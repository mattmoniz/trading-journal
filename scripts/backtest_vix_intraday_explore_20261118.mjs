import fs from 'fs';
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';

const PREREG = 'docs/VIX_INTRADAY_EXPLORE_PREREG_20261118.md';
const FAMILY = 'vix_intraday_runner_var_20261118';
const WINDOW = '2025-02-14..2025-05-16';
const SCID_PATH = '/mnt/c/SierraChart/Data/VIX_CGI.scid';
const SCORE_START_DATE = '2025-02-28';
const END_EXCLUSIVE_DATE = '2025-05-17'; // hard hr-023 boundary

function isUsDst2025(utcMs) {
  // 2025 US DST: starts 2025-03-09 07:00 UTC (02:00 EST -> 03:00 EDT), ends 2025-11-02 06:00 UTC
  return utcMs >= Date.UTC(2025, 2, 9, 7, 0, 0) && utcMs < Date.UTC(2025, 10, 2, 6, 0, 0);
}

function utcMsToEtParts(utcMs) {
  const offsetMs = (isUsDst2025(utcMs) ? -4 : -5) * 3600000;
  const d = new Date(utcMs + offsetMs);
  const y = d.getUTCFullYear();
  const m = String(d.getUTCMonth() + 1).padStart(2, '0');
  const day = String(d.getUTCDate()).padStart(2, '0');
  const hh = String(d.getUTCHours()).padStart(2, '0');
  const mm = String(d.getUTCMinutes()).padStart(2, '0');
  const dateStr = `${y}-${m}-${day}`;
  const hm = `${hh}:${mm}`;
  const minOfDay = d.getUTCHours() * 60 + d.getUTCMinutes();
  return { dateStr, hm, minOfDay, tsStr: `${dateStr} ${hm}:00` };
}

function loadVixMinuteMap() {
  const buf = fs.readFileSync(SCID_PATH);
  const headerSize = 56, recSize = 40;
  const nRecs = Math.floor((buf.length - headerSize) / recSize);
  const scEpochMs = Date.UTC(1899, 11, 30);
  const cutoffUtcMs = Date.UTC(2025, 4, 17, 5, 0, 0); // past 2025-05-17 00:00 EDT
  const minMap = new Map(); // tsStr (YYYY-MM-DD HH:MM:00 ET) -> last VIX close in that minute

  for (let i = 0; i < nRecs; i++) {
    const off = headerSize + i * recSize;
    const us = Number(buf.readBigInt64LE(off));
    const utcMs = scEpochMs + us / 1000;
    if (utcMs >= cutoffUtcMs) break; // hr-023: never read past 2025-05-16 ET
    const vix = buf.readFloatLE(off + 20);
    if (!Number.isFinite(vix) || vix <= 0) continue;
    const { dateStr, tsStr } = utcMsToEtParts(utcMs);
    if (dateStr < '2025-02-14' || dateStr >= END_EXCLUSIVE_DATE) continue;
    minMap.set(tsStr, vix);
  }
  return minMap;
}

function percentile(sortedArr, p) {
  if (!sortedArr.length) return null;
  const idx = Math.min(sortedArr.length - 1, Math.max(0, Math.floor(p * (sortedArr.length - 1))));
  return sortedArr[idx];
}

function mean(arr) { return arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : 0; }
function stddev(arr) {
  if (arr.length < 2) return 1;
  const m = mean(arr);
  const v = arr.reduce((s, x) => s + (x - m) ** 2, 0) / (arr.length - 1);
  return Math.sqrt(Math.max(v, 1e-9));
}

