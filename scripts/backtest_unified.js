// scripts/backtest_unified.js
// ═══════════════════════════════════════════════════════════════════════
// UNIFIED SETUP BACKTEST — bar-by-bar replay across all setup families.
// One canonical source replacing fragmented per-setup scripts.
// Writes to performance_audit with signal_type='UNIFIED_BACKTEST'.
//
// Scope: 405 sessions, 2023-11-16 → present.
// Setups: 9 level fades, IB, C_STANDALONE, OTD, VA_RESP, TRT, BRACKET,
//         VWAP_MAGNET, STOP_SWEEP, COIL_SURGE, RSI_DIV.
// Not included: FAILED_AUCTION (timeline-event dependent),
//               ABSORPTION (bar-pattern + day_type gate; add later),
//               ZONE_EDGE_FADE, C_REVERSAL, C_PAIRED, TRT_MAH (rare).
// ═══════════════════════════════════════════════════════════════════════

import fs from 'fs';
import { query } from '../server/db.js';
import { computeRigor } from '../server/services/rigorDiagnostics.js';
import { findTradingDayGaps, classifyOpeningCallType } from '../server/services/queries.js';

const PT     = 2;   // $2/pt NQ micro
const COMM   = 2;   // $2 round-trip commission ($1/side x2, corrected 2026-08-11 — matches server/config/instruments.js MNQ.commissionPerRoundTrip)
const DRY_RUN = process.argv.includes('--dry-run');
// Research hooks (2026-10-26, stored-vs-tick level comparison): UB_LEVELS_TABLE swaps the level source (default the canonical level_prices); UB_DUMP=<path> writes every resolved trade as JSON. Both inert unless set.
const LEVELS_TABLE = /^[a-z0-9_]+$/.test(process.env.UB_LEVELS_TABLE || '') ? process.env.UB_LEVELS_TABLE : 'level_prices';
// UB_ACD_TABLE (2026-10-27) swaps the ACD source (default acd_daily_log), for before/after checks of ACD repairs. Inert unless set.
const ACD_TABLE = /^[a-z0-9_]+$/.test(process.env.UB_ACD_TABLE || '') ? process.env.UB_ACD_TABLE : 'acd_daily_log';

// ── helpers ──────────────────────────────────────────────────────────────────
const mean = arr => arr.length ? arr.reduce((a,b)=>a+b,0)/arr.length : null;
const pct  = (n,d) => d > 0 ? (n/d*100).toFixed(1)+'%' : 'N/A';

function percentile(sorted, p) {
  if (!sorted.length) return null;
  const idx = (p / 100) * (sorted.length - 1);
  const lo = Math.floor(idx), hi = Math.ceil(idx);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo);
}

function floorPivots(h, l, c) {
  const pp = (h + l + c) / 3;
  return { FLOOR_PIVOT: pp, FLOOR_R1: 2*pp - l, FLOOR_S1: 2*pp - h };
}
// Exported alongside `resolve`/`loadData`/`detectStopSweep` below (2026-08-11, roadmap
// Phase 4, Setup B) so a new-setup Stage 1 script that reuses detectStopSweep's real fires
// can also reuse this trivial-but-canonical pivot formula rather than re-typing it.

// MAE/MFE stats helper
function mfmaeStats(vals) {
  if (!vals.length) return { p50: null, p75: null, p90: null, avg: null };
  const s = [...vals].sort((a,b)=>a-b);
  return { p50: percentile(s,50), p75: percentile(s,75), p90: percentile(s,90), avg: mean(vals) };
}

// ── Resolution ────────────────────────────────────────────────────────────────
// Walk bars from entryIdx+1. Returns { result, pnl, mae, mfe, barsHeld }.
// Conservative same-bar rule: if stop and target both hit in same bar → STOP_HIT.
// Already exported via the named `export { resolve, ... }` block at the bottom of this
// file (added 2026-07-28) -- reuse that, don't add a second export site.
function resolve(bars, entryIdx, direction, entry, stop, target, maxBars = 240) {
  let mae = 0, mfe = 0;
  const isLong = direction === 'LONG';
  for (let i = entryIdx + 1; i < bars.length && i <= entryIdx + maxBars; i++) {
    const b = bars[i];
    const excursionAdverse  = isLong ? entry - b.low  : b.high - entry;
    const excursionFavorable = isLong ? b.high - entry : entry - b.low;
    mae = Math.max(mae, excursionAdverse);
    mfe = Math.max(mfe, excursionFavorable);

    const stopHit   = isLong ? b.low  <= stop   : b.high >= stop;
    const targetHit = isLong ? b.high >= target  : b.low  <= target;

    if (stopHit && targetHit) {
      // same-bar: conservative — stop wins
      return { result: 'STOP_HIT', pnl: -(entry - stop) * PT - COMM, mae, mfe, barsHeld: i - entryIdx };
    }
    if (stopHit)   return { result: 'STOP_HIT',   pnl: -(Math.abs(entry - stop))   * PT - COMM, mae, mfe, barsHeld: i - entryIdx };
    if (targetHit) return { result: 'TARGET_HIT', pnl:  (Math.abs(target - entry)) * PT - COMM, mae, mfe, barsHeld: i - entryIdx };
  }
  // FIXED 2026-08-05: this used to unconditionally return barsHeld: maxBars on the EXPIRED
  // path, regardless of how many bars the loop actually examined -- wrong whenever the walk
  // ran out of real bar data (bars.length) before reaching maxBars, which is the normal case
  // for any near-real-time use (a fire close to "now" simply doesn't have maxBars of future
  // data yet). Found auditing scripts/export_row_level_audit_20260805.mjs's "uncensored MAE/
  // MFE" column: every single row reported barsHeld=390 (=maxBars) including a fire only ~30
  // real minutes before the export ran -- confirmed via a direct bar-count check that only 31
  // real bars actually existed and were walked, not 390. The mae/mfe VALUES were already
  // correct (the loop's own bounds -- `i < bars.length` -- were never wrong), only this
  // diagnostic field was. Now reports the actual number of bars examined either way.
  const lastIdxExamined = Math.min(bars.length - 1, entryIdx + maxBars);
  return { result: 'EXPIRED', pnl: 0, mae, mfe, barsHeld: Math.max(0, lastIdxExamined - entryIdx) };
}

// ── Scale-out resolver: T1 (half off) then runner after stop moves to BE ─────
// Returns combined PnL: T1 half-lot + runner half-lot. Stop = 30pt; T1 = 20pt; runner = custom.
function resolveScaleOut(bars, entryIdx, direction, entry, t1Target, runnerTarget, stop, maxBars = 240) {
  let mae = 0, mfe = 0;
  const isLong = direction === 'LONG';
  let t1Hit = false;
  let beStop = stop; // stop stays original until T1 hit, then moves to entry (BE)
  let halfPnl = 0;
  for (let i = entryIdx + 1; i < bars.length && i <= entryIdx + maxBars; i++) {
    const b = bars[i];
    mae = Math.max(mae, isLong ? entry - b.low : b.high - entry);
    mfe = Math.max(mfe, isLong ? b.high - entry : entry - b.low);
    const stopHit = isLong ? b.low <= beStop : b.high >= beStop;
    if (!t1Hit) {
      const t1Hit_ = isLong ? b.high >= t1Target : b.low <= t1Target;
      if (stopHit && t1Hit_) {
        return { result: 'STOP_HIT', pnl: -(Math.abs(entry - stop)) * PT - COMM, mae, mfe, barsHeld: i - entryIdx };
      }
      if (stopHit) return { result: 'STOP_HIT', pnl: -(Math.abs(entry - stop)) * PT - COMM, mae, mfe, barsHeld: i - entryIdx };
      if (t1Hit_) {
        t1Hit = true;
        halfPnl = Math.abs(t1Target - entry) * PT * 0.5 - COMM * 0.5;
        beStop = entry; // move stop to breakeven on remaining half
      }
    } else {
      const runnerHit = isLong ? b.high >= runnerTarget : b.low <= runnerTarget;
      if (stopHit && runnerHit) {
        // same bar: conservative — stop wins on runner; T1 half already locked
        return { result: 'T1_ONLY', pnl: halfPnl - COMM * 0.5, mae, mfe, barsHeld: i - entryIdx };
      }
      if (stopHit) return { result: 'T1_ONLY', pnl: halfPnl - COMM * 0.5, mae, mfe, barsHeld: i - entryIdx };
      if (runnerHit) return { result: 'TARGET_HIT', pnl: halfPnl + Math.abs(runnerTarget - entry) * PT * 0.5 - COMM * 0.5, mae, mfe, barsHeld: i - entryIdx };
    }
  }
  // Expired: if T1 already hit, lock in T1 half
  if (t1Hit) return { result: 'T1_ONLY', pnl: halfPnl - COMM * 0.5, mae, mfe, barsHeld: maxBars };
  return { result: 'EXPIRED', pnl: 0, mae, mfe, barsHeld: maxBars };
}

// ── Aggregate stats for a set of resolved trades ──────────────────────────────
function aggregate(trades) {
  if (!trades.length) return null;
  const decided = trades.filter(t => t.result !== 'EXPIRED');
  // T1_ONLY = T1 hit, runner stopped at BE — profitable, counts as a win
  const wins    = decided.filter(t => t.result === 'TARGET_HIT' || t.result === 'T1_ONLY');
  const totalPnl = trades.reduce((s,t) => s + t.pnl, 0);
  const maeSorted = [...trades.map(t=>t.mae)].sort((a,b)=>a-b);
  const mfeSorted = [...trades.map(t=>t.mfe)].sort((a,b)=>a-b);
  // Winner-only MAE: how much room did winning trades need before succeeding
  const winMaeSorted = [...wins.map(t=>t.mae)].sort((a,b)=>a-b);
  return {
    n: trades.length,
    decided: decided.length,
    wins: wins.length,
    wr: decided.length ? wins.length / decided.length : null,
    totalPnl,
    evPerTrade: totalPnl / trades.length,
    p50_mae: percentile(maeSorted, 50),
    p75_mae: percentile(maeSorted, 75),
    p90_mae: percentile(maeSorted, 90),
    p80_mae_winners: wins.length >= 5 ? percentile(winMaeSorted, 80) : null,  // stop calibration
    p50_mfe: percentile(mfeSorted, 50),
    p75_mfe: percentile(mfeSorted, 75),
  };
}

