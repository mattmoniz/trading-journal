import fs from 'fs';
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const PREREG = 'docs/VX_NOWCAST_AND_DEPTH_HEDGE_PREREG_20261119.md';
const FAMILY = 'vx_nowcast_depth_hedge_20261119';
const WINDOW = '2026-07-10..2026-11-18';
const VX_CACHE_PATH = 'scratch/vx_1m_2026_forward.json';
const DEPTH_CACHE_PATH = 'scratch/depth_1m_rth_2026.json';
const NQ_START_DATE = '2026-07-01'; // strictly inside forward era (hr-023 safe)
const DEPTH_START_DATE = '2026-07-10';
const NOWCAST_EVAL_START = '2026-07-15';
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
  const mA = mean(groupA.map(r => r.val)), mB = mean(groupB.map(r => r.val));
  const obs = mA - mB;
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

// Small p x p Ridge regression solver (X^T X + lambda*I_no_intercept) w = X^T y
function fitRidge(X, y, lambda = 10.0) {
  const n = X.length;
  const p = X[0].length;
  const A = Array.from({ length: p }, () => new Float64Array(p));
  const b = new Float64Array(p);
  for (let i = 0; i < n; i++) {
    const xi = X[i], yi = y[i];
    for (let j = 0; j < p; j++) {
      b[j] += xi[j] * yi;
      for (let k = j; k < p; k++) A[j][k] += xi[j] * xi[k];
    }
  }
  for (let j = 0; j < p; j++) {
    for (let k = 0; k < j; k++) A[j][k] = A[k][j];
    if (j > 0) A[j][j] += lambda; // don't penalize intercept
  }
  // Gaussian elimination with partial pivoting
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
function predictDot(w, x) {
  let s = 0;
  for (let i = 0; i < w.length; i++) s += w[i] * x[i];
  return s;
}
function rSquared(yTrue, yPred) {
  const m = mean(yTrue);
  let ssTot = 0, ssRes = 0;
  for (let i = 0; i < yTrue.length; i++) {
    ssTot += (yTrue[i] - m) ** 2;
    ssRes += (yTrue[i] - yPred[i]) ** 2;
  }
  return ssTot > 0 ? 1 - ssRes / ssTot : 0;
}

class VxStore {
  constructor(cacheJson) {
    this.bars = (cacheJson.bars || []).map(b => ({ ...b, utcMs: etStrToUtcMs(b.ts) })).sort((a, b) => a.utcMs - b.utcMs);
    this.samplePts = [];
    let lastBucket = -1;
    const winSp = [];
    for (const b of this.bars) {
      const bucket = Math.floor(b.utcMs / 300000);
      if (bucket === lastBucket) continue;
      lastBucket = bucket;
      let sp_p33 = null, sp_p67 = null;
      if (winSp.length >= 60) {
        const s = [...winSp].sort((a, c) => a - c);
        sp_p33 = quantileSorted(s, 0.33);
        sp_p67 = quantileSorted(s, 0.67);
      }
      this.samplePts.push({ utcMs: b.utcMs, sp_p33, sp_p67 });
      winSp.push(b.spread);
      if (winSp.length > 5760) winSp.shift();
    }
  }
  _findLatestBefore(arr, targetUtcMs) {
    let lo = 0, hi = arr.length - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid].utcMs < targetUtcMs) { ans = mid; lo = mid + 1; }
      else hi = mid - 1;
    }
    return ans;
  }
  getAtUtc(targetUtcMs, maxStaleMin = 60) {
    const idx = this._findLatestBefore(this.bars, targetUtcMs);
    if (idx < 0) return null;
    const b = this.bars[idx];
    if ((targetUtcMs - b.utcMs) > maxStaleMin * 60000) return null;
    const qIdx = this._findLatestBefore(this.samplePts, targetUtcMs);
    const q = qIdx >= 0 ? this.samplePts[qIdx] : null;
    return { ...b, sp_p33: q?.sp_p33 ?? null, sp_p67: q?.sp_p67 ?? null };
  }
}

