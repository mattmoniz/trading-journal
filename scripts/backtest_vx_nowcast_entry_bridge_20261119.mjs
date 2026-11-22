import fs from 'fs';
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const PREREG = 'docs/VX_NOWCAST_ENTRY_BRIDGE_PREREG_20261119.md';
const FAMILY = 'vx_nowcast_entry_bridge_20261119';
const WINDOW = '2026-07-15..2026-11-18';
const VX_CACHE_PATH = 'scratch/vx_1m_2026_forward.json';
const NQ_START_DATE = '2026-07-01';
const EVAL_START_DATE = '2026-07-15';
const END_EXCLUSIVE_DATE = '2026-11-19';

function isUsDst2026(utcMs) {
  return utcMs >= Date.UTC(2026, 2, 8, 7, 0, 0) && utcMs < Date.UTC(2026, 10, 1, 6, 0, 0);
}
function etStrToUtcMs(tsStr) {
  const s = String(tsStr).slice(0, 19);
  const y = Number(s.slice(0, 4)), m = Number(s.slice(5, 7)) - 1, d = Number(s.slice(8, 10));
  const hh = Number(s.slice(11, 13)), mm = Number(s.slice(14, 16)), ss = Number(s.slice(17, 19) || 0);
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
  const byDayA = new Map(), byDayB = new Map(), allDays = new Set();
  for (const r of groupA) { allDays.add(r.date); if (!byDayA.has(r.date)) byDayA.set(r.date, []); byDayA.get(r.date).push(r.val); }
  for (const r of groupB) { allDays.add(r.date); if (!byDayB.has(r.date)) byDayB.set(r.date, []); byDayB.get(r.date).push(r.val); }
  const days = [...allDays].sort();
  const mA = mean(groupA.map(r => r.val)), mB = mean(groupB.map(r => r.val)), obs = mA - mB;
  if (days.length < 2 || !groupA.length || !groupB.length) return { mA, mB, obs, ciLow: obs, ciHigh: obs, pTwo: 1, nA: groupA.length, nB: groupB.length, days: days.length };
  const rng = mulberry32(seed), boot = [];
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
  const ciLow = quantileSorted(boot, 0.025), ciHigh = quantileSorted(boot, 0.975);
  const pPos = boot.filter(x => x >= 0).length / Math.max(1, boot.length);
  const pNeg = boot.filter(x => x <= 0).length / Math.max(1, boot.length);
  return { mA, mB, obs, ciLow, ciHigh, pTwo: Math.min(1, 2 * Math.min(pPos, pNeg)), nA: groupA.length, nB: groupB.length, days: days.length };
}
function dayBlockedPairedBootstrap(pairedRows, B = 3000, seed = 20261119) {
  const byDay = new Map();
  for (const r of pairedRows) { if (!byDay.has(r.date)) byDay.set(r.date, []); byDay.get(r.date).push(r.diff); }
  const days = [...byDay.keys()].sort();
  const obs = mean(pairedRows.map(r => r.diff));
  if (days.length < 2 || !pairedRows.length) return { obs, ciLow: obs, ciHigh: obs, pTwo: 1, n: pairedRows.length, days: days.length };
  const rng = mulberry32(seed), boot = [];
  for (let b = 0; b < B; b++) {
    let s = 0, c = 0;
    for (let k = 0; k < days.length; k++) {
      const arr = byDay.get(days[Math.floor(rng() * days.length)]);
      for (const v of arr) { s += v; c++; }
    }
    if (c > 0) boot.push(s / c);
  }
  boot.sort((a, b) => a - b);
  const ciLow = quantileSorted(boot, 0.025), ciHigh = quantileSorted(boot, 0.975);
  const pPos = boot.filter(x => x >= 0).length / Math.max(1, boot.length);
  const pNeg = boot.filter(x => x <= 0).length / Math.max(1, boot.length);
  return { obs, ciLow, ciHigh, pTwo: Math.min(1, 2 * Math.min(pPos, pNeg)), n: pairedRows.length, days: days.length };
}
function holmAdjust(pVals) {
  const idx = pVals.map((p, i) => ({ p, i })).sort((a, b) => a.p - b.p);
  const out = new Array(pVals.length);
  let maxSoFar = 0;
  for (let r = 0; r < idx.length; r++) {
    maxSoFar = Math.max(maxSoFar, Math.min(1, idx[r].p * (idx.length - r)));
    out[idx[r].i] = maxSoFar;
  }
  return out;
}
function fitRidge(X, y, lambda = 15.0) {
  const n = X.length, p = X[0].length;
  const A = Array.from({ length: p }, () => new Float64Array(p));
  const b = new Float64Array(p);
  for (let i = 0; i < n; i++) {
    const xi = X[i], yi = y[i];
    for (let j = 0; j < p; j++) {
      b[j] += xi[j] * yi;
      for (let k = j; k < p; k++) A[j][k] += xi[j] * xi[k];
    }
  }
  for (let j = 0; j < p; j++) { for (let k = 0; k < j; k++) A[j][k] = A[k][j]; if (j > 0) A[j][j] += lambda; }
  for (let i = 0; i < p; i++) {
    let piv = i;
    for (let r = i + 1; r < p; r++) if (Math.abs(A[r][i]) > Math.abs(A[piv][i])) piv = r;
    if (piv !== i) { [A[i], A[piv]] = [A[piv], A[i]]; [b[i], b[piv]] = [b[piv], b[i]]; }
    const diag = Math.abs(A[i][i]) < 1e-12 ? 1e-12 : A[i][i];
    for (let r = i + 1; r < p; r++) {
      const f = A[r][i] / diag;
      b[r] -= f * b[i];
      for (let k = i; k < p; k++) A[r][k] -= f * A[i][k];
    }
  }
  const w = new Float64Array(p);
  for (let i = p - 1; i >= 0; i--) {
    let s = b[i];
    for (let k = i + 1; k < p; k++) s -= A[i][k] * w[k];
    w[i] = s / (Math.abs(A[i][i]) < 1e-12 ? 1e-12 : A[i][i]);
  }
  return w;
}
function predictDot(w, x) { let s = 0; for (let i = 0; i < w.length; i++) s += w[i] * x[i]; return s; }
function rSquared(yTrue, yPred) {
  const m = mean(yTrue);
  let ssTot = 0, ssRes = 0;
  for (let i = 0; i < yTrue.length; i++) { ssTot += (yTrue[i] - m) ** 2; ssRes += (yTrue[i] - yPred[i]) ** 2; }
  return ssTot > 0 ? 1 - ssRes / ssTot : 0;
}

