// Descriptive summary of the price reaction after fast-bar bursts (docs/BAR_RATE_TURN_PREREG_20261116.md RESULT; user question 2026-11-16 'Is there a price reaction to those fast bar time durations?'). 0 counted tests; explore only.
import fs from 'node:fs';
import { logLook } from './lib/look_ledger.mjs';
console.log('look logged:', await logLook({ family: 'bar_rate_reaction_20261116', dataWindow: 'explore 500V bars <=2025-05-16 (events from the burst build)', kind: 'EXPLORE', tests: 0, label: 'Descriptive price reaction after fast-bar bursts versus controls', script: 'scripts/bar_rate_reaction_summary.mjs', prereg: 'none (descriptive)' }));
const L = fs.readFileSync(new URL('../scratch/bar_rate_turn/events.csv', import.meta.url).pathname, 'utf8').trim().split('\n'), H = L[0].split(','), ix = Object.fromEntries(H.map((h, i) => [h, i]));
const rows = L.slice(1).map((l) => { const c = l.split(','); return { kind: c[ix.kind], type: c[ix.type], d: c[ix.date], A: +c[ix.A], V: +c[ix.V], p1t: +c[ix.pnl1_turn], p1c: +c[ix.pnl1_cont], Rt: +c[ix.R_turn], Rc: +c[ix.R_cont] }; });
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
for (const kind of ['RTH', 'GLOBEX']) { console.log(`\n=== ${kind} ===`); console.log('type   events  | mean R (favourable excursion in stop units) TURN / CONTINUE | reaches 1R before the stop: TURN / CONTINUE | mean TURN - CONTINUE dollars | mean stop A (points)');
  for (const t of ['CTRL', 'F1', 'F2', 'F3', 'F3P5']) { const g = rows.filter((r) => r.kind === kind && r.type === t); if (!g.length) continue; const h = (k) => 100 * g.filter((r) => r[k] > 0).length / g.length;
    console.log(`${t.padEnd(5)} ${String(g.length).padStart(6)}  |  ${mean(g.map((r) => r.Rt)).toFixed(3)} / ${mean(g.map((r) => r.Rc)).toFixed(3)}  |  ${h('p1t').toFixed(1)}% / ${h('p1c').toFixed(1)}%  |  ${mean(g.map((r) => r.p1t - r.p1c)).toFixed(2)}  |  ${mean(g.map((r) => r.A)).toFixed(1)}`); } }
process.exit(0);