async function run() {
  const vx = new VxStore(JSON.parse(fs.readFileSync(VX_CACHE_PATH, 'utf8')));
  const depthJson = JSON.parse(fs.readFileSync(DEPTH_CACHE_PATH, 'utf8'));
  const depthMap = depthJson.bars; // 'YYYY-MM-DD HH:MM:00' -> [b10, a10, b40, a40, imb10]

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
    const dArr = depthMap[tsStr] || null;
    return {
      tsStr, utcMs, dateStr, minOfDay,
      o: r.o, h: r.h, l: r.l, c: r.c, bv: r.bv, av: r.av, vol: r.bv + r.av, delta: r.av - r.bv,
      b10: dArr ? dArr[0] : null, a10: dArr ? dArr[1] : null,
      b40: dArr ? dArr[2] : null, a40: dArr ? dArr[3] : null,
      d40: dArr ? (dArr[2] + dArr[3]) : null,
      d10: dArr ? (dArr[0] + dArr[1]) : null,
      imb10: dArr ? dArr[4] : null,
    };
  });
  const n = bars.length;
  const barIdxByTs = new Map(bars.map((b, i) => [b.tsStr, i]));

  // Causal 1m NQ + Depth indicators
  const atr15 = new Float64Array(n), roc10 = new Float64Array(n), rocP95 = new Float64Array(n);
  const d40Med = new Float64Array(n), d10Med = new Float64Array(n), volMed15 = new Float64Array(n);
  let atrSum = 0;
  const absRocWin = [], d40Win = [], d10Win = [], volWin = [];

  for (let i = 0; i < n; i++) {
    const prevC = i > 0 ? bars[i - 1].c : bars[i].o;
    const tr = Math.max(bars[i].h - bars[i].l, Math.abs(bars[i].h - prevC), Math.abs(bars[i].l - prevC));
    atrSum += tr;
    if (i >= 16) {
      const pPrevC = bars[i - 16].c;
      const oldTr = Math.max(bars[i - 15].h - bars[i - 15].l, Math.abs(bars[i - 15].h - pPrevC), Math.abs(bars[i - 15].l - pPrevC));
      atrSum -= oldTr;
    }
    atr15[i] = i >= 15 ? atrSum / 15 : 0;
    roc10[i] = (i >= 10 && (bars[i].utcMs - bars[i - 10].utcMs) <= 25 * 60000) ? (bars[i].c - bars[i - 10].c) : 0;

    if (i % 5 === 0) {
      if (absRocWin.length >= 60) rocP95[i] = quantileSorted([...absRocWin].sort((a, b) => a - b), 0.95);
      if (d40Win.length >= 60) d40Med[i] = quantileSorted([...d40Win].sort((a, b) => a - b), 0.50);
      if (d10Win.length >= 60) d10Med[i] = quantileSorted([...d10Win].sort((a, b) => a - b), 0.50);
      if (volWin.length >= 60) volMed15[i] = quantileSorted([...volWin].sort((a, b) => a - b), 0.50);
      if (atr15[i] > 0) { absRocWin.push(Math.abs(roc10[i])); if (absRocWin.length > 2760) absRocWin.shift(); }
      if (bars[i].d40 != null) {
        d40Win.push(bars[i].d40); if (d40Win.length > 500) d40Win.shift();
        d10Win.push(bars[i].d10); if (d10Win.length > 500) d10Win.shift();
      }
      if (bars[i].vol > 0) { volWin.push(bars[i].vol); if (volWin.length > 500) volWin.shift(); }
    } else if (i > 0) {
      rocP95[i] = rocP95[i - 1]; d40Med[i] = d40Med[i - 1]; d10Med[i] = d10Med[i - 1]; volMed15[i] = volMed15[i - 1];
    }
  }

  // Helper: compute causal NQ + Depth features over interval [iStart .. iEnd] (inclusive completed bars)
  function intervalFeatures(iStart, iEnd, idxAtAnchor) {
    if (iStart < 1 || iEnd <= iStart) return null;
    if ((bars[iEnd].utcMs - bars[iStart].utcMs) > 40 * 60000) return null;
    const a15 = atr15[idxAtAnchor] > 0 ? atr15[idxAtAnchor] : atr15[iEnd];
    if (!(a15 > 0)) return null;
    const r = bars[iEnd].c - bars[iStart - 1].c;
    const rNorm = Math.max(-6, Math.min(6, r / a15));
    let hi = -Infinity, lo = Infinity, sumDelta = 0, sumVol = 0;
    for (let k = iStart; k <= iEnd; k++) {
      if (bars[k].h > hi) hi = bars[k].h;
      if (bars[k].l < lo) lo = bars[k].l;
      sumDelta += bars[k].delta;
      sumVol += bars[k].vol;
    }
    const rangeShock = Math.max(-2, Math.min(6, (hi - lo) / a15 - 1.0));
    const deltaNorm = sumVol > 0 ? sumDelta / sumVol : 0;
    const dEnd = bars[iEnd].d40, dBeg = bars[iStart - 1].d40;
    const logD40 = (dEnd > 0 && dBeg > 0) ? Math.max(-2, Math.min(2, Math.log(dEnd / dBeg))) : 0;
    const d40Ratio = (dEnd > 0 && d40Med[iEnd] > 0) ? dEnd / d40Med[iEnd] : null;
    return {
      priceX: [1, Math.min(0, rNorm), Math.max(0, rNorm), rangeShock, deltaNorm],
      depthX: [1, Math.min(0, rNorm), Math.max(0, rNorm), rangeShock, deltaNorm, logD40],
      hasDepth: dEnd != null && dBeg != null,
      absRetNorm: Math.abs(rNorm),
      d40Ratio,
      imb10: bars[iEnd].imb10,
      vol15: sumVol,
    };
  }

  // ---------------- N1 & N2: Build Causal 15-Minute Nowcaster Across 5m RTH Checkpoints ----------------
  const allTrainPairs = []; // completed intervals [t-15 .. t] strictly ordered by endUtcMs
  for (let i = 30; i < n; i += 5) {
    const bEnd = bars[i];
    if (bEnd.dateStr < DEPTH_START_DATE || bEnd.minOfDay < 590 || bEnd.minOfDay > 955) continue; // 09:50..15:55
    const iStart = Math.max(1, i - 14);
    const feat = intervalFeatures(iStart, i, iStart - 1);
    if (!feat) continue;
    const endUtc = bEnd.utcMs + 60000; // after bar i completes
    const begUtc = bars[iStart - 1].utcMs + 60000;
    const vxBeg = vx.getAtUtc(begUtc, 30);
    const vxEnd = vx.getAtUtc(endUtc, 30);
    if (!vxBeg || !vxEnd || vxBeg.c1 !== vxEnd.c1) continue; // contract-roll guard
    const dvx = vxEnd.vx1 - vxBeg.vx1;
    if (Math.abs(dvx) > 10) continue; // guard extreme corrupt ticks if any

    // Future 15m VX1 change [endUtc -> endUtc + 15m] for N2 hedge anticipation test
    const vxFut = vx.getAtUtc(endUtc + 15 * 60000, 30);
    const futDvx = (vxFut && vxFut.c1 === vxEnd.c1) ? (vxFut.vx1 - vxEnd.vx1) : null;

    allTrainPairs.push({
      date: bEnd.dateStr,
      minOfDay: bEnd.minOfDay,
      endIdx: i,
      endUtc,
      readyAtUtc: endUtc + 15 * 60000, // 15-min delayed feed delivers vxEnd at endUtc + 15m!
      vxBeg: vxBeg.vx1,
      vxEnd: vxEnd.vx1,
      dvx,
      futDvx,
      ...feat,
    });
  }

  // Evaluate N1 & N2 causally on NOWCAST_EVAL_START..2026-11-18
  const evalCheckpoints = [];
  let trainPtr = 0; // advance strictly where pair.endUtc <= cp.endUtc - 15m (i.e. pair.vxEnd already arrived on delayed feed!)
  const wPriceHistory = []; // store checkpoints to look up latest Ridge weights for N4/N5
  const absRetWin = [], d40RatWin = [];

  for (let pIdx = 0; pIdx < allTrainPairs.length; pIdx++) {
    const cp = allTrainPairs[pIdx];
    const cutoffAnchorUtc = cp.endUtc - 15 * 60000;
    while (trainPtr < pIdx && allTrainPairs[trainPtr].endUtc <= cutoffAnchorUtc) trainPtr++;

    // Keep rolling window of up to 500 causal pairs whose target arrived strictly <= now
    const startTrain = Math.max(0, trainPtr - 500);
    const trainSlice = allTrainPairs.slice(startTrain, trainPtr);

    if (cp.date >= NOWCAST_EVAL_START && trainSlice.length >= 150) {
      const wPrice = fitRidge(trainSlice.map(x => x.priceX), trainSlice.map(x => x.dvx), 15.0);
      const depthTrain = trainSlice.filter(x => x.hasDepth);
      const wDepth = depthTrain.length >= 100 ? fitRidge(depthTrain.map(x => x.depthX), depthTrain.map(x => x.dvx), 15.0) : null;

      wPriceHistory.push({ utcMs: cp.endUtc, wPrice });

      const predDvxPrice = predictDot(wPrice, cp.priceX);
      const predDvxDepth = (wDepth && cp.hasDepth) ? predictDot(wDepth, cp.depthX) : predDvxPrice;
      const errDelayed = Math.abs(cp.vxEnd - cp.vxBeg); // naive: predict 0 change since anchor 15m ago
      const errNowPrice = Math.abs(cp.vxEnd - (cp.vxBeg + predDvxPrice));
      const errNowDepth = Math.abs(cp.vxEnd - (cp.vxBeg + predDvxDepth));

      const absRetMed = absRetWin.length >= 40 ? quantileSorted([...absRetWin].sort((a, b) => a - b), 0.50) : null;
      const d40P33 = d40RatWin.length >= 40 ? quantileSorted([...d40RatWin].sort((a, b) => a - b), 0.33) : null;
      const d40P67 = d40RatWin.length >= 40 ? quantileSorted([...d40RatWin].sort((a, b) => a - b), 0.67) : null;

      evalCheckpoints.push({
        date: cp.date,
        endUtc: cp.endUtc,
        trueDvx: cp.dvx,
        predDvxPrice,
        predDvxDepth,
        errDelayed,
        errNowPrice,
        errNowDepth,
        hasDepth: cp.hasDepth,
        quiet: absRetMed != null && cp.absRetNorm <= absRetMed,
        thinBook: d40P33 != null && cp.d40Ratio != null && cp.d40Ratio <= d40P33,
        thickBook: d40P67 != null && cp.d40Ratio != null && cp.d40Ratio >= d40P67,
        futDvx: cp.futDvx,
      });
    }
    absRetWin.push(cp.absRetNorm); if (absRetWin.length > 500) absRetWin.shift();
    if (cp.d40Ratio != null) { d40RatWin.push(cp.d40Ratio); if (d40RatWin.length > 500) d40RatWin.shift(); }
  }

  const n1ErrDiff = dayBlockedPairedBootstrap(evalCheckpoints.map(c => ({ date: c.date, diff: c.errDelayed - c.errNowPrice })), 3000, 20261160);
  const n1R2Price = rSquared(evalCheckpoints.map(c => c.trueDvx), evalCheckpoints.map(c => c.predDvxPrice));
  const depthCps = evalCheckpoints.filter(c => c.hasDepth);
  const n1R2Depth = rSquared(depthCps.map(c => c.trueDvx), depthCps.map(c => c.predDvxDepth));

  const quietCps = evalCheckpoints.filter(c => c.quiet && c.hasDepth);
  const n2DepthErrDiff = dayBlockedPairedBootstrap(quietCps.map(c => ({ date: c.date, diff: c.errNowPrice - c.errNowDepth })), 3000, 20261161);
  const quietFut = quietCps.filter(c => c.futDvx != null);
  const n2ThinVsThickSpike = dayBlockedDiffBootstrap(
    quietFut.filter(c => c.thinBook).map(c => ({ date: c.date, val: c.futDvx })),
    quietFut.filter(c => c.thickBook).map(c => ({ date: c.date, val: c.futDvx })),
    3000, 20261162
  );

  // ---------------- N3: Iceberg Absorption & Book Thinning on Setup Entries ----------------
  function icebergScoreAt(idx, dir) {
    if (idx < 6 || !(atr15[idx] > 0) || !(d10Med[idx] > 0)) return null;
    let sumVol = 0, sumD10 = 0, cntD = 0;
    for (let k = idx - 5; k < idx; k++) {
      sumVol += bars[k].vol;
      const sideD = dir === 1 ? bars[k].b10 : bars[k].a10;
      if (sideD != null) { sumD10 += sideD; cntD++; }
    }
    if (cntD === 0 || sumVol <= 0) return null;
    const move5m = Math.abs(bars[idx - 1].c - bars[idx - 5].o);
    const meanSideD10 = sumD10 / cntD;
    const medSide = d10Med[idx] / 2.0;
    if (!(medSide > 0)) return null;
    return (sumVol / (move5m + 0.25 * atr15[idx])) * (meanSideD10 / medSide);
  }

  // N3a: OR5_FADES with Iceberg Absorption
  const or5Q = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, setup_type, actual_pnl::float AS pnl
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER}
      AND trade_date >= $1::date AND trade_date < $2::date
      AND is_cluster_primary = true
      AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL
      AND setup_type ~ '^OR5_(HIGH|LOW|MID)_FADE_'
    ORDER BY fired_at ASC
  `, [DEPTH_START_DATE, END_EXCLUSIVE_DATE]);

  const absWin = [], or5Scored = [];
  for (const r of or5Q.rows) {
    const fMinTs = r.fired_at.slice(0, 16) + ':00';
    const bIdx = barIdxByTs.get(fMinTs);
    if (bIdx == null) continue;
    const dir = r.setup_type.includes('_LONG') ? 1 : -1;
    const sc = icebergScoreAt(bIdx, dir);
    if (sc == null) continue;
    if (absWin.length >= 20) {
      const s = [...absWin].sort((a, b) => a - b);
      or5Scored.push({ date: r.trade_date, val: r.pnl, hiAbs: sc >= quantileSorted(s, 0.67), loAbs: sc <= quantileSorted(s, 0.33) });
    }
    absWin.push(sc); if (absWin.length > 200) absWin.shift();
  }
  const n3aIceberg = dayBlockedDiffBootstrap(
    or5Scored.filter(x => x.hiAbs).map(x => ({ date: x.date, val: x.val })),
    or5Scored.filter(x => x.loAbs).map(x => ({ date: x.date, val: x.val })),
    3000, 20261163
  );

  // ---------------- N3b & N4: Liq Pull RTH Thin Book + Mid-Trade Nowcasted VIX Manager ----------------
  function getLatestWeightsAt(utcMs) {
    let lo = 0, hi = wPriceHistory.length - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (wPriceHistory[mid].utcMs <= utcMs) { ans = mid; lo = mid + 1; }
      else hi = mid - 1;
    }
    return ans >= 0 ? wPriceHistory[ans].wPrice : null;
  }

  const liqTrades = [];
  let busyIdx = -1;
  const d40PreWin = [];
  for (let i = 20; i < n - 32; i++) {
    const b = bars[i];
    if (b.dateStr < DEPTH_START_DATE || b.minOfDay < 575 || b.minOfDay > 900) continue;
    if (i <= busyIdx || !(atr15[i] > 0) || !(rocP95[i] > 0) || Math.abs(roc10[i]) < rocP95[i]) continue;
    if ((bars[i + 1].utcMs - b.utcMs) > 120000) continue;
    const entryBar = bars[i + 1];
    const dir = roc10[i] > 0 ? 1 : -1;
    const entryPx = entryBar.o, stopDist = 2.5 * atr15[i], stopPx = dir === 1 ? entryPx - stopDist : entryPx + stopDist;

    let exitIdx = i + 30, exitPx = null, stopped = false;
    let bar10Open = true;
    for (let j = i + 1; j <= Math.min(n - 1, i + 30); j++) {
      const bj = bars[j];
      if (bj.minOfDay >= 955) { exitIdx = j; exitPx = bj.o; if (j <= i + 10) bar10Open = false; break; }
      if (dir === 1 ? bj.l <= stopPx : bj.h >= stopPx) { exitIdx = j; exitPx = stopPx; stopped = true; if (j <= i + 10) bar10Open = false; break; }
      if (j === i + 30 || j === n - 1) { exitIdx = j; exitPx = bj.c; break; }
    }
    if (exitPx == null) continue;
    busyIdx = exitIdx;
    const baseNetPts = dir * (exitPx - entryPx) - 1.0;

    // N3b thin book at pre-entry completed bar i
    const d40Rat = (b.d40 != null && d40Med[i] > 0) ? (b.d40 / d40Med[i]) : null;
    let thinBook = false, thickBook = false;
    if (d40Rat != null && d40PreWin.length >= 25) {
      const s = [...d40PreWin].sort((a, c) => a - c);
      thinBook = d40Rat <= quantileSorted(s, 0.33);
      thickBook = d40Rat >= quantileSorted(s, 0.67);
    }
    if (d40Rat != null) { d40PreWin.push(d40Rat); if (d40PreWin.length > 250) d40PreWin.shift(); }

    // N4 mid-trade Nowcasted VIX check at +10m (bar i+10)
    let mgrNetPts = baseNetPts, n4Applied = false;
    if (bar10Open && b.dateStr >= NOWCAST_EVAL_START && i + 10 < n && (bars[i + 10].utcMs - entryBar.utcMs) <= 20 * 60000) {
      const w = getLatestWeightsAt(bars[i + 10].utcMs);
      const feat10 = intervalFeatures(i + 1, i + 10, i);
      if (w && feat10) {
        const predDvx10 = predictDot(w, feat10.priceX);
        const unrealPts = dir * (bars[i + 10].c - entryPx);
        if (unrealPts < 0 && predDvx10 <= 0) {
          mgrNetPts = unrealPts - 1.0;
          n4Applied = true;
        }
      }
    }

    liqTrades.push({
      date: entryBar.dateStr,
      baseNetPts,
      mgrNetPts,
      n4Applied,
      d40Rat,
      thinBook,
      thickBook,
      eligibleN4: b.dateStr >= NOWCAST_EVAL_START,
    });
  }

  const n3bThinBook = dayBlockedDiffBootstrap(
    liqTrades.filter(t => t.thinBook).map(t => ({ date: t.date, val: t.baseNetPts })),
    liqTrades.filter(t => t.thickBook).map(t => ({ date: t.date, val: t.baseNetPts })),
    3000, 20261164
  );
  const n4LiqMgr = dayBlockedPairedBootstrap(
    liqTrades.filter(t => t.eligibleN4).map(t => ({ date: t.date, diff: t.mgrNetPts - t.baseNetPts })),
    3000, 20261165
  );

  // ---------------- N5: Mid-Trade Nowcasted VIX Bailout on AMT Tell (V1/split) ----------------
  const tellQ = await query(`
    SELECT id, trade_date::text AS trade_date, entry_at::text AS entry_at, exit_bar_start::text AS exit_at,
           direction, entry_price::float AS entry_price, net_dollars::float AS net_dollars
    FROM amt_tell_trades
    WHERE book = 'V1' AND bar_rule = 'split' AND status = 'CLOSED'
      AND trade_date >= $1::date AND trade_date < $2::date AND net_dollars IS NOT NULL
    ORDER BY entry_at ASC
  `, ['2026-10-28', END_EXCLUSIVE_DATE]);

  // Precompute empirical P67 of recent positive 10m nowcasts strictly causally
  const n5Paired = [];
  let n5Triggered = 0, n5BailoutBaseSum = 0, n5BailoutNewSum = 0;
  for (const t of tellQ.rows) {
    const entryUtc = etStrToUtcMs(t.entry_at);
    const exitUtc = t.exit_at ? etStrToUtcMs(t.exit_at) : entryUtc;
    const anchorMinStr = utcMsToEtParts(Math.floor(entryUtc / 60000) * 60000).tsStr;
    const min10Str = utcMsToEtParts(Math.floor(entryUtc / 60000) * 60000 + 10 * 60000).tsStr;
    const i0 = barIdxByTs.get(anchorMinStr), i10 = barIdxByTs.get(min10Str);
    let altUsd = t.net_dollars;
    if (i0 != null && i10 != null && i10 > i0 && exitUtc > entryUtc + 10 * 60000 && atr15[i0] > 0) {
      const vxAnc = vx.getAtUtc(Math.floor(entryUtc / 60000) * 60000 - 15 * 60000, 120);
      const w = getLatestWeightsAt(bars[i10].utcMs);
      const feat10 = intervalFeatures(i0, i10, i0);
      if (vxAnc && vxAnc.sp_p33 != null && w && feat10) {
        const predDvx10 = predictDot(w, feat10.priceX);
        const unrealPts = Number(t.direction) * (bars[i10].c - t.entry_price);
        // Causal threshold for spike: compare against positive prediction > 0.25 SD of recent predictions (here predDvx10 > 0 && unrealPts < -0.5*atr15 && spread <= sp_p33)
        // Wait: use P67 of all positive checkpoint nowcasts so far (zero static threshold, hr-003!)
        const isStress = vxAnc.spread <= vxAnc.sp_p33;
        const posPreds = evalCheckpoints.filter(c => c.endUtc < entryUtc && c.predDvxPrice > 0).slice(-200).map(c => c.predDvxPrice).sort((a, b) => a - b);
        const p67Spike = posPreds.length >= 20 ? quantileSorted(posPreds, 0.67) : null;
        if (isStress && p67Spike != null && predDvx10 >= p67Spike && unrealPts < -0.5 * atr15[i0]) {
          altUsd = Math.round((unrealPts * 2.0 - 2.0) * 100) / 100;
          n5Triggered++;
          n5BailoutBaseSum += t.net_dollars;
          n5BailoutNewSum += altUsd;
        }
      }
    }
    n5Paired.push({ date: t.trade_date, diff: altUsd - t.net_dollars, base: t.net_dollars, alt: altUsd });
  }
  const n5Res = dayBlockedPairedBootstrap(n5Paired, 3000, 20261166);

  // Holm across N1, N2 (quiet thin-book spike), N3a (iceberg), N4 (Liq mid-trade mgr), N5 (AMT Tell mid-trade bailout)
  const rawP = [n1ErrDiff.pTwo, n2ThinVsThickSpike.pTwo, n3aIceberg.pTwo, n4LiqMgr.pTwo, n5Res.pTwo];
  const holmP = holmAdjust(rawP);

  const output = {
    meta: { prereg: PREREG, family: FAMILY, window: WINDOW, depthDates: depthJson.dates.length, generatedAt: new Date().toISOString() },
    N1_nowcasterAccuracy: {
      nCheckpoints: evalCheckpoints.length,
      days: new Set(evalCheckpoints.map(c => c.date)).size,
      maeDelayed: mean(evalCheckpoints.map(c => c.errDelayed)),
      maeNowcastPriceOnly: mean(evalCheckpoints.map(c => c.errNowPrice)),
      maeReduction: n1ErrDiff,
      r2DeltaVx1_priceOnly: Math.round(n1R2Price * 10000) / 10000,
      r2DeltaVx1_withDepth: Math.round(n1R2Depth * 10000) / 10000,
      holmP: holmP[0],
    },
    N2_quietDepthHedging: {
      quietCheckpointsWithDepth: quietCps.length,
      errPriceMinusWithDepth: n2DepthErrDiff,
      thinVsThickNext15mVx1Spike: n2ThinVsThickSpike,
      holmP: holmP[1],
    },
    N3_depthEntries: {
      n3a_or5FadeIcebergAbsorption: { ...n3aIceberg, holmP: holmP[2] },
      n3b_liqPullThinVsThickBook: n3bThinBook,
    },
    N4_liqPullMidTradeNowcastMgr: {
      nTrades: liqTrades.filter(t => t.eligibleN4).length,
      nCutEarly: liqTrades.filter(t => t.eligibleN4 && t.n4Applied).length,
      baseMeanPts: mean(liqTrades.filter(t => t.eligibleN4).map(t => t.baseNetPts)),
      mgrMeanPts: mean(liqTrades.filter(t => t.eligibleN4).map(t => t.mgrNetPts)),
      pairedDiff: n4LiqMgr,
      holmP: holmP[3],
    },
    N5_amtTellMidTradeBailout: {
      nTrades: n5Paired.length,
      days: new Set(n5Paired.map(x => x.date)).size,
      nTriggered: n5Triggered,
      baseTotalUsd: Math.round(n5Paired.reduce((s, x) => s + x.base, 0) * 100) / 100,
      altTotalUsd: Math.round(n5Paired.reduce((s, x) => s + x.alt, 0) * 100) / 100,
      onTriggeredBaseUsd: Math.round(n5BailoutBaseSum * 100) / 100,
      onTriggeredNewUsd: Math.round(n5BailoutNewSum * 100) / 100,
      pairedDiff: n5Res,
      holmP: holmP[4],
    },
  };

  fs.writeFileSync('scratch/vx_nowcast_depth_20261119.json', JSON.stringify(output, null, 2));
  console.log('NOWCAST + DEPTH SUMMARY:', JSON.stringify(output, null, 2));

  await logLook({
    family: FAMILY,
    dataWindow: WINDOW,
    kind: 'FORWARD',
    tests: 5,
    label: '15m VX Nowcaster, Market Depth Quiet Hedge / Iceberg Detection, and Mid-Trade Exits N1-N5',
    script: 'scripts/backtest_vx_nowcast_depth_20261119.mjs',
    prereg: PREREG,
    claimSlug: FAMILY,
    outcome: `N1 R2=${output.N1_nowcasterAccuracy.r2DeltaVx1_priceOnly} (Holm p=${holmP[0].toFixed(3)}); N4=${n4LiqMgr.obs.toFixed(2)}pt (Holm p=${holmP[3].toFixed(3)}); N5=$${n5Res.obs.toFixed(2)}/tr`,
    ref: `vx_nowcast_depth_${Date.now()}`,
  });

  const n1Pass = n1ErrDiff.ciLow > 0 && holmP[0] < 0.10;
  await recordClaim({
    slug: FAMILY,
    claimText: `15m VX Nowcaster & Depth test (N1-N5, 2026-07-10..11-18): N1 R2(dVX1)=${output.N1_nowcasterAccuracy.r2DeltaVx1_priceOnly}, MAE reduction=${n1ErrDiff.obs.toFixed(4)} (Holm p=${holmP[0].toFixed(3)}); N2 quiet depth spike diff=${n2ThinVsThickSpike.obs.toFixed(4)} (Holm p=${holmP[1].toFixed(3)}); N3a iceberg=$${n3aIceberg.obs.toFixed(2)}; N4 Liq 10m mgr=${n4LiqMgr.obs.toFixed(2)}pt; N5 Tell bailout=$${n5Res.obs.toFixed(2)}/tr (16d).`,
    sourceFile: PREREG,
    sampleSize: evalCheckpoints.length,
    rigorStatus: n1Pass ? 'n1_nowcaster_passed_see_report' : 'not_shown',
    status: n1Pass ? 'PROVISIONAL' : 'NOT_SHOWN',
    extra: output,
  });

  process.exit(0);
}

run().catch(e => { console.error(e); process.exit(1); });
