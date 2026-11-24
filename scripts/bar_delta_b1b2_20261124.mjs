// Counted run of docs/BAR_DELTA_B1_B2_PREREG_20261124.md (family bar_delta_b1b2_20261124): 8 cells, Holm 0.10, day-block bootstrap.
//   node scripts/bar_delta_b1b2_20261124.mjs --signals-only   signal COUNTS only: no outcome is computed or printed, no ledger row
//   node scripts/bar_delta_b1b2_20261124.mjs --run            logs the EXPLORE look FIRST (hr-023), then computes outcomes and prints the report
// Explore window 2023-04-10..2025-05-16 only (sealed 2025-05-17.. and forward are never read). Bars before 2023-04-10 are loaded from 2023-03-20 ONLY to seed the
// 20-session same-time-of-day baselines (prices/volume, no outcome is read from them; no signal is taken before 2023-04-10).
import { loadBars, buildSessions, detectSignals, outcome, median, P } from './lib/barDeltaB1B2.mjs';
import { loadNqStitches } from './lib/nqRollStitch.mjs';
import { hashSeed, mulberry32 } from '../server/services/rigorDiagnostics.js';
import { logLook } from './lib/look_ledger.mjs';

const FAMILY = 'bar_delta_b1b2_20261124', EXPLORE_FROM = '2023-04-10', EXPLORE_TO = '2025-05-17' /* exclusive */, LOAD_FROM = '2023-03-20';
const ITERS = 10000, PLACEBO_DRAWS = 1000, SEED = 20261124, ALPHA = 0.10, MDE_Z = 1.2816 + 0.8416, MDE_POWERED_PTS = 7; // co-025: MDE <= ~7 pts (0.015 ADR20) counts as powered
const mode = process.argv.includes('--run') ? 'run' : process.argv.includes('--signals-only') ? 'signals' : null;
if (!mode) { console.error('usage: --signals-only | --run'); process.exit(2); }

const stitch = loadNqStitches();
const bars = await loadBars(LOAD_FROM, EXPLORE_TO);
const sessions = buildSessions(bars);
console.log(`bars loaded ${bars.length}; sessions RTH ${sessions.RTH.length} GLX ${sessions.GLX.length}; stitches ${stitch.stitches.length}`);

// hr-070 sensitivity: sessions whose total volume is above 2x the median of the previous 20 same-arm sessions
const flagged = { RTH: new Set(), GLX: new Set() };
for (const a of ['RTH', 'GLX']) {
  sessions[a].forEach((s, i) => {
    const prev = sessions[a].slice(Math.max(0, i - 20), i).map((x) => x.totalVol);
    if (prev.length >= 15 && s.totalVol > 2 * median(prev)) flagged[a].add(s.key);
  });
}

const sigs = {};
for (const model of ['B1', 'B2']) {
  for (const arm of ['RTH', 'GLX']) {
    const r = detectSignals(sessions, model, arm, stitch, { fromDate: EXPLORE_FROM, toDate: EXPLORE_TO });
    sigs[`${model}|${arm}`] = r.signals;
    const L = r.signals.filter((x) => x.side > 0).length, Sx = r.signals.length - L;
    console.log(`${model} ${arm}: signals ${r.signals.length} (long ${L}, short ${Sx}) days ${new Set(r.signals.map((x) => x.key)).size}  skips ${JSON.stringify(r.counts)}`);
  }
}
console.log(`volume-flagged sessions (hr-070): RTH ${flagged.RTH.size}, GLX ${flagged.GLX.size}`);
if (mode === 'signals') process.exit(0);

// ---------------------------------------------------------------- outcomes (look is logged FIRST) ----------------------------------------------------------------
await logLook({
  family: FAMILY, dataWindow: `${EXPLORE_FROM}..2025-05-16`, kind: 'EXPLORE', tests: 8,
  label: 'B1/B2 bar-delta directional test, 8 cells (model x session x side), Holm 0.10',
  script: 'scripts/bar_delta_b1b2_20261124.mjs', prereg: 'docs/BAR_DELTA_B1_B2_PREREG_20261124.md',
  claimSlug: 'bar_delta_b1_20261124,bar_delta_b2_20261124', ref: `${FAMILY}|explore|run1`,
});

