// FORWARD log A (docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md): a copy of Gemini's scratch/backtest_final_target_ruleset.mjs (2026-11-14) with ONLY two changes: price bars read to today,
// and the in-sample report replaced by the forward report. Usage: node scripts/forward/core_fade_target_forward.mjs [count|read]
import { query } from '../../server/db.js';
import {
  computeRigor,
  collapseClusterSiblings,
  dayBlockedBootstrapCI,
  hashSeed,
  mulberry32,
} from '../../server/services/rigorDiagnostics.js';
import { resolveDirection } from '../../server/config/setupTypes.js';
import { buildRollWeekDateSet } from '../../server/services/acdShared.js';

const LOOKBACK_DAYS = 60;
const PNL_PER_POINT = 2.0;
const COMMISSION = 2.0;
const SPLIT_DATE = '2025-07-01';

const MTM_CLAUSE_V2 = `(resolution_method IS NULL OR (resolution_method <> 'RECOVERY_MTM' AND (resolution_method <> 'MARK_TO_MARKET' OR (expires_at IS NOT NULL AND resolved_at <= expires_at + interval '5 minutes'))))`;
const CLEAN_FILTER = `
  ${MTM_CLAUSE_V2}
  AND ib_window_stale_basis IS NOT TRUE
  AND stale_entry_price_basis IS NOT TRUE
  AND late_fill_past_expiry_basis IS NOT TRUE
  AND bad_bars_basis IS NOT TRUE
  AND stale_levels_basis IS NOT TRUE
  AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
  AND actual_pnl IS NOT NULL
  AND stop_level IS NOT NULL
  AND t1_level IS NOT NULL
`;

function binarySearchLastLe(arr, target) {
  let lo = 0, hi = arr.length - 1, ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid] <= target) { ans = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return ans;
}

function binarySearchStrictCausal1m(arr, firedStr) {
  const floorMin = firedStr.slice(0, 16) + ':00';
  let idx = binarySearchLastLe(arr, floorMin);
  while (idx >= 0 && arr[idx] >= floorMin) idx--;
  return idx;
}

function pctRank(arr, val) {
  if (!arr || arr.length < 15 || val === null || !Number.isFinite(val)) return null;
  let c = 0; for (let i = 0; i < arr.length; i++) if (arr[i] <= val) c++;
  return c / arr.length;
}

function summarize(trades, getPnl, seed) {
  const events = trades.map(t => ({ date: t.trade_date, pnl: getPnl(t), cluster_touch_id: t.cluster_touch_id }))
    .filter(e => Number.isFinite(e.pnl));
  if (!events.length) return { n: 0, days: 0, wr: 0, pf: 0, mean: 0, sum: 0, maxDd: 0, sharpeAnn: 0, lo95: null, hi95: null, clean: null, t1: 0, t2: 0, t3: 0 };
  const collapsed = collapseClusterSiblings(events);
  const n = collapsed.length;
  const sum = collapsed.reduce((s, x) => s + x.pnl, 0);
  const mean = sum / n;
  const wins = collapsed.filter(x => x.pnl > 0);
  const losses = collapsed.filter(x => x.pnl < 0);
  const grossWin = wins.reduce((s, x) => s + x.pnl, 0);
  const grossLoss = Math.abs(losses.reduce((s, x) => s + x.pnl, 0));
  const pf = grossLoss > 0 ? +(grossWin / grossLoss).toFixed(2) : (grossWin > 0 ? 99 : 0);

  // Portfolio equity & MaxDD across collapsed chronological events
  let eq = 0, peak = 0, maxDd = 0;
  const dailyMap = new Map();
  for (const x of collapsed) {
    eq += x.pnl;
    if (eq > peak) peak = eq;
    if (peak - eq > maxDd) maxDd = peak - eq;
    dailyMap.set(x.date, (dailyMap.get(x.date) || 0) + x.pnl);
  }
  const dayPnls = [...dailyMap.values()];
  const dMean = dayPnls.reduce((a, b) => a + b, 0) / Math.max(1, dayPnls.length);
  const dVar = dayPnls.length > 1 ? dayPnls.reduce((s, v) => s + (v - dMean) ** 2, 0) / (dayPnls.length - 1) : 0;
  const sharpeAnn = dVar > 0 ? +((dMean / Math.sqrt(dVar)) * Math.sqrt(252)).toFixed(2) : 0;

  const ci = dayPnls.length >= 5 ? dayBlockedBootstrapCI(collapsed, seed, { iters: 1500 }) : { lo: null, hi: null };
  const rig = computeRigor(collapsed, { dateField: 'date', pnlFn: x => x.pnl });
  const q1 = Math.floor(n / 3), q2 = Math.floor((2 * n) / 3);
  const t1 = q1 > 0 ? collapsed.slice(0, q1).reduce((s, x) => s + x.pnl, 0) / q1 : mean;
  const t2 = (q2 - q1) > 0 ? collapsed.slice(q1, q2).reduce((s, x) => s + x.pnl, 0) / (q2 - q1) : mean;
  const t3 = (n - q2) > 0 ? collapsed.slice(q2).reduce((s, x) => s + x.pnl, 0) / (n - q2) : mean;

  return {
    n,
    days: dayPnls.length,
    wr: +(100 * wins.length / n).toFixed(1),
    pf,
    mean: +mean.toFixed(2),
    sum: +sum.toFixed(0),
    maxDd: +maxDd.toFixed(0),
    sharpeAnn,
    lo95: ci.lo != null ? +ci.lo.toFixed(2) : null,
    hi95: ci.hi != null ? +ci.hi.toFixed(2) : null,
    clean: rig.clean,
    t1: +t1.toFixed(1), t2: +t2.toFixed(1), t3: +t3.toFixed(1),
  };
}