// ── Data loading ──────────────────────────────────────────────────────────────
async function loadData() {
  console.log('Loading data...');

  // All RTH bars bulk (the big one)
  const barsRes = await query(`
    SELECT ts::date::text as d,
           EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts)::int as tod,
           open::float, high::float, low::float, close::float,
           COALESCE(volume,0)::int as vol,
           COALESCE(bid_volume,0)::int as bid_vol,
           COALESCE(ask_volume,0)::int as ask_vol
    FROM price_bars_primary
    WHERE symbol='NQ'
      AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 959
    ORDER BY ts
  `);
  const barsByDate = new Map();
  for (const r of barsRes.rows) {
    if (!barsByDate.has(r.d)) barsByDate.set(r.d, []);
    barsByDate.get(r.d).push(r);
  }
  console.log(`  Bars: ${barsRes.rows.length} across ${barsByDate.size} sessions`);

  // ACD daily log (OR levels, A/C signals, day_type, NL30 score, A levels for TRT stops)
  const acdRes = await query(`
    SELECT trade_date::text as d,
           or_high::float, or_low::float,
           a_up_level::float, a_down_level::float,
           COALESCE(a_up_fired, false) as a_up,
           COALESCE(a_down_fired, false) as a_down,
           COALESCE(c_up_confirmed, false) as c_up,
           COALESCE(c_down_confirmed, false) as c_down,
           day_type,
           COALESCE(daily_score, 0)::int as score,
           SUM(COALESCE(daily_score,0)) OVER (ORDER BY trade_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW) as nl30
    FROM ${ACD_TABLE}
    ORDER BY trade_date
  `);
  const acdByDate = new Map();
  for (const r of acdRes.rows) acdByDate.set(r.d, r);
  console.log(`  ACD log: ${acdRes.rows.length} rows`);

  // Developing value log (PD VA/POC — using prior day's values)
  const dvlRes = await query(`
    SELECT trade_date::text as d,
           poc::float, vah::float, val::float,
           session_high::float, session_low::float, session_close::float
    FROM developing_value_log
    ORDER BY trade_date
  `);
  const dvlByDate = new Map();
  for (const r of dvlRes.rows) dvlByDate.set(r.d, r);
  console.log(`  DVL: ${dvlRes.rows.length} rows`);

  // Rolling 30-session VWAP std (close vs RTH VWAP) — σ-based threshold for VWAP_MAGNET
  // Computed from bars directly so backtest coverage matches full bar history
  const vwapStdRes = await query(`
    WITH rth_session AS (
      SELECT ts::date::text as d,
        (array_agg(close ORDER BY ts DESC))[1]::float as session_close,
        SUM((high+low+close)/3.0 * volume) / NULLIF(SUM(volume::float),0) as session_vwap
      FROM price_bars_primary
      WHERE symbol='NQ'
        AND EXTRACT(hour FROM ts)*60+EXTRACT(minute FROM ts) BETWEEN 570 AND 959
      GROUP BY ts::date
    )
    SELECT d,
      (session_close - session_vwap)::float as close_vs_vwap,
      STDDEV(session_close - session_vwap) OVER (
        ORDER BY d ROWS BETWEEN 30 PRECEDING AND 1 PRECEDING
      )::float as rolling_std
    FROM rth_session ORDER BY d
  `);
  const vwapStdByDate = new Map();
  for (const r of vwapStdRes.rows) {
    if (r.rolling_std != null) vwapStdByDate.set(r.d, r.rolling_std);
  }
  console.log(`  VWAP std: ${vwapStdByDate.size} sessions with rolling std`);

  // Compute mean of all available rolling stds — used as fallback for early sessions
  const vwapStdVals = [...vwapStdByDate.values()].filter(v => v > 10);
  const vwapStdFallback = vwapStdVals.length >= 10 ? mean(vwapStdVals) : 130;

  // Ordered list of all trading dates with complete data
  const dates = [...barsByDate.keys()]
    .filter(d => acdByDate.has(d))
    .sort();

  console.log(`  Total qualifying dates: ${dates.length} (${dates[0]} → ${dates[dates.length-1]})`);

  // Live-matching stop/target calibration for any LONG/SHORT-direction setup pair, keyed by
  // full setup_type (BASE_LONG/BASE_SHORT), latest run_date -- mirrors acd.js's own
  // getCached(...)?._opt?.[type] contract (2026-09-07, OPEN_DECISION
  // backtest_unified_detectors_systemic_divergence_20260907, first written for VWAP_MAGNET's
  // reconciliation, reused here rather than copy-pasting the same query again for
  // VALUE_AREA_RESPONSIVE). Returns {} for a direction with no OPTIMAL_STOP row yet -- callers
  // fall back to their own pre-calibration literal, same as acd.js's own fallback.
  async function loadDirectionalCalib(baseType) {
    const res = await query(`
      SELECT DISTINCT ON (signal_name) signal_name, optimal_stop::float as stop, optimal_target::float as target
      FROM performance_audit
      WHERE signal_type = 'OPTIMAL_STOP' AND signal_name IN ($1, $2)
      ORDER BY signal_name, run_date DESC
    `, [`${baseType}_LONG`, `${baseType}_SHORT`]);
    const calib = { LONG: {}, SHORT: {} };
    for (const r of res.rows) {
      if (r.stop == null || r.target == null) continue;
      const dir = r.signal_name.endsWith('_LONG') ? 'LONG' : 'SHORT';
      calib[dir] = { stop: r.stop, target: r.target };
    }
    return calib;
  }

  const vwapMagnetCalib = await loadDirectionalCalib('VWAP_MAGNET');
  console.log(`  VWAP Magnet calib: LONG stop=${vwapMagnetCalib.LONG.stop ?? 'fallback-30'}/target=${vwapMagnetCalib.LONG.target ?? 'fallback-20'}, SHORT stop=${vwapMagnetCalib.SHORT.stop ?? 'fallback-30'}/target=${vwapMagnetCalib.SHORT.target ?? 'fallback-20'}`);

  // FIXED 2026-09-07 (same OPEN_DECISION): detectVAResp's stop was a hardcoded literal
  // distance from the LEVEL (pdVAH+18/pdVAL-8, itself a "no static thresholds" violation
  // independent of anything else) and its target was the structural PD POC/VAH/VAL level --
  // live moved to a calibrated FLAT distance from ENTRY for both (acd.js ~2553-2562).
  const vaRespCalib = await loadDirectionalCalib('VALUE_AREA_RESPONSIVE');
  console.log(`  Value Area Responsive calib: LONG stop=${vaRespCalib.LONG.stop ?? 'fallback-30'}/target=${vaRespCalib.LONG.target ?? 'fallback-28'}, SHORT stop=${vaRespCalib.SHORT.stop ?? 'fallback-30'}/target=${vaRespCalib.SHORT.target ?? 'fallback-28'}`);

  return { barsByDate, acdByDate, dvlByDate, dates, vwapStdByDate, vwapStdFallback, vwapMagnetCalib, vaRespCalib };
}

// ── 5-day bracket levels ──────────────────────────────────────────────────────
function buildBracketLevels(dates, barsByDate) {
  const bracketByDate = new Map();
  for (let i = 5; i < dates.length; i++) {
    const prior5 = dates.slice(i-5, i);
    let hi = -Infinity, lo = Infinity;
    for (const d of prior5) {
      const bars = barsByDate.get(d) || [];
      for (const b of bars) { hi = Math.max(hi, b.high); lo = Math.min(lo, b.low); }
    }
    if (hi > lo) bracketByDate.set(dates[i], { top: hi, bot: lo });
  }
  return bracketByDate;
}

// ── 5-day rolling OR mid ──────────────────────────────────────────────────────
function buildOrMids(dates, acdByDate) {
  const or5MidByDate = new Map();
  for (let i = 5; i < dates.length; i++) {
    const prior5 = dates.slice(i-5, i).map(d => acdByDate.get(d)).filter(Boolean);
    const orHighs = prior5.map(r=>r.or_high).filter(v=>v!=null);
    const orLows  = prior5.map(r=>r.or_low).filter(v=>v!=null);
    if (orHighs.length >= 3) {
      or5MidByDate.set(dates[i], (Math.max(...orHighs) + Math.min(...orLows)) / 2);
    }
  }
  return or5MidByDate;
}

// ── 10-day rolling IB mid ─────────────────────────────────────────────────────
function buildIbMids(dates, barsByDate) {
  const ib10MidByDate = new Map();
  for (let i = 10; i < dates.length; i++) {
    const prior10 = dates.slice(i-10, i);
    const mids = [];
    for (const d of prior10) {
      const bs = barsByDate.get(d);
      if (!bs) continue;
      const ibBars = bs.filter(b => b.tod >= 570 && b.tod < 630);
      if (ibBars.length < 3) continue;
      const ibH = Math.max(...ibBars.map(b => b.high));
      const ibL = Math.min(...ibBars.map(b => b.low));
      mids.push((ibH + ibL) / 2);
    }
    if (mids.length >= 7) {
      ib10MidByDate.set(dates[i], mids.reduce((a, b) => a + b, 0) / mids.length);
    }
  }
  return ib10MidByDate;
}

// ── Value area from a bag of bars (70% volume) ───────────────────────────────
function computeVA(bars) {
  const vbk = {};
  for (const b of bars) {
    const bk = Math.round(b.close / 25) * 25;
    vbk[bk] = (vbk[bk] || 0) + b.vol;
  }
  const sorted = Object.entries(vbk).sort((a, b) => Number(b[1]) - Number(a[1]));
  const totalV = sorted.reduce((s, [, v]) => s + Number(v), 0);
  if (!totalV) return null;
  let cumV = 0; const levels = [];
  for (const [price, vol] of sorted) {
    cumV += Number(vol); levels.push(parseFloat(price));
    if (cumV >= totalV * 0.7) break;
  }
  if (!levels.length) return null;
  return { vah: Math.max(...levels), val: Math.min(...levels) };
}

// ── Monthly open (first RTH 9:30 bar of the current calendar month) ──────────
function buildMonthlyOpens(dates, barsByDate) {
  const monthOpenByDate = new Map();
  const firstOpenByMonth = new Map();
  for (const d of dates) {
    const month = d.slice(0, 7);
    if (!firstOpenByMonth.has(month)) {
      const bars = barsByDate.get(d) || [];
      // bars are ordered by ts; first bar = open bar of the month's first trading day
      if (bars.length && bars[0].open != null) firstOpenByMonth.set(month, bars[0].open);
    }
  }
  for (const d of dates) {
    const month = d.slice(0, 7);
    const open = firstOpenByMonth.get(month);
    if (open != null) monthOpenByDate.set(d, open);
  }
  console.log(`  Monthly opens: ${firstOpenByMonth.size} months`);
  return monthOpenByDate;
}

// ── Prior calendar month value area ──────────────────────────────────────────
function buildPriorMonthVAs(dates, barsByDate) {
  const barsByMonth = new Map();
  for (const d of dates) {
    const month = d.slice(0, 7);
    if (!barsByMonth.has(month)) barsByMonth.set(month, []);
    for (const b of (barsByDate.get(d) || [])) barsByMonth.get(month).push(b);
  }
  const vaByMonth = new Map();
  for (const [month, bars] of barsByMonth) {
    const va = computeVA(bars);
    if (va) vaByMonth.set(month, va);
  }
  const pmVAByDate = new Map();
  for (const d of dates) {
    const [yr, mo] = d.slice(0, 7).split('-').map(Number);
    const prevMo = mo === 1 ? `${yr-1}-12` : `${yr}-${String(mo-1).padStart(2,'0')}`;
    const va = vaByMonth.get(prevMo);
    if (va) pmVAByDate.set(d, va);
  }
  console.log(`  Prior-month VAs: ${pmVAByDate.size} dates`);
  return pmVAByDate;
}

// ── Rolling 1M and 3M value areas ────────────────────────────────────────────
function buildRollingVAs(dates, barsByDate) {
  const m1VAByDate = new Map();
  const m3VAByDate = new Map();
  const dateMs = new Map(dates.map(d => [d, new Date(d + 'T12:00:00').getTime()]));
  const MS_30D = 30 * 24 * 3600 * 1000;
  const MS_90D = 90 * 24 * 3600 * 1000;

  for (let i = 1; i < dates.length; i++) {
    const d = dates[i];
    const dMs = dateMs.get(d);
    const m1Bars = [], m3Bars = [];
    for (let j = i - 1; j >= 0; j--) {
      const dj = dates[j];
      const diff = dMs - dateMs.get(dj);
      if (diff > MS_90D) break;
      const bs = barsByDate.get(dj) || [];
      m3Bars.push(...bs);
      if (diff <= MS_30D) m1Bars.push(...bs);
    }
    if (m1Bars.length >= 100) { const va = computeVA(m1Bars); if (va) m1VAByDate.set(d, va); }
    if (m3Bars.length >= 100) { const va = computeVA(m3Bars); if (va) m3VAByDate.set(d, va); }
  }
  console.log(`  Rolling VAs: 1M=${m1VAByDate.size} 3M=${m3VAByDate.size} dates`);
  return { m1VAByDate, m3VAByDate };
}

