// ONE counted test: B2 RTH short signals traded as a fade (long), prereg docs/BAR_DELTA_B2_RTH_FADE_PREREG_20261124.md. Family bar_delta_b2_rth_fade_20261124.
//   --check : EXPLORE window only (2023-04-10..2025-05-16): must reproduce run 1 (55 shorts, gross -6.64 pts as signals, fade = minus that). Logs a tests=0 EXPLORE look. No sealed read.
//   --run   : spends the SEALED window once (spendSealedLook) + logs the FORWARD window, then reports. Run once (cv-111: never chained with --check).
import { loadBars, buildSessions, detectSignals, outcome, median, P } from './lib/barDeltaB1B2.mjs';
import { loadNqStitches } from './lib/nqRollStitch.mjs';
import { hashSeed, mulberry32 } from '../server/services/rigorDiagnostics.js';
import { logLook, spendSealedLook } from './lib/look_ledger.mjs';

const FAMILY = 'bar_delta_b2_rth_fade_20261124', PREREG = 'docs/BAR_DELTA_B2_RTH_FADE_PREREG_20261124.md', SCRIPT = 'scripts/bar_delta_b2_fade_20261124.mjs';
const SEALED = ['2025-05-17', '2026-06-15'], FORWARD = ['2026-06-15', '2026-11-24'], EXPLORE = ['2023-04-10', '2025-05-17']; // [from, to) on session key
const H = P.H_PRIMARY.B2, ITERS = 10000, PLACEBO_DRAWS = 1000, SEED = 20261124, ALPHA = 0.10, MDE_Z = 1.2816 + 0.8416, MDE_POWERED_PTS = 7;
const mode = process.argv.includes('--run') ? 'run' : process.argv.includes('--check') ? 'check' : null;
if (!mode) { console.error('usage: --check | --run'); process.exit(2); }

const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
const fmt = (x, d = 3) => (x == null || !Number.isFinite(x) ? 'n/a' : x.toFixed(d));
const stitch = loadNqStitches();
const loadFrom = mode === 'check' ? '2023-03-20' : '2025-04-10', loadTo = mode === 'check' ? EXPLORE[1] : FORWARD[1];
const sessions = buildSessions(await loadBars(loadFrom, loadTo));
const win = mode === 'check' ? EXPLORE : [SEALED[0], FORWARD[1]];
const det = detectSignals(sessions, 'B2', 'RTH', stitch, { fromDate: win[0], toDate: win[1] });
const shorts = det.signals.filter((s) => s.side < 0);
console.log(`B2 RTH signals ${det.signals.length}, shorts ${shorts.length}, days ${new Set(shorts.map((s) => s.key)).size}, counts ${JSON.stringify(det.counts)}`);

// fade = opposite side of the signal; same entry (open of the next bar), same horizon, same cost
function trades(list, costPts = P.COST_PTS) {
  const out = [];
  for (const s of list) {
    const o = outcome(sessions, { ...s, side: -s.side }, H, costPts);
    if (o) out.push({ ...o, key: s.key, sg: s });
  }
  return out;
}
if (mode === 'check') {
  await logLook({ family: FAMILY, dataWindow: `${EXPLORE[0]}..2025-05-16`, kind: 'EXPLORE', tests: 0, label: 'pipeline check (cv-111): reproduce run-1 B2 RTH shorts as a fade on explore rows',
    script: SCRIPT, prereg: PREREG, claimSlug: FAMILY, ref: `${FAMILY}|explore|check1` });
  const t = trades(shorts), asSignal = shorts.map((s) => outcome(sessions, s, H)).filter(Boolean);
  const fadeGross = mean(t.map((x) => x.gross)), sigGross = mean(asSignal.map((x) => x.gross));
  console.log(`explore check: N ${t.length}; as-signal gross ${fmt(sigGross, 2)} pts; fade gross ${fmt(fadeGross, 2)} pts; fade net ${fmt(mean(t.map((x) => x.net)), 2)} pts`);
  const pass = t.length === 55 && Math.abs(sigGross - -6.64) < 0.01 && Math.abs(fadeGross + sigGross) < 1e-9;
  console.log(pass ? 'CHECK PASSED (reproduces run 1: 55 shorts, signal gross -6.64)' : 'CHECK FAILED');
  process.exit(pass ? 0 : 1);
}

