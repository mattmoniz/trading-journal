// Causality + unit tests for scripts/lib/barDeltaB1B2.mjs (prereg docs/BAR_DELTA_B1_B2_PREREG_20261124.md section 7).
// Run FIRST and alone: node scripts/test_bar_delta_b1b2.mjs . Reads bars 2023-03-20..2023-09-01 (before any outcome-bearing run; signals are only COMPARED between a clean and a poisoned copy).
import assert from 'node:assert/strict';
import { loadBars, buildSessions, detectSignals, P } from './lib/barDeltaB1B2.mjs';
import { loadNqStitches } from './lib/nqRollStitch.mjs';
import { mulberry32 } from '../server/services/rigorDiagnostics.js';

let fails = 0;
const ok = (name, cond, extra = '') => { console.log(`${cond ? 'PASS' : 'FAIL'}  ${name} ${extra}`); if (!cond) fails++; };
const stitch = loadNqStitches();

// ---- unit: ATR seeds at the SMA of 14 bars then EMA; VWAP / SD are volume weighted ----
{
  const mk = (i, o, h, l, c, v) => ({ t: `2023-05-02 ${String(9 + Math.floor((30 + i) / 60)).padStart(2, '0')}:${String((30 + i) % 60).padStart(2, '0')}:00`, o, h, l, c, v, bv: v / 2, av: v / 2, contract: 'NQM23' });
  const bars = [];
  for (let i = 0; i < 30; i++) bars.push(mk(i, 100, 102, 100, 101, 10)); // TR: first bar 2, then max(2,|102-101|,|100-101|)=2
  const s = buildSessions(bars).RTH[0];
  ok('atr constant TR=2 -> ATR=2 from 14th bar', Math.abs(s.atr[13] - 2) < 1e-9 && Math.abs(s.atr[29] - 2) < 1e-9);
  ok('atr is NaN before the 14th valid bar', Number.isNaN(s.atr[12]));
  const tp = (102 + 100 + 101) / 3;
  ok('vwap of identical bars = TP and sd = 0', Math.abs(s.vwap[5] - tp) < 1e-9 && s.sdv[5] < 1e-6);
  const b2 = [mk(0, 100, 100, 100, 100, 10), mk(1, 110, 110, 110, 110, 30)];
  const s2 = buildSessions(b2).RTH[0];
  ok('vwap volume-weighted (10@100,30@110 -> 107.5)', Math.abs(s2.vwap[1] - 107.5) < 1e-9);
  ok('sd volume-weighted', Math.abs(s2.sdv[1] - Math.sqrt((10 * 7.5 ** 2 + 30 * 2.5 ** 2) / 40)) < 1e-9);
  ok('delta = ask - bid', Math.abs(s2.d[0]) < 1e-9 && s.idx0 === undefined);
}

// ---- causality on real bars ----
const bars = await loadBars('2023-03-20', '2023-09-01');
const clean = buildSessions(bars);
const sigKey = (r) => r.signals.map((x) => `${x.model}|${x.arm}|${x.key}|${x.t}|${x.side}`);
const rand = mulberry32(7);
const poison = (b) => ({ ...b, o: b.o * (0.9 + 0.2 * rand()), h: b.h * 1.1, l: b.l * 0.9, c: b.c * (0.9 + 0.2 * rand()), v: b.v * (0.1 + 5 * rand()), bv: b.bv * (0.1 + 5 * rand()), av: b.av * (0.1 + 5 * rand()) });

// 1) poison every bar on/after a cutoff date; signals in sessions that end before the cutoff must be identical (no baseline or feature reads the future)
{
  const cutoff = '2023-07-03', lastKey = '2023-06-29'; // GLX session keyed 06-30 runs into 07-03 early hours? keys < 06-30 end before 07-01 09:30, well before the cutoff
  const poisoned = buildSessions(bars.map((b) => (b.t.slice(0, 10) >= cutoff ? poison(b) : b)));
  let total = 0;
  for (const model of ['B1', 'B2']) for (const arm of ['RTH', 'GLX']) {
    const a = sigKey(detectSignals(clean, model, arm, stitch, { toDate: lastKey })), b = sigKey(detectSignals(poisoned, model, arm, stitch, { toDate: lastKey }));
    total += a.length;
    ok(`future poison leaves ${model} ${arm} signals unchanged`, a.length === b.length && a.every((x, i) => x === b[i]), `(${a.length} signals)`);
  }
  ok('test has signals to compare (not vacuous)', total >= 20, `(${total})`);
}

// 2) within-session poison: bars at idx >= 250 poisoned; signals with t <= 247 in those sessions must not change (B2 uses t-1, t; exit bars are beyond t)
{
  const lim = 250;
  const idxOf = (b) => { const m = +b.t.slice(11, 13) * 60 + +b.t.slice(14, 16); return m >= 570 && m < 960 ? m - 570 : -1; };
  const poisoned = buildSessions(bars.map((b) => (idxOf(b) >= lim ? poison(b) : b)));
  for (const model of ['B1', 'B2']) {
    const a = sigKey(detectSignals(clean, model, 'RTH', stitch)).filter((k) => +k.split('|')[3] <= lim - 3);
    const b = sigKey(detectSignals(poisoned, model, 'RTH', stitch)).filter((k) => +k.split('|')[3] <= lim - 3);
    ok(`same-session future poison leaves ${model} RTH signals (t<=${lim - 3}) unchanged`, a.length === b.length && a.every((x, i) => x === b[i]), `(${a.length})`);
  }
}

// 3) baselines never include the current session: replacing ONLY the current session's later bars cannot move its own earlier z (covered by 2); here, check the
//    prior-session window is strictly earlier by blanking every session from the signal's session onward and confirming the first eligible session still signals identically
{
  const k = clean.RTH.findIndex((s) => s.key >= '2023-05-15');
  const keep = new Set(clean.RTH.slice(0, k + 1).map((s) => s.key));
  const truncated = buildSessions(bars.filter((b) => { const m = +b.t.slice(11, 13) * 60 + +b.t.slice(14, 16); return m < 570 || m >= 960 ? true : keep.has(b.t.slice(0, 10)); }));
  const target = clean.RTH[k].key;
  for (const model of ['B1', 'B2']) {
    const a = sigKey(detectSignals(clean, model, 'RTH', stitch, { fromDate: target, toDate: target + '~' }));
    const b = sigKey(detectSignals(truncated, model, 'RTH', stitch, { fromDate: target, toDate: target + '~' }));
    ok(`${model} RTH signals on ${target} identical with all later sessions removed`, a.length === b.length && a.every((x, i) => x === b[i]), `(${a.length})`);
  }
}

// 4) de-overlap: successive signals of one model/arm/session are at least H bars apart
{
  for (const model of ['B1', 'B2']) {
    const r = detectSignals(clean, model, 'RTH', stitch).signals, H = P.H_PRIMARY[model];
    let bad = 0;
    for (let i = 1; i < r.length; i++) if (r[i].key === r[i - 1].key && r[i].t - r[i - 1].t < H) bad++;
    ok(`${model} RTH de-overlap (>= ${H} bars apart)`, bad === 0, `(${r.length} signals)`);
  }
}
// 5) cost parameter comes from the repo ground truth
ok('cost = 2.0 points ($4 round trip at $2/pt)', Math.abs(P.COST_PTS - 2.0) < 1e-12 && P.DPP === 2);
console.log(fails ? `\n${fails} FAILED` : '\nALL PASSED');
process.exit(fails ? 1 : 0);