const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
const fmt = (x, d = 3) => (x == null || !Number.isFinite(x) ? 'n/a' : x.toFixed(d));
function events(model, arm, side, { costPts = P.COST_PTS, excl = null } = {}) {
  const h = P.H_PRIMARY[model], out = [];
  for (const sg of sigs[`${model}|${arm}`]) {
    if (side && sg.side !== side) continue;
    if (excl && excl.has(sg.key)) continue;
    const o = outcome(sessions, sg, h, costPts);
    if (!o) continue;
    out.push({ ...o, key: sg.key, side: sg.side, ts: sg.ts, sg });
  }
  return out;
}
function dayBoot(ev, label) {
  const days = new Map();
  for (const e of ev) { if (!days.has(e.key)) days.set(e.key, []); days.get(e.key).push(e); }
  const g = [...days.values()].map((a) => ({ n: a.length, r: a.reduce((x, e) => x + e.rNet, 0), p: a.reduce((x, e) => x + e.net, 0) }));
  const rand = mulberry32(hashSeed(`${SEED}|${label}`)), mr = [], mp = [];
  for (let i = 0; i < ITERS; i++) {
    let n = 0, r = 0, p = 0;
    for (let k = 0; k < g.length; k++) { const x = g[Math.floor(rand() * g.length)]; n += x.n; r += x.r; p += x.p; }
    mr.push(r / n); mp.push(p / n);
  }
  mr.sort((a, b) => a - b); mp.sort((a, b) => a - b);
  const q = (a, f) => a[Math.min(a.length - 1, Math.floor(f * a.length))];
  const sd = (a) => { const m = mean(a); return Math.sqrt(mean(a.map((v) => (v - m) ** 2))); };
  return { p: (mr.filter((v) => v <= 0).length + 1) / (ITERS + 1), ciR: [q(mr, 0.025), q(mr, 0.975)], ciP: [q(mp, 0.025), q(mp, 0.975)], sdR: sd(mr), sdP: sd(mp) };
}
function describe(ev, label) {
  const N = ev.length;
  if (!N) return { label, N: 0 };
  const rs = ev.map((e) => e.rNet), days = new Map(), dayR = new Map();
  for (const e of ev) { days.set(e.key, (days.get(e.key) || 0) + 1); dayR.set(e.key, (dayR.get(e.key) || 0) + e.rNet); }
  const best5 = new Set([...dayR.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5).map((x) => x[0]));
  const rest = ev.filter((e) => !best5.has(e.key)), sorted = [...ev].sort((a, b) => (a.ts < b.ts ? -1 : 1)), c = Math.floor(N / 3);
  const terc = [sorted.slice(0, c), sorted.slice(c, 2 * c), sorted.slice(2 * c)].map((a) => (a.length ? mean(a.map((e) => e.rNet)) : NaN));
  const top5n = [...days.values()].sort((a, b) => b - a).slice(0, 5).reduce((x, y) => x + y, 0);
  const b = dayBoot(ev, label);
  return {
    label, N, days: days.size, rMean: mean(rs), rMed: median(rs), ptsMean: mean(ev.map((e) => e.net)), grossPts: mean(ev.map((e) => e.gross)), usd: mean(ev.map((e) => e.usd)),
    top5share: top5n / N, terc, exTop5: rest.length ? mean(rest.map((e) => e.rNet)) : NaN, perDay: N / days.size,
    firstHour: ev.filter((e) => e.sg.t < 60).length / N, ...b, mdeR: MDE_Z * b.sdR, mdePts: MDE_Z * b.sdP,
  };
}
function placebo(ev, label) { // same signal bars, random direction (cv-029)
  const rand = mulberry32(hashSeed(`${SEED}|placebo|${label}`)), ms = [];
  for (let d = 0; d < PLACEBO_DRAWS; d++) {
    let t = 0;
    for (const e of ev) { const sgn = rand() < 0.5 ? 1 : -1; t += (sgn * e.sg.side * e.gross - P.COST_PTS) / e.atr; }
    ms.push(t / ev.length);
  }
  ms.sort((a, b) => a - b);
  return ms[Math.floor(0.95 * ms.length)];
}
function holm(cells) {
  const idx = cells.map((c, i) => [c.p ?? 1, i]).sort((a, b) => a[0] - b[0]), m = cells.length;
  let ok = true;
  idx.forEach(([p, i], k) => { if (!(ok && p <= ALPHA / (m - k))) ok = false; cells[i].holm = ok; });
}
function runAll({ costPts = P.COST_PTS, excl = false, tag }) {
  const cells = [];
  for (const model of ['B1', 'B2']) {
    for (const arm of ['RTH', 'GLX']) {
      for (const side of [1, -1]) {
        const label = `${model}|${arm}|${side > 0 ? 'long' : 'short'}${tag}`;
        const ev = events(model, arm, side, { costPts, excl: excl ? flagged[arm] : null });
        cells.push({ model, arm, side, ev, ...describe(ev, label), plb95: ev.length ? placebo(ev, label) : null });
      }
    }
  }
  holm(cells);
  return cells;
}
const cells = runAll({ tag: '' });
for (const c of cells) {
  console.log(`\n=== ${c.label} ===\nN ${c.N} days ${c.days} /day ${fmt(c.perDay, 2)} top5-days share ${fmt(c.top5share, 2)} first-hour share ${fmt(c.firstHour, 2)}`);
  if (!c.N) continue;
  c.lead = c.N >= 20 && c.days >= 10 && c.holm && c.ciR[0] > 0 && c.terc.every((x) => x > 0) && c.exTop5 > 0 && c.rMean > c.plb95;
  c.powered = c.mdePts <= MDE_POWERED_PTS;
  console.log(`net mean ${fmt(c.rMean)} ATR (median ${fmt(c.rMed)}) = ${fmt(c.ptsMean, 2)} pts = $${fmt(c.usd, 2)}/trade; gross ${fmt(c.grossPts, 2)} pts`);
  console.log(`day-block 95% CI ATR [${fmt(c.ciR[0])}, ${fmt(c.ciR[1])}] pts [${fmt(c.ciP[0], 2)}, ${fmt(c.ciP[1], 2)}]  one-sided p ${fmt(c.p, 4)}  Holm(0.10) ${c.holm ? 'REJECT' : 'no'}`);
  console.log(`terciles ${c.terc.map((x) => fmt(x)).join(' / ')}  ex-top5-days ${fmt(c.exTop5)}  placebo95 ${fmt(c.plb95)}  MDE ${fmt(c.mdeR)} ATR / ${fmt(c.mdePts, 2)} pts (${c.powered ? 'powered' : 'UNDERPOWERED'})  ${c.N < 20 ? 'N<20 NOT DECISIVE' : ''}`);
  console.log(`VERDICT ${c.lead ? 'LEAD' : (c.ciR[1] < 0 ? 'NOT SHOWN (CI below zero: lead for a SEPARATE fade prereg)' : 'NOT SHOWN')}`);
  const decay = P.HORIZONS.map((h) => {
    const r = sigs[`${c.model}|${c.arm}`].filter((s) => s.side === c.side).map((s) => outcome(sessions, s, h)).filter(Boolean).map((o) => o.rNet);
    return `h${h} ${fmt(r.length ? mean(r) : NaN)}`;
  });
  console.log(`decay (uncounted, net ATR): ${decay.join('  ')}`);
}
console.log('\n--- sensitivities (uncounted): cost 3.0 pts / volume-flagged sessions removed ---');
for (const [name, opt] of [['cost3', { costPts: P.COST_PTS_SENS, tag: '|cost3' }], ['exflag', { excl: true, tag: '|exflag' }]]) {
  for (const c of runAll(opt)) console.log(`${name} ${c.label}: N ${c.N} net ${fmt(c.rMean)} ATR $${fmt(c.usd, 2)} CI [${fmt(c.ciR?.[0])}, ${fmt(c.ciR?.[1])}] p ${fmt(c.p, 4)}`);
}
console.log(`\nSUMMARY: leads ${cells.filter((c) => c.lead).map((c) => c.label).join(', ') || 'none'}; looks logged under ${FAMILY}.`);
process.exit(0);
