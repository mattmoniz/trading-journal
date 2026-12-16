// Honest chronological train/test comparison of range-scaled gate & stop variants for OVERNIGHT_ORDERFLOW.
// Read-only DB query; touches nothing live.
// Train: 2025-11-20 .. 2026-07-31 (parameters selected strictly on TRAIN).
// Test:  2026-08-01 .. 2026-12-31 (judged once on held-out TEST).

import { query } from '../../server/db.js';
import { detectRotationLegs } from '../../server/services/rotationDetector.js';
import { dayBlockedBootstrapCI } from '../../server/services/rigorDiagnostics.js';

const WARMUP_START = '2025-10-01'; // strictly prior bars only to warm up causal ADR20 for Nov 2025
const CLEAN_DATA_START = '2025-11-20';
const TRAIN_END = '2026-07-31';
const TEST_START = '2026-08-01';
const EXIT_TIME = '14:30';
const DOLLAR_PER_PT = 2;
const COMMISSION = 2;
const MIN_LEGS = 6;
const MIN_TRAIN_N = 20;

function getNqRollWeekDates(year) {
  const excluded = new Set();
  for (const month of [2, 5, 8, 11]) {
    const d = new Date(year, month, 1);
    const thursdays = [], fridays = [];
    while (d.getMonth() === month) {
      if (d.getDay() === 4) thursdays.push(new Date(d));
      if (d.getDay() === 5) fridays.push(new Date(d));
      d.setDate(d.getDate() + 1);
    }
    const secondThursday = thursdays[1], thirdFriday = fridays[2];
    const mondayBefore = new Date(thirdFriday); mondayBefore.setDate(mondayBefore.getDate() - 4);
    const curr = new Date(secondThursday);
    while (curr <= mondayBefore) { excluded.add(curr.toISOString().slice(0, 10)); curr.setDate(curr.getDate() + 1); }
  }
  return excluded;
}
const excludedDates = new Set();
for (let y = 2024; y <= 2027; y++) getNqRollWeekDates(y).forEach((d) => excludedDates.add(d));

function minSince6pm(isoDate, timeStr, tDay) {
  const [hh, mm] = timeStr.split(':').map(Number);
  if (isoDate < tDay) return (hh - 18) * 60 + mm;
  return 360 + hh * 60 + mm;
}