// ── Prior calendar-week high/low ──────────────────────────────────────────────
function buildPriorWeekLevels(dates, barsByDate) {
  const pwByDate = new Map();
  for (let i = 0; i < dates.length; i++) {
    const d = dates[i];
    const dt = new Date(d + 'T12:00:00');
    const dow = dt.getDay(); // 0=Sun,1=Mon,...,5=Fri
    // Monday of current week
    const thisMon = new Date(dt);
    thisMon.setDate(dt.getDate() - (dow === 0 ? 6 : dow - 1));
    // Last Friday = thisMon - 3 days; last Monday = lastFri - 4 days
    const lastFri = new Date(thisMon); lastFri.setDate(thisMon.getDate() - 3);
    const lastMon = new Date(lastFri);  lastMon.setDate(lastFri.getDate() - 4);
    const fromStr = lastMon.toISOString().slice(0, 10);
    const toStr   = lastFri.toISOString().slice(0, 10);
    let hi = null, lo = null;
    for (let j = i - 1; j >= 0 && dates[j] >= fromStr; j--) {
      if (dates[j] > toStr) continue;
      for (const b of (barsByDate.get(dates[j]) || [])) {
        if (hi === null || b.high > hi) hi = b.high;
        if (lo === null || b.low  < lo) lo = b.low;
      }
    }
    if (hi != null && lo != null) pwByDate.set(d, { high: hi, low: lo });
  }
  console.log(`  Prior-week levels: ${pwByDate.size} dates`);
  return pwByDate;
}

// ── 2-session composite POC ───────────────────────────────────────────────────
function buildTwoDayPOC(dates, barsByDate) {
  // FIXED 2026-08-31 (OPEN_DECISION audit_remaining_positional_dategap_scripts_20260831):
  // dates[i-1]/dates[i-2] below are treated as "the prior 2 trading sessions" -- silently
  // wrong on the handful of dates immediately after one of the real ~63-day NQ
  // contract-rollover gaps in price_bars_dedup_hist (Dec2023-May2025, see
  // server/services/queries.js's header comment), where they're actually ~2 months in the
  // past. Feeds PD2_VAH/PD2_VAL/2D_POC, already confirmed no real edge (CLAUDE.md, 2026-07-17)
  // independent of this fix -- applied for correctness/completeness, not because this signal
  // is expected to matter.
  const gapAfterIndex = new Set(findTradingDayGaps(dates, 5).map(g => g.fromIndex));
  const pocByDate = new Map();
  for (let i = 2; i < dates.length; i++) {
    if (gapAfterIndex.has(i - 1) || gapAfterIndex.has(i - 2)) continue;
    const bars = [...(barsByDate.get(dates[i-1]) || []), ...(barsByDate.get(dates[i-2]) || [])];
    if (!bars.length) continue;
    const vbk = {};
    for (const b of bars) {
      const bk = Math.round(b.close / 25) * 25;
      vbk[bk] = (vbk[bk] || 0) + b.vol;
    }
    const sorted = Object.entries(vbk).sort((a, b) => b[1] - a[1]);
    if (sorted.length) pocByDate.set(dates[i], parseFloat(sorted[0][0]));
  }
  console.log(`  2D POC: ${pocByDate.size} dates`);
  return pocByDate;
}

// ── Per-session PD IB mid ─────────────────────────────────────────────────────
function pdIbMid(prevBars) {
  if (!prevBars) return null;
  const ibBars = prevBars.filter(b => b.tod >= 570 && b.tod < 600);
  if (!ibBars.length) return null;
  const ibH = Math.max(...ibBars.map(b=>b.high));
  const ibL = Math.min(...ibBars.map(b=>b.low));
  return (ibH + ibL) / 2;
}

// ── SETUP DETECTION ───────────────────────────────────────────────────────────
// Each detector returns an array of { type, direction, entryIdx, entry, stop, target }
// entryIdx is the bars[] index of the detection bar (resolution starts at entryIdx+1).

// 1. Level Fades — IB-close gate: no touches before 10:30 AM (matching live system's 60-bar minimum)
// Proximity widened to 15pt (was 10pt) to match live detection and catch approaches that
// reverse before piercing deeply. confluenceCount tags how many OTHER levels fired within
// the same bar — feeds CONFLUENCE_AUDIT in performance_audit.
// Per-level formation gate (ET minute-of-day a level is first known without lookahead),
// matching the exact convention already established and verified across the 2026-07-14
// window-mismatch repair waves (scripts/repair_cam_r4_s3_window_mismatch.mjs,
// repair_top8_window_mismatch.mjs, repair_ib_dependent_window_mismatch.mjs,
// repair_remaining_window_mismatch.mjs, repair_weekly_vwap_window_mismatch.mjs) — reused
// here rather than re-derived, since re-deriving per-level formation timing from scratch
// is exactly the kind of mistake that caused the original CAM_R4/CAM_S3 lookahead bug.
// Default is RTH_START (570, 9:30 ET) for every prior-period level (prior day/week/month/
// quarter, floor/camarilla pivots, ONH/ONL, all rolling composites — verified directly
// against their own computation functions in this file: buildIbMids/buildRollingVAs/
// buildTwoDayPOC/etc. all window strictly BEFORE the current date, never including it).
// Only same-day-forming levels get a later gate: OR5_HIGH/OR5_LOW/OR5_MID need the opening
// range's own bars to complete (575 = bars 570-574), IB-dependent levels need IB to close (630).
const RTH_START = 570, RTH_END = 960; // 9:30 AM - 4:00 PM ET, matches live acd.js's all-session detection
// FIXED 2026-08-12: OR5_MID (renamed from OR_MID_AFTER_IB) was still gated at 630 here,
// the exact stale copy-paste bug already found and fixed live in acd.js on 2026-07-16 (the
// OR mid forms with the 5-min OR itself, ~9:35 ET, and was never actually IB-dependent) --
// this backtest script's population never got that correction, so its formation-gate
// filtering has been silently more restrictive than live detection for nearly a month.
const LEVEL_GATES = {
  OR5_HIGH: 575, OR5_LOW: 575, OR5_MID: 575,
  IB_HIGH: 630, IB_LOW: 630, IB_MID_SCALP: 630,
};

// Direction convention fixed 2026-07-27 (backtest_unified_uses_wrong_direction_formula_for_rth):
// this used to compare only the 1 prior bar's close vs the level (`prev.close > lvl`) --
// structurally the early-touch-backfill convention, NOT the live RTH candidate path's own
// convention. Confirmed directly against the live system (server/routes/acd.js's `nearLevels`
// block: `approachDir = last5[0].close < currentPrice ? FROM_BELOW : FROM_ABOVE`, 5-bar
// momentum vs the CURRENT price, not 1-bar vs the level) -- the two conventions disagreed on
// 27.5% (39/142) of real RTH touches, a real methodology gap, not noise. Now matches the live
// formula exactly: 5 bars ago's close vs the current (touch) bar's close.
function detectLevelFades(bars, levels, isMonday) {
  const STOP = isMonday ? 60 : 90, TARGET = isMonday ? 30 : 40;
  const fires = [];
  const fired = new Set();
  for (let i = 5; i < bars.length; i++) {
    const b = bars[i];
    if (b.tod < RTH_START || b.tod >= RTH_END) continue;
    for (const [name, entry] of Object.entries(levels)) {
      if (b.tod < (LEVEL_GATES[name] ?? RTH_START)) continue; // not yet formed
      // Level entry can be a plain price or { price, stop, target } for custom params
      const lvl    = (entry !== null && typeof entry === 'object') ? entry.price  : entry;
      const stopPt = (entry !== null && typeof entry === 'object') ? (entry.stop   ?? STOP)   : STOP;
      const tgtPt  = (entry !== null && typeof entry === 'object') ? (entry.target ?? TARGET) : TARGET;
      if (lvl == null || fired.has(name)) continue;
      const nearNow  = Math.abs(b.close - lvl) <= 15;
      if (!nearNow) continue;
      const fromAbove = !(bars[i - 5].close < b.close); // matches acd.js's approachDir/isLong exactly
      const dir = fromAbove ? 'LONG' : 'SHORT';
      fires.push({ type: `${name}_${dir}`, direction: dir,
        entryIdx: i, entry: b.close,
        // stopPts/targetPts (2026-08-12, added for scripts/backtest_defended_level_retest.mjs):
        // the point-distance form of the same stop/target already computed below -- needed by
        // any caller that re-derives a NEW stop/target from a LATER bar's close (a delayed-entry
        // arm) rather than reusing entry/stop/target as-is. Purely additive; every existing
        // caller of this function is unaffected.
        stopPts: stopPt, targetPts: tgtPt,
        stop:   dir === 'LONG' ? b.close - stopPt : b.close + stopPt,
        target: dir === 'LONG' ? b.close + tgtPt  : b.close - tgtPt });
      fired.add(name);
    }
  }
  // Tag each fire with how many other levels fired on the same bar (confluence)
  for (const fire of fires) {
    fire.confluenceCount = fires.filter(f => f.entryIdx === fire.entryIdx).length;
  }
  return fires;
}

// 2. IB (bearish/bullish) — detected at IB close (first bar at tod >= 600)
function detectIB(bars, orH, orL, pdVAH, pdVAL) {
  const ibBars = bars.filter(b => b.tod >= 570 && b.tod < 600);
  if (ibBars.length < 2) return [];
  const ibH = Math.max(...ibBars.map(b=>b.high));
  const ibL = Math.min(...ibBars.map(b=>b.low));
  const ibMid = (ibH + ibL) / 2;
  const ibClose = ibBars[ibBars.length-1].close;
  const totalAsk = ibBars.reduce((s,b)=>s+b.ask_vol,0);
  const totalBid = ibBars.reduce((s,b)=>s+b.bid_vol,0);
  // Use price direction when no volume data (bid/ask = 0)
  const hasVol = totalAsk + totalBid > 0;
  const isBull = hasVol ? (ibClose > ibMid && totalAsk >= totalBid) : (ibClose > ibMid);
  const isBear = hasVol ? (ibClose < ibMid && totalBid > totalAsk) : (ibClose < ibMid);
  if (!isBull && !isBear) return [];

  // Entry: first post-IB bar where price is on correct side of IB mid
  const postIdx = bars.findIndex(b => b.tod >= 600);
  if (postIdx === -1) return [];
  for (let i = postIdx; i < bars.length && bars[i].tod < 720; i++) {
    const b = bars[i];
    if (isBull && b.close > ibMid) {
      const target = pdVAH && pdVAH > b.close ? pdVAH : ibH + (orH - orL) * 0.5;
      return [{ type: 'IB_BULLISH', direction: 'LONG', entryIdx: i, entry: b.close,
        stop: ibL - 2, target }];
    }
    if (isBear && b.close < ibMid) {
      const ibRange = ibH - ibL;
      const target = pdVAL && pdVAL < b.close ? pdVAL : ibL - (orH - orL) * 0.5;
      return [{ type: 'IB_BEARISH', direction: 'SHORT', entryIdx: i, entry: b.close,
        stop: ibMid + ibRange * 0.46, target }];
    }
  }
  return [];
}

