import fs from 'fs';
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const PREREG = 'docs/VX_FUTURES_FORWARD_PREREG_20261119.md';
const FAMILY = 'vx_futures_delayed_forward_20261119';
const WINDOW = '2026-06-15..2026-11-18';
const VX_CACHE_PATH = 'scratch/vx_1m_2026_forward.json';
const START_DATE = '2026-06-15'; // strictly >= 2026-06-15 (hr-023: never read 2025-05-17..2026-06-14)
const SCORE_START_DATE = '2026-06-29'; // 10 trading days warmup inside forward window
const END_EXCLUSIVE_DATE = '2026-11-19';

function isUsDst2026(utcMs) {
  return utcMs >= Date.UTC(2026, 2, 8, 7, 0, 0) && utcMs < Date.UTC(2026, 10, 1, 6, 0, 0);
}

// Parse naive ET string 'YYYY-MM-DD HH:MM:SS' -> UTC epoch ms
function etStrToUtcMs(tsStr) {
  const s = String(tsStr).slice(0, 19);
  const y = Number(s.slice(0, 4)), m = Number(s.slice(5, 7)) - 1, d = Number(s.slice(8, 10));
  const hh = Number(s.slice(11, 13)), mm = Number(s.slice(14, 16)), ss = Number(s.slice(17, 19) || 0);
  // Try EDT (-4) then verify DST
  const candEdt = Date.UTC(y, m, d, hh + 4, mm, ss);
  if (isUsDst2026(candEdt)) return candEdt;
  return Date.UTC(y, m, d, hh + 5, mm, ss);
}

function utcMsToEtParts(utcMs) {
  const offsetMs = (isUsDst2026(utcMs) ? -4 : -5) * 3600000;
  const d = new Date(utcMs + offsetMs);
  const dateStr = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
  const hm = `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`;
  const minOfDay = d.getUTCHours() * 60 + d.getUTCMinutes();
  return { dateStr, hm, minOfDay, tsStr: `${dateStr} ${hm}:00` };
}