async function loadSessions() {
  const res = await query(`
    SELECT ts AT TIME ZONE 'America/New_York' as ts_et, open, high, low, close, bid_volume, ask_volume
    FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1
    ORDER BY ts ASC
  `, [WARMUP_START]);

  const bars = res.rows.map((b, idx) => {
    const d = new Date(b.ts_et + 'Z');
    return {
      idx, ts: d, isoDate: d.toISOString().slice(0, 10), timeStr: d.toISOString().slice(11, 16),
      dayOfWeek: d.getUTCDay(), open: Number(b.open), high: Number(b.high), low: Number(b.low), close: Number(b.close),
      bid_volume: Number(b.bid_volume || 0), ask_volume: Number(b.ask_volume || 0),
    };
  });

  // Group into trading days (exact same logic as calibrate_overnight_orderflow_entry.mjs)
  const days = new Map();
  for (const bar of bars) {
    let tDay = bar.isoDate;
    if (bar.timeStr >= '18:00') {
      const nextD = new Date(bar.ts); nextD.setUTCDate(nextD.getUTCDate() + (bar.dayOfWeek === 5 ? 3 : 1)); tDay = nextD.toISOString().slice(0, 10);
    } else if (bar.dayOfWeek === 0) {
      const nextD = new Date(bar.ts); nextD.setUTCDate(nextD.getUTCDate() + 1); tDay = nextD.toISOString().slice(0, 10);
    } else if (bar.dayOfWeek === 6) {
      const nextD = new Date(bar.ts); nextD.setUTCDate(nextD.getUTCDate() + 2); tDay = nextD.toISOString().slice(0, 10);
    }
    if (!days.has(tDay)) days.set(tDay, { overnight: [], rth: [] });
    if (bar.timeStr >= '09:30' && bar.timeStr < '16:00') {
      if (tDay === bar.isoDate) days.get(tDay).rth.push(bar);
    } else {
      days.get(tDay).overnight.push(bar);
    }
  }

  // Causal RTH range and pre-midnight overnight range for every valid day
  const sortedTDays = [...days.keys()].sort();
  const rthHistory = []; // { tDay, range }
  const ovnHistory = []; // { tDay, range12am, legs65 }

  const sessions = [];
  for (const tDay of sortedTDays) {
    const data = days.get(tDay);
    const rth = data.rth, ov = data.overnight;
    if (rth.length < 300) continue;
    ov.sort((a, b) => a.ts - b.ts); rth.sort((a, b) => a.ts - b.ts);

    let rthHi = -1e9, rthLo = 1e9;
    for (const b of rth) { if (b.high > rthHi) rthHi = b.high; if (b.low < rthLo) rthLo = b.low; }
    const rthRange = rthHi - rthLo;

    // Strictly prior ADR20 (before this session)
    const priorRth = rthHistory.slice(-20);
    const adr20 = priorRth.length >= 15 ? priorRth.reduce((s, x) => s + x.range, 0) / priorRth.length : null;
    const priorOvn = ovnHistory.slice(-20);
    const ovnAdr20 = priorOvn.length >= 15 ? priorOvn.reduce((s, x) => s + x.range12am, 0) / priorOvn.length : null;
    const prior60Ovn = ovnHistory.slice(-60);

    const validOv = ov.filter((b) => (b.isoDate < tDay && b.timeStr >= '18:00') || (b.isoDate === tDay && b.timeStr < '09:30'));
    validOv.sort((a, b) => minSince6pm(a.isoDate, a.timeStr, tDay) - minSince6pm(b.isoDate, b.timeStr, tDay));
    const bars12am = validOv.filter((b) => minSince6pm(b.isoDate, b.timeStr, tDay) <= 360);

    let ov12Hi = -1e9, ov12Lo = 1e9;
    for (const b of bars12am) { if (b.high > ov12Hi) ov12Hi = b.high; if (b.low < ov12Lo) ov12Lo = b.low; }
    const range12am = bars12am.length ? (ov12Hi - ov12Lo) : 0;
    const legs65 = detectRotationLegs(bars12am, 65).length;

    // Update histories AFTER reading strictly prior values (zero lookahead)
    rthHistory.push({ tDay, range: rthRange });
    if (bars12am.length >= 30) ovnHistory.push({ tDay, range12am, legs65 });

    if (tDay < CLEAN_DATA_START || excludedDates.has(tDay)) continue;
    if (validOv.length < 100) continue;

    const bars9pm = validOv.filter((b) => minSince6pm(b.isoDate, b.timeStr, tDay) <= 180);
    const bars9to12 = validOv.filter((b) => { const m = minSince6pm(b.isoDate, b.timeStr, tDay); return m > 180 && m <= 360; });
    if (bars9pm.length < 5) continue;

    const shareOf = (arr) => {
      let a = 0, b = 0;
      for (const x of arr) { a += x.ask_volume; b += x.bid_volume; }
      return (a + b) > 0 ? a / (a + b) : 0.5;
    };
    const share9pm = shareOf(bars9pm);
    const share9to12 = shareOf(bars9to12);
    const share6to12 = shareOf(bars12am);

    const after12am = validOv.filter((b) => minSince6pm(b.isoDate, b.timeStr, tDay) >= 360);
    if (!after12am.length) continue;
    const entryBar = after12am[0];
    const entryPrice = entryBar.open;

    const exitMatch = rth.find((b) => b.timeStr >= EXIT_TIME);
    const exitIdx = exitMatch ? exitMatch.idx : rth[rth.length - 1].idx;
    const exitPrice = bars[exitIdx].close;

    let maeLong = 0, maeShort = 0, mfeLong = 0, mfeShort = 0;
    for (let p = entryBar.idx; p <= exitIdx; p++) {
      const b = bars[p];
      if (!b) continue;
      if (entryPrice - b.low > maeLong) maeLong = entryPrice - b.low;
      if (b.high - entryPrice > maeShort) maeShort = b.high - entryPrice;
      if (b.high - entryPrice > mfeLong) mfeLong = b.high - entryPrice;
      if (entryPrice - b.low > mfeShort) mfeShort = entryPrice - b.low;
    }

    // Trailing 60-night percentile of range12am and of (range12am / adr20)
    let range12Pct60 = null;
    if (prior60Ovn.length >= 20) {
      range12Pct60 = prior60Ovn.filter((x) => x.range12am < range12am).length / prior60Ovn.length;
    }

    sessions.push({
      tDay,
      month: tDay.slice(0, 7),
      adr20,
      ovnAdr20,
      range12am,
      range12Pct60,
      bars12am,
      legs65,
      share9pm,
      share9to12,
      share6to12,
      dir9pm: share9pm > 0.5 ? 1 : -1,
      dir9to12: share9to12 > 0.5 ? 1 : -1,
      dir6to12: share6to12 > 0.5 ? 1 : -1,
      entryPrice,
      exitPrice,
      maeLong,
      maeShort,
      mfeLong,
      mfeShort,
    });
  }
  return sessions;
}