// 3. C_STANDALONE (no A fired, first OR break)
// FIXED 2026-09-07 (OPEN_DECISION backtest_unified_detectors_systemic_divergence_20260907):
// 3 divergences from live (acd.js ~2578-2591) closed. (1) live also gates on
// !hasCFiredToday, passed in here -- numerically a no-op given this function's own
// single-fire-per-session loop already prevents a second fire, and given ACD's C
// confirmation structurally requires A to have fired first (so hasCFiredToday can only be
// true here if aUp/aDown is also true, already excluded by the line below) -- kept as an
// explicit parameter for exact parity rather than relying on that being obvious to a future
// reader. (2) DOWN branch now requires nearPD2VA (proximity to a 2-days-prior value area
// level) exactly like live -- a REAL population-narrowing gate, computed per-bar since
// currentPrice is per-bar here (live evaluates it fresh each poll). (3) orRange fallback
// aligned to live's real 80 (was 60) -- both are dead code in practice since orH>orL is
// never falsy for a real OR, but aligned exactly per this reconciliation's own standard.
function detectCStandalone(bars, orH, orL, aUp, aDown, pdVAH, pdVAL, hasCFiredToday, pd2VAH, pd2VAL) {
  if (aUp || aDown || hasCFiredToday) return [];
  const orRange = orH - orL || 80;
  const fires = [];
  let cFired = false;
  for (let i = 0; i < bars.length; i++) {
    if (cFired) break;
    const b = bars[i];
    const nearPD2VA = (pd2VAH && Math.abs(b.close - pd2VAH) <= 25) || (pd2VAL && Math.abs(b.close - pd2VAL) <= 25);
    if (b.close > orH) {
      const target = pdVAH && pdVAH > b.close ? pdVAH : b.close + orRange;
      fires.push({ type: 'C_STANDALONE_UP', direction: 'LONG', entryIdx: i, entry: b.close,
        stop: orL - 4, target });
      cFired = true;
    } else if (b.close < orL && nearPD2VA) {
      const target = pdVAL && pdVAL < b.close ? pdVAL : b.close - orRange;
      fires.push({ type: 'C_STANDALONE_DOWN', direction: 'SHORT', entryIdx: i, entry: b.close,
        stop: orH + 4, target });
      cFired = true;
    }
  }
  return fires;
}

// detectOTD() (OPEN_TEST_DRIVE) removed 2026-09-07 (backtest_unified_detectors_systemic_
// divergence_20260907): OPEN_TEST_DRIVE_LONG/SHORT is unconditionally, permanently killed
// live (acd.js ~1890-1899, hardcoded OTD_HARDCODED_KILL gate, confirmed negative both
// directions: LONG -$100 EV N=44, SHORT -$74 EV N=45, suppressed 2026-07-05) -- not a
// suppress-pending-recovery state, so continuing to backtest it here produced zero-value
// output every weekly run. Checked for consumers before removing: BacktestView.jsx's "Open
// Test Drive" dropdown filters a different field (auction_reads.opening_call_type) and never
// called this function or read its UNIFIED_BACKTEST row -- nothing else referenced it.

// 5. VALUE_AREA_RESPONSIVE (open inside prior value, price tests VA edge)
// FIXED 2026-09-07 (OPEN_DECISION backtest_unified_detectors_systemic_divergence_20260907):
// this used to fire unconditionally (no OPEN_DRIVE exclusion, unlike live), use a stop that
// was a hardcoded literal distance from the LEVEL (pdVAH+18/pdVAL-8 -- itself a "no static
// thresholds" violation independent of the reconciliation), and target the structural PD
// POC/VAH/VAL level. Live (acd.js ~2543-2562) gates on the opening call type NOT being
// OPEN_DRIVE and uses a calibrated FLAT distance from ENTRY for both stop and target -- now
// matches exactly: same gate (classifyOpeningCallType(), shared with acd.js via queries.js,
// not reimplemented a third time), same calibrated stop/target source (calib =
// {LONG:{stop,target}, SHORT:{stop,target}} from loadData()'s vaRespCalib).
function detectVAResp(bars, pdVAH, pdVAL, orH, orL, calib = {}) {
  if (!pdVAH || !pdVAL || !orH || !orL) return [];
  // FIXED 2026-09-07 (found while re-verifying this reconciliation against real SETUP_STATUS
  // data -- the two disagreed in SIGN, not just magnitude, which is what caught this): this
  // used to gate on bars[0].close (the very first 1-min bar's close) being inside PD value.
  // Live's actual gate (acd.js ~1666-1667, liveOpenVsPrior === 'INSIDE_VALUE') uses the
  // Opening Range MIDPOINT ((orH+orL)/2), a materially different quantity computed only once
  // the OR period completes, not the instant-of-open price. Using the wrong variable here
  // silently selected a different (and differently-profitable) population of days.
  const orMid = (orH + orL) / 2;
  const insideValue = orMid >= pdVAL && orMid <= pdVAH;
  if (!insideValue) return [];
  const first15Bars = bars.filter(b => b.tod >= 570 && b.tod <= 585);
  if (classifyOpeningCallType(first15Bars, orH, orL) === 'OPEN_DRIVE') return [];

  const shortC = calib.SHORT || {}, longC = calib.LONG || {};
  const shortStopPts = shortC.stop ?? 30, shortTargetPts = shortC.target ?? 28;
  const longStopPts = longC.stop ?? 30, longTargetPts = longC.target ?? 28;
  const fires = [];

  // FIXED 2026-09-07 (same pass, found the same way -- checking against real SETUP_STATUS
  // numbers after the INSIDE_VALUE fix still showed a WR mismatch too large to be explained
  // by calibration drift alone): these loops used to break at tod>=720 (noon), but live
  // re-evaluates currentPrice vs pdVAH/pdVAL on every poll all session long (acd.js ~2543 has
  // no time-of-day gate beyond the outer etMinNow<960 RTH block) -- an afternoon first-touch
  // was structurally unreachable here. Now scans the full RTH session bars actually cover.
  // SHORT: price approaches pdVAH from below
  for (let i = 0; i < bars.length; i++) {
    if (Math.abs(bars[i].close - pdVAH) <= 20 && bars[i].close <= pdVAH + 20) {
      fires.push({ type: 'VALUE_AREA_RESPONSIVE_SHORT', direction: 'SHORT', entryIdx: i,
        entry: bars[i].close, stop: bars[i].close + shortStopPts, target: bars[i].close - shortTargetPts });
      break;
    }
  }
  // LONG: price approaches pdVAL from above
  for (let i = 0; i < bars.length; i++) {
    if (Math.abs(bars[i].close - pdVAL) <= 20 && bars[i].close >= pdVAL - 20) {
      fires.push({ type: 'VALUE_AREA_RESPONSIVE_LONG', direction: 'LONG', entryIdx: i,
        entry: bars[i].close, stop: bars[i].close - longStopPts, target: bars[i].close + longTargetPts });
      break;
    }
  }
  return fires;
}

// 6. TRT (A+C both failed in same direction, price reverses through OR)
// Stop = aLevel ± 12 — matches live acd.js exactly (aDownLevel-12 / aUpLevel+12).
function detectTRT(bars, orH, orL, aUp, aDown, cUp, cDown, pdVAH, pdVAL, aUpLevel, aDownLevel) {
  const orRange = orH - orL || 60;
  const fires = [];

  // TRT_LONG: A_DOWN + C_DOWN both fired, price reclaims above OR High
  if (aDown && cDown && aDownLevel) {
    const stop = +(aDownLevel - 12);
    for (let i = 0; i < bars.length; i++) {
      if (bars[i].tod >= 720) break;
      if (bars[i].close > orH) {
        const target = pdVAH && pdVAH > bars[i].close ? pdVAH : orH + orRange;
        fires.push({ type: 'TRT_LONG', direction: 'LONG', entryIdx: i,
          entry: bars[i].close, stop, target });
        break;
      }
    }
  }

  // TRT_SHORT: A_UP + C_UP both fired, price breaks back below OR Low
  if (aUp && cUp && aUpLevel) {
    const stop = +(aUpLevel + 12);
    for (let i = 0; i < bars.length; i++) {
      if (bars[i].tod >= 720) break;
      if (bars[i].close < orL) {
        const target = pdVAL && pdVAL < bars[i].close ? pdVAL : orL - orRange;
        fires.push({ type: 'TRT_SHORT', direction: 'SHORT', entryIdx: i,
          entry: bars[i].close, stop, target });
        break;
      }
    }
  }
  return fires;
}

// 7. BRACKET_BREAKOUT
function detectBracketBreakout(bars, bracket, orH, orL, nl30, pdVAH, pdVAL) {
  if (!bracket) return [];
  const orRange = orH - orL || 60;
  const nl30Bull = nl30 > 9, nl30Bear = nl30 < -9;
  const fires = [];

  for (let i = 0; i < bars.length; i++) {
    if (bars[i].tod >= 720) break;
    if (nl30Bull && bars[i].close > bracket.top + 5) {
      const vaExt = pdVAH && pdVAL ? pdVAH + (pdVAH - pdVAL) : null;
      const target = (vaExt && vaExt > bars[i].close) ? vaExt
                   : (pdVAH && pdVAH > bars[i].close) ? pdVAH
                   : bars[i].close + orRange;
      fires.push({ type: 'BRACKET_BREAKOUT_LONG', direction: 'LONG', entryIdx: i,
        entry: bars[i].close, stop: bracket.top - orRange * 1.2, target });
      break;
    }
    if (nl30Bear && bars[i].close < bracket.bot - 5) {
      const vaExtS = pdVAH && pdVAL ? pdVAL - (pdVAH - pdVAL) : null;
      const target = (vaExtS && vaExtS < bars[i].close) ? vaExtS
                   : (pdVAL && pdVAL < bars[i].close) ? pdVAL
                   : bars[i].close - orRange;
      fires.push({ type: 'BRACKET_BREAKOUT_SHORT', direction: 'SHORT', entryIdx: i,
        entry: bars[i].close, stop: bracket.bot + 5, target });
      break;
    }
  }
  return fires;
}

// 8. VWAP_MAGNET — σ-based trigger: fires when price is ≥1.5σ from VWAP.
// σ = rolling 30-session std of (session_close - RTH_VWAP), precomputed from bar data.
// Matches live acd.js which uses session_analysis.close_vs_vwap rolling std.
//
// Trigger detection is factored out into findVwapMagnetTriggers() so the two exit-
// mechanism variants below (detectVwapMagnet = flat T1, matches live; the
// scale-out research variant) always share the exact same entry population — the
// confound checklist's item 1 ("do the two compared arms differ ONLY in the
// hypothesis variable") for any future flat-vs-scale-out comparison.
function findVwapMagnetTriggers(bars, vwapStd, vwapStdFallback = 130) {
  const SIGMA_TRIGGER = 1.5;
  const effectiveStd = (vwapStd && vwapStd > 10) ? vwapStd : vwapStdFallback;
  const thresh = Math.round(effectiveStd * SIGMA_TRIGGER);

  let pv = 0, tv = 0;
  const events = [];
  let fired = false;
  for (let i = 0; i < bars.length; i++) {
    const b = bars[i];
    const tp = (b.high + b.low + b.close) / 3;
    pv += tp * (b.vol || 1); tv += (b.vol || 1);
    const vwap = pv / tv;
    if (i < 20 || fired) continue;
    const dist = b.close - vwap;
    if (Math.abs(dist) >= thresh) {
      const isLong = dist < 0;
      events.push({ entryIdx: i, entry: b.close, direction: isLong ? 'LONG' : 'SHORT', dist: Math.abs(dist) });
      fired = true;
    }
  }
  return events;
}