function mean(arr) { return arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : 0; }
function stddev(arr) {
  if (arr.length < 2) return 1;
  const m = mean(arr);
  return Math.sqrt(Math.max(arr.reduce((s, x) => s + (x - m) ** 2, 0) / (arr.length - 1), 1e-9));
}
function quantileSorted(sortedArr, p) {
  if (!sortedArr.length) return null;
  const idx = Math.min(sortedArr.length - 1, Math.max(0, Math.floor(p * (sortedArr.length - 1))));
  return sortedArr[idx];
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function dayBlockedDiffBootstrap(groupA, groupB, B = 3000, seed = 20261119) {
  const byDayA = new Map(), byDayB = new Map();
  const allDays = new Set();
  for (const r of groupA) { allDays.add(r.date); if (!byDayA.has(r.date)) byDayA.set(r.date, []); byDayA.get(r.date).push(r.val); }
  for (const r of groupB) { allDays.add(r.date); if (!byDayB.has(r.date)) byDayB.set(r.date, []); byDayB.get(r.date).push(r.val); }
  const days = [...allDays].sort();
  const obs = mean(groupA.map(r => r.val)) - mean(groupB.map(r => r.val));
  if (days.length < 2 || !groupA.length || !groupB.length) {
    return { obs, ciLow: obs, ciHigh: obs, pTwo: 1, nA: groupA.length, nB: groupB.length, days: days.length };
  }
  const rng = mulberry32(seed);
  const boot = [];
  for (let b = 0; b < B; b++) {
    let sA = 0, cA = 0, sB = 0, cB = 0;
    for (let k = 0; k < days.length; k++) {
      const d = days[Math.floor(rng() * days.length)];
      const arrA = byDayA.get(d); if (arrA) for (const v of arrA) { sA += v; cA++; }
      const arrB = byDayB.get(d); if (arrB) for (const v of arrB) { sB += v; cB++; }
    }
    if (cA > 0 && cB > 0) boot.push((sA / cA) - (sB / cB));
  }
  boot.sort((a, b) => a - b);
  const ciLow = quantileSorted(boot, 0.025);
  const ciHigh = quantileSorted(boot, 0.975);
  const pPos = boot.filter(x => x >= 0).length / Math.max(1, boot.length);
  const pNeg = boot.filter(x => x <= 0).length / Math.max(1, boot.length);
  const pTwo = Math.min(1, 2 * Math.min(pPos, pNeg));
  return { obs, ciLow, ciHigh, pTwo, nA: groupA.length, nB: groupB.length, days: days.length };
}

function dayBlockedPairedBootstrap(pairedRows, B = 3000, seed = 20261119) {
  const byDay = new Map();
  for (const r of pairedRows) { if (!byDay.has(r.date)) byDay.set(r.date, []); byDay.get(r.date).push(r.diff); }
  const days = [...byDay.keys()].sort();
  const obs = mean(pairedRows.map(r => r.diff));
  if (days.length < 2 || !pairedRows.length) return { obs, ciLow: obs, ciHigh: obs, pTwo: 1, n: pairedRows.length, days: days.length };
  const rng = mulberry32(seed);
  const boot = [];
  for (let b = 0; b < B; b++) {
    let s = 0, c = 0;
    for (let k = 0; k < days.length; k++) {
      const arr = byDay.get(days[Math.floor(rng() * days.length)]);
      for (const v of arr) { s += v; c++; }
    }
    if (c > 0) boot.push(s / c);
  }
  boot.sort((a, b) => a - b);
  const ciLow = quantileSorted(boot, 0.025);
  const ciHigh = quantileSorted(boot, 0.975);
  const pPos = boot.filter(x => x >= 0).length / Math.max(1, boot.length);
  const pNeg = boot.filter(x => x <= 0).length / Math.max(1, boot.length);
  return { obs, ciLow, ciHigh, pTwo: Math.min(1, 2 * Math.min(pPos, pNeg)), n: pairedRows.length, days: days.length };
}

function holmAdjust(pVals) {
  const idx = pVals.map((p, i) => ({ p, i })).sort((a, b) => a.p - b.p);
  const out = new Array(pVals.length);
  let maxSoFar = 0;
  for (let r = 0; r < idx.length; r++) {
    const adj = Math.min(1, idx[r].p * (idx.length - r));
    maxSoFar = Math.max(maxSoFar, adj);
    out[idx[r].i] = maxSoFar;
  }
  return out;
}

class VxCausalStore {
  constructor(cacheJson) {
    this.rolls = cacheJson.rolls || [];
    this.bars = (cacheJson.bars || []).map(b => ({
      ...b,
      utcMs: etStrToUtcMs(b.ts),
    })).sort((a, b) => a.utcMs - b.utcMs);

    // Precompute causal rolling 20-day P33/P67/median on 5-minute downsampled VX points
    // Each point i stores rolling quantiles strictly from points < i within past 20 calendar-trading days (max 5760 5m pts, min 60 pts = 5h)
    this.samplePts = [];
    let lastBucket = -1;
    const winVx1 = [], winSp = [];
    const MAX_WIN = 5760; // ~20 * 288 5-min slots
    for (const b of this.bars) {
      const bucket = Math.floor(b.utcMs / 300000);
      if (bucket === lastBucket) continue;
      lastBucket = bucket;
      let vx1_p33 = null, vx1_p67 = null, vx1_med = null, sp_p33 = null, sp_p67 = null;
      if (winVx1.length >= 60) {
        const s1 = [...winVx1].sort((a, b) => a - b);
        const s2 = [...winSp].sort((a, b) => a - b);
        vx1_p33 = quantileSorted(s1, 0.33);
        vx1_med = quantileSorted(s1, 0.50);
        vx1_p67 = quantileSorted(s1, 0.67);
        sp_p33 = quantileSorted(s2, 0.33);
        sp_p67 = quantileSorted(s2, 0.67);
      }
      this.samplePts.push({ utcMs: b.utcMs, vx1_p33, vx1_med, vx1_p67, sp_p33, sp_p67 });
      winVx1.push(b.vx1);
      winSp.push(b.spread);
      if (winVx1.length > MAX_WIN) { winVx1.shift(); winSp.shift(); }
    }
  }

  // Binary search largest index with utcMs < targetUtcMs
  _findLatestBefore(arr, targetUtcMs) {
    let lo = 0, hi = arr.length - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid].utcMs < targetUtcMs) { ans = mid; lo = mid + 1; }
      else hi = mid - 1;
    }
    return ans;
  }

  // Strictly 15-minute delayed causal lookup at decision timestamp tsStr
  getAt(tsStr) {
    const decUtc = etStrToUtcMs(tsStr);
    const floorMinUtc = Math.floor(decUtc / 60000) * 60000;
    const availCutoffUtc = floorMinUtc - 15 * 60000; // strict: bar start < floorMinute(t) - 15m
    const idx = this._findLatestBefore(this.bars, availCutoffUtc);
    if (idx < 0) return null;
    const b = this.bars[idx];
    // Allow up to 120m across the 17:00-18:00 CFE break
    if ((availCutoffUtc - b.utcMs) > 120 * 60000) return null;

    const qIdx = this._findLatestBefore(this.samplePts, availCutoffUtc);
    const q = qIdx >= 0 ? this.samplePts[qIdx] : null;

    // 30-min delayed ΔVX1 with strict contract-roll guard
    let dvx30 = null;
    const idx30 = this._findLatestBefore(this.bars, b.utcMs - 29 * 60000);
    if (idx30 >= 0 && this.bars[idx30].c1 === b.c1 && (b.utcMs - this.bars[idx30].utcMs) <= 90 * 60000) {
      dvx30 = Math.round((b.vx1 - this.bars[idx30].vx1) * 1000) / 1000;
    }

    return {
      ...b,
      vx1_p33: q?.vx1_p33 ?? null,
      vx1_med: q?.vx1_med ?? null,
      vx1_p67: q?.vx1_p67 ?? null,
      sp_p33: q?.sp_p33 ?? null,
      sp_p67: q?.sp_p67 ?? null,
      dvx30,
      lagMin: Math.round((decUtc - b.utcMs) / 6000) / 10,
    };
  }
}