function evalTrade(s, stopPts, dirKey = 'dir9pm') {
  const dir = s[dirKey];
  const mae = dir === 1 ? s.maeLong : s.maeShort;
  const stopped = Number.isFinite(stopPts) && mae >= stopPts;
  const rawPts = (s.exitPrice - s.entryPrice) * dir;
  const pts = stopped ? -stopPts : rawPts;
  const dollars = pts * DOLLAR_PER_PT - COMMISSION;
  const rMult = Number.isFinite(stopPts) && stopPts > 0 ? pts / stopPts : null;
  return { tDay: s.tDay, month: s.month, adr20: s.adr20, dir, pts, rawPts, dollars, rMult, stopped, stopPts };
}

function summarize(trades, totalSessions, label = '') {
  const n = trades.length;
  if (!n) return { label, n: 0, firePct: 0, hitPct: 0, rawHitPct: 0, stopPct: 0, meanPts: 0, totPts: 0, meanUsd: 0, meanR: 0, meanNormPts: 0, ci: null };
  const hits = trades.filter((t) => t.pts > 0).length;
  const rawHits = trades.filter((t) => t.rawPts > 0).length;
  const stops = trades.filter((t) => t.stopped).length;
  const totPts = trades.reduce((a, t) => a + t.pts, 0);
  const meanPts = totPts / n;
  const meanUsd = trades.reduce((a, t) => a + t.dollars, 0) / n;
  const rVals = trades.map((t) => t.rMult).filter((v) => v !== null);
  const meanR = rVals.length ? rVals.reduce((a, b) => a + b, 0) / rVals.length : null;
  const normVals = trades.filter((t) => t.adr20 > 0).map((t) => t.pts / t.adr20);
  const meanNormPts = normVals.length ? normVals.reduce((a, b) => a + b, 0) / normVals.length : null;
  const ci = n >= 5 ? dayBlockedBootstrapCI(trades.map((t) => ({ date: t.tDay, pnl: t.pts })), label || 'ci', { dateField: 'date' }) : null;
  return {
    label, n, totalSessions,
    firePct: 100 * n / totalSessions,
    hitPct: 100 * hits / n,
    rawHitPct: 100 * rawHits / n,
    stopPct: 100 * stops / n,
    meanPts, totPts, meanUsd, meanR, meanNormPts, ci,
  };
}

function fmtRow(name, tr, te) {
  const f = (s) => `${String(s.n).padStart(3)} (${s.firePct.toFixed(0).padStart(2)}%) | hit ${s.hitPct.toFixed(0).padStart(2)}% (raw ${s.rawHitPct.toFixed(0).padStart(2)}%) | stop ${s.stopPct.toFixed(0).padStart(2)}% | ${s.meanPts.toFixed(0).padStart(4)}pt (${s.meanUsd >= 0 ? '+' : ''}\$${s.meanUsd.toFixed(0).padStart(4)}) | R ${s.meanR !== null ? (s.meanR >= 0 ? '+' : '') + s.meanR.toFixed(2) : '  n/a'}`;
  const ciStr = te.ci ? `[${te.ci.lo.toFixed(0)}, ${te.ci.hi.toFixed(0)}]` : 'n/a';
  console.log(`${name.padEnd(42)} | TRAIN: ${f(tr)} || TEST: ${f(te)} CI95=${ciStr}`);
}

const sessions = await loadSessions();
const trainS = sessions.filter((s) => s.tDay <= TRAIN_END);
const testS = sessions.filter((s) => s.tDay >= TEST_START);
console.log(`Loaded sessions: total=${sessions.length}, TRAIN=${trainS.length} (${trainS[0].tDay}..${trainS[trainS.length - 1].tDay}), TEST=${testS.length} (${testS[0].tDay}..${testS[testS.length - 1].tDay})`);
console.log(`Missing ADR20: train=${trainS.filter((s) => !s.adr20).length}, test=${testS.filter((s) => !s.adr20).length}\n`);