// Deterministic seeded PRNG for reproducible day-blocked bootstrap
function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function dayBlockedDiffBootstrap(groupA, groupB, B = 3000, seed = 20261118) {
  // groupA / groupB: arrays of { date, val }
  const byDayA = new Map(), byDayB = new Map();
  const allDaysSet = new Set();
  for (const r of groupA) { allDaysSet.add(r.date); if (!byDayA.has(r.date)) byDayA.set(r.date, []); byDayA.get(r.date).push(r.val); }
  for (const r of groupB) { allDaysSet.add(r.date); if (!byDayB.has(r.date)) byDayB.set(r.date, []); byDayB.get(r.date).push(r.val); }
  const days = [...allDaysSet].sort();
  if (days.length < 8) return { nA: groupA.length, nB: groupB.length, days: days.length, obs: 0, ci: [0, 0], p: 1 };

  const sumA = new Map(), cntA = new Map(), sumB = new Map(), cntB = new Map();
  for (const d of days) {
    const a = byDayA.get(d) || [], b = byDayB.get(d) || [];
    sumA.set(d, a.reduce((x, y) => x + y, 0)); cntA.set(d, a.length);
    sumB.set(d, b.reduce((x, y) => x + y, 0)); cntB.set(d, b.length);
  }
  const obs = mean(groupA.map(x => x.val)) - mean(groupB.map(x => x.val));
  const rand = mulberry32(seed);
  const diffs = [];
  for (let b = 0; b < B; b++) {
    let sA = 0, cA = 0, sB = 0, cB = 0;
    for (let k = 0; k < days.length; k++) {
      const d = days[Math.floor(rand() * days.length)];
      sA += sumA.get(d); cA += cntA.get(d);
      sB += sumB.get(d); cB += cntB.get(d);
    }
    if (cA > 0 && cB > 0) diffs.push(sA / cA - sB / cB);
  }
  diffs.sort((x, y) => x - y);
  const ci = [diffs[Math.floor(0.025 * diffs.length)], diffs[Math.floor(0.975 * diffs.length)]];
  const ge0 = diffs.filter(x => x >= 0).length;
  const le0 = diffs.filter(x => x <= 0).length;
  const p = (2 * Math.min(ge0, le0) + 1) / (diffs.length + 1);
  return { nA: groupA.length, nB: groupB.length, days: days.length, obs, ci, p: Math.min(1, p) };
}

function dayBlockedPairedBootstrap(items, B = 3000, seed = 20261119) {
  // items: array of { date, val }
  const byDay = new Map();
  for (const r of items) { if (!byDay.has(r.date)) byDay.set(r.date, []); byDay.get(r.date).push(r.val); }
  const days = [...byDay.keys()].sort();
  if (days.length < 8) return { n: items.length, days: days.length, obs: 0, ci: [0, 0], p: 1 };
  const sums = new Map(), cnts = new Map();
  for (const d of days) { const a = byDay.get(d); sums.set(d, a.reduce((x, y) => x + y, 0)); cnts.set(d, a.length); }
  const obs = mean(items.map(x => x.val));
  const rand = mulberry32(seed);
  const boots = [];
  for (let b = 0; b < B; b++) {
    let s = 0, c = 0;
    for (let k = 0; k < days.length; k++) {
      const d = days[Math.floor(rand() * days.length)];
      s += sums.get(d); c += cnts.get(d);
    }
    if (c > 0) boots.push(s / c);
  }
  boots.sort((x, y) => x - y);
  const ci = [boots[Math.floor(0.025 * boots.length)], boots[Math.floor(0.975 * boots.length)]];
  const ge0 = boots.filter(x => x >= 0).length;
  const le0 = boots.filter(x => x <= 0).length;
  const p = (2 * Math.min(ge0, le0) + 1) / (boots.length + 1);
  return { n: items.length, days: days.length, obs, ci, p: Math.min(1, p) };
}

await logLook({
  family: FAMILY,
  dataWindow: WINDOW,
  kind: 'EXPLORE',
  tests: 4,
  label: 'Intraday VIX_CGI.scid + NQ 1-min causality replay (T1-T4, 2025-02-28..2025-05-16)',
  script: 'scripts/backtest_vix_intraday_explore_20261118.mjs',
  prereg: PREREG,
  claimSlug: FAMILY,
  ref: `${FAMILY}_run_v1`,
});

const vixMap = loadVixMinuteMap();
const nqQ = await query(`
  SELECT TO_CHAR(ts, 'YYYY-MM-DD HH24:MI:SS') AS ts_str,
         ts::date::text AS d,
         (EXTRACT(HOUR FROM ts)::int * 60 + EXTRACT(MINUTE FROM ts)::int) AS m,
         open::float, high::float, low::float, close::float
  FROM price_bars_primary
  WHERE symbol = 'NQ' AND ts >= '2025-01-15 00:00:00' AND ts < '2025-05-17 00:00:00'
  ORDER BY ts
`);
const bars = nqQ.rows;
console.log(`Loaded NQ bars: ${bars.length} | VIX 1-min entries: ${vixMap.size}`);