// FIXED 2026-09-07 (OPEN_DECISION backtest_unified_detectors_systemic_divergence_20260907):
// this used to hardcode stop=30/target=20 and always resolve via resolveScaleOut() (bank
// half at T1, run the rest toward VWAP) -- but live's INSERT (acd.js ~5861) never sets
// runner_trail_width/extend_target_level for this setup, so every real trade resolves flat
// against a single target, AND live has read OPTIMAL_STOP-calibrated stop/target (not
// hardcoded 30/20) since 2026-08-02. This now matches live exactly: flat exit (no
// isScaleOut, resolved via the plain resolve()), same calib source as acd.js's
// getCached(...)?._opt?.[type] lookup. `calib` = { LONG: {stop,target}, SHORT: {stop,target} }
// from loadData()'s vwapMagnetCalib -- falls back to the pre-calibration 30/20 only when
// genuinely uncalibrated, same as acd.js's own fallback.
function detectVwapMagnet(bars, vwapStd, vwapStdFallback = 130, calib = {}) {
  return findVwapMagnetTriggers(bars, vwapStd, vwapStdFallback).map(e => {
    const c = calib[e.direction] || {};
    const stopPts = c.stop ?? 30, targetPts = c.target ?? 20;
    return {
      type: e.direction === 'LONG' ? 'VWAP_MAGNET_LONG' : 'VWAP_MAGNET_SHORT',
      direction: e.direction, entryIdx: e.entryIdx, entry: e.entry,
      stop: e.direction === 'LONG' ? e.entry - stopPts : e.entry + stopPts,
      target: e.direction === 'LONG' ? e.entry + targetPts : e.entry - targetPts,
    };
  });
}

// RESEARCH-ONLY, not called from main()'s production run and not wired into anything
// live: tests whether a 2-leg scale-out (bank half at the calibrated T1, run the other
// half toward VWAP with a breakeven stop) beats the flat mechanism live actually uses.
// Reuses findVwapMagnetTriggers() so the comparison against detectVwapMagnet() above
// shares the identical trigger population, entry price, and stop/T1 distance — the ONLY
// difference is the exit mechanism. See scripts/backtest_vwap_magnet_scaleout_test.mjs,
// the actual comparison script that calls both variants on the same bars.
function detectVwapMagnetScaleOut(bars, vwapStd, vwapStdFallback = 130, calib = {}) {
  return findVwapMagnetTriggers(bars, vwapStd, vwapStdFallback).map(e => {
    const c = calib[e.direction] || {};
    const stopPts = c.stop ?? 30, t1Pts = c.target ?? 20;
    const runnerDist = Math.min(Math.round(e.dist * 0.5), 100);
    return {
      type: e.direction === 'LONG' ? 'VWAP_MAGNET_LONG' : 'VWAP_MAGNET_SHORT',
      direction: e.direction, entryIdx: e.entryIdx, entry: e.entry,
      stop: e.direction === 'LONG' ? e.entry - stopPts : e.entry + stopPts,
      t1Target: e.direction === 'LONG' ? e.entry + t1Pts : e.entry - t1Pts,
      target: e.direction === 'LONG' ? e.entry + runnerDist : e.entry - runnerDist,
      isScaleOut: true,
    };
  });
}

// 9. STOP_SWEEP (sweep key level within session range, close back inside + reversal)
// NOTE 2026-09-07: this function's raw fires are reused unchanged by
// backtest_setup_b_failed_sweep_reversal_stage1.mjs/backtest_setup_b_correlation_check.mjs
// for the real FAILED_SWEEP_REVERSAL setup — do not change this function's signature or its
// own `type` values without checking those two consumers first. The main detection loop
// below remaps `type` at its own call site (not here) before writing to UNIFIED_BACKTEST,
// since this generic/unconfluenced level-sweep strategy is NOT the same as live's actual
// confluence-gated STOP_SWEEP_LONG/SHORT mechanism (acd.js ~7790) — see that call site's
// comment for the full explanation.
function detectStopSweep(bars, levels) {
  const keyLevels = Object.values(levels).filter(v => v != null);
  const fires = [];
  const sweptLevels = new Set();

  for (let i = 2; i < bars.length; i++) {
    const b = bars[i], prev = bars[i-1];
    for (const lvl of keyLevels) {
      if (sweptLevels.has(lvl.toFixed(0))) continue;
      // Sweep: range of bar extends beyond level, but close is back inside
      const swept = (b.low < lvl && b.high > lvl) ||
                    (prev.low < lvl && b.close > lvl && b.close > prev.close) ||
                    (prev.high > lvl && b.close < lvl && b.close < prev.close);
      if (!swept) continue;
      // Check 2-bar reversal confirmation
      const isLong  = b.close > lvl; // bounced above level
      const isShort = b.close < lvl; // rejected below level
      if (!isLong && !isShort) continue;
      sweptLevels.add(lvl.toFixed(0));
      const dir = isLong ? 'LONG' : 'SHORT';
      fires.push({ type: isLong ? 'STOP_SWEEP_LONG' : 'STOP_SWEEP_SHORT',
        direction: dir, entryIdx: i, entry: b.close,
        stop: isLong ? b.close - 15 : b.close + 15,
        target: isLong ? b.close + 30 : b.close - 30 });
    }
  }
  return fires.slice(0, 2); // cap at 2 per session
}

// 10. COIL_SURGE (tight 15-bar range + low vol + volume spike)
function detectCoilSurge(bars) {
  if (bars.length < 60) return [];
  let pv = 0, tv = 0;
  const vwaps = [];
  for (const b of bars) {
    pv += (b.high+b.low+b.close)/3*(b.vol||1); tv += (b.vol||1);
    vwaps.push(tv > 0 ? pv/tv : null);
  }
  const fires = [];
  const cbars = bars;
  const RW=15, RT=40, VR=0.40, BB=20, POP=2.5;

  for (let ci = 50; ci < cbars.length-5; ci++) {
    let hi=-Infinity, lo=Infinity;
    for (let j=ci-RW+1;j<=ci;j++){hi=Math.max(hi,cbars[j].high);lo=Math.min(lo,cbars[j].low);}
    if (hi-lo >= RT) continue;
    const cbs=Math.max(0,ci-RW-BB), cbe=ci-RW;
    if (cbe-cbs<10) continue;
    const baseVol = cbars.slice(cbs,cbe).reduce((s,b)=>s+(b.vol||0),0)/(cbe-cbs);
    if (baseVol <= 0) continue;
    const coilVol = cbars.slice(ci-RW+1,ci+1).reduce((s,b)=>s+(b.vol||0),0)/RW;
    if (coilVol/baseVol >= VR) continue; // coil must be quiet
    // Check if any of the next 5 bars is a surge
    for (let si=ci+1;si<=ci+5 && si<cbars.length;si++) {
      if ((cbars[si].vol||0)/baseVol < POP) continue;
      const vwap = vwaps[si];
      if (!vwap) continue;
      const dist = cbars[si].close - vwap;
      if (Math.abs(dist) < 8) continue;
      const isLong = dist < 0;
      const stopDist = Math.max(15, isLong ? cbars[si].close-(lo-5) : (hi+5)-cbars[si].close);
      fires.push({ type: isLong ? 'COIL_SURGE_LONG' : 'COIL_SURGE_SHORT',
        direction: isLong?'LONG':'SHORT', entryIdx: si, entry: cbars[si].close,
        stop: isLong ? cbars[si].close-stopDist : cbars[si].close+stopDist,
        target: Math.round(vwap) });
      break; // one fire per coil
    }
    if (fires.length) break; // one fire per session
  }
  return fires;
}

// 11. RSI_DIV on 15-min bars
function detectRsiDiv(bars) {
  // Resample to 15-min
  const bk = {};
  for (const b of bars) {
    const k = Math.floor(b.tod/15)*15;
    if (!bk[k]) bk[k]={open:b.open,high:b.high,low:b.low,close:b.close};
    else { bk[k].high=Math.max(bk[k].high,b.high); bk[k].low=Math.min(bk[k].low,b.low); bk[k].close=b.close; }
  }
  const fb = Object.values(bk);
  if (fb.length < 17) return [];
  const fc=fb.map(b=>b.close), fh=fb.map(b=>b.high), fl=fb.map(b=>b.low);
  const rsi=new Array(fc.length).fill(null);
  let ag=0,al=0;
  for(let i=1;i<=14;i++){const d=fc[i]-fc[i-1];ag+=d>0?d:0;al+=d<0?-d:0;}
  ag/=14;al/=14;
  rsi[14]=al===0?100:100-100/(1+ag/al);
  for(let i=15;i<fc.length;i++){const d=fc[i]-fc[i-1];ag=(ag*13+(d>0?d:0))/14;al=(al*13+(d<0?-d:0))/14;rsi[i]=al===0?100:100-100/(1+ag/al);}
  const SW=2;
  const sH=[],sL=[];
  for(let i=SW;i<fc.length-SW;i++){
    let iH=true,iL=true;
    for(let j=1;j<=SW;j++){if(fh[i]<=fh[i-j]||fh[i]<=fh[i+j])iH=false;if(fl[i]>=fl[i-j]||fl[i]>=fl[i+j])iL=false;}
    if(iH)sH.push({idx:i,price:fh[i],rsi:rsi[i]});
    if(iL)sL.push({idx:i,price:fl[i],rsi:rsi[i]});
  }

  const fires = [];
  // Bullish: price lower low + RSI higher low + confirmation
  if (sL.length >= 2) {
    const curr=sL[sL.length-1], prev=sL[sL.length-2];
    if (curr.idx-prev.idx<=12 && curr.price<prev.price && curr.rsi!=null && prev.rsi!=null && curr.rsi>prev.rsi) {
      const last=fc.length-1, confIdx=curr.idx+1;
      if (confIdx<=last && last-confIdx<=2 && fc[confIdx]>fc[curr.idx]) {
        // Map 15-min bar index to minute-of-day (tod)
        const confTod = 570 + confIdx * 15;
        const entryBarIdx = bars.findIndex(b => b.tod >= confTod);
        if (entryBarIdx > 0) {
          const sd = Math.max(20, Math.round((fh[curr.idx]-fl[curr.idx])*1.5));
          const eb = bars[entryBarIdx];
          fires.push({ type:'RSI_DIV_BULLISH', direction:'LONG', entryIdx:entryBarIdx,
            entry:eb.close, stop:eb.close-sd, target:eb.close+sd*2 });
        }
      }
    }
  }
  // Bearish: price higher high + RSI lower high + confirmation
  if (!fires.length && sH.length >= 2) {
    const curr=sH[sH.length-1], prev=sH[sH.length-2];
    if (curr.idx-prev.idx<=12 && curr.price>prev.price && curr.rsi!=null && prev.rsi!=null && curr.rsi<prev.rsi) {
      const last=fc.length-1, confIdx=curr.idx+1;
      if (confIdx<=last && last-confIdx<=2 && fc[confIdx]<fc[curr.idx]) {
        const confTod = 570 + confIdx*15;
        const entryBarIdx = bars.findIndex(b => b.tod >= confTod);
        if (entryBarIdx > 0) {
          const sd = Math.max(20, Math.round((fh[curr.idx]-fl[curr.idx])*1.5));
          const eb = bars[entryBarIdx];
          fires.push({ type:'RSI_DIV_BEARISH', direction:'SHORT', entryIdx:entryBarIdx,
            entry:eb.close, stop:eb.close+sd, target:eb.close-sd*2 });
        }
      }
    }
  }
  return fires;
}