// Precompute leg counts for ADR-scaled and OVN-ADR-scaled gates
const gGrid = [0.10, 0.12, 0.14, 0.15, 0.16, 0.18, 0.20, 0.22, 0.25];
const sGrid = [0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 2.0, Infinity];
const ovnGGrid = [0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60];

for (const s of sessions) {
  s.legsByAdrG = {};
  for (const g of gGrid) {
    s.legsByAdrG[g] = s.adr20 ? detectRotationLegs(s.bars12am, g * s.adr20).length : 0;
  }
  s.legsByOvnG = {};
  for (const g of ovnGGrid) {
    s.legsByOvnG[g] = s.ovnAdr20 ? detectRotationLegs(s.bars12am, g * s.ovnAdr20).length : 0;
  }
}

const runRule = (pool, gateFn, stopFn, dirKey = 'dir9pm', label = '') => {
  const trades = [];
  for (const s of pool) {
    if (!gateFn(s)) continue;
    trades.push(evalTrade(s, stopFn(s), dirKey));
  }
  return summarize(trades, pool.length, label);
};

// 0. Baseline
const baseGate = (s) => s.legs65 >= MIN_LEGS;
const baseStop = () => 400;
const baseTr = runRule(trainS, baseGate, baseStop, 'dir9pm', 'base_tr');
const baseTe = runRule(testS, baseGate, baseStop, 'dir9pm', 'base_te');

console.log('=== SUMMARY TABLE (all params picked STRICTLY on TRAIN Nov 2025..Jul 2026, judged ONCE on TEST Aug..Dec 2026) ===');
fmtRow('0. Baseline (R=65pt, stop=400pt)', baseTr, baseTe);

// 1. ADR-scaled gate + ADR-scaled stop (pick best on TRAIN by meanPts, also check by meanR, also check with stop<=500pt DLL cap)
function pickBestOnTrain(candidates, scoreFn) {
  let best = null;
  for (const c of candidates) {
    const tr = runRule(trainS, c.gate, c.stop, c.dirKey || 'dir9pm');
    if (tr.n < MIN_TRAIN_N) continue;
    const sc = scoreFn(tr);
    if (sc === null || !Number.isFinite(sc)) continue;
    if (!best || sc > best.sc) best = { c, tr, sc };
  }
  return best;
}

const adrBothCands = [];
for (const g of gGrid) for (const k of sGrid) {
  adrBothCands.push({
    name: `R=${g}*ADR20, S=${k === Infinity ? 'Inf' : k + '*ADR20'}`,
    g, k,
    gate: (s) => s.legsByAdrG[g] >= MIN_LEGS,
    stop: (s) => k === Infinity ? Infinity : k * s.adr20,
  });
}
const bestBothPts = pickBestOnTrain(adrBothCands, (tr) => tr.meanPts);
fmtRow(`1a. ADR gate+stop (max pts/tr: ${bestBothPts.c.name})`, bestBothPts.tr, runRule(testS, bestBothPts.c.gate, bestBothPts.c.stop, 'dir9pm', '1a_te'));

const adrBothFiniteCands = adrBothCands.filter((c) => Number.isFinite(c.k));
const bestBothFinitePts = pickBestOnTrain(adrBothFiniteCands, (tr) => tr.meanPts);
fmtRow(`1b. ADR gate+finite stop (pts: ${bestBothFinitePts.c.name})`, bestBothFinitePts.tr, runRule(testS, bestBothFinitePts.c.gate, bestBothFinitePts.c.stop, 'dir9pm', '1b_te'));

const bestBothR = pickBestOnTrain(adrBothFiniteCands, (tr) => tr.meanR);
fmtRow(`1c. ADR gate+stop (max R/tr: ${bestBothR.c.name})`, bestBothR.tr, runRule(testS, bestBothR.c.gate, bestBothR.c.stop, 'dir9pm', '1c_te'));

const bestBothTot = pickBestOnTrain(adrBothFiniteCands, (tr) => tr.totPts);
fmtRow(`1d. ADR gate+stop (max totPts: ${bestBothTot.c.name})`, bestBothTot.tr, runRule(testS, bestBothTot.c.gate, bestBothTot.c.stop, 'dir9pm', '1d_te'));