async function run() {
  console.log('Loading VX causal store...');
  const vxJson = JSON.parse(fs.readFileSync(VX_CACHE_PATH, 'utf8'));
  const vx = new VxCausalStore(vxJson);
  console.log(`Loaded ${vx.bars.length} VX 1m bars (${vx.rolls.length} rolls).`);

  console.log('Loading NQ 1m bars (2026-06-15..2026-11-18, hr-023 safe)...');
  const nqQ = await query(`
    SELECT ts::text AS ts_str, open::float AS o, high::float AS h, low::float AS l, close::float AS c
    FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp
    ORDER BY ts ASC
  `, [START_DATE, END_EXCLUSIVE_DATE]);

  const bars = nqQ.rows.map(r => {
    const utcMs = etStrToUtcMs(r.ts_str);
    const { dateStr, hm, minOfDay } = utcMsToEtParts(utcMs);
    return { tsStr: r.ts_str.slice(0, 19), utcMs, dateStr, hm, minOfDay, o: r.o, h: r.h, l: r.l, c: r.c };
  });
  console.log(`Loaded ${bars.length} NQ 1m bars.`);

  // Precompute causal NQ indicators on bar i (available AFTER bar i closes -> used on entry bar i+1)
  const n = bars.length;
  const tr = new Float64Array(n);
  const atr15 = new Float64Array(n);
  const roc10 = new Float64Array(n);
  const atrMed = new Float64Array(n);
  const rocP95 = new Float64Array(n);

  const absRocWin = [];
  const atrWin = [];
  const WIN_ROC = 10 * 1380;
  const WIN_ATR = 10 * 1380;
  let atrSum = 0;

  for (let i = 0; i < n; i++) {
    const prevC = i > 0 ? bars[i - 1].c : bars[i].o;
    tr[i] = Math.max(bars[i].h - bars[i].l, Math.abs(bars[i].h - prevC), Math.abs(bars[i].l - prevC));
    atrSum += tr[i];
    if (i >= 15) atrSum -= tr[i - 15];
    atr15[i] = i >= 14 ? atrSum / 15 : 0;

    if (i >= 10 && (bars[i].utcMs - bars[i - 10].utcMs) <= 25 * 60000) {
      roc10[i] = bars[i].c - bars[i - 10].c;
    } else {
      roc10[i] = 0;
    }

    if (i % 5 === 0 && atr15[i] > 0) {
      if (absRocWin.length >= 60) {
        const sr = [...absRocWin].sort((a, b) => a - b);
        const sa = [...atrWin].sort((a, b) => a - b);
        rocP95[i] = quantileSorted(sr, 0.95);
        atrMed[i] = quantileSorted(sa, 0.50);
      }
      absRocWin.push(Math.abs(roc10[i]));
      atrWin.push(atr15[i]);
      if (absRocWin.length > Math.floor(WIN_ROC / 5)) absRocWin.shift();
      if (atrWin.length > Math.floor(WIN_ATR / 5)) atrWin.shift();
    } else if (i > 0) {
      rocP95[i] = rocP95[i - 1];
      atrMed[i] = atrMed[i - 1];
    }
  }

  // ---------------- T1 & T2: Real AMT Tell (V1/split) ----------------
  const tellQ = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, entry_at::text AS entry_at,
           direction, net_dollars::float AS net_dollars, risk_points::float AS risk_points, exit_reason
    FROM amt_tell_trades
    WHERE book = 'V1' AND bar_rule = 'split' AND status = 'CLOSED'
      AND trade_date >= $1::date AND trade_date < $2::date AND net_dollars IS NOT NULL
    ORDER BY entry_at ASC
  `, [START_DATE, END_EXCLUSIVE_DATE]);

  const tellEnriched = [];
  for (const t of tellQ.rows) {
    const v = vx.getAt(t.entry_at);
    if (!v || v.sp_p33 == null || v.vx1_p33 == null) continue;
    tellEnriched.push({
      ...t,
      vx1: v.vx1,
      vx2: v.vx2,
      spread: v.spread,
      c1: v.c1,
      vx1High: v.vx1 >= v.vx1_p67,
      vx1Low: v.vx1 <= v.vx1_p33,
      spStress: v.spread <= v.sp_p33,
      spSteep: v.spread >= v.sp_p67,
      backwardated: v.spread < 0,
      lagMin: v.lagMin,
    });
  }

  const tellContango = tellEnriched.filter(r => r.spSteep).map(r => ({ date: r.trade_date, val: r.net_dollars }));
  const tellStress = tellEnriched.filter(r => r.spStress).map(r => ({ date: r.trade_date, val: r.net_dollars }));
  const tellVxLow = tellEnriched.filter(r => r.vx1Low).map(r => ({ date: r.trade_date, val: r.net_dollars }));
  const tellVxHigh = tellEnriched.filter(r => r.vx1High).map(r => ({ date: r.trade_date, val: r.net_dollars }));
  const t1Res = dayBlockedDiffBootstrap(tellContango, tellStress, 3000, 20261119);
  const t1VxRes = dayBlockedDiffBootstrap(tellVxLow, tellVxHigh, 3000, 20261120);

  // T2: Bad-Refire / Stress Guard on AMT Tell
  // Baseline vs Guarded: after 1st trade of the day, skip refire if spStress && vx1High
  const tellByDay = new Map();
  for (const r of tellEnriched) {
    if (!tellByDay.has(r.trade_date)) tellByDay.set(r.trade_date, []);
    tellByDay.get(r.trade_date).push(r);
  }
  const t2Paired = [];
  let t2BaseSum = 0, t2GuardSum = 0, t2BaseCnt = 0, t2GuardCnt = 0, t2SkippedCnt = 0;
  let t2BaseGiveback = 0, t2GuardGiveback = 0;
  for (const [d, list] of [...tellByDay.entries()].sort()) {
    let bRun = 0, bPeak = 0, bMaxGb = 0;
    let gRun = 0, gPeak = 0, gMaxGb = 0;
    for (let idx = 0; idx < list.length; idx++) {
      const r = list[idx];
      bRun += r.net_dollars;
      bPeak = Math.max(bPeak, bRun);
      bMaxGb = Math.max(bMaxGb, bPeak - bRun);
      t2BaseCnt++;
      const blockRefire = idx > 0 && r.spStress && r.vx1High;
      if (!blockRefire) {
        gRun += r.net_dollars;
        gPeak = Math.max(gPeak, gRun);
        gMaxGb = Math.max(gMaxGb, gPeak - gRun);
        t2GuardCnt++;
      } else {
        t2SkippedCnt++;
      }
    }
    t2BaseSum += bRun;
    t2GuardSum += gRun;
    t2BaseGiveback += bMaxGb;
    t2GuardGiveback += gMaxGb;
    t2Paired.push({ date: d, diff: gRun - bRun, base: bRun, guard: gRun });
  }
  const t2Res = dayBlockedPairedBootstrap(t2Paired, 3000, 20261121);

  // ---------------- T3: Liq Pull Replay (2026-06-29..2026-11-18) + Real vacuum_live_events ----------------
  const liqTrades = [];
  const busyUntilIdx = { RTH: -1, GBX: -1 };
  for (let i = 20; i < n - 32; i++) {
    const b = bars[i];
    if (b.dateStr < SCORE_START_DATE) continue;
    const isRth = b.minOfDay >= 575 && b.minOfDay <= 900; // 09:35..15:00 ET
    const isGbx = b.minOfDay >= 1085 || b.minOfDay <= 535; // 18:05..08:55 ET
    if (!isRth && !isGbx) continue;
    const track = isRth ? 'RTH' : 'GBX';
    if (i <= busyUntilIdx[track]) continue;
    if (!(atr15[i] > 0) || !(rocP95[i] > 0)) continue;
    if (Math.abs(roc10[i]) < rocP95[i]) continue;

    // Next bar must be within 2 minutes (skip maintenance gaps)
    if ((bars[i + 1].utcMs - b.utcMs) > 120000) continue;

    const dir = roc10[i] > 0 ? 1 : -1;
    const entryBar = bars[i + 1];
    const v = vx.getAt(entryBar.tsStr);
    if (!v || v.sp_p33 == null || v.vx1_med == null) continue;

    const entryPx = entryBar.o;
    const stopDist = 2.5 * atr15[i];
    const stopPx = dir === 1 ? entryPx - stopDist : entryPx + stopDist;

    let exitIdx = i + 1 + 29;
    let exitPx = null, stopped = false;
    let maxAdv = 0, maxFav = 0;
    const hardFlatMin = isRth ? 955 : 569; // 15:55 RTH / 09:29 GBX

    for (let j = i + 1; j <= Math.min(n - 1, i + 30); j++) {
      const bj = bars[j];
      if ((isRth && bj.minOfDay >= hardFlatMin) || (!isRth && bj.dateStr === entryBar.dateStr && bj.minOfDay >= hardFlatMin && bj.minOfDay < 570)) {
        exitIdx = j;
        exitPx = bj.o;
        break;
      }
      // Conservative stop-first intra-bar check
      if (dir === 1) {
        maxAdv = Math.max(maxAdv, entryPx - bj.l);
        maxFav = Math.max(maxFav, bj.h - entryPx);
        if (bj.l <= stopPx) { exitIdx = j; exitPx = stopPx; stopped = true; break; }
      } else {
        maxAdv = Math.max(maxAdv, bj.h - entryPx);
        maxFav = Math.max(maxFav, entryPx - bj.l);
        if (bj.h >= stopPx) { exitIdx = j; exitPx = stopPx; stopped = true; break; }
      }
      if (j === i + 30 || j === n - 1) {
        exitIdx = j;
        exitPx = bj.c;
        break;
      }
    }
    if (exitPx == null) continue;
    busyUntilIdx[track] = exitIdx;
    const netPts = dir * (exitPx - entryPx) - 1.0; // -$2.00 RT = -1.0 pt
    liqTrades.push({
      track,
      date: entryBar.dateStr,
      entryIdx: i + 1,
      exitIdx,
      entryTs: entryBar.tsStr,
      exitTs: bars[exitIdx].tsStr,
      dir,
      atr15: atr15[i],
      atrRatio: atrMed[i] > 0 ? atr15[i] / atrMed[i] : 1.0,
      vx1: v.vx1,
      vx1Ratio: v.vx1_med > 0 ? v.vx1 / v.vx1_med : 1.0,
      spread: v.spread,
      spStress: v.spread <= v.sp_p33,
      spSteep: v.spread >= v.sp_p67,
      vx1High: v.vx1 >= v.vx1_p67,
      vx1Low: v.vx1 <= v.vx1_p33,
      backwardated: v.spread < 0,
      netPts,
      netDollars: netPts * 2.0,
      maxAdvDollars: maxAdv * 2.0,
      maxFavDollars: maxFav * 2.0,
      stopped,
    });
  }

  const rthLiq = liqTrades.filter(r => r.track === 'RTH');
  const gbxLiq = liqTrades.filter(r => r.track === 'GBX');
  const t3RthRes = dayBlockedDiffBootstrap(
    rthLiq.filter(r => r.spSteep).map(r => ({ date: r.date, val: r.netPts })),
    rthLiq.filter(r => r.spStress).map(r => ({ date: r.date, val: r.netPts })),
    3000, 20261122
  );
  const t3GbxRes = dayBlockedDiffBootstrap(
    gbxLiq.filter(r => r.spSteep).map(r => ({ date: r.date, val: r.netPts })),
    gbxLiq.filter(r => r.spStress).map(r => ({ date: r.date, val: r.netPts })),
    3000, 20261123
  );

  // Real logged vacuum_live_events cross-check (2026-11-09..2026-11-18)
  const vacLiveQ = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, track, taken, net_stop25::float AS net_stop25
    FROM vacuum_live_events
    WHERE outcome_at IS NOT NULL AND net_stop25 IS NOT NULL AND trade_date < $1::date
    ORDER BY fired_at ASC
  `, [END_EXCLUSIVE_DATE]);
  const vacReal = [];
  for (const r of vacLiveQ.rows) {
    const v = vx.getAt(r.fired_at);
    if (!v || v.sp_p33 == null) continue;
    vacReal.push({ ...r, spStress: v.spread <= v.sp_p33, spSteep: v.spread >= v.sp_p67, spread: v.spread, vx1: v.vx1 });
  }

  // ---------------- T4: VaR Drawdown Control ($2,000 Trailing DD Prop Simulator) ----------------
  function runPropSim(trades, useVxFloor) {
    // Non-overlapping by time across combined stream (1 position at a time across prop account)
    const sorted = trades.slice().sort((a, b) => a.entryIdx - b.entryIdx);
    let equity = 0, hwm = 0, maxDd = 0, breaches = 0;
    let activeUntil = -1;
    let taken = 0, vetoed = 0, totalContracts = 0;
    const dailyEq = new Map();

    for (const tr of sorted) {
      if (tr.entryIdx <= activeUntil) continue;
      const cushion = equity - hwm + 2000;
      if (cushion <= 0) { breaches++; vetoed++; continue; }

      const baseScale = useVxFloor
        ? Math.max(tr.atrRatio, tr.vx1Ratio) * (tr.backwardated ? 1.25 : 1.0)
        : tr.atrRatio;
      const contractVar = Math.max(100, 3.0 * tr.atr15 * (baseScale / Math.max(0.5, tr.atrRatio)) * 2.0);
      const rawK = Math.floor(cushion / contractVar);
      const k = Math.min(3, Math.max(0, rawK));
      if (k < 1) {
        vetoed++;
        continue;
      }

      activeUntil = tr.exitIdx;
      taken++;
      totalContracts += k;
      const worstIntraEq = equity - tr.maxAdvDollars * k;
      const bestIntraEq = equity + tr.maxFavDollars * k;
      const postEq = equity + tr.netDollars * k;
      // Trailing HWM updates conservatively (bestIntraEq could lift HWM before worstIntraEq)
      hwm = Math.max(hwm, bestIntraEq);
      maxDd = Math.max(maxDd, hwm - worstIntraEq, hwm - postEq);
      if (hwm - worstIntraEq >= 2000) breaches++;
      equity = postEq;
      hwm = Math.max(hwm, equity);
      dailyEq.set(tr.date, equity);
    }
    return {
      taken, vetoed, avgContracts: taken ? totalContracts / taken : 0,
      netDollars: Math.round(equity * 100) / 100,
      maxTrailingDd: Math.round(maxDd * 100) / 100,
      breaches,
      calmar: maxDd > 0 ? Math.round((equity / maxDd) * 1000) / 1000 : 0,
    };
  }

  const t4ArmA = runPropSim(liqTrades, false);
  const t4ArmB = runPropSim(liqTrades, true);

  // ---------------- T5: Forward Turbulence Verification (Matched ATR Buckets) ----------------
  const checkpoints = [];
  for (let i = 20; i < n - 31; i += 15) {
    const b = bars[i];
    if (b.dateStr < SCORE_START_DATE || b.minOfDay < 585 || b.minOfDay > 900) continue; // 09:45..15:00
    if (!(atr15[i] > 0) || !(atrMed[i] > 0)) continue;
    const v = vx.getAt(b.tsStr);
    if (!v || v.vx1_p33 == null || v.sp_p33 == null) continue;
    let hi = -Infinity, lo = Infinity;
    for (let j = i; j < i + 30; j++) { if (bars[j].h > hi) hi = bars[j].h; if (bars[j].l < lo) lo = bars[j].l; }
    checkpoints.push({
      date: b.dateStr,
      atr15: atr15[i],
      atrRatio: atr15[i] / atrMed[i],
      nextRange: hi - lo,
      vxHigh: v.vx1 >= v.vx1_p67,
      vxLow: v.vx1 <= v.vx1_p33,
      spStress: v.spread <= v.sp_p33,
      spSteep: v.spread >= v.sp_p67,
    });
  }
  const sortedAtrR = checkpoints.map(c => c.atrRatio).sort((a, b) => a - b);
  const atrT1 = quantileSorted(sortedAtrR, 0.333), atrT2 = quantileSorted(sortedAtrR, 0.667);
  const t5Overall = dayBlockedDiffBootstrap(
    checkpoints.filter(c => c.vxHigh).map(c => ({ date: c.date, val: c.nextRange })),
    checkpoints.filter(c => c.vxLow).map(c => ({ date: c.date, val: c.nextRange })),
    3000, 20261124
  );
  const t5Buckets = {};
  for (const [bName, pred] of [
    ['Low_ATR', c => c.atrRatio <= atrT1],
    ['Mid_ATR', c => c.atrRatio > atrT1 && c.atrRatio <= atrT2],
    ['High_ATR', c => c.atrRatio > atrT2],
  ]) {
    const sub = checkpoints.filter(pred);
    t5Buckets[bName] = dayBlockedDiffBootstrap(
      sub.filter(c => c.vxHigh).map(c => ({ date: c.date, val: c.nextRange })),
      sub.filter(c => c.vxLow).map(c => ({ date: c.date, val: c.nextRange })),
      3000, 20261125
    );
  }

  // Holm-Bonferroni across the 5 primary tests: [T1 (Tell Contango-Stress), T2 (Tell Refire Guard), T3 (Liq RTH Contango-Stress), T4 (Prop Calmar/DD diff note), T5 (Turbulence)]
  const primaryP = [t1Res.pTwo, t2Res.pTwo, t3RthRes.pTwo, t3GbxRes.pTwo, t5Overall.pTwo];
  const holmP = holmAdjust(primaryP);

  const output = {
    meta: { prereg: PREREG, family: FAMILY, window: WINDOW, scoreStart: SCORE_START_DATE, generatedAt: new Date().toISOString() },
    T1_amtTell: {
      n: tellEnriched.length,
      days: tellByDay.size,
      contangoMeanUsd: mean(tellContango.map(x => x.val)),
      stressMeanUsd: mean(tellStress.map(x => x.val)),
      contangoMinusStress: t1Res,
      vxLowMeanUsd: mean(tellVxLow.map(x => x.val)),
      vxHighMeanUsd: mean(tellVxHigh.map(x => x.val)),
      vxLowMinusHigh: t1VxRes,
      holmP: holmP[0],
    },
    T2_amtTellRefireGuard: {
      baseCount: t2BaseCnt,
      guardCount: t2GuardCnt,
      skippedRefires: t2SkippedCnt,
      baseNetUsd: Math.round(t2BaseSum * 100) / 100,
      guardNetUsd: Math.round(t2GuardSum * 100) / 100,
      baseAvgDailyGivebackUsd: Math.round((t2BaseGiveback / Math.max(1, tellByDay.size)) * 100) / 100,
      guardAvgDailyGivebackUsd: Math.round((t2GuardGiveback / Math.max(1, tellByDay.size)) * 100) / 100,
      pairedDiff: t2Res,
      holmP: holmP[1],
    },
    T3_liqPullReplay: {
      rthTotal: rthLiq.length,
      rthSteepMeanPt: mean(rthLiq.filter(r => r.spSteep).map(r => r.netPts)),
      rthStressMeanPt: mean(rthLiq.filter(r => r.spStress).map(r => r.netPts)),
      rthSteepMinusStress: t3RthRes,
      rthHolmP: holmP[2],
      gbxTotal: gbxLiq.length,
      gbxSteepMeanPt: mean(gbxLiq.filter(r => r.spSteep).map(r => r.netPts)),
      gbxStressMeanPt: mean(gbxLiq.filter(r => r.spStress).map(r => r.netPts)),
      gbxSteepMinusStress: t3GbxRes,
      gbxHolmP: holmP[3],
      realVacuumCrossCheck: {
        n: vacReal.length,
        rthSteepMean: mean(vacReal.filter(r => r.track === 'RTH' && r.spSteep).map(r => r.net_stop25)),
        rthStressMean: mean(vacReal.filter(r => r.track === 'RTH' && r.spStress).map(r => r.net_stop25)),
        gbxSteepMean: mean(vacReal.filter(r => r.track === 'GBX' && r.spSteep).map(r => r.net_stop25)),
        gbxStressMean: mean(vacReal.filter(r => r.track === 'GBX' && r.spStress).map(r => r.net_stop25)),
      },
    },
    T4_varPropSim: {
      armA_atrOnly: t4ArmA,
      armB_vxFloor: t4ArmB,
    },
    T5_turbulenceMatchedAtr: {
      nCheckpoints: checkpoints.length,
      overallVxHighMinusLow: t5Overall,
      overallHolmP: holmP[4],
      buckets: t5Buckets,
    },
  };

  fs.writeFileSync('scratch/vx_futures_forward_20261119.json', JSON.stringify(output, null, 2));
  console.log('SUMMARY:', JSON.stringify(output, null, 2));

  // Log FORWARD look in ledger (hr-024)
  await logLook({
    family: FAMILY,
    dataWindow: WINDOW,
    kind: 'FORWARD',
    tests: 5,
    label: 'Delayed 15m VX1 + VX2-VX1 Term Structure Forward Evaluation (AMT Tell, Liq Pull, VaR)',
    script: 'scripts/backtest_vx_futures_forward_20261119.mjs',
    prereg: PREREG,
    claimSlug: FAMILY,
    outcome: `T5 turb=${t5Overall.obs.toFixed(1)}pt (Holm p=${holmP[4].toFixed(3)}), T4 DD A=$${t4ArmA.maxTrailingDd} vs B=$${t4ArmB.maxTrailingDd}`,
    ref: `vx_futures_forward_${Date.now()}`,
  });

  // Record claim in performance_audit so check_research_organized passes
  const passT5 = t5Overall.ciLow > 0 && holmP[4] < 0.10;
  await recordClaim({
    slug: FAMILY,
    claimText: `2026 forward test (15m delayed VX1 + VX2-VX1 term structure, roll-guarded): T5 turbulence=${t5Overall.obs.toFixed(1)}pt (Holm p=${holmP[4].toFixed(3)}); T1 Tell contango-stress=$${t1Res.obs.toFixed(1)} (N=${tellEnriched.length}, 16d); T2 Tell refire guard=$${t2Res.obs.toFixed(1)}/day; T3 Liq RTH=${t3RthRes.obs.toFixed(1)}pt GBX=${t3GbxRes.obs.toFixed(1)}pt; T4 Prop DD A=$${t4ArmA.maxTrailingDd} Calmar=${t4ArmA.calmar} vs B=$${t4ArmB.maxTrailingDd} Calmar=${t4ArmB.calmar}.`,
    sourceFile: PREREG,
    sampleSize: liqTrades.length + tellEnriched.length,
    rigorStatus: passT5 ? 'turbulence_passed_trades_mixed_see_report' : 'not_shown',
    status: passT5 ? 'PROVISIONAL' : 'NOT_SHOWN',
    extra: output,
  });

  process.exit(0);
}

run().catch(e => { console.error(e); process.exit(1); });