// Index bars by date and build rolling causal series
const nqIndices = new Map();
for (let i = 0; i < bars.length; i++) {
  bars[i].vix = vixMap.get(bars[i].ts_str) ?? null;
  if (i > 0) {
    const tr = Math.max(
      bars[i].high - bars[i].low,
      Math.abs(bars[i].high - bars[i - 1].close),
      Math.abs(bars[i].low - bars[i - 1].close)
    );
    bars[i].tr = tr;
  } else {
    bars[i].tr = bars[i].high - bars[i].low;
  }
  bars[i].atr15 = i >= 14 ? mean(bars.slice(i - 14, i + 1).map(b => b.tr)) : bars[i].tr;
  bars[i].roc10 = (i >= 10 && bars[i].d === bars[i - 10].d) ? (bars[i].close - bars[i - 10].close) : null;
  if (!nqIndices.has(bars[i].ts_str)) nqIndices.set(bars[i].ts_str, i);
}

// Track VIX within same RTH day for 15-min dVIX
const rthVixHistory = [];   // prior RTH completed VIX values (< bar i)
const rthAtrHistory = [];   // prior RTH ATR15 values (< bar i)
const rthAbsRoc10 = [];     // trailing RTH |ROC10|
const rthDvix15Hist = [];   // trailing RTH 15-min dVIX
const rthSpreadHist = [];   // trailing RTH (vix_z - atr_z)
const rthDailyVix = new Map();

let curDay = null;
let dayVixByMin = new Map();

const t1High = [], t1Low = [];
const trades = []; // T2, T3, T4 events
let lastCheckpointMin = -999;
let busyUntilIdx = -1;