// 1e. ADR gate + ADR stop capped at 500pt ($1,000 DLL)
const adrCapCands = adrBothFiniteCands.map((c) => ({
  ...c,
  name: `R=${c.g}*ADR, S=min(${c.k}*ADR,500)`,
  stop: (s) => Math.min(c.k * s.adr20, 500),
}));
const bestBothCap = pickBestOnTrain(adrCapCands, (tr) => tr.meanPts);
fmtRow(`1e. ADR gate+stop<=500 (${bestBothCap.c.name})`, bestBothCap.tr, runRule(testS, bestBothCap.c.gate, bestBothCap.c.stop, 'dir9pm', '1e_te'));

// 2. ADR-scaled gate ONLY (fixed 400pt stop)
const adrGateOnly = gGrid.map((g) => ({
  name: `R=${g}*ADR20, S=400`,
  g,
  gate: (s) => s.legsByAdrG[g] >= MIN_LEGS,
  stop: () => 400,
}));
const bestGateOnly = pickBestOnTrain(adrGateOnly, (tr) => tr.meanPts);
fmtRow(`2. ADR gate only (${bestGateOnly.c.name})`, bestGateOnly.tr, runRule(testS, bestGateOnly.c.gate, bestGateOnly.c.stop, 'dir9pm', '2_te'));

// 3. ADR-scaled stop ONLY (fixed 65pt gate)
const adrStopOnly = sGrid.filter(Number.isFinite).map((k) => ({
  name: `R=65, S=${k}*ADR20`,
  k,
  gate: baseGate,
  stop: (s) => k * s.adr20,
}));
const bestStopOnly = pickBestOnTrain(adrStopOnly, (tr) => tr.meanPts);
fmtRow(`3. ADR stop only (${bestStopOnly.c.name})`, bestStopOnly.tr, runRule(testS, bestStopOnly.c.gate, bestStopOnly.c.stop, 'dir9pm', '3_te'));

// 4. Overnight-range-scaled gate + ADR-scaled stop
const ovnGateCands = [];
for (const g of ovnGGrid) for (const k of sGrid.filter(Number.isFinite)) {
  ovnGateCands.push({
    name: `R=${g}*OVN20, S=${k}*ADR`,
    g, k,
    gate: (s) => s.legsByOvnG[g] >= MIN_LEGS,
    stop: (s) => k * s.adr20,
  });
}
const bestOvn = pickBestOnTrain(ovnGateCands, (tr) => tr.meanPts);
fmtRow(`4. OVN-ADR gate+ADR stop (${bestOvn.c.name})`, bestOvn.tr, runRule(testS, bestOvn.c.gate, bestOvn.c.stop, 'dir9pm', '4_te'));

// 5. Rolling 60-night percentile of pre-midnight range + ADR-scaled stop
const pctCands = [];
for (const q of [0.50, 0.60, 0.65, 0.70, 0.75, 0.80]) for (const k of sGrid.filter(Number.isFinite)) {
  pctCands.push({
    name: `rng12>=p${Math.round(q * 100)}, S=${k}*ADR`,
    q, k,
    gate: (s) => s.range12Pct60 !== null && s.range12Pct60 >= q,
    stop: (s) => k * s.adr20,
  });
}
const bestPct = pickBestOnTrain(pctCands, (tr) => tr.meanPts);
fmtRow(`5. 60d-pct range gate (${bestPct.c.name})`, bestPct.tr, runRule(testS, bestPct.c.gate, bestPct.c.stop, 'dir9pm', '5_te'));

// 6. Ratio of pre-midnight range to ADR20 >= c + ADR-scaled stop
const ratioCands = [];
for (const c of [0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55]) for (const k of sGrid.filter(Number.isFinite)) {
  ratioCands.push({
    name: `rng12/ADR>=${c}, S=${k}*ADR`,
    c, k,
    gate: (s) => s.adr20 && (s.range12am / s.adr20) >= c,
    stop: (s) => k * s.adr20,
  });
}
const bestRatio = pickBestOnTrain(ratioCands, (tr) => tr.meanPts);
fmtRow(`6. rng12/ADR20 gate (${bestRatio.c.name})`, bestRatio.tr, runRule(testS, bestRatio.c.gate, bestRatio.c.stop, 'dir9pm', '6_te'));