// ---------------------------------------------------------------- --run: sealed window spent once, forward logged, then the report ----------------------------------------------------------------
await spendSealedLook({ family: FAMILY, dataWindow: '2025-05-17..2026-06-14', label: 'B2 RTH short signal traded as fade, sealed window, 1 counted test (pooled with forward)', script: SCRIPT, prereg: PREREG, claimSlug: FAMILY, tests: 1, ref: `${FAMILY}|sealed|run1` });
await logLook({ family: FAMILY, dataWindow: '2026-06-15..2026-11-23', kind: 'FORWARD', tests: 0, label: 'same cell, forward window, read together with the sealed window (the one counted test is pooled)', script: SCRIPT, prereg: PREREG, claimSlug: FAMILY, ref: `${FAMILY}|forward|run1` });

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
  return { p: (mr.filter((v) => v <= 0).length + 1) / (ITERS + 1), ciR: [q(mr, 0.025), q(mr, 0.975)], ciP: [q(mp, 0.025), q(mp, 0.975)], mdePts: MDE_Z * sd(mp), mdeR: MDE_Z * sd(mr) };
}
function placebo95(ev) { // same signal bars, random direction
  const rand = mulberry32(hashSeed(`${SEED}|placebo|fade`)), ms = [];
  for (let d = 0; d < PLACEBO_DRAWS; d++) {
    let t = 0;
    for (const e of ev) { t += ((rand() < 0.5 ? 1 : -1) * e.gross - P.COST_PTS) / e.atr; }
    ms.push(t / ev.length);
  }
  ms.sort((a, b) => a - b);
  return ms[Math.floor(0.95 * ms.length)];
}
const all = trades(shorts), sealed = all.filter((e) => e.key < SEALED[1]), fwd = all.filter((e) => e.key >= FORWARD[0]);
const exBest3 = (ev) => { const d = new Map(); for (const e of ev) d.set(e.key, (d.get(e.key) || 0) + e.rNet); const b = new Set([...d.entries()].sort((a, b2) => b2[1] - a[1]).slice(0, 3).map((x) => x[0])); const r = ev.filter((e) => !b.has(e.key)); return r.length ? mean(r.map((e) => e.rNet)) : NaN; };
const line = (name, ev) => console.log(`${name}: N ${ev.length} days ${new Set(ev.map((e) => e.key)).size} net ${fmt(ev.length ? mean(ev.map((e) => e.rNet)) : NaN)} ATR = ${fmt(ev.length ? mean(ev.map((e) => e.net)) : NaN, 2)} pts = $${fmt(ev.length ? mean(ev.map((e) => e.usd)) : NaN, 2)}/trade; gross ${fmt(ev.length ? mean(ev.map((e) => e.gross)) : NaN, 2)} pts`);
console.log('\n=== B2 RTH short signal, FADE (long), pooled sealed + forward ===');
line('POOLED ', all); line('sealed ', sealed); line('forward', fwd);
if (all.length) {
  const b = dayBoot(all, 'fade'), plb = placebo95(all), obs = mean(all.map((e) => e.rNet));
  console.log(`day-block 95% CI ATR [${fmt(b.ciR[0])}, ${fmt(b.ciR[1])}] pts [${fmt(b.ciP[0], 2)}, ${fmt(b.ciP[1], 2)}]  one-sided p ${fmt(b.p, 4)}  MDE ${fmt(b.mdeR)} ATR / ${fmt(b.mdePts, 2)} pts (${b.mdePts <= MDE_POWERED_PTS ? 'powered' : 'UNDERPOWERED'})`);
  const e3 = exBest3(all);
  console.log(`ex-3-best-days ${fmt(e3)}  placebo95 ${fmt(plb)}  ${all.length < 20 ? 'N<20 NOT DECISIVE' : ''}`);
  const lead = all.length >= 20 && new Set(all.map((e) => e.key)).size >= 10 && b.p < ALPHA && b.ciR[0] > 0 && sealed.length && fwd.length && mean(sealed.map((e) => e.rNet)) > 0 && mean(fwd.map((e) => e.rNet)) > 0 && e3 > 0 && obs > plb;
  console.log(`VERDICT ${lead ? 'LEAD' : 'NOT SHOWN (PARK: underpowered null cannot retire; no further B2 RTH reads before ~2027-06)'}`);
  const decay = P.HORIZONS.map((h) => { const r = shorts.map((s) => outcome(sessions, { ...s, side: -s.side }, h)).filter(Boolean).map((o) => o.rNet); return `h${h} ${fmt(r.length ? mean(r) : NaN)}`; });
  console.log(`decay (uncounted, net ATR): ${decay.join('  ')}`);
  const c3 = trades(shorts, P.COST_PTS_SENS); console.log(`cost 3.0 sensitivity: net ${fmt(mean(c3.map((e) => e.rNet)))} ATR $${fmt(mean(c3.map((e) => e.usd)), 2)}/trade`);
}
process.exit(0);