// public/forward_shadow_counts.json: one key per forward log, read by scripts/lib/researchBoard.mjs (2026-11-15)
async function writeCount(key, val) {
  const fs = await import('node:fs'); const p = new URL('../../public/forward_shadow_counts.json', import.meta.url);
  let o = {}; try { o = JSON.parse(fs.readFileSync(p, 'utf8')); } catch (_) { o = {}; }
  o[key] = { ...val, updated: new Date().toISOString() }; fs.writeFileSync(p, JSON.stringify(o, null, 1));
}

async function main() {
  const optRes = await query(`
    SELECT DISTINCT ON (signal_name) signal_name, optimal_stop::float, optimal_target::float
    FROM performance_audit
    WHERE signal_type = 'OPTIMAL_STOP'
    ORDER BY signal_name, run_date DESC, id DESC
  `);
  const optMap = new Map();
  for (const r of optRes.rows) optMap.set(r.signal_name, { stop: r.optimal_stop, target: r.optimal_target });

  const lpRes = await query(`
    SELECT trade_date::text AS d, level_name, price::float
    FROM level_prices
    WHERE trade_date >= '2023-10-01'
      AND level_name IN ('PD_POC','PD_VAH','PD_VAL','PD_HIGH','PD_LOW','PD_SESSION_MID','ONH','ONL','WEEKLY_OPEN','PW_POC','PW_VAH','PW_VAL','DAILY_OPEN')
  `);
  const levelsByDate = new Map();
  for (const r of lpRes.rows) {
    if (!levelsByDate.has(r.d)) levelsByDate.set(r.d, []);
    levelsByDate.get(r.d).push({ name: r.level_name, price: r.price });
  }

  const setupsRes = await query(`
    SELECT id, trade_date::text as trade_date, setup_type, origin_status,
           is_cluster_primary, cluster_touch_id,
           to_char(fired_at, 'YYYY-MM-DD HH24:MI:SS') as fired_str,
           to_char(expires_at, 'YYYY-MM-DD HH24:MI:SS') as expires_str,
           to_char(resolved_at, 'YYYY-MM-DD HH24:MI:SS') as resolved_str,
           entry_zone_low::float, entry_zone_high::float, price_at_detection::float,
           stop_level::float, t1_level::float, actual_pnl::float, is_rth, resolution,
           mae_points::float
    FROM active_setups WHERE ${CLEAN_FILTER}
      AND NOT (
        EXTRACT(HOUR FROM fired_at) = 16
        AND EXTRACT(MINUTE FROM fired_at) BETWEEN 0 AND 4
        AND EXTRACT(SECOND FROM fired_at) = 0
      )
      AND is_cluster_primary IS NOT FALSE
    ORDER BY fired_at ASC, id ASC
  `);

  const barsRes = await query(`
    SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS') as tc, to_char(ts, 'YYYY-MM-DD') as d,
           open::float, high::float, low::float, close::float, volume::float
    FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= '2023-10-01'::date AND ts < (CURRENT_DATE + 1) ORDER BY ts ASC
  `);

  const bars = barsRes.rows, nBars = bars.length;
  const tcArr = bars.map(b => b.tc), dArr = bars.map(b => b.d);
  const O = new Float64Array(nBars), H = new Float64Array(nBars), L = new Float64Array(nBars), C = new Float64Array(nBars), V = new Float64Array(nBars);
  for (let i = 0; i < nBars; i++) {
    O[i] = bars[i].open; H[i] = bars[i].high; L[i] = bars[i].low; C[i] = bars[i].close; V[i] = bars[i].volume || 1;
  }

  const rollDates = buildRollWeekDateSet(bars.map(b => ({ dateStr: b.d })));
  const isRollBar = new Uint8Array(nBars);
  for (let i = 0; i < nBars; i++) if (rollDates.has(dArr[i])) isRollBar[i] = 1;

  const SWING_LEN = 10;
  const atr14 = new Float64Array(nBars);
  const nearestHighDistAtr = new Float64Array(nBars).fill(Infinity);
  const nearestLowDistAtr = new Float64Array(nBars).fill(Infinity);
  const rthVwap = new Float64Array(nBars).fill(NaN);
  const breakDirCode = new Int8Array(nBars);

  const rthByDate = new Map(), gbxByCalDate = new Map();
  let activeHighs = [], activeLows = [], curBreak = 0, trSum = 0, trRing = [], epochStart = 0;
  let curVwapDate = '', pvSum = 0, vSum = 0;

  for (let i = 0; i < nBars; i++) {
    if (isRollBar[i]) {
      activeHighs = []; activeLows = []; curBreak = 0; trRing.length = 0; trSum = 0; epochStart = i + 1;
      pvSum = 0; vSum = 0; curVwapDate = ''; continue;
    }
    const prevC = (i > epochStart) ? C[i - 1] : O[i];
    const tr = Math.max(H[i] - L[i], Math.abs(H[i] - prevC), Math.abs(L[i] - prevC));
    trRing.push(tr); trSum += tr; if (trRing.length > 14) trSum -= trRing.shift();
    const curAtr = trSum / trRing.length; atr14[i] = curAtr;

    let bh = false, bl = false;
    if (activeHighs.length) { const nh = []; for (const v of activeHighs) { if (H[i] >= v) bh = true; else nh.push(v); } activeHighs = nh; }
    if (activeLows.length) { const nl = []; for (const v of activeLows) { if (L[i] <= v) bl = true; else nl.push(v); } activeLows = nl; }
    if (bh && !bl) curBreak = 1; else if (bl && !bh) curBreak = -1; else if (bh && bl) curBreak = 2;

    const p = i - SWING_LEN;
    if (p - SWING_LEN >= epochStart) {
      const ph = H[p], pl = L[p]; let isH = true, isL = true;
      for (let j = 1; j <= SWING_LEN; j++) {
        if (ph <= H[p - j] || ph <= H[p + j]) isH = false;
        if (pl >= L[p - j] || pl >= L[p + j]) isL = false;
        if (!isH && !isL) break;
      }
      if (isH) activeHighs.push(ph);
      if (isL) activeLows.push(pl);
    }
    breakDirCode[i] = curBreak;

    const cl = C[i];
    let mh = Infinity, ml = Infinity;
    for (const v of activeHighs) { const d = v - cl; if (d > 0 && d < mh) mh = d; }
    for (const v of activeLows) { const d = cl - v; if (d > 0 && d < ml) ml = d; }
    nearestHighDistAtr[i] = curAtr > 0 && Number.isFinite(mh) ? mh / curAtr : Infinity;
    nearestLowDistAtr[i] = curAtr > 0 && Number.isFinite(ml) ? ml / curAtr : Infinity;

    const d = dArr[i], hhmm = tcArr[i].slice(11, 16);
    if (hhmm >= '09:30' && hhmm < '16:00') {
      if (d !== curVwapDate) { curVwapDate = d; pvSum = 0; vSum = 0; }
      const tp = (H[i] + L[i] + C[i]) / 3;
      const vol = Math.max(1, V[i]);
      pvSum += tp * vol; vSum += vol;
      rthVwap[i] = pvSum / vSum;

      let r = rthByDate.get(d);
      if (!r) { r = { h: H[i], l: L[i], or5H: -Infinity, or5L: Infinity, n5: 0, or15H: -Infinity, or15L: Infinity, n15: 0, ib30H: -Infinity, ib30L: Infinity, n30: 0, nAll: 0 }; rthByDate.set(d, r); }
      if (H[i] > r.h) r.h = H[i]; if (L[i] < r.l) r.l = L[i]; r.nAll++;
      if (hhmm < '09:35') { r.or5H = Math.max(r.or5H, H[i]); r.or5L = Math.min(r.or5L, L[i]); r.n5++; }
      if (hhmm < '09:45') { r.or15H = Math.max(r.or15H, H[i]); r.or15L = Math.min(r.or15L, L[i]); r.n15++; }
      if (hhmm < '10:00') { r.ib30H = Math.max(r.ib30H, H[i]); r.ib30L = Math.min(r.ib30L, L[i]); r.n30++; }
    } else {
      let a = gbxByCalDate.get(d); if (!a) { a = []; gbxByCalDate.set(d, a); } a.push(i);
    }
  }

  const rthDates = [...rthByDate.keys()].filter(d => !rollDates.has(d) && rthByDate.get(d).nAll >= 200).sort();
  const dfMap = new Map();
  const histRth = [], histOn = [], histOr5 = [], histOr15 = [];
  for (let idx = 0; idx < rthDates.length; idx++) {
    const d = rthDates[idx], r = rthByDate.get(d), prevD = idx > 0 ? rthDates[idx - 1] : null, prevR = prevD ? rthByDate.get(prevD) : null;
    let onH = -Infinity, onL = Infinity, onB = 0;
    if (prevD) {
      let c = new Date(prevD + 'T00:00:00Z'); const end = new Date(d + 'T00:00:00Z');
      while (c <= end) {
        const ds = c.toISOString().slice(0, 10);
        for (const bi of (gbxByCalDate.get(ds) || [])) {
          const hhmm = tcArr[bi].slice(11, 16);
          if ((ds === prevD && hhmm >= '18:00') || (ds > prevD && ds < d) || (ds === d && hhmm < '09:30')) {
            if (H[bi] > onH) onH = H[bi]; if (L[bi] < onL) onL = L[bi]; onB++;
          }
        }
        c = new Date(c.getTime() + 86400000);
      }
    }
    const adr20 = histRth.length >= 20 ? histRth.slice(-20).reduce((a, b) => a + b, 0) / 20 : null;
    const prevRange = prevR ? (prevR.h - prevR.l) : null;
    const onRat = (adr20 && onB > 10) ? (onH - onL) / adr20 : null;
    const or5Rat = (adr20 && r.n5 >= 3) ? (r.or5H - r.or5L) / adr20 : null;
    const or15Rat = (adr20 && r.n15 >= 10) ? (r.or15H - r.or15L) / adr20 : null;
    dfMap.set(d, {
      adr20: adr20 || 350,
      prevPct: pctRank(histRth.slice(-LOOKBACK_DAYS), prevRange),
      onPct: pctRank(histOn.slice(-LOOKBACK_DAYS), onRat),
      or5Pct: pctRank(histOr5.slice(-LOOKBACK_DAYS), or5Rat),
      or15Pct: pctRank(histOr15.slice(-LOOKBACK_DAYS), or15Rat),
      or5Mid: r.n5 >= 3 ? (r.or5H + r.or5L) / 2 : null,
      ibMid: r.n30 >= 20 ? (r.ib30H + r.ib30L) / 2 : null,
    });
    histRth.push(r.h - r.l);
    if (onRat !== null) histOn.push(onRat);
    if (or5Rat !== null) histOr5.push(or5Rat);
    if (or15Rat !== null) histOr15.push(or15Rat);
  }

  // Standard touch-fill vs STRICT 1-tick-through limit fill + 1-tick adverse stop slippage!
  function runSim({ fireBarIdx, isLong, entry, stopPx, targetPx, maxEndTs, strictThrough = false, stopSlip = 0 }) {
    let exitPrice = null, out = 'EXPIRY';
    const hardEnd = Math.min(nBars - 1, fireBarIdx + 1500);
    for (let k = fireBarIdx + 1; k <= hardEnd; k++) {
      if (isRollBar[k] || tcArr[k] > maxEndTs) { exitPrice = C[k - 1]; out = 'EXPIRY'; break; }
      if (isLong ? (L[k] <= stopPx) : (H[k] >= stopPx)) {
        const rawFill = isLong ? Math.min(stopPx, O[k]) : Math.max(stopPx, O[k]);
        exitPrice = isLong ? (rawFill - stopSlip) : (rawFill + stopSlip);
        out = 'STOP'; break;
      }
      if (targetPx != null) {
        const hit = strictThrough
          ? (isLong ? (H[k] >= targetPx + 0.25) : (L[k] <= targetPx - 0.25))
          : (isLong ? (H[k] >= targetPx) : (L[k] <= targetPx));
        if (hit) {
          exitPrice = isLong ? Math.max(targetPx, O[k]) : Math.min(targetPx, O[k]);
          out = 'TARGET'; break;
        }
      }
      if (k === hardEnd) { exitPrice = C[k]; out = 'EXPIRY'; }
    }
    if (exitPrice === null) exitPrice = C[fireBarIdx];
    return { pnl: +((isLong ? exitPrice - entry : entry - exitPrice) * PNL_PER_POINT - COMMISSION).toFixed(2), out };
  }

  // Track rolling per-setup RTH MAE history (strictly causal prior closed trades) for UNPOOLED_RTH_P75_STOP check
  const rthMaeBySetup = new Map();
  const wallHist = [];
  const rowsAll = [];

  for (const row of setupsRes.rows) {
    if (!row.is_rth || row.trade_date < '2023-11-16' || rollDates.has(row.trade_date)) continue;
    const firedDate = row.fired_str.slice(0, 10);
    const hhmm = row.fired_str.slice(11, 16);
    if (firedDate !== row.trade_date || hhmm < '09:30' || hhmm >= '16:00') continue;

    const dir = resolveDirection(row);
    if (dir !== 'LONG' && dir !== 'SHORT') continue;
    const isLong = dir === 'LONG';
    const entry = row.entry_zone_high ?? row.entry_zone_low ?? row.price_at_detection;
    const origStop = row.stop_level, origT1 = row.t1_level;
    if (!Number.isFinite(entry) || !Number.isFinite(origStop) || !Number.isFinite(origT1)) continue;
    if (isLong ? (origStop >= entry) : (origStop <= entry)) continue;

    const featIdx = binarySearchStrictCausal1m(tcArr, row.fired_str);
    const fireBarIdx = binarySearchLastLe(tcArr, row.fired_str);
    if (featIdx < 0 || fireBarIdx < 0 || fireBarIdx + 1 >= nBars || isRollBar[featIdx] || isRollBar[fireBarIdx]) continue;

    const df = dfMap.get(row.trade_date) || { adr20: 350, prevPct: null, onPct: null, or5Pct: null, or15Pct: null };
    const atr = Math.max(5, atr14[featIdx] || 15);
    const bc = breakDirCode[featIdx];
    const oppWallAtr = isLong ? nearestHighDistAtr[featIdx] : nearestLowDistAtr[featIdx];
    const wPct = Number.isFinite(oppWallAtr) ? pctRank(wallHist.slice(-500), oppWallAtr) : null;
    if (Number.isFinite(oppWallAtr)) wallHist.push(oppWallAtr);

    const causalActive = (hhmm >= '09:45')
      ? (df.onPct !== null && df.or15Pct !== null && df.onPct > 0.5 && df.or15Pct > 0.5)
      : (hhmm >= '09:35' ? (df.onPct !== null && df.or5Pct !== null && df.onPct > 0.5 && df.or5Pct > 0.5) : false);

    const rthCloseTs = `${row.trade_date} 15:59:00`;
    let maxEndTs = (row.expires_str && row.expires_str > row.fired_str) ? row.expires_str : rthCloseTs;
    if (maxEndTs > rthCloseTs) maxEndTs = rthCloseTs;

    // Causal opposing key levels
    const candLevels = [...(levelsByDate.get(row.trade_date) || [])];
    if (Number.isFinite(rthVwap[featIdx])) candLevels.push({ name: 'RTH_VWAP', price: rthVwap[featIdx] });
    if (hhmm >= '09:36' && df.or5Mid != null) candLevels.push({ name: 'OR5_MID', price: df.or5Mid });
    if (hhmm >= '10:01' && df.ibMid != null) candLevels.push({ name: 'IB_MID', price: df.ibMid });

    let bestD = Infinity, bestPx = null;
    for (const lv of candLevels) {
      const d = isLong ? (lv.price - entry) : (entry - lv.price);
      if (d >= 1.5 * atr && d <= 0.50 * df.adr20 && d < bestD) { bestD = d; bestPx = lv.price; }
    }

    const origRisk = Math.abs(entry - origStop);
    const dyn12Px = isLong ? entry + 0.12 * df.adr20 : entry - 0.12 * df.adr20;
    const r15Px = isLong ? entry + 1.5 * origRisk : entry - 1.5 * origRisk;
    const exactKeyPx = bestPx != null ? bestPx : dyn12Px;
    const minus1TickKeyPx = bestPx != null ? (isLong ? bestPx - 0.25 : bestPx + 0.25) : dyn12Px;

    // Proposed Final Hybrid Target Rule per Core Fade Setup:
    // - GLOBEX_VWAP_FADE_LONG, OR5_MID_FADE_LONG, IB_HIGH_FADE_SHORT -> KEY_LEVEL_EXACT (0.0*ATR, [1.5*ATR14, 0.50*ADR20], fb 0.12*ADR20)
    // - CAM_R1_FADE_SHORT -> 0.12 * ADR20 (scale-free pivot fade)
    // - VALUE_AREA_RESPONSIVE_SHORT -> 1.5R (curing 128pt original)
    let proposedTgtPx = exactKeyPx;
    if (row.setup_type === 'CAM_R1_FADE_SHORT') proposedTgtPx = dyn12Px;
    else if (row.setup_type === 'VALUE_AREA_RESPONSIVE_SHORT') proposedTgtPx = r15Px;

    // Also compute rolling RTH-only p75 MAE stop (causal: trailing 60 closed RTH rows of same setup_type, clamped >= 1.5*ATR)
    if (!rthMaeBySetup.has(row.setup_type)) rthMaeBySetup.set(row.setup_type, []);
    const sMae = rthMaeBySetup.get(row.setup_type);
    const closedMae = sMae.filter(x => x.resolved_str <= row.fired_str && Number.isFinite(x.mae)).slice(-60).map(x => x.mae).sort((a, b) => a - b);
    let rthUnpooledStop = origStop;
    if (closedMae.length >= 20) {
      const p75 = closedMae[Math.floor(0.75 * closedMae.length)];
      const sDist = Math.max(1.5 * atr, p75);
      rthUnpooledStop = isLong ? entry - sDist : entry + sDist;
    }
    const resolvedStr = row.resolved_str || maxEndTs;
    sMae.push({ resolved_str: resolvedStr, mae: row.mae_points });

    // Live 2026-11-13 OPT_STOP
    const opt = optMap.get(row.setup_type);
    const optStopPx = opt ? (isLong ? entry - opt.stop : entry + opt.stop) : origStop;
    const optTgtPx = opt ? (isLong ? entry + opt.target : entry - opt.target) : origT1;

    rowsAll.push({
      trade_date: row.trade_date, setup_type: row.setup_type, origin_status: row.origin_status,
      is_real: row.origin_status === 'ACTIVE' || row.origin_status === 'SHADOW',
      cluster_touch_id: row.cluster_touch_id,
      fired_str: row.fired_str, resolved_str: resolvedStr,
      year: row.trade_date.slice(0, 4),
      fireBarIdx, isLong, entry, origStop, origT1, maxEndTs, adr20: df.adr20,
      isTightWall: wPct !== null && wPct < 0.5,
      isAligned: (isLong && bc === 1) || (!isLong && bc === -1),
      strictNotActive: !causalActive,
      prevLe67: df.prevPct !== null && df.prevPct <= 0.667,

      // Target distances as ADR20 ratio for exact within-group shuffled placebo
      propRatio: Math.abs(proposedTgtPx - entry) / df.adr20,

      // Standard Touch Fills (1m OHLC touch = fill, 0 stop slip)
      ACTUAL_DB: row.actual_pnl,
      ORIG: runSim({ fireBarIdx, isLong, entry, stopPx: origStop, targetPx: origT1, maxEndTs }).pnl,
      OPT_20261113: runSim({ fireBarIdx, isLong, entry, stopPx: optStopPx, targetPx: optTgtPx, maxEndTs }).pnl,
      KEY_EXACT: runSim({ fireBarIdx, isLong, entry, stopPx: origStop, targetPx: exactKeyPx, maxEndTs }).pnl,
      KEY_MINUS1TK: runSim({ fireBarIdx, isLong, entry, stopPx: origStop, targetPx: minus1TickKeyPx, maxEndTs }).pnl,
      FINAL_PROP: runSim({ fireBarIdx, isLong, entry, stopPx: origStop, targetPx: proposedTgtPx, maxEndTs }).pnl,
      FINAL_PROP_UNPOOLSTOP: runSim({ fireBarIdx, isLong, entry, stopPx: rthUnpooledStop, targetPx: proposedTgtPx, maxEndTs }).pnl,

      // STRICT Stress Test: Must trade 1 tick THROUGH target + 1 tick adverse slippage on every STOP!
      ORIG_STRESS: runSim({ fireBarIdx, isLong, entry, stopPx: origStop, targetPx: origT1, maxEndTs, strictThrough: true, stopSlip: 0.25 }).pnl,
      OPT_STRESS: runSim({ fireBarIdx, isLong, entry, stopPx: optStopPx, targetPx: optTgtPx, maxEndTs, strictThrough: true, stopSlip: 0.25 }).pnl,
      FINAL_EXACT_STRESS: runSim({ fireBarIdx, isLong, entry, stopPx: origStop, targetPx: proposedTgtPx, maxEndTs, strictThrough: true, stopSlip: 0.25 }).pnl,
      FINAL_M1TK_STRESS: runSim({ fireBarIdx, isLong, entry, stopPx: origStop, targetPx: (bestPx != null && proposedTgtPx === exactKeyPx ? minus1TickKeyPx : proposedTgtPx), maxEndTs, strictThrough: true, stopSlip: 0.25 }).pnl,
    });
  }

  function dedupBase(rows) {
    const out = []; let lastEnd = '';
    for (const r of rows) {
      if (lastEnd && r.fired_str <= lastEnd) continue;
      out.push(r); lastEnd = r.resolved_str;
    }
    return out;
  }

  const setups = [
    { name: 'GLOBEX_VWAP_FADE_LONG (Same-Day RTH)', rows: dedupBase(rowsAll.filter(t => t.setup_type === 'GLOBEX_VWAP_FADE_LONG')) },
    { name: 'OR5_MID_FADE_LONG | TIGHT_WALL', rows: dedupBase(rowsAll.filter(t => t.setup_type === 'OR5_MID_FADE_LONG')).filter(t => t.isTightWall) },
    { name: 'IB_HIGH_FADE_SHORT | PREV<=67%', rows: dedupBase(rowsAll.filter(t => t.setup_type === 'IB_HIGH_FADE_SHORT')).filter(t => t.prevLe67) },
    { name: 'CAM_R1_FADE_SHORT | ALIGNED', rows: dedupBase(rowsAll.filter(t => t.setup_type === 'CAM_R1_FADE_SHORT')).filter(t => t.isAligned) },
    { name: 'VALUE_AREA_RESP_SHORT | STRICT_OR_TIGHT', rows: dedupBase(rowsAll.filter(t => t.setup_type === 'VALUE_AREA_RESPONSIVE_SHORT')).filter(t => t.strictNotActive || t.isTightWall) },
  ];

  // Combined Core Fade Portfolio (all qualified Core Fade trades chronologically, plus strict non-overlapping portfolio version)
  const combinedAll = setups.flatMap(s => s.rows).sort((a, b) => a.fired_str.localeCompare(b.fired_str));
  const combinedNonOverlap = dedupBase(combinedAll);

  // Shuffled 50x placebo for combinedAll & combinedNonOverlap (exact same target ratio distribution within setup_type, wrong trades!)
  function addShuffledPlacebo(list, tag) {
    const byType = new Map();
    for (const r of list) { if (!byType.has(r.setup_type)) byType.set(r.setup_type, []); byType.get(r.setup_type).push(r); }
    const rand = mulberry32(hashSeed(`shuf:${tag}`));
    const S = 50;
    const pMap = new Map();
    for (const [st, arr] of byType.entries()) {
      for (let i = 0; i < arr.length; i++) pMap.set(arr[i], 0);
      if (arr.length < 15) { for (const r of arr) pMap.set(r, r.FINAL_PROP); continue; }
      for (let s = 0; s < S; s++) {
        const shift = Math.max(3, Math.floor(rand() * (arr.length - 6)) + 3);
        for (let i = 0; i < arr.length; i++) {
          const r = arr[i];
          const donorRatio = arr[(i + shift) % arr.length].propRatio;
          const p = runSim({
            fireBarIdx: r.fireBarIdx, isLong: r.isLong, entry: r.entry, stopPx: r.origStop,
            targetPx: r.isLong ? r.entry + donorRatio * r.adr20 : r.entry - donorRatio * r.adr20,
            maxEndTs: r.maxEndTs,
          }).pnl;
          pMap.set(r, pMap.get(r) + p / S);
        }
      }
    }
    return list.map(r => ({ ...r, SHUF_PLACEBO: pMap.get(r) }));
  }

  const combAllWithShuf = addShuffledPlacebo(combinedAll, 'combAll');
  const combNoOvWithShuf = addShuffledPlacebo(combinedNonOverlap, 'combNoOv');

  // ===== FORWARD REPORT (docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md, log A) =====
  const FORWARD_FROM = '2026-11-16 09:30:00', READ_AT = 60, stage = process.argv[2] || 'count';
  const fwd = combNoOvWithShuf.filter((r) => r.is_real && r.fired_str >= FORWARD_FROM);
  const byType = {}; for (const r of fwd) byType[r.setup_type] = (byType[r.setup_type] || 0) + 1;
  console.log(`FORWARD core-fade target log since ${FORWARD_FROM}: ${fwd.length} / ${READ_AT} qualified non-overlapping real rows ${JSON.stringify(byType)} [counts only]`);
  await writeCount('coreFadeTargets', { n: fwd.length, target: READ_AT, since: FORWARD_FROM.slice(0, 10) });
  if (stage !== 'read') process.exit(0);
  if (fwd.length < READ_AT) { console.log(`not due: ${fwd.length} of ${READ_AT}`); process.exit(0); }
  const { logLook } = await import('./../lib/look_ledger.mjs');
  const id = await logLook({ family: 'gemini_dynamic_target_20261114', dataWindow: 'forward from 2026-11-16', kind: 'FORWARD', tests: 1, label: 'Forward read A: dynamic key-level targets on the 5 core RTH fades', script: 'scripts/forward/core_fade_target_forward.mjs', prereg: 'docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md#A', ref: 'core_fade_target_forward_read1' });
  console.log('look logged:', id);
  const boot = (rows, key) => { const days = [...new Set(rows.map((r) => r.trade_date))]; const rand = mulberry32(hashSeed('fwdA:' + key)); const m = [];
    for (let b = 0; b < 10000; b++) { let s = 0, n = 0; for (let k = 0; k < days.length; k++) { const d = days[Math.floor(rand() * days.length)]; for (const r of rows) if (r.trade_date === d) { s += r[key]; n++; } } m.push(n ? s / n : 0); }
    m.sort((x, y) => x - y); return [m[Math.floor(0.05 * m.length)], m[Math.floor(0.95 * m.length)]]; };
  const rows = fwd.map((r) => ({ ...r, dOrig: r.FINAL_PROP - r.ORIG, dShuf: r.FINAL_PROP - r.SHUF_PLACEBO }));
  const mean = (k) => rows.reduce((a, r) => a + r[k], 0) / rows.length;
  const ci = boot(rows, 'dOrig');
  console.log(`FINAL ${mean('FINAL_PROP').toFixed(2)} vs ORIG (as traded) ${mean('ORIG').toFixed(2)}: diff ${mean('dOrig').toFixed(2)} [90%: ${ci[0].toFixed(2)}, ${ci[1].toFixed(2)}] | FINAL minus placebo ${mean('dShuf').toFixed(2)} | PASS ${ci[0] > 0 && mean('dShuf') > 0}`);
  process.exit(0);
}

main().catch(e => { console.error(e); process.exit(1); });