// ── Write results to performance_audit ───────────────────────────────────────
async function writeResults(setupName, stats, windowDays, signalType = 'UNIFIED_BACKTEST', recommendation = null, rigor = null) {
  if (!stats || stats.n === 0) return;
  const wr = stats.decided > 0 ? stats.wr : null;
  const confidence_tier = stats.n < 20 ? 'THIN' : stats.n < 50 ? 'MARGINAL' : 'CONFIDENT';
  const notes = JSON.stringify({
    decided: stats.decided,
    wins: stats.wins,
    confidence_tier,
    p80_mae_winners: stats.p80_mae_winners ?? null,
    // Chronological EV-sign stability (computeRigor, 2026-07-20) -- this file was the one
    // pipeline of the "all 4" standing rigor-diagnostic set (CLAUDE.md) that never got this
    // check, despite being exactly the kind of full-history aggregate backtest it exists to
    // validate. Only computed for the all-time (window_days=9999) row -- doesn't mean much
    // on an already-windowed sub-slice. Informational only, does not feed recommendation.
    ...(rigor ? { rigor: { distinct_dates: rigor.distinctDates, top5_day_pct: rigor.top5DayPct, three_way_stable: rigor.stable, thirds: rigor.thirds } } : {}),
  });
  await query(`
    INSERT INTO performance_audit
      (run_date, window_days, signal_type, signal_name,
       sample_size, win_rate, ev_per_trade, total_pnl,
       p50_mae, p75_mae, p90_mae, p50_mfe, p75_mfe, notes, recommendation)
    VALUES (CURRENT_DATE,$1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
    ON CONFLICT (run_date, window_days, signal_type, signal_name) DO UPDATE SET
      sample_size=EXCLUDED.sample_size, win_rate=EXCLUDED.win_rate,
      ev_per_trade=EXCLUDED.ev_per_trade, total_pnl=EXCLUDED.total_pnl,
      p50_mae=EXCLUDED.p50_mae, p75_mae=EXCLUDED.p75_mae, p90_mae=EXCLUDED.p90_mae,
      p50_mfe=EXCLUDED.p50_mfe, p75_mfe=EXCLUDED.p75_mfe,
      notes=EXCLUDED.notes, recommendation=EXCLUDED.recommendation, created_at=now()
  `, [windowDays, signalType, setupName, stats.n, wr, stats.evPerTrade, stats.totalPnl,
      stats.p50_mae, stats.p75_mae, stats.p90_mae, stats.p50_mfe, stats.p75_mfe,
      notes, recommendation]);
}