for (let i = 15; i < bars.length - 95; i++) {
  const b = bars[i];
  if (b.d !== curDay) {
    if (curDay && dayVixByMin.size > 0) {
      const vals = [...dayVixByMin.values()];
      rthDailyVix.set(curDay, mean(vals));
    }
    curDay = b.d;
    dayVixByMin = new Map();
    lastCheckpointMin = -999;
  }

  const isRth = b.m >= 570 && b.m <= 955; // 09:30..15:55 ET
  if (!isRth) continue;

  // Record current bar's causal completed stats into trailing buffers AFTER scoring bar i,
  // OR compute bar i features strictly from COMPLETED bar i (entry is NEXT bar i+1 open!)
  if (b.vix != null) dayVixByMin.set(b.m, b.vix);
  const vix15Ago = dayVixByMin.get(b.m - 15) ?? dayVixByMin.get(b.m - 14) ?? dayVixByMin.get(b.m - 16) ?? null;
  const dvix15 = (b.vix != null && vix15Ago != null) ? (b.vix - vix15Ago) : null;

  // Compute causal rolling stats BEFORE updating history buffers with bar i
  let rocP95 = null, dvixP33 = null, dvixP67 = null, spreadP33 = null, spreadP67 = null;
  let vixZ = null, atrZ = null, ivRvSpread = null, vixMed = null;

  if (rthAbsRoc10.length >= 300) {
    const s = rthAbsRoc10.slice(-1500).sort((x, y) => x - y);
    rocP95 = percentile(s, 0.95);
  }
  if (rthAtrHistory.length >= 300 && rthVixHistory.length >= 300 && b.vix != null) {
    const winA = rthAtrHistory.slice(-2000);
    const winV = rthVixHistory.slice(-2000);
    atrZ = (b.atr15 - mean(winA)) / stddev(winA);
    vixZ = (b.vix - mean(winV)) / stddev(winV);
    ivRvSpread = vixZ - atrZ;
    vixMed = percentile([...winV].sort((x, y) => x - y), 0.50);
  }
  if (rthDvix15Hist.length >= 200) {
    const s = rthDvix15Hist.slice(-1500).sort((x, y) => x - y);
    dvixP33 = percentile(s, 0.33);
    dvixP67 = percentile(s, 0.67);
  }
  if (rthSpreadHist.length >= 200) {
    const s = rthSpreadHist.slice(-1500).sort((x, y) => x - y);
    spreadP33 = percentile(s, 0.33);
    spreadP67 = percentile(s, 0.67);
  }

  // Score ONLY in clean evaluation period >= SCORE_START_DATE and strictly after 09:35 dead zone (b.m >= 575)
  if (b.d >= SCORE_START_DATE && b.m >= 575 && b.m <= 900 && bars[i + 1]?.d === b.d) {
    // T1: Sampled every 15 min
    if (b.m - lastCheckpointMin >= 15 && ivRvSpread != null && spreadP33 != null && spreadP67 != null) {
      let hi = -Infinity, lo = Infinity, ok = true;
      for (let k = 1; k <= 30; k++) {
        if (bars[i + k].d !== b.d) { ok = false; break; }
        if (bars[i + k].high > hi) hi = bars[i + k].high;
        if (bars[i + k].low < lo) lo = bars[i + k].low;
      }
      if (ok && b.atr15 > 0) {
        const fwdNormRange = (hi - lo) / b.atr15;
        if (ivRvSpread >= spreadP67) t1High.push({ date: b.d, val: fwdNormRange });
        else if (ivRvSpread <= spreadP33) t1Low.push({ date: b.d, val: fwdNormRange });
        lastCheckpointMin = b.m;
      }
    }

    // T2, T3, T4: Non-overlapping RTH extreme impulse |ROC10| >= P95 (1 open position at a time)
    if (i > busyUntilIdx && b.roc10 != null && rocP95 != null && Math.abs(b.roc10) >= rocP95 && b.vix != null && dvix15 != null && dvixP33 != null && dvixP67 != null) {
      const dir = b.roc10 > 0 ? 1 : -1;
      const entryIdx = i + 1;
      const entryPx = bars[entryIdx].open;
      const stopPts = Math.max(5, 2.5 * b.atr15);
      const vixMedSafe = vixMed || b.vix;
      const atrMedSafe = percentile(rthAtrHistory.slice(-1500).sort((x, y) => x - y), 0.50) || b.atr15;
      const atrRatio = b.atr15 / Math.max(0.5, atrMedSafe);
      const vixRatio = b.vix / Math.max(5, vixMedSafe);

      // Simulate Arm A (30-bar fixed hold), Arm B (hold to 90 bars w/ trail if VIX expanding >= P67), AND T3 Fade
      let armAExitIdx = null, armAPts = null, armAMfe = 0, armAMae = 0;
      let armAStopped = false, bar30OpenPts = null, bar30Dvix = null, bar30DvixP67 = dvixP67;

      // First run up to bar 30 for Arm A & bar-30 status
      const barWalk = [];
      let peakFavor = 0;
      let stoppedA = false;
      for (let k = 0; k <= 90; k++) {
        const j = entryIdx + k;
        if (j >= bars.length || bars[j].d !== b.d || bars[j].m >= 955) break;
        const jb = bars[j];
        const favor = dir * ((dir === 1 ? jb.high : jb.low) - entryPx);
        const adverse = dir * (entryPx - (dir === 1 ? jb.low : jb.high));
        if (k <= 30) {
          armAMfe = Math.max(armAMfe, favor);
          armAMae = Math.max(armAMae, adverse);
        }
        peakFavor = Math.max(peakFavor, favor);
        if (!stoppedA && adverse >= stopPts) {
          stoppedA = true;
          armAPts = -stopPts - 1.0; // -$2 comm
          armAExitIdx = j;
        }
        barWalk.push({ k, j, jb, favor, adverse, peakFavor, closePts: dir * (jb.close - entryPx) });
        if (k === 30 && !stoppedA) {
          bar30OpenPts = dir * (jb.close - entryPx);
          const vNow = vixMap.get(jb.ts_str) ?? null;
          const v15 = dayVixByMin.get(jb.m) ?? null; // causal completed up to k<=30? use entry bar dvix15 to keep strictly entry-known + bar30 known
          bar30Dvix = vNow != null && dayVixByMin.get(b.m) != null ? (vNow - dayVixByMin.get(b.m)) : dvix15;
          if (bar30OpenPts != null) {
            armAPts = bar30OpenPts - 1.0;
            armAExitIdx = j;
          }
        }
      }
      if (armAPts == null && barWalk.length) {
        const lastW = barWalk[barWalk.length - 1];
        armAPts = lastW.closePts - 1.0;
        armAExitIdx = lastW.j;
      }

      // Arm B: if Arm A wasn't stopped by bar 30 AND bar30OpenPts > 0 AND VIX is expanding (dvix15 >= dvixP67 or bar30Dvix > 0)
      let armBPts = armAPts;
      let armBExitIdx = armAExitIdx;
      let extended = false;
      if (!stoppedA && bar30OpenPts != null && bar30OpenPts > 0 && dvix15 >= dvixP67) {
        extended = true;
        // Trail behind peak at max(entryPx, peak - 1.5 * ATR15) from bar 31..90 (or EOD 15:55)
        let peakAfter = barWalk.find(w => w.k === 30)?.peakFavor ?? bar30OpenPts;
        let exitedB = false;
        for (const w of barWalk) {
          if (w.k <= 30) continue;
          const trailFloorPts = Math.max(0, peakAfter - 1.5 * b.atr15);
          const worstBarPts = dir * ((dir === 1 ? w.jb.low : w.jb.high) - entryPx);
          if (worstBarPts <= trailFloorPts) {
            armBPts = trailFloorPts - 1.0;
            armBExitIdx = w.j;
            exitedB = true;
            break;
          }
          peakAfter = Math.max(peakAfter, w.favor);
        }
        if (!exitedB && barWalk.length) {
          const lastW = barWalk[barWalk.length - 1];
          armBPts = lastW.closePts - 1.0;
          armBExitIdx = lastW.j;
        }
      }

      // T3: Counter-trend FADE trade (-dir) held 30 bars / symmetric stop
      let fadePts = null;
      for (const w of barWalk) {
        if (w.k > 30) break;
        const fadeAdverse = -dir * (entryPx - (dir === 1 ? w.jb.high : w.jb.low));
        if (fadeAdverse >= stopPts) { fadePts = -stopPts - 1.0; break; }
        if (w.k === 30 || w === barWalk[Math.min(barWalk.length - 1, 30)]) {
          fadePts = (-dir * (w.jb.close - entryPx)) - 1.0;
        }
      }
      if (fadePts == null && barWalk.length) {
        const last30 = barWalk[Math.min(barWalk.length - 1, 30)];
        fadePts = (-dir * (last30.jb.close - entryPx)) - 1.0;
      }

      if (armAPts != null) {
        trades.push({
          d: b.d, ts: b.ts_str, dir, entryPx, stopPts, atrRatio, vixRatio,
          vixNow: b.vix, dvix15, dvixP33, dvixP67,
          armAPts, armBPts, deltaBA: armBPts - armAPts, extended,
          fadePts,
          maePts: armAMae, mfePts: armAMfe,
          ivExpanding: dvix15 >= dvixP67,
          ivCrushing: dvix15 <= dvixP33,
        });
        busyUntilIdx = armBExitIdx ?? (entryIdx + 30);
      }
    }
  }

  // Update causal trailing buffers AFTER evaluating bar i
  rthAtrHistory.push(b.atr15);
  if (b.vix != null) rthVixHistory.push(b.vix);
  if (b.roc10 != null) rthAbsRoc10.push(Math.abs(b.roc10));
  if (dvix15 != null) rthDvix15Hist.push(dvix15);
  if (ivRvSpread != null) rthSpreadHist.push(ivRvSpread);
}