class VxStore {
  constructor(cacheJson) {
    this.bars = (cacheJson.bars || []).map(b => ({ ...b, utcMs: etStrToUtcMs(b.ts) })).sort((a, b) => a.utcMs - b.utcMs);
    this.samplePts = [];
    let lastBucket = -1;
    const winVx1 = [], winSp = [];
    for (const b of this.bars) {
      const bucket = Math.floor(b.utcMs / 300000);
      if (bucket === lastBucket) continue;
      lastBucket = bucket;
      let vx1_p67 = null, sp_p33 = null, sp_p67 = null;
      if (winSp.length >= 60) {
        const s1 = [...winVx1].sort((a, c) => a - c);
        const s2 = [...winSp].sort((a, c) => a - c);
        vx1_p67 = quantileSorted(s1, 0.67);
        sp_p33 = quantileSorted(s2, 0.33);
        sp_p67 = quantileSorted(s2, 0.67);
      }
      this.samplePts.push({ utcMs: b.utcMs, vx1_p67, sp_p33, sp_p67 });
      winVx1.push(b.vx1); winSp.push(b.spread);
      if (winVx1.length > 5760) { winVx1.shift(); winSp.shift(); }
    }
  }
  _findLatestBefore(arr, targetUtcMs) {
    let lo = 0, hi = arr.length - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid].utcMs < targetUtcMs) { ans = mid; lo = mid + 1; } else hi = mid - 1;
    }
    return ans;
  }
  getAtUtc(targetUtcMs, maxStaleMin = 120) {
    const idx = this._findLatestBefore(this.bars, targetUtcMs);
    if (idx < 0) return null;
    const b = this.bars[idx];
    if ((targetUtcMs - b.utcMs) > maxStaleMin * 60000) return null;
    const qIdx = this._findLatestBefore(this.samplePts, targetUtcMs);
    const q = qIdx >= 0 ? this.samplePts[qIdx] : null;
    return { ...b, vx1_p67: q?.vx1_p67 ?? null, sp_p33: q?.sp_p33 ?? null, sp_p67: q?.sp_p67 ?? null };
  }
}