// ── MAIN ──────────────────────────────────────────────────────────────────────
async function main() {
  const { barsByDate, acdByDate, dvlByDate, dates, vwapStdByDate, vwapStdFallback, vwapMagnetCalib, vaRespCalib } = await loadData();
  const bracketByDate   = buildBracketLevels(dates, barsByDate);
  const or5MidByDate    = buildOrMids(dates, acdByDate);
  const ib10MidByDate   = buildIbMids(dates, barsByDate);
  const monthOpenByDate = buildMonthlyOpens(dates, barsByDate);
  const pmVAByDate      = buildPriorMonthVAs(dates, barsByDate);
  const { m1VAByDate, m3VAByDate } = buildRollingVAs(dates, barsByDate);
  const pwByDate        = buildPriorWeekLevels(dates, barsByDate);
  const twoDayPOCByDate = buildTwoDayPOC(dates, barsByDate);

  // Batch load all level_prices for the full date range — single query.
  // These are the canonical static levels; inline-computed values are used as fallback.
  const lpResult = await query(
    `SELECT trade_date::text, level_name, price::float FROM ${LEVELS_TABLE} WHERE trade_date >= $1 AND trade_date <= $2`,
    [dates[0], dates[dates.length - 1]]
  );
  const levelPricesByDate = new Map();
  for (const row of lpResult.rows) {
    if (!levelPricesByDate.has(row.trade_date)) levelPricesByDate.set(row.trade_date, {});
    levelPricesByDate.get(row.trade_date)[row.level_name] = row.price;
  }
  console.log(`  Level prices loaded: ${levelPricesByDate.size} dates`);

  // All trades keyed by setup_type: array of resolved trade objects with .date
  const allTrades = new Map();

  console.log('\nRunning detection + resolution...');
  let sessionsDone = 0;

  for (let di = 5; di < dates.length; di++) {
    const date = dates[di];
    const bars  = barsByDate.get(date);
    const acd   = acdByDate.get(date);
    if (!bars || !acd || !bars.length) continue;

    // Prior day data
    const prevDate = dates[di-1];
    const prevDvl  = dvlByDate.get(prevDate);
    const prevBars = barsByDate.get(prevDate);
    const prevAcd  = acdByDate.get(prevDate);

    const pdVAH = prevDvl?.vah ?? null;
    const pdVAL = prevDvl?.val ?? null;
    const pdPOC = prevDvl?.poc ?? null;
    const orH   = acd.or_high, orL = acd.or_low;
    if (!orH || !orL) continue;
    const orRange = orH - orL;

    // Floor pivots from prior session
    let fpLevels = {};
    if (prevDvl?.session_high && prevDvl?.session_low && prevDvl?.session_close) {
      fpLevels = floorPivots(prevDvl.session_high, prevDvl.session_low, prevDvl.session_close);
    }

    // PD IB mid from prior session's bars
    const pdIb = pdIbMid(prevBars);

    // PD OR mid
    const pdOrMid = prevAcd?.or_high && prevAcd?.or_low
      ? (prevAcd.or_high + prevAcd.or_low) / 2 : null;

    // 5D OR mid / 10D IB mid
    const or5Mid  = or5MidByDate.get(date) ?? null;
    const ib10Mid = ib10MidByDate.get(date) ?? null;

    // Level fade levels
    const pmVA = pmVAByDate.get(date);
    const m1VA = m1VAByDate.get(date);
    const m3VA = m3VAByDate.get(date);

    // IB high/low for today (needed for IB_HIGH/IB_LOW fades, valid post-IB)
    const ibBarsToday = bars.filter(b => b.tod >= 570 && b.tod < 630);
    const ibH = ibBarsToday.length >= 3 ? Math.max(...ibBarsToday.map(b => b.high)) : null;
    const ibL = ibBarsToday.length >= 3 ? Math.min(...ibBarsToday.map(b => b.low)) : null;

    // level_prices is the canonical source — inline computation as fallback
    const lp = levelPricesByDate.get(date) || {};

    const fadeLevels = {
      // Prior-day levels
      PD_POC:      lp.PD_POC      ?? pdPOC,
      PD_VAH:      lp.PD_VAH      ?? pdVAH,
      PD_VAL:      lp.PD_VAL      ?? pdVAL,
      PD_HIGH:     lp.PD_HIGH     ?? null,
      PD_LOW:      lp.PD_LOW      ?? null,
      PD_CLOSE:    lp.PD_CLOSE    ?? null,
      PD_IB_HIGH:  lp.PD_IB_HIGH  ?? null,
      PD_IB_LOW:   lp.PD_IB_LOW   ?? null,
      PD_IB_MID:   lp.PD_IB_MID   ?? pdIb,
      PD_OR_MID:   pdOrMid,
      PD_SESSION_MID: lp.PD_SESSION_MID ?? (prevDvl?.session_high && prevDvl?.session_low ? (prevDvl.session_high + prevDvl.session_low) / 2 : null),
      // Floor pivots (all 7)
      FLOOR_PIVOT: lp.FLOOR_PIVOT ?? fpLevels.FLOOR_PIVOT ?? null,
      FLOOR_R1:    lp.FLOOR_R1    ?? fpLevels.FLOOR_R1    ?? null,
      FLOOR_R2:    lp.FLOOR_R2    ?? null,
      FLOOR_R3:    lp.FLOOR_R3    ?? null,
      FLOOR_S1:    lp.FLOOR_S1    ?? fpLevels.FLOOR_S1    ?? null,
      FLOOR_S2:    lp.FLOOR_S2    ?? null,
      FLOOR_S3:    lp.FLOOR_S3    ?? null,
      // Today's OR/IB (from live bar data — lp values may be stale during session)
      OR5_HIGH:    orH,
      OR5_LOW:     orL,
      IB_HIGH:     lp.IB_HIGH     ?? ibH,
      IB_LOW:      lp.IB_LOW      ?? ibL,
      // Overnight
      ONH:         lp.ONH         ?? null,
      ONL:         lp.ONL         ?? null,
      // Opens
      DAILY_OPEN:    lp.DAILY_OPEN    ?? null,
      WEEKLY_OPEN:   lp.WEEKLY_OPEN   ?? null,
      MONTHLY_OPEN:  lp.MONTHLY_OPEN  ?? monthOpenByDate.get(date) ?? null,
      WEEKLY_VWAP:   lp.WEEKLY_VWAP   ?? null,
      // Prior-week
      PW_HIGH:     lp.PW_HIGH     ?? pwByDate.get(date)?.high ?? null,
      PW_LOW:      lp.PW_LOW      ?? pwByDate.get(date)?.low  ?? null,
      PW_VAH:      lp.PW_VAH      ?? null,
      PW_VAL:      lp.PW_VAL      ?? null,
      PW_POC:      lp.PW_POC      ?? null,
      // Prior-month
      PM_VAH:      lp.PM_VAH      ?? pmVA?.vah ?? null,
      PM_VAL:      lp.PM_VAL      ?? pmVA?.val ?? null,
      PM_HIGH:     lp.PM_HIGH     ?? null,
      PM_LOW:      lp.PM_LOW      ?? null,
      PM_POC:      lp.PM_POC      ?? null,
      // Quarterly (3M from level_prices, M1/M3 from rolling inline computation)
      '3M_VAH':    lp['3M_VAH']   ?? m3VA?.vah ?? null,
      '3M_VAL':    lp['3M_VAL']   ?? m3VA?.val ?? null,
      '3M_POC':    lp['3M_POC']   ?? null,
      M1_VAH:      m1VA?.vah      ?? null,
      M1_VAL:      m1VA?.val      ?? null,
      M3_VAH:      m3VA?.vah      ?? null,
      M3_VAL:      m3VA?.val      ?? null,
      // Camarilla pivots (from prior-day H/L/C via level_prices)
      CAM_R1:      lp.CAM_R1      ?? null,
      CAM_R2:      lp.CAM_R2      ?? null,
      CAM_R3:      lp.CAM_R3      ?? null,
      CAM_R4:      lp.CAM_R4      ?? null,
      CAM_S1:      lp.CAM_S1      ?? null,
      CAM_S2:      lp.CAM_S2      ?? null,
      CAM_S3:      lp.CAM_S3      ?? null,
      CAM_S4:      lp.CAM_S4      ?? null,
      // Weekly floor pivots
      WPP:         lp.WPP         ?? null,
      WR1:         lp.WR1         ?? null,
      WR2:         lp.WR2         ?? null,
      WS1:         lp.WS1         ?? null,
      WS2:         lp.WS2         ?? null,
      // Monthly floor pivots
      MPP:         lp.MPP         ?? null,
      MR1:         lp.MR1         ?? null,
      MR2:         lp.MR2         ?? null,
      MS1:         lp.MS1         ?? null,
      MS2:         lp.MS2         ?? null,
      // Computed meta-levels (not in level_prices)
      '5D_OR_MID':  or5Mid,
      '10D_IB_MID': ib10Mid,
      '2D_POC':    twoDayPOCByDate.get(date) ?? null,
      PD2_VAH:     dvlByDate.get(dates[di-2])?.vah ?? null,
      PD2_VAL:     dvlByDate.get(dates[di-2])?.val ?? null,
      // Custom stop/target overrides
      IB_MID_SCALP:    (ibH && ibL) ? { price: (ibH + ibL) / 2, stop: 50, target: 15 } : null,
      OR5_MID: (orH && orL) ? { price: (orH + orL) / 2, stop: 35, target: 20 } : null,
    };

    const nl30    = parseInt(acd.nl30) || 0;
    const isMonday = new Date(date + 'T12:00:00').getDay() === 1;

    // Collect all fires for this session
    const fires = [
      ...detectLevelFades(bars, fadeLevels, isMonday),
      ...detectIB(bars, orH, orL, pdVAH, pdVAL),
      ...detectCStandalone(bars, orH, orL, acd.a_up, acd.a_down, pdVAH, pdVAL,
        acd.c_up || acd.c_down, fadeLevels.PD2_VAH, fadeLevels.PD2_VAL),
      ...detectVAResp(bars, pdVAH, pdVAL, orH, orL, vaRespCalib),
      ...detectTRT(bars, orH, orL, acd.a_up, acd.a_down, acd.c_up, acd.c_down, pdVAH, pdVAL, acd.a_up_level, acd.a_down_level),
      ...detectBracketBreakout(bars, bracketByDate.get(date), orH, orL, nl30, pdVAH, pdVAL),
      ...detectVwapMagnet(bars, vwapStdByDate.get(date), vwapStdFallback, vwapMagnetCalib),
      // RENAMED 2026-09-07 (OPEN_DECISION backtest_unified_detectors_systemic_divergence_
      // 20260907): detectStopSweep()'s own emitted type is left untouched (STOP_SWEEP_LONG/
      // SHORT) since backtest_setup_b_failed_sweep_reversal_stage1.mjs/backtest_setup_b_
      // correlation_check.mjs both import and reuse this exact function unchanged for the
      // real, already-shipped FAILED_SWEEP_REVERSAL setup (confirmed: neither reads .type,
      // only .direction/.entry/.stop/.target/.entryIdx, so remapping here is fully safe for
      // them). Remapped ONLY at this call site, because this function tests a fundamentally
      // different strategy than live's actual STOP_SWEEP_LONG/SHORT (acd.js ~7790): a raw
      // sweep-and-reverse of ANY key level in `levels` (10+ floor pivots/PD-VA/OR levels,
      // no confluence gate, fixed 15/30pt stop/target) vs. live's confluence-gated sweep of
      // only ONL/ONH/PDL/PDH/IB_LOW/IB_HIGH (requires proximity to a SEPARATE set of
      // secondary levels within 30pt, variable stop, paused calibrated target). Writing both
      // under the identical 'STOP_SWEEP_LONG'/'STOP_SWEEP_SHORT' UNIFIED_BACKTEST signal_name
      // silently misrepresented backtest_unified.js's own row as backtesting live's actual
      // mechanism when it never did — confirmed via grep that no live/display consumer reads
      // UNIFIED_BACKTEST's STOP_SWEEP_LONG/SHORT specifically (live's displayed edge text
      // comes from real SETUP_STATUS via _setupStats, not this row), so this is a pure
      // labeling-hygiene fix with zero live consequence, not something that was ever actually
      // read as ground truth for the live mechanism.
      ...detectStopSweep(bars, { pdPOC, pdVAH, pdVAL, orH, orL, ...fpLevels }).map(f => ({
        ...f, type: f.type === 'STOP_SWEEP_LONG' ? 'STOP_SWEEP_RAW_LONG' : 'STOP_SWEEP_RAW_SHORT',
      })),
      ...detectCoilSurge(bars),
      ...detectRsiDiv(bars),
    ];

    // Resolve each fire
    for (const fire of fires) {
      if (fire.entryIdx == null || fire.entryIdx < 0) continue;
      if (!fire.stop || !fire.target) continue;
      // Validate non-degenerate stop/target
      const isLong = fire.direction === 'LONG';
      if (isLong && (fire.stop >= fire.entry || fire.target <= fire.entry)) continue;
      if (!isLong && (fire.stop <= fire.entry || fire.target >= fire.entry)) continue;

      const res = fire.isScaleOut
        ? resolveScaleOut(bars, fire.entryIdx, fire.direction, fire.entry, fire.t1Target, fire.target, fire.stop)
        : resolve(bars, fire.entryIdx, fire.direction, fire.entry, fire.stop, fire.target);
      const trade = { date, ...fire, ...res };

      if (!allTrades.has(fire.type)) allTrades.set(fire.type, []);
      allTrades.get(fire.type).push(trade);
    }

    sessionsDone++;
    if (sessionsDone % 50 === 0) process.stdout.write(`  ${sessionsDone}/${dates.length - 5} sessions...\r`);
  }

  console.log(`\nDetection complete. ${sessionsDone} sessions processed.`);

  // ── Aggregate and report ────────────────────────────────────────────────────
  // session-based windows defined per-setup in the aggregation loop below
  const allSetupTypes = [...allTrades.keys()].sort();

  // UNIFIED_BACKTEST rows real recommendation (SUPPRESS/THIN_N/ACTIVE/PROMOTE) --
  // added 2026-07-18 per OPEN_DECISION unified_display_allowlist_vs_dynamic_criteria.
  // Same thresholds as scripts/backtest_setup_status.mjs (SUPPRESS_MIN_N/SUPPRESS_MAX_EV/
  // PROMOTE_MIN_N/PROMOTE_MIN_WR/PROMOTE_MIN_EV) -- reused directly, not re-derived, so
  // UNIFIED_BACKTEST and SETUP_STATUS never drift to different bars for the "same" verdict.
  // PROMOTE_MIN_N is measured over the session-based 90-window this file already computes
  // for everything else (windowStats[90]), not backtest_setup_status.mjs's own calendar-day
  // 90-day window -- this file's own established convention (see SESSION_WINDOWS' comment
  // below: "much more meaningful than calendar-day cutoffs for infrequent setups"), not an
  // inconsistency.
  const SUPPRESS_MIN_N = 20, SUPPRESS_MAX_EV = -5;
  const PROMOTE_MIN_N = 15, PROMOTE_MIN_WR = 0.52, PROMOTE_MIN_EV = 0;

  const priorRecRows = await query(`
    SELECT DISTINCT ON (signal_name) signal_name, recommendation
    FROM performance_audit WHERE signal_type = 'UNIFIED_BACKTEST' AND window_days = 9999
    ORDER BY signal_name, run_date DESC
  `);
  const priorRec = new Map(priorRecRows.rows.map(r => [r.signal_name, r.recommendation]));

  function classifyUnifiedRecommendation(setupType, statsAll, stats90) {
    if (!statsAll) return null;
    const wasSuppressed = priorRec.get(setupType) === 'SUPPRESS';
    if (wasSuppressed && stats90 && stats90.n >= PROMOTE_MIN_N && stats90.wr >= PROMOTE_MIN_WR && stats90.evPerTrade > PROMOTE_MIN_EV) {
      return 'PROMOTE';
    }
    if (statsAll.n >= SUPPRESS_MIN_N && statsAll.evPerTrade < SUPPRESS_MAX_EV) return 'SUPPRESS';
    if (statsAll.n < SUPPRESS_MIN_N) return 'THIN_N';
    return 'ACTIVE';
  }

  console.log('\n── UNIFIED BACKTEST RESULTS ───────────────────────────────────────────');
  console.log(`${'SETUP'.padEnd(35)} ${'N'.padStart(4)} ${'WR'.padStart(7)} ${'EV/trade'.padStart(10)} ${'P50 MAE'.padStart(9)} ${'P50 MFE'.padStart(9)}`);
  console.log('─'.repeat(80));

  const SESSION_WINDOWS = [10, 30, 90, 180]; // trading sessions
  const writePromises = [];

  for (const setupType of allSetupTypes) {
    const trades = allTrades.get(setupType);
    // All-time
    const statsAll = aggregate(trades);

    // Session-based windows: last N trading sessions (not calendar days).
    // Much more meaningful than calendar-day cutoffs for infrequent setups.
    const windowStats = {};
    for (const sw of SESSION_WINDOWS) {
      const cutoffDate = dates.length > sw ? dates[dates.length - sw - 1] : '';
      const recent = cutoffDate ? trades.filter(t => t.date > cutoffDate) : trades;
      windowStats[sw] = aggregate(recent);
    }

    const recommendation = classifyUnifiedRecommendation(setupType, statsAll, windowStats[90]);
    const rigor = statsAll ? computeRigor(trades, { dateField: 'date', pnlFn: t => t.pnl }) : null;

    if (statsAll) {
      const wrStr = statsAll.wr != null ? (statsAll.wr*100).toFixed(1)+'%' : 'N/A';
      const evStr = statsAll.evPerTrade != null ? '$'+statsAll.evPerTrade.toFixed(0) : 'N/A';
      const maeStr = statsAll.p50_mae != null ? statsAll.p50_mae.toFixed(0)+'pt' : 'N/A';
      const mfeStr = statsAll.p50_mfe != null ? statsAll.p50_mfe.toFixed(0)+'pt' : 'N/A';
      const rigorFlag = rigor?.stable === false ? ' ⚠ UNSTABLE' : '';
      console.log(`${setupType.padEnd(35)} ${String(statsAll.n).padStart(4)} ${wrStr.padStart(7)} ${evStr.padStart(10)} ${maeStr.padStart(9)} ${mfeStr.padStart(9)} [${recommendation}]${rigorFlag}`);
    }

    if (!DRY_RUN) {
      // Write all-time (window_days=9999)
      writePromises.push(writeResults(setupType, statsAll, 9999, 'UNIFIED_BACKTEST', recommendation, rigor));
      for (const sw of SESSION_WINDOWS) {
        writePromises.push(writeResults(setupType, windowStats[sw], sw));
      }
    }
  }

  // ── SYSTEM_BACKTEST: direction-aggregated rows (all-time only) ────────────────
  // Combines LONG+SHORT for each level pair into a single non-directional row.
  // Directional rows (UNIFIED_BACKTEST) already have all windows — only write 9999 here.
  // Single canonical list — every entry here fires in live detection AND gets backtested.
  // Adding a level to level_prices + here is all that's needed to make it fully symmetric.
  const SYSTEM_BACKTEST_PAIRS = {
    // Prior-day
    'PD_POC':        ['PD_POC_LONG',        'PD_POC_SHORT'],
    'PD_VAH':        ['PD_VAH_LONG',        'PD_VAH_SHORT'],
    'PD_VAL':        ['PD_VAL_LONG',        'PD_VAL_SHORT'],
    'PD_HIGH':       ['PD_HIGH_LONG',       'PD_HIGH_SHORT'],
    'PD_LOW':        ['PD_LOW_LONG',        'PD_LOW_SHORT'],
    'PD_CLOSE':      ['PD_CLOSE_LONG',      'PD_CLOSE_SHORT'],
    'PD_IB_HIGH':    ['PD_IB_HIGH_LONG',    'PD_IB_HIGH_SHORT'],
    'PD_IB_LOW':     ['PD_IB_LOW_LONG',     'PD_IB_LOW_SHORT'],
    'PD_IB_MID':     ['PD_IB_MID_LONG',     'PD_IB_MID_SHORT'],
    'PD_OR_MID':     ['PD_OR_MID_LONG',     'PD_OR_MID_SHORT'],
    // Floor pivots
    'FLOOR_PIVOT':   ['FLOOR_PIVOT_LONG',   'FLOOR_PIVOT_SHORT'],
    'FLOOR_R1':      ['FLOOR_R1_LONG',      'FLOOR_R1_SHORT'],
    'FLOOR_R2':      ['FLOOR_R2_LONG',      'FLOOR_R2_SHORT'],
    'FLOOR_R3':      ['FLOOR_R3_LONG',      'FLOOR_R3_SHORT'],
    'FLOOR_S1':      ['FLOOR_S1_LONG',      'FLOOR_S1_SHORT'],
    'FLOOR_S2':      ['FLOOR_S2_LONG',      'FLOOR_S2_SHORT'],
    'FLOOR_S3':      ['FLOOR_S3_LONG',      'FLOOR_S3_SHORT'],
    // Today's OR/IB
    'OR5_HIGH':      ['OR5_HIGH_LONG',      'OR5_HIGH_SHORT'],
    'OR5_LOW':       ['OR5_LOW_LONG',       'OR5_LOW_SHORT'],
    'IB_HIGH':       ['IB_HIGH_LONG',       'IB_HIGH_SHORT'],
    'IB_LOW':        ['IB_LOW_LONG',        'IB_LOW_SHORT'],
    // Overnight
    'ONH':           ['ONH_LONG',           'ONH_SHORT'],
    'ONL':           ['ONL_LONG',           'ONL_SHORT'],
    // Opens
    'DAILY_OPEN':    ['DAILY_OPEN_LONG',    'DAILY_OPEN_SHORT'],
    'WEEKLY_OPEN':   ['WEEKLY_OPEN_LONG',   'WEEKLY_OPEN_SHORT'],
    'MONTHLY_OPEN':  ['MONTHLY_OPEN_LONG',  'MONTHLY_OPEN_SHORT'],
    'WEEKLY_VWAP':   ['WEEKLY_VWAP_LONG',   'WEEKLY_VWAP_SHORT'],
    // Prior-week
    'PW_HIGH':       ['PW_HIGH_LONG',       'PW_HIGH_SHORT'],
    'PW_LOW':        ['PW_LOW_LONG',        'PW_LOW_SHORT'],
    'PW_VAH':        ['PW_VAH_LONG',        'PW_VAH_SHORT'],
    'PW_VAL':        ['PW_VAL_LONG',        'PW_VAL_SHORT'],
    'PW_POC':        ['PW_POC_LONG',        'PW_POC_SHORT'],
    // Prior-month
    'PM_VAH':        ['PM_VAH_LONG',        'PM_VAH_SHORT'],
    'PM_VAL':        ['PM_VAL_LONG',        'PM_VAL_SHORT'],
    'PM_HIGH':       ['PM_HIGH_LONG',       'PM_HIGH_SHORT'],
    'PM_LOW':        ['PM_LOW_LONG',        'PM_LOW_SHORT'],
    'PM_POC':        ['PM_POC_LONG',        'PM_POC_SHORT'],
    // Quarterly + rolling
    '3M_VAH':        ['3M_VAH_LONG',        '3M_VAH_SHORT'],
    '3M_VAL':        ['3M_VAL_LONG',        '3M_VAL_SHORT'],
    '3M_POC':        ['3M_POC_LONG',        '3M_POC_SHORT'],
    'M1_VAH':        ['M1_VAH_LONG',        'M1_VAH_SHORT'],
    'M1_VAL':        ['M1_VAL_LONG',        'M1_VAL_SHORT'],
    'M3_VAH':        ['M3_VAH_LONG',        'M3_VAH_SHORT'],
    'M3_VAL':        ['M3_VAL_LONG',        'M3_VAL_SHORT'],
    // Computed meta-levels
    '5D_OR_MID':     ['5D_OR_MID_LONG',     '5D_OR_MID_SHORT'],
    '10D_IB_MID':    ['10D_IB_MID_LONG',    '10D_IB_MID_SHORT'],
    'PD2_VAH':       ['PD2_VAH_LONG',       'PD2_VAH_SHORT'],
    'PD2_VAL':       ['PD2_VAL_LONG',       'PD2_VAL_SHORT'],
    '2D_POC':        ['2D_POC_LONG',        '2D_POC_SHORT'],
    // Custom-stop scalps
    'IB_MID_SCALP':    ['IB_MID_SCALP_LONG',   'IB_MID_SCALP_SHORT'],
    'OR5_MID':       ['OR5_MID_LONG',       'OR5_MID_SHORT'],
    // Camarilla pivots (R3/S3 = reversal zones, R4/S4 = breakout levels)
    'CAM_R1':    ['CAM_R1_LONG',    'CAM_R1_SHORT'],
    'CAM_R2':    ['CAM_R2_LONG',    'CAM_R2_SHORT'],
    'CAM_R3':    ['CAM_R3_LONG',    'CAM_R3_SHORT'],
    'CAM_R4':    ['CAM_R4_LONG',    'CAM_R4_SHORT'],
    'CAM_S1':    ['CAM_S1_LONG',    'CAM_S1_SHORT'],
    'CAM_S2':    ['CAM_S2_LONG',    'CAM_S2_SHORT'],
    'CAM_S3':    ['CAM_S3_LONG',    'CAM_S3_SHORT'],
    'CAM_S4':    ['CAM_S4_LONG',    'CAM_S4_SHORT'],
    // Weekly floor pivots
    'WPP':       ['WPP_LONG',       'WPP_SHORT'],
    'WR1':       ['WR1_LONG',       'WR1_SHORT'],
    'WR2':       ['WR2_LONG',       'WR2_SHORT'],
    'WS1':       ['WS1_LONG',       'WS1_SHORT'],
    'WS2':       ['WS2_LONG',       'WS2_SHORT'],
    // Monthly floor pivots
    'MPP':       ['MPP_LONG',       'MPP_SHORT'],
    'MR1':       ['MR1_LONG',       'MR1_SHORT'],
    'MR2':       ['MR2_LONG',       'MR2_SHORT'],
    'MS1':       ['MS1_LONG',       'MS1_SHORT'],
    'MS2':       ['MS2_LONG',       'MS2_SHORT'],
  };

  if (process.env.UB_DUMP) fs.writeFileSync(process.env.UB_DUMP, JSON.stringify(Object.fromEntries(allTrades)));
  const sysBacktestPromises = [];
  if (!DRY_RUN) {
    console.log('\n── SYSTEM_BACKTEST (combined direction) ──────────────────────────────────');
    for (const [baseName, [longKey, shortKey]] of Object.entries(SYSTEM_BACKTEST_PAIRS)) {
      const longTrades  = allTrades.get(longKey)  || [];
      const shortTrades = allTrades.get(shortKey) || [];
      const combined = [...longTrades, ...shortTrades];
      if (!combined.length) continue;
      const statsAll = aggregate(combined);
      if (statsAll) {
        const wrStr = statsAll.wr != null ? (statsAll.wr*100).toFixed(1)+'%' : 'N/A';
        // ACTIVE: N≥20, WR≥65%, positive EV. CONTEXT: N≥20, WR≥55% (or positive EV but WR<65%). null=thin
        const rec = statsAll.n >= 20 && statsAll.wr >= 0.65 && (statsAll.evPerTrade ?? 0) > 0 ? 'ACTIVE'
                  : statsAll.n >= 20 && statsAll.wr >= 0.55 ? 'CONTEXT'
                  : null;
        console.log(`  ${baseName.padEnd(15)} N=${statsAll.n} WR=${wrStr}${rec ? ` [${rec}]` : ' [THIN]'}`);
        // Write all-time + all session windows for SYSTEM_BACKTEST (so multi-window trend queries work)
        sysBacktestPromises.push(writeResults(baseName, statsAll, 9999, 'SYSTEM_BACKTEST', rec));
        for (const sw of SESSION_WINDOWS) {
          const cutoffDate = dates.length > sw ? dates[dates.length - sw - 1] : '';
          const recent = cutoffDate ? combined.filter(t => t.date > cutoffDate) : combined;
          const statsWin = aggregate(recent);
          if (statsWin) sysBacktestPromises.push(writeResults(baseName, statsWin, sw, 'SYSTEM_BACKTEST'));
        }
      }
    }
  }

  // Setups with zero fires
  const allKnownTypes = [
    'C_REVERSAL_LONG','C_REVERSAL_SHORT','ABSORPTION_LONG',
    'ZONE_EDGE_FADE','FAILED_AUCTION_LONG','FAILED_AUCTION_SHORT',
    'A_UP_STRONG','A_DOWN_STRONG','A_UP_WEAK','A_DOWN_WEAK'
  ];
  const zeroFire = allKnownTypes.filter(t => !allTrades.has(t));
  if (zeroFire.length) {
    console.log('\n── ZERO FIRES (conditions too tight or detection not implemented) ─────────');
    for (const t of zeroFire) console.log(`  ${t}`);
  }

  if (!DRY_RUN) {
    await Promise.all([...writePromises, ...sysBacktestPromises]);
    console.log(`\nWrote ${writePromises.length} UNIFIED_BACKTEST rows + ${sysBacktestPromises.length} SYSTEM_BACKTEST rows to performance_audit.`);
  } else {
    console.log('\n[DRY RUN — no DB writes]');
  }

  console.log('\nDone.');
}

