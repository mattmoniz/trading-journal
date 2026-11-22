import fs from 'fs';
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { setupKind, getBetClass } from '../server/config/setupTypes.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const PREREG = 'docs/VX_NOWCAST_ALL_SETUPS_PREREG_20261119.md';
const FAMILY = 'vx_nowcast_all_setups_20261119';
const WINDOW = '2026-07-15..2026-11-18';
const VX_CACHE_PATH = 'scratch/vx_1m_2026_forward.json';
const NQ_START_DATE = '2026-07-01';
const EVAL_START_DATE = '2026-07-15';
const END_EXCLUSIVE_DATE = '2026-11-19';

function isUsDst2026(utcMs) { return utcMs >= Date.UTC(2026, 2, 8, 7, 0, 0) && utcMs < Date.UTC(2026, 10, 1, 6, 0, 0); }
function etStrToUtcMs(tsStr) {
  const s = String(tsStr).slice(0, 19);
  const y = Number(s.slice(0, 4)), m = Number(s.slice(5, 7)) - 1, d = Number(s.slice(8, 10));
  const hh = Number(s.slice(11, 13)), mm = Number(s.slice(14, 16)), ss = Number(s.slice(17, 19) || 0);
  const candEdt = Date.UTC(y, m, d, hh + 4, mm, ss);
  return isUsDst2026(candEdt) ? candEdt : Date.UTC(y, m, d, hh + 5, mm, ss);
}
function mean(arr) { return arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : 0; }
function quantileSorted(sortedArr, p) {
  if (!sortedArr.length) return null;
  return sortedArr[Math.min(sortedArr.length - 1, Math.max(0, Math.floor(p * (sortedArr.length - 1))))];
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
  return { mA, mB, obs, ciLow: quantileSorted(boot, 0.025), ciHigh: quantileSorted(boot, 0.975), pTwo: Math.min(1, 2 * Math.min(boot.filter(x => x >= 0).length / Math.max(1, boot.length), boot.filter(x => x <= 0).length / Math.max(1, boot.length))), nA: groupA.length, nB: groupB.length, days: days.length };
}
function dayBlockedPairedBootstrap(pairedRows, B = 3000, seed = 20261119) {
  const byDay = new Map();
  for (const r of pairedRows) { if (!byDay.has(r.date)) byDay.set(r.date, []); byDay.get(r.date).push(r.diff); }
  const days = [...byDay.keys()].sort(), obs = mean(pairedRows.map(r => r.diff));
  if (days.length < 2 || !pairedRows.length) return { obs, ciLow: obs, ciHigh: obs, pTwo: 1, n: pairedRows.length, days: days.length };
  const rng = mulberry32(seed), boot = [];
  for (let b = 0; b < B; b++) {
    let s = 0, c = 0;
    for (let k = 0; k < days.length; k++) { const arr = byDay.get(days[Math.floor(rng() * days.length)]); for (const v of arr) { s += v; c++; } }
    if (c > 0) boot.push(s / c);
  }
  boot.sort((a, b) => a - b);
  return { obs, ciLow: quantileSorted(boot, 0.025), ciHigh: quantileSorted(boot, 0.975), pTwo: Math.min(1, 2 * Math.min(boot.filter(x => x >= 0).length / Math.max(1, boot.length), boot.filter(x => x <= 0).length / Math.max(1, boot.length))), n: pairedRows.length, days: days.length };
}
function holmAdjust(pVals) {
  const idx = pVals.map((p, i) => ({ p, i })).sort((a, b) => a.p - b.p);
  const out = new Array(pVals.length);
  let maxSoFar = 0;
  for (let r = 0; r < idx.length; r++) { maxSoFar = Math.max(maxSoFar, Math.min(1, idx[r].p * (idx.length - r))); out[idx[r].i] = maxSoFar; }
  return out;
}
function fitRidge(X, y, lambda = 15.0) {
  const n = X.length, p = X[0].length, A = Array.from({ length: p }, () => new Float64Array(p)), b = new Float64Array(p);
  for (let i = 0; i < n; i++) { const xi = X[i], yi = y[i]; for (let j = 0; j < p; j++) { b[j] += xi[j] * yi; for (let k = j; k < p; k++) A[j][k] += xi[j] * xi[k]; } }
  for (let j = 0; j < p; j++) { for (let k = 0; k < j; k++) A[j][k] = A[k][j]; if (j > 0) A[j][j] += lambda; }
  for (let i = 0; i < p; i++) {
    let piv = i; for (let r = i + 1; r < p; r++) if (Math.abs(A[r][i]) > Math.abs(A[piv][i])) piv = r;
    if (piv !== i) { [A[i], A[piv]] = [A[piv], A[i]]; [b[i], b[piv]] = [b[piv], b[i]]; }
    const diag = Math.abs(A[i][i]) < 1e-12 ? 1e-12 : A[i][i];
    for (let r = i + 1; r < p; r++) { const f = A[r][i] / diag; b[r] -= f * b[i]; for (let k = i; k < p; k++) A[r][k] -= f * A[i][k]; }
  }
  const w = new Float64Array(p);
  for (let i = p - 1; i >= 0; i--) { let s = b[i]; for (let k = i + 1; k < p; k++) s -= A[i][k] * w[k]; w[i] = s / (Math.abs(A[i][i]) < 1e-12 ? 1e-12 : A[i][i]); }
  return w;
}
function predictDot(w, x) { let s = 0; for (let i = 0; i < w.length; i++) s += w[i] * x[i]; return s; }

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
      let vx1_p33 = null, vx1_p67 = null, sp_p33 = null, sp_p67 = null;
      if (winSp.length >= 60) {
        const s1 = [...winVx1].sort((a, c) => a - c), s2 = [...winSp].sort((a, c) => a - c);
        vx1_p33 = quantileSorted(s1, 0.33); vx1_p67 = quantileSorted(s1, 0.67);
        sp_p33 = quantileSorted(s2, 0.33); sp_p67 = quantileSorted(s2, 0.67);
      }
      this.samplePts.push({ utcMs: b.utcMs, vx1_p33, vx1_p67, sp_p33, sp_p67 });
      winVx1.push(b.vx1); winSp.push(b.spread);
      if (winVx1.length > 5760) { winVx1.shift(); winSp.shift(); }
    }
  }
  _findLatestBefore(arr, targetUtcMs) {
    let lo = 0, hi = arr.length - 1, ans = -1;
    while (lo <= hi) { const mid = (lo + hi) >> 1; if (arr[mid].utcMs < targetUtcMs) { ans = mid; lo = mid + 1; } else hi = mid - 1; }
    return ans;
  }
  getAtUtc(targetUtcMs, maxStaleMin = 120) {
    const idx = this._findLatestBefore(this.bars, targetUtcMs);
    if (idx < 0) return null;
    const b = this.bars[idx];
    if ((targetUtcMs - b.utcMs) > maxStaleMin * 60000) return null;
    const qIdx = this._findLatestBefore(this.samplePts, targetUtcMs);
    const q = qIdx >= 0 ? this.samplePts[qIdx] : null;
    return { ...b, vx1_p33: q?.vx1_p33 ?? null, vx1_p67: q?.vx1_p67 ?? null, sp_p33: q?.sp_p33 ?? null, sp_p67: q?.sp_p67 ?? null };
  }
}