// Compute Holm-Bonferroni adjusted p-values for T1, T2, T3
const resT1 = dayBlockedDiffBootstrap(t1High, t1Low, 3000, 101);
const resT2 = dayBlockedPairedBootstrap(trades.map(t => ({ date: t.d, val: t.deltaBA })), 3000, 102);
const t2ExtendedOnly = trades.filter(t => t.extended);
const resT2Sub = dayBlockedPairedBootstrap(t2ExtendedOnly.map(t => ({ date: t.d, val: t.deltaBA })), 3000, 103);
const fadeCrush = trades.filter(t => t.ivCrushing).map(t => ({ date: t.d, val: t.fadePts }));
const fadeExpand = trades.filter(t => t.ivExpanding).map(t => ({ date: t.d, val: t.fadePts }));
const resT3 = dayBlockedDiffBootstrap(fadeCrush, fadeExpand, 3000, 104);

// T4: Trailing $2,000 Drawdown Prop Simulator
function simulateProp(tradeList, useVixFloor) {
  let eq = 0, hwm = 0, maxTrailingDD = 0, breached = false, vetoes = 0, contractsTotal = 0, taken = 0;
  for (const t of tradeList) {
    const cushion = Math.max(0, eq - (hwm - 2000));
    const scaleRatio = useVixFloor ? Math.max(1, t.vixRatio / Math.max(0.5, t.atrRatio)) : 1;
    const contractVar = 2 * (t.stopPts * scaleRatio + 2.0) + 2.0; // MNQ $2/pt + slippage buffer + comm
    const riskBudget = cushion * 0.10;
    const rawK = Math.floor(riskBudget / contractVar);
    const k = Math.min(4, Math.max(0, rawK));
    if (k < 1) { vetoes++; continue; }
    taken++;
    contractsTotal += k;
    const mfeDollar = k * 2 * t.mfePts;
    const maeDollar = k * 2 * t.maePts;
    // Track intraday HWM ratchet cleanly at trade peak and drawdown
    const intraHwm = Math.max(hwm, eq + mfeDollar);
    const worstEq = eq - maeDollar;
    const ddFromHwm = intraHwm - worstEq;
    if (ddFromHwm > maxTrailingDD) maxTrailingDD = ddFromHwm;
    if (worstEq <= intraHwm - 2000) breached = true;
    eq += k * 2 * t.armAPts;
    if (eq > hwm) hwm = eq;
  }
  return {
    taken, vetoes, avgContracts: taken ? +(contractsTotal / taken).toFixed(2) : 0,
    netUsd: Math.round(eq), maxTrailingDD: Math.round(maxTrailingDD),
    calmar: maxTrailingDD > 0 ? +(eq / maxTrailingDD).toFixed(2) : null, breached,
  };
}