async function run() {
  const vx = new VxStore(JSON.parse(fs.readFileSync(VX_CACHE_PATH, 'utf8')));
  const nqQ = await query(`
    SELECT ts::text AS ts_str, open::float AS o, high::float AS h, low::float AS l, close::float AS c,
           COALESCE(bid_volume, 0)::float AS bv, COALESCE(ask_volume, 0)::float AS av
    FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp
    ORDER BY ts ASC
  `, [NQ_START_DATE, END_EXCLUSIVE_DATE]);

  const bars = nqQ.rows.map(r => {
    const tsStr = r.ts_str.slice(0, 19);
    const utcMs = etStrToUtcMs(tsStr);
    const { dateStr, minOfDay } = utcMsToEtParts(utcMs);
    return { tsStr, utcMs, dateStr, minOfDay, o: r.o, h: r.h, l: r.l, c: r.c, vol: r.bv + r.av, delta: r.av - r.bv };
  });
  const n = bars.length;

  const atr15 = new Float64Array(n), roc10 = new Float64Array(n), rocP95 = new Float64Array(n);
  let atrSum = 0;
  const absRocWin = [];
  for (let i = 0; i < n; i++) {
    const prevC = i > 0 ? bars[i - 1].c : bars[i].o;
    const tr = Math.max(bars[i].h - bars[i].l, Math.abs(bars[i].h - prevC), Math.abs(bars[i].l - prevC));
    atrSum += tr;
    if (i >= 16) {
      const pPrevC = bars[i - 16].c;
      atrSum -= Math.max(bars[i - 15].h - bars[i - 15].l, Math.abs(bars[i - 15].h - pPrevC), Math.abs(bars[i - 15].l - pPrevC));
    }
    atr15[i] = i >= 15 ? atrSum / 15 : 0;
    roc10[i] = (i >= 10 && (bars[i].utcMs - bars[i - 10].utcMs) <= 25 * 60000) ? (bars[i].c - bars[i - 10].c) : 0;
    if (i % 5 === 0 && atr15[i] > 0) {
      if (absRocWin.length >= 60) rocP95[i] = quantileSorted([...absRocWin].sort((a, b) => a - b), 0.95);
      absRocWin.push(Math.abs(roc10[i]));
      if (absRocWin.length > 2760) absRocWin.shift();
    } else if (i > 0) rocP95[i] = rocP95[i - 1];
  }

  function intervalFeatures(iStart, iEnd, idxAtAnchor) {
    if (iStart < 1 || iEnd <= iStart) return null;
    if ((bars[iEnd].utcMs - bars[iStart].utcMs) > 40 * 60000) return null;
    const a15 = atr15[idxAtAnchor] > 0 ? atr15[idxAtAnchor] : atr15[iEnd];
    if (!(a15 > 0)) return null;
    const rNorm = Math.max(-6, Math.min(6, (bars[iEnd].c - bars[iStart - 1].c) / a15));
    let hi = -Infinity, lo = Infinity, sumDelta = 0, sumVol = 0;
    for (let k = iStart; k <= iEnd; k++) {
      if (bars[k].h > hi) hi = bars[k].h;
      if (bars[k].l < lo) lo = bars[k].l;
      sumDelta += bars[k].delta; sumVol += bars[k].vol;
    }
    return [1, Math.min(0, rNorm), Math.max(0, rNorm), Math.max(-2, Math.min(6, (hi - lo) / a15 - 1.0)), sumVol > 0 ? sumDelta / sumVol : 0];
  }

  // Build causal training pairs + B1 checkpoints
  const trainPairs = [];
  for (let i = 30; i < n; i += 5) {
    const bEnd = bars[i];
    if (bEnd.minOfDay < 590 || bEnd.minOfDay > 955) continue;
    const iStart = Math.max(1, i - 14);
    const x = intervalFeatures(iStart, i, iStart - 1);
    if (!x) continue;
    const endUtc = bEnd.utcMs + 60000, begUtc = bars[iStart - 1].utcMs + 60000;
    const vxBeg = vx.getAtUtc(begUtc, 30), vxEnd = vx.getAtUtc(endUtc, 30);
    if (!vxBeg || !vxEnd || vxBeg.c1 !== vxEnd.c1 || vxBeg.c2 !== vxEnd.c2) continue;
    const dvx1 = vxEnd.vx1 - vxBeg.vx1;
    const dSpread = vxEnd.spread - vxBeg.spread;
    if (Math.abs(dvx1) > 10 || Math.abs(dSpread) > 5) continue;
    trainPairs.push({ date: bEnd.dateStr, endUtc, x, vxBeg: vxBeg.vx1, vxEnd: vxEnd.vx1, spBeg: vxBeg.spread, spEnd: vxEnd.spread, dvx1, dSpread });
  }

  const evalCps = [], weightHistory = [];
  let trainPtr = 0;
  for (let pIdx = 0; pIdx < trainPairs.length; pIdx++) {
    const cp = trainPairs[pIdx];
    const cutoffUtc = cp.endUtc - 15 * 60000;
    while (trainPtr < pIdx && trainPairs[trainPtr].endUtc <= cutoffUtc) trainPtr++;
    const slice = trainPairs.slice(Math.max(0, trainPtr - 500), trainPtr);
    if (cp.date >= EVAL_START_DATE && slice.length >= 150) {
      const wVx1 = fitRidge(slice.map(s => s.x), slice.map(s => s.dvx1), 15.0);
      const wSp = fitRidge(slice.map(s => s.x), slice.map(s => s.dSpread), 15.0);
      weightHistory.push({ utcMs: cp.endUtc, wVx1, wSp });

      const pSp = predictDot(wSp, cp.x);
      evalCps.push({
        date: cp.date,
        trueDsp: cp.dSpread,
        predDsp: pSp,
        errDelSp: Math.abs(cp.spEnd - cp.spBeg),
        errNowSp: Math.abs(cp.spEnd - (cp.spBeg + pSp)),
      });
    }
  }
  const b1Res = dayBlockedPairedBootstrap(evalCps.map(c => ({ date: c.date, diff: c.errDelSp - c.errNowSp })), 3000, 20261170);
  const b1R2 = rSquared(evalCps.map(c => c.trueDsp), evalCps.map(c => c.predDsp));

  // Helper: get causal Delayed + Nowcasted VX state at arbitrary timestamp
  let barSearchPtr = 0;
  function findBarIdxBefore(utcMs) {
    let lo = 0, hi = n - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (bars[mid].utcMs < utcMs) { ans = mid; lo = mid + 1; } else hi = mid - 1;
    }
    return ans;
  }
  function getWeightsAt(utcMs) {
    let lo = 0, hi = weightHistory.length - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (weightHistory[mid].utcMs <= utcMs) { ans = mid; lo = mid + 1; } else hi = mid - 1;
    }
    return ans >= 0 ? weightHistory[ans] : null;
  }
  function getEntryStates(tsStr) {
    const decUtc = etStrToUtcMs(tsStr);
    const floorMin = Math.floor(decUtc / 60000) * 60000;
    const vxAnc = vx.getAtUtc(floorMin - 15 * 60000, 120);
    if (!vxAnc || vxAnc.sp_p33 == null || vxAnc.vx1_p67 == null) return null;

    const iEnd = findBarIdxBefore(floorMin);
    const w = getWeightsAt(floorMin);
    let vx1Now = vxAnc.vx1, spNow = vxAnc.spread;
    if (iEnd >= 15 && w) {
      const iStart = Math.max(1, iEnd - 14);
      const x = intervalFeatures(iStart, iEnd, iStart - 1);
      if (x) {
        vx1Now = vxAnc.vx1 + predictDot(w.wVx1, x);
        spNow = vxAnc.spread + predictDot(w.wSp, x);
      }
    }
    return {
      delStress: vxAnc.spread <= vxAnc.sp_p33,
      delSteep: vxAnc.spread >= vxAnc.sp_p67,
      delVx1High: vxAnc.vx1 >= vxAnc.vx1_p67,
      nowStress: spNow <= vxAnc.sp_p33,
      nowSteep: spNow >= vxAnc.sp_p67,
      nowVx1High: vx1Now >= vxAnc.vx1_p67,
    };
  }

  function compareFilterOnStream(rows, mode, seed) {
    // mode: 'stress' or 'steep'; compare taking mode under Nowcast vs Delayed paired by day
    const byDay = new Map();
    let delN = 0, delSum = 0, nowN = 0, nowSum = 0, changed = 0;
    for (const r of rows) {
      const takeDel = mode === 'stress' ? r.delStress : r.delSteep;
      const takeNow = mode === 'stress' ? r.nowStress : r.nowSteep;
      if (takeDel !== takeNow) changed++;
      if (!byDay.has(r.date)) byDay.set(r.date, { del: 0, now: 0 });
      const dObj = byDay.get(r.date);
      if (takeDel) { delN++; delSum += r.val; dObj.del += r.val; }
      if (takeNow) { nowN++; nowSum += r.val; dObj.now += r.val; }
    }
    const paired = [...byDay.entries()].map(([date, o]) => ({ date, diff: o.now - o.del }));
    const boot = dayBlockedPairedBootstrap(paired, 3000, seed);
    return {
      totalRows: rows.length,
      changedDecisions: changed,
      delayedN: delN,
      delayedMean: delN ? delSum / delN : 0,
      delayedTotal: Math.round(delSum * 100) / 100,
      nowcastN: nowN,
      nowcastMean: nowN ? nowSum / nowN : 0,
      nowcastTotal: Math.round(nowSum * 100) / 100,
      pairedDailyDiff: boot,
    };
  }

  // ---------------- B2: Sim1 Fwd (12) ----------------
  const sftTypes = [...SIM_FORWARD_TEST.keys()];
  const sftQ = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, actual_pnl::float AS pnl
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER} AND trade_date >= $1::date AND trade_date < $2::date
      AND is_cluster_primary = true AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL AND setup_type = ANY($3::text[])
    ORDER BY fired_at ASC
  `, [EVAL_START_DATE, END_EXCLUSIVE_DATE, sftTypes]);

  const sftRows = [];
  for (const r of sftQ.rows) {
    const st = getEntryStates(r.fired_at);
    if (st) sftRows.push({ date: r.trade_date, val: r.pnl, ...st });
  }
  const b2Sim1 = compareFilterOnStream(sftRows, 'stress', 20261171);
  const b2NowSpreadEdge = dayBlockedDiffBootstrap(
    sftRows.filter(r => r.nowStress).map(r => ({ date: r.date, val: r.val })),
    sftRows.filter(r => r.nowSteep).map(r => ({ date: r.date, val: r.val })),
    3000, 20261172
  );

  // ---------------- B3: Liq Pull RTH ----------------
  const liqRows = [];
  let busyIdx = -1;
  for (let i = 20; i < n - 32; i++) {
    const b = bars[i];
    if (b.dateStr < EVAL_START_DATE || b.minOfDay < 575 || b.minOfDay > 900) continue;
    if (i <= busyIdx || !(atr15[i] > 0) || !(rocP95[i] > 0) || Math.abs(roc10[i]) < rocP95[i]) continue;
    if ((bars[i + 1].utcMs - b.utcMs) > 120000) continue;
    const entryBar = bars[i + 1];
    const st = getEntryStates(entryBar.tsStr);
    if (!st) continue;
    const dir = roc10[i] > 0 ? 1 : -1;
    const entryPx = entryBar.o, stopDist = 2.5 * atr15[i], stopPx = dir === 1 ? entryPx - stopDist : entryPx + stopDist;
    let exitIdx = i + 30, exitPx = null;
    for (let j = i + 1; j <= Math.min(n - 1, i + 30); j++) {
      const bj = bars[j];
      if (bj.minOfDay >= 955) { exitIdx = j; exitPx = bj.o; break; }
      if (dir === 1 ? bj.l <= stopPx : bj.h >= stopPx) { exitIdx = j; exitPx = stopPx; break; }
      if (j === i + 30 || j === n - 1) { exitIdx = j; exitPx = bj.c; break; }
    }
    if (exitPx == null) continue;
    busyIdx = exitIdx;
    liqRows.push({ date: entryBar.dateStr, val: dir * (exitPx - entryPx) - 1.0, ...st });
  }
  const b3Liq = compareFilterOnStream(liqRows, 'stress', 20261173);

  // ---------------- B4: OR5_FADES ----------------
  const or5Q = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, actual_pnl::float AS pnl
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER} AND trade_date >= $1::date AND trade_date < $2::date
      AND is_cluster_primary = true AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL AND setup_type ~ '^OR5_(HIGH|LOW|MID)_FADE_'
    ORDER BY fired_at ASC
  `, [EVAL_START_DATE, END_EXCLUSIVE_DATE]);
  const or5Rows = [];
  for (const r of or5Q.rows) {
    const st = getEntryStates(r.fired_at);
    if (st) or5Rows.push({ date: r.trade_date, val: r.pnl, ...st });
  }
  const b4Or5 = compareFilterOnStream(or5Rows, 'steep', 20261174);

  // ---------------- B5: AMT Tell Refire Guard ----------------
  const tellQ = await query(`
    SELECT id, trade_date::text AS trade_date, entry_at::text AS entry_at, net_dollars::float AS net_dollars
    FROM amt_tell_trades
    WHERE book = 'V1' AND bar_rule = 'split' AND status = 'CLOSED'
      AND trade_date >= $1::date AND trade_date < $2::date AND net_dollars IS NOT NULL
    ORDER BY entry_at ASC
  `, ['2026-10-28', END_EXCLUSIVE_DATE]);
  const tellByDay = new Map();
  for (const r of tellQ.rows) {
    const st = getEntryStates(r.entry_at);
    if (!st) continue;
    if (!tellByDay.has(r.trade_date)) tellByDay.set(r.trade_date, []);
    tellByDay.get(r.trade_date).push({ val: r.net_dollars, ...st });
  }
  const b5Paired = [];
  let delTellSum = 0, nowTellSum = 0, delTellN = 0, nowTellN = 0;
  for (const [date, list] of [...tellByDay.entries()].sort()) {
    let dRun = 0, nRun = 0;
    for (let idx = 0; idx < list.length; idx++) {
      const r = list[idx];
      if (!(idx > 0 && r.delStress && r.delVx1High)) { dRun += r.val; delTellN++; }
      if (!(idx > 0 && r.nowStress && r.nowVx1High)) { nRun += r.val; nowTellN++; }
    }
    delTellSum += dRun; nowTellSum += nRun;
    b5Paired.push({ date, diff: nRun - dRun });
  }
  const b5Tell = {
    days: tellByDay.size,
    delayedN: delTellN, delayedTotal: Math.round(delTellSum * 100) / 100,
    nowcastN: nowTellN, nowcastTotal: Math.round(nowTellSum * 100) / 100,
    pairedDailyDiff: dayBlockedPairedBootstrap(b5Paired, 3000, 20261175),
  };

  const holmP = holmAdjust([b1Res.pTwo, b2Sim1.pairedDailyDiff.pTwo, b3Liq.pairedDailyDiff.pTwo, b4Or5.pairedDailyDiff.pTwo, b5Tell.pairedDailyDiff.pTwo]);

  const out = {
    meta: { prereg: PREREG, family: FAMILY, window: WINDOW, generatedAt: new Date().toISOString() },
    B1_spreadNowcaster: {
      nCheckpoints: evalCps.length, days: new Set(evalCps.map(c => c.date)).size,
      maeDelayedSpread: mean(evalCps.map(c => c.errDelSp)),
      maeNowcastSpread: mean(evalCps.map(c => c.errNowSp)),
      maeReduction: b1Res, r2DeltaSpread: Math.round(b1R2 * 10000) / 10000, holmP: holmP[0],
    },
    B2_sim1Fwd12: { ...b2Sim1, nowcastStressMinusContango: b2NowSpreadEdge, holmP: holmP[1] },
    B3_liqPullRth: { ...b3Liq, holmP: holmP[2] },
    B4_or5Fades: { ...b4Or5, holmP: holmP[3] },
    B5_amtTellGuard: { ...b5Tell, holmP: holmP[4] },
  };

  fs.writeFileSync('scratch/vx_nowcast_entry_bridge_20261119.json', JSON.stringify(out, null, 2));
  console.log('ENTRY BRIDGE RESULT:', JSON.stringify(out, null, 2));

  await logLook({
    family: FAMILY, dataWindow: WINDOW, kind: 'FORWARD', tests: 5,
    label: '15m VX2-VX1 Nowcast Entry Bridge vs Plain Delayed VX Across Setups B1-B5',
    script: 'scripts/backtest_vx_nowcast_entry_bridge_20261119.mjs',
    prereg: PREREG, claimSlug: FAMILY,
    outcome: `B1 R2(dSpread)=${out.B1_spreadNowcaster.r2DeltaSpread} (Holm p=${holmP[0].toFixed(3)}); B2 SFT diff=$${b2Sim1.pairedDailyDiff.obs.toFixed(2)}/d (p=${holmP[1].toFixed(3)}); B3 Liq=${b3Liq.pairedDailyDiff.obs.toFixed(2)}pt/d`,
    ref: `vx_entry_bridge_${Date.now()}`,
  });

  const anySetupPassed = [holmP[1], holmP[2], holmP[3], holmP[4]].some(p => p < 0.10);
  await recordClaim({
    slug: FAMILY,
    claimText: `15m VX2-VX1 Nowcast Entry Bridge (B1-B5, 2026-07-15..11-18): B1 R2(dSpread)=${out.B1_spreadNowcaster.r2DeltaSpread} (Holm p=${holmP[0].toFixed(3)}); B2 Sim1Fwd Now-Del=$${b2Sim1.pairedDailyDiff.obs.toFixed(2)}/d (Holm=${holmP[1].toFixed(3)}); B3 Liq Now-Del=${b3Liq.pairedDailyDiff.obs.toFixed(2)}pt/d (Holm=${holmP[2].toFixed(3)}); B4 OR5=$${b4Or5.pairedDailyDiff.obs.toFixed(2)}/d (Holm=${holmP[3].toFixed(3)}); B5 Tell=$${b5Tell.pairedDailyDiff.obs.toFixed(2)}/d.`,
    sourceFile: PREREG,
    sampleSize: sftRows.length + liqRows.length + or5Rows.length,
    rigorStatus: anySetupPassed ? 'entry_bridge_setup_passed' : (holmP[0] < 0.10 ? 'b1_spread_nowcast_passed_setup_delta_not_shown' : 'not_shown'),
    status: anySetupPassed ? 'PROVISIONAL' : 'NOT_SHOWN',
    extra: out,
  });

  process.exit(0);
}
run().catch(e => { console.error(e); process.exit(1); });