// 7. Diagnostic: does changing the flow window (6-9pm vs 9pm-12am vs 6pm-12am) matter under the TRAIN-picked ADR gate+stop?
console.log('\n=== DIAGNOSTIC: DIRECTION SIGNAL ON BEST TRAIN ADR GATE+STOP (1b) ===');
for (const [label, dirKey] of [['6-9pm flow (current)', 'dir9pm'], ['9pm-12am flow', 'dir9to12'], ['6pm-12am full flow', 'dir6to12']]) {
  const tr = runRule(trainS, bestBothFinitePts.c.gate, bestBothFinitePts.c.stop, dirKey, `dir_${dirKey}_tr`);
  const te = runRule(testS, bestBothFinitePts.c.gate, bestBothFinitePts.c.stop, dirKey, `dir_${dirKey}_te`);
  fmtRow(`  ${label}`, tr, te);
}

// 8. Full TRAIN sensitivity table across gGrid (at fixed S=1.2*ADR20) so we can see if there's a broad plateau or a sharp spike
console.log('\n=== TRAIN SENSITIVITY (Nov 2025..Jul 2026) across gate g * ADR20 (stop = 1.2 * ADR20) ===');
console.log('g      | TRAIN n (fire%) | hit% (raw%) | stop% | pts/tr | totPts | R/tr  || TEST n (fire%) | hit% (raw%) | stop% | pts/tr');
for (const g of gGrid) {
  const gate = (s) => s.legsByAdrG[g] >= MIN_LEGS;
  const stop = (s) => 1.2 * s.adr20;
  const tr = runRule(trainS, gate, stop);
  const te = runRule(testS, gate, stop);
  console.log(
    `${g.toFixed(2).padEnd(6)} | ${String(tr.n).padStart(3)} (${tr.firePct.toFixed(0).padStart(2)}%)       | ${tr.hitPct.toFixed(0).padStart(3)}% (${tr.rawHitPct.toFixed(0).padStart(3)}%) | ${tr.stopPct.toFixed(0).padStart(3)}%  | ${tr.meanPts.toFixed(0).padStart(6)} | ${tr.totPts.toFixed(0).padStart(6)} | ${(tr.meanR ?? 0).toFixed(2).padStart(5)} || ${String(te.n).padStart(3)} (${te.firePct.toFixed(0).padStart(2)}%)      | ${te.hitPct.toFixed(0).padStart(3)}% (${te.rawHitPct.toFixed(0).padStart(3)}%) | ${te.stopPct.toFixed(0).padStart(3)}%  | ${te.meanPts.toFixed(0).padStart(6)}`
  );
}

// 9. Monthly breakdown for Baseline vs 1b (best finite ADR gate+stop)
console.log(`\n=== MONTHLY BREAKDOWN: Baseline vs 1b (${bestBothFinitePts.c.name}) ===`);
console.log('month   | sess | BASE n (fire%) hit% pts/tr || SCALED n (fire%) hit% (raw%) stop% pts/tr | ADR20');
const months = [...new Set(sessions.map((s) => s.month))].sort();
for (const m of months) {
  const ms = sessions.filter((s) => s.month === m);
  const b = runRule(ms, baseGate, baseStop);
  const sc = runRule(ms, bestBothFinitePts.c.gate, bestBothFinitePts.c.stop);
  const adrs = ms.map((s) => s.adr20).filter(Number.isFinite);
  const avgAdr = adrs.length ? (adrs.reduce((a, x) => a + x, 0) / adrs.length).toFixed(0) : '-';
  const tag = m >= '2026-08' ? 'TEST ' : 'TRAIN';
  console.log(
    `${m} ${tag}| ${String(ms.length).padStart(4)} | ${String(b.n).padStart(3)} (${b.firePct.toFixed(0).padStart(2)}%)     ${b.n ? b.hitPct.toFixed(0).padStart(3) + '%' : '   -'} ${b.n ? b.meanPts.toFixed(0).padStart(6) : '     -'} || ${String(sc.n).padStart(3)} (${sc.firePct.toFixed(0).padStart(2)}%)     ${sc.n ? sc.hitPct.toFixed(0).padStart(3) + '%' : '   -'} (${sc.n ? sc.rawHitPct.toFixed(0).padStart(3) + '%' : '   -'}) ${sc.n ? sc.stopPct.toFixed(0).padStart(3) + '%' : '   -'} ${sc.n ? sc.meanPts.toFixed(0).padStart(6) : '     -'} | ${String(avgAdr).padStart(5)}`
  );
}

process.exit(0);