const simNoVix = simulateProp(trades, false);
const simVixFloor = simulateProp(trades, true);

// Holm adjustment across 3 confirmatory tests (T1, T2, T3; T4 is portfolio risk simulation)
const pList = [
  { key: 'T1', p: resT1.p },
  { key: 'T2', p: resT2.p },
  { key: 'T3', p: resT3.p },
].sort((a, b) => a.p - b.p);
const holmMap = {};
let prevH = 0;
pList.forEach((item, idx) => {
  const h = Math.min(1, Math.max(prevH, item.p * (pList.length - idx)));
  prevH = h;
  holmMap[item.key] = h;
});

console.log('\n=== T1: Intraday IV - RV Divergence -> Next-30m Realized Range / ATR15 ===');
console.log({
  highDivN: resT1.nA, lowDivN: resT1.nB, days: resT1.days,
  meanHigh: +mean(t1High.map(x => x.val)).toFixed(3),
  meanLow: +mean(t1Low.map(x => x.val)).toFixed(3),
  diff: +resT1.obs.toFixed(3), ci95: resT1.ci.map(x => +x.toFixed(3)),
  pRaw: +resT1.p.toFixed(4), pHolm: +holmMap.T1.toFixed(4),
});

console.log('\n=== T2: Hanging Onto Momentum Winners (Arm B VIX-Gated Runner vs Arm A 30-bar Exit) ===');
console.log({
  allImpulsesN: trades.length, extendedN: t2ExtendedOnly.length,
  days: resT2.days,
  armAMeanPts: +mean(trades.map(t => t.armAPts)).toFixed(2),
  armBMeanPts: +mean(trades.map(t => t.armBPts)).toFixed(2),
  deltaAllPts: +resT2.obs.toFixed(2), ci95All: resT2.ci.map(x => +x.toFixed(2)),
  pRaw: +resT2.p.toFixed(4), pHolm: +holmMap.T2.toFixed(4),
  extendedOnlyDeltaPts: +resT2Sub.obs.toFixed(2), extendedOnlyCi95: resT2Sub.ci.map(x => +x.toFixed(2)),
});

console.log('\n=== T3: Mean-Reversion Fade When dVIX Crushes (<=P33) vs Expands (>=P67) ===');
console.log({
  crushN: fadeCrush.length, expandN: fadeExpand.length, days: resT3.days,
  meanFadeCrushPts: +mean(fadeCrush.map(x => x.val)).toFixed(2),
  meanFadeExpandPts: +mean(fadeExpand.map(x => x.val)).toFixed(2),
  diffPts: +resT3.obs.toFixed(2), ci95: resT3.ci.map(x => +x.toFixed(2)),
  pRaw: +resT3.p.toFixed(4), pHolm: +holmMap.T3.toFixed(4),
});

console.log('\n=== T4: $2,000 Trailing Drawdown Prop Simulator (2025-02-28..2025-05-16 Mar-May Tariff Shock) ===');
console.table({
  'Sizer A (NQ ATR Only)': simNoVix,
  'Sizer B (+ Causal VIX Floor)': simVixFloor,
});

process.exit(0);