function baseFamilyOf(st) {
  return st.replace(/_(LONG|SHORT)(_OVERNIGHT)?$/, '').replace(/_TRAIL$/, '');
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
    return { tsStr, utcMs, o: r.o, h: r.h, l: r.l, c: r.c, vol: r.bv + r.av, delta: r.av - r.bv };
  });
  const n = bars.length;
  const atr15 = new Float64Array(n);
  let atrSum = 0;
  for (let i = 0; i < n; i++) {
    const prevC = i > 0 ? bars[i - 1].c : bars[i].o;
    atrSum += Math.max(bars[i].h - bars[i].l, Math.abs(bars[i].h - prevC), Math.abs(bars[i].l - prevC));
    if (i >= 16) {
      const pPrevC = bars[i - 16].c;
      atrSum -= Math.max(bars[i - 15].h - bars[i - 15].l, Math.abs(bars[i - 15].h - pPrevC), Math.abs(bars[i - 15].l - pPrevC));
    }
    atr15[i] = i >= 15 ? atrSum / 15 : 0;
  }

  function intervalFeatures(iStart, iEnd, idxAtAnchor) {
    if (iStart < 1 || iEnd <= iStart || (bars[iEnd].utcMs - bars[iStart].utcMs) > 40 * 60000) return null;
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

  const trainPairs = [];
  for (let i = 30; i < n; i += 5) {
    const iStart = Math.max(1, i - 14);
    const x = intervalFeatures(iStart, i, iStart - 1);
    if (!x) continue;
    const endUtc = bars[i].utcMs + 60000, begUtc = bars[iStart - 1].utcMs + 60000;
    const vxBeg = vx.getAtUtc(begUtc, 30), vxEnd = vx.getAtUtc(endUtc, 30);
    if (!vxBeg || !vxEnd || vxBeg.c1 !== vxEnd.c1 || vxBeg.c2 !== vxEnd.c2) continue;
    const dvx1 = vxEnd.vx1 - vxBeg.vx1, dSpread = vxEnd.spread - vxBeg.spread;
    if (Math.abs(dvx1) > 10 || Math.abs(dSpread) > 5) continue;
    trainPairs.push({ endUtc, x, dvx1, dSpread });
  }

  const weightHistory = [];
  let trainPtr = 0;
  for (let pIdx = 0; pIdx < trainPairs.length; pIdx++) {
    const cp = trainPairs[pIdx];
    const cutoffUtc = cp.endUtc - 15 * 60000;
    while (trainPtr < pIdx && trainPairs[trainPtr].endUtc <= cutoffUtc) trainPtr++;
    const slice = trainPairs.slice(Math.max(0, trainPtr - 500), trainPtr);
    if (slice.length >= 150) {
      weightHistory.push({
        utcMs: cp.endUtc,
        wVx1: fitRidge(slice.map(s => s.x), slice.map(s => s.dvx1), 15.0),
        wSp: fitRidge(slice.map(s => s.x), slice.map(s => s.dSpread), 15.0),
      });
    }
  }

  function findBarIdxBefore(utcMs) {
    let lo = 0, hi = n - 1, ans = -1;
    while (lo <= hi) { const mid = (lo + hi) >> 1; if (bars[mid].utcMs < utcMs) { ans = mid; lo = mid + 1; } else hi = mid - 1; }
    return ans;
  }
  function getWeightsAt(utcMs) {
    let lo = 0, hi = weightHistory.length - 1, ans = -1;
    while (lo <= hi) { const mid = (lo + hi) >> 1; if (weightHistory[mid].utcMs <= utcMs) { ans = mid; lo = mid + 1; } else hi = mid - 1; }
    return ans >= 0 ? weightHistory[ans] : null;
  }
  function getEntryStates(tsStr) {
    const floorMin = Math.floor(etStrToUtcMs(tsStr) / 60000) * 60000;
    const vxAnc = vx.getAtUtc(floorMin - 15 * 60000, 120);
    if (!vxAnc || vxAnc.sp_p33 == null || vxAnc.vx1_p33 == null) return null;
    const iEnd = findBarIdxBefore(floorMin), w = getWeightsAt(floorMin);
    let vx1Now = vxAnc.vx1, spNow = vxAnc.spread;
    if (iEnd >= 15 && w) {
      const iStart = Math.max(1, iEnd - 14), x = intervalFeatures(iStart, iEnd, iStart - 1);
      if (x) { vx1Now = vxAnc.vx1 + predictDot(w.wVx1, x); spNow = vxAnc.spread + predictDot(w.wSp, x); }
    }
    return {
      delStress: vxAnc.spread <= vxAnc.sp_p33,
      delSteep: vxAnc.spread >= vxAnc.sp_p67,
      delVx1Low: vxAnc.vx1 <= vxAnc.vx1_p33,
      nowStress: spNow <= vxAnc.sp_p33,
      nowSteep: spNow >= vxAnc.sp_p67,
      nowVx1Low: vx1Now <= vxAnc.vx1_p33,
    };
  }

  const { rows } = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, setup_type, is_rth, actual_pnl::float AS pnl
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER} AND trade_date >= $1::date AND trade_date < $2::date
      AND is_cluster_primary = true AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL
    ORDER BY fired_at ASC
  `, [EVAL_START_DATE, END_EXCLUSIVE_DATE]);

  const enriched = [];
  for (const r of rows) {
    const st = getEntryStates(r.fired_at);
    if (!st) continue;
    enriched.push({
      date: r.trade_date, setup_type: r.setup_type, family: baseFamilyOf(r.setup_type),
      kind: setupKind(r.setup_type), bet_class: getBetClass(r.setup_type), is_rth: r.is_rth, val: r.pnl, ...st,
    });
  }

  function evalClass(sub, mode, seed) {
    const byDay = new Map();
    let delN = 0, delSum = 0, nowN = 0, nowSum = 0, changed = 0;
    for (const r of sub) {
      const dOn = mode === 'steep' ? r.delSteep : mode === 'stress' ? r.delStress : r.delVx1Low;
      const nOn = mode === 'steep' ? r.nowSteep : mode === 'stress' ? r.nowStress : r.nowVx1Low;
      if (dOn !== nOn) changed++;
      if (!byDay.has(r.date)) byDay.set(r.date, { del: 0, now: 0 });
      if (dOn) { delN++; delSum += r.val; byDay.get(r.date).del += r.val; }
      if (nOn) { nowN++; nowSum += r.val; byDay.get(r.date).now += r.val; }
    }
    const paired = [...byDay.entries()].map(([date, o]) => ({ date, diff: o.now - o.del }));
    const nowSpreadDiff = mode === 'vx1low' ? null : dayBlockedDiffBootstrap(
      sub.filter(r => r.nowSteep).map(r => ({ date: r.date, val: r.val })),
      sub.filter(r => r.nowStress).map(r => ({ date: r.date, val: r.val })),
      3000, seed + 100
    );
    const delSpreadDiff = mode === 'vx1low' ? null : dayBlockedDiffBootstrap(
      sub.filter(r => r.delSteep).map(r => ({ date: r.date, val: r.val })),
      sub.filter(r => r.delStress).map(r => ({ date: r.date, val: r.val })),
      3000, seed + 200
    );
    return {
      totalN: sub.length,
      days: new Set(sub.map(r => r.date)).size,
      changedDecisions: changed,
      delayedN: delN, delayedMean: delN ? delSum / delN : 0, delayedTotal: Math.round(delSum * 100) / 100,
      nowcastN: nowN, nowcastMean: nowN ? nowSum / nowN : 0, nowcastTotal: Math.round(nowSum * 100) / 100,
      pairedDailyDiff: dayBlockedPairedBootstrap(paired, 3000, seed),
      delSpreadDiff,
      nowSpreadDiff,
    };
  }

  const a1 = evalClass(enriched.filter(r => r.kind === 'LEVEL' && r.is_rth), 'steep', 20261201);
  const a2 = evalClass(enriched.filter(r => r.bet_class === 'GLOBEX_LEVEL'), 'stress', 20261202);
  const a3 = evalClass(enriched.filter(r => r.kind === 'MARKET_MECHANICS' && !r.setup_type.startsWith('AMT_TELL_') && !r.setup_type.startsWith('VACUUM_EXP_')), 'stress', 20261203);
  const a4 = evalClass(enriched.filter(r => r.kind === 'STRUCTURE'), 'steep', 20261204);
  const a5 = evalClass(enriched, 'vx1low', 20261205);
  const holmP = holmAdjust([a1.pairedDailyDiff.pTwo, a2.pairedDailyDiff.pTwo, a3.pairedDailyDiff.pTwo, a4.pairedDailyDiff.pTwo, a5.pairedDailyDiff.pTwo]);

  // All families with N >= 40 and days >= 15
  const byFam = new Map();
  for (const r of enriched) {
    if (!byFam.has(r.family)) byFam.set(r.family, []);
    byFam.get(r.family).push(r);
  }
  const famTable = [];
  for (const [fam, sub] of byFam.entries()) {
    const days = new Set(sub.map(r => r.date)).size;
    if (sub.length < 40 || days < 15) continue;
    const delDiff = dayBlockedDiffBootstrap(
      sub.filter(r => r.delSteep).map(r => ({ date: r.date, val: r.val })),
      sub.filter(r => r.delStress).map(r => ({ date: r.date, val: r.val })),
      1500, 20261210
    );
    const nowDiff = dayBlockedDiffBootstrap(
      sub.filter(r => r.nowSteep).map(r => ({ date: r.date, val: r.val })),
      sub.filter(r => r.nowStress).map(r => ({ date: r.date, val: r.val })),
      1500, 20261211
    );
    famTable.push({
      family: fam, n: sub.length, days,
      overallMean: Math.round(mean(sub.map(r => r.val)) * 100) / 100,
      delSteepMean: Math.round(delDiff.mA * 100) / 100,
      delStressMean: Math.round(delDiff.mB * 100) / 100,
      delP: Math.round(delDiff.pTwo * 1000) / 1000,
      nowSteepMean: Math.round(nowDiff.mA * 100) / 100,
      nowStressMean: Math.round(nowDiff.mB * 100) / 100,
      nowP: Math.round(nowDiff.pTwo * 1000) / 1000,
      absGainByNowcast: Math.round((Math.abs(nowDiff.obs) - Math.abs(delDiff.obs)) * 100) / 100,
    });
  }
  famTable.sort((a, b) => Math.min(a.delP, a.nowP) - Math.min(b.delP, b.nowP));

  const out = {
    meta: { prereg: PREREG, family: FAMILY, window: WINDOW, totalN: enriched.length, totalFamCount: famTable.length },
    countedClasses: {
      A1_levelRth_steep: { ...a1, holmP: holmP[0] },
      A2_globexLevel_stress: { ...a2, holmP: holmP[1] },
      A3_mktMech_stress: { ...a3, holmP: holmP[2] },
      A4_structure_steep: { ...a4, holmP: holmP[3] },
      A5_allPrimary_vx1Low: { ...a5, holmP: holmP[4] },
    },
    allFamilies: famTable,
  };

  fs.writeFileSync('scratch/vx_nowcast_all_setups_20261119.json', JSON.stringify(out, null, 2));
  console.log('ALL SETUPS SUMMARY:', JSON.stringify(out.countedClasses, null, 2));
  console.log(`FAMILIES TESTED (${famTable.length}):`, JSON.stringify(famTable.slice(0, 15), null, 2));

  await logLook({
    family: FAMILY, dataWindow: WINDOW, kind: 'FORWARD', tests: 5,
    label: '15m VX Nowcast Entry Bridge Across ALL Setup Classes and Families A1-A5',
    script: 'scripts/backtest_vx_nowcast_all_setups_20261119.mjs',
    prereg: PREREG, claimSlug: FAMILY,
    outcome: `N=${enriched.length}, fams=${famTable.length}, minHolmP=${Math.min(...holmP).toFixed(3)}`,
    ref: `vx_nowcast_all_${Date.now()}`,
  });

  const passed = holmP.some(p => p < 0.10);
  await recordClaim({
    slug: FAMILY,
    claimText: `15m VX Nowcast Entry Bridge across ALL ${enriched.length} setups (${famTable.length} families): A1 LevelRTH=$${a1.pairedDailyDiff.obs.toFixed(2)}/d (Holm=${holmP[0].toFixed(3)}), A2 GBX=$${a2.pairedDailyDiff.obs.toFixed(2)}/d (Holm=${holmP[1].toFixed(3)}), A3 MktMech=$${a3.pairedDailyDiff.obs.toFixed(2)}/d (Holm=${holmP[2].toFixed(3)}), A4 Struct=$${a4.pairedDailyDiff.obs.toFixed(2)}/d (Holm=${holmP[3].toFixed(3)}), A5 All=$${a5.pairedDailyDiff.obs.toFixed(2)}/d (Holm=${holmP[4].toFixed(3)}).`,
    sourceFile: PREREG,
    sampleSize: enriched.length,
    rigorStatus: passed ? 'nowcast_bridge_passed_class_check' : 'not_shown',
    status: passed ? 'PROVISIONAL' : 'NOT_SHOWN',
    extra: out.countedClasses,
  });

  process.exit(0);
}
run().catch(e => { console.error(e); process.exit(1); });