// Export necessary components for external testing
export {
  resolve, resolveScaleOut, aggregate, loadData, detectLevelFades, LEVEL_GATES,
  buildBracketLevels, buildOrMids, buildIbMids, buildMonthlyOpens,
  buildPriorMonthVAs, buildRollingVAs, buildPriorWeekLevels, buildTwoDayPOC, pdIbMid,
  floorPivots,
  PT, COMM,
  // Added 2026-07-28 so the "OTHER" (non-level-fade) setup family's real detection
  // functions can be reused by external test scripts instead of reimplemented --
  // same "export the real function" convention as detectLevelFades above.
  detectIB, detectCStandalone, detectVAResp, detectTRT,
  detectBracketBreakout, detectVwapMagnet, detectStopSweep,
  // Added 2026-09-07 (OPEN_DECISION backtest_unified_detectors_systemic_divergence_20260907)
  // so scripts/backtest_vwap_magnet_scaleout_test.mjs can reuse the real, canonical trigger/
  // exit logic instead of reimplementing it.
  detectVwapMagnetScaleOut,
  // Exported 2026-12-02 (Edge Factory J178, hr-022) so the 10-year simulated setup universe
  // reuses ALL real backtest_unified.js detectors and level/VA helpers without reimplementation.
  detectCoilSurge, detectRsiDiv, computeVA, RTH_START, RTH_END,
};

import { fileURLToPath } from 'url';
if (process.argv[1] && process.argv[1] === fileURLToPath(import.meta.url)) {
  main().catch(e => { console.error(e); process.exit(1); });
}
