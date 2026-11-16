// Swing10 covariate-adjusted regression (docs/SWING10_REGIME_PREREG_20261115.md Amendment A5, look 352). Keeps every fire; day-blocked bootstrap refits the model.
// Usage: ulimit -v 6000000; node scripts/swing10_regression.mjs   Sealed window 2025-05-17..2026-06-14 is never read.
import { PERIODS, mean, f2, buildConfoundRows } from './lib/swing10Features.mjs';
import { model, top5Days } from './lib/regressionOls.mjs';
const FLOOR = 5;
const WHICH = process.argv[2] === 'explore' ? 1 : 0;   // 0 = FORWARD-ERA (A5), 1 = EXPLORE-BACKFILL (A6: the frozen model on the older synthetic replay)
console.log(`PERIOD ${PERIODS[WHICH].name}`);
const kept = await buildConfoundRows(PERIODS[WHICH]);
const show = (name, rows, full = true) => {
  const m = model(rows, 'tight', full), pl = model(rows, 'tightB', full), raw = mean(rows.filter((r) => r.tight).map((r) => r.pnl)) - mean(rows.filter((r) => !r.tight).map((r) => r.pnl));
  console.log(`\n${name}: N=${rows.length} (tight ${rows.filter((r) => r.tight).length}, wide ${rows.filter((r) => !r.tight).length}, days ${new Set(rows.map((r) => r.d)).size}), ${m.params} parameters${full ? '' : ' (no setup-type dummies)'}`);
  console.log(`  raw spread ${f2(raw)}   REGRESSION beta(tight) ${f2(m.beta)}  day-block CI [${f2(m.lo)}, ${f2(m.hi)}]  p ${m.p.toFixed(4)}  (${m.boots} resamples)   top-5 DAY share ${f2(top5Days(rows))}`);
  console.log(`  placebo beta(wall BEHIND the trade) ${f2(pl.beta)}  CI [${f2(pl.lo)}, ${f2(pl.hi)}]  p ${pl.p.toFixed(4)}`);
  return { m, pl, top5: top5Days(rows) };
};
const open = kept.filter((r) => r.m >= 570 && r.m < 660);
const A = show('PRIMARY 09:30-11:00 (all fires kept)', open);
show('descriptive: 09:30-11:00 without setup-type dummies', open, false);
show('descriptive: 11:00-16:00', kept.filter((r) => r.m >= 660 && r.m < 960));
show('descriptive: all RTH', kept);
const mon = new Map(); for (const r of open) { const k = r.d.slice(0, 7); if (!mon.has(k)) mon.set(k, []); mon.get(k).push(r); }
console.log('\nDESCRIPTIVE by month, 09:30-11:00 (raw tight-minus-wide; ACTIVE-only in brackets):');
for (const [k, a] of [...mon.entries()].sort()) { const sp = (x) => (x.filter((r) => r.tight).length >= 5 && x.filter((r) => !r.tight).length >= 5 ? f2(mean(x.filter((r) => r.tight).map((r) => r.pnl)) - mean(x.filter((r) => !r.tight).map((r) => r.pnl))) : 'n/a'); const ac = a.filter((r) => r.origin_status === 'ACTIVE');
  console.log(`  ${k}: N ${a.length} (tight ${a.filter((r) => r.tight).length}) days ${new Set(a.map((r) => r.d)).size}  spread ${sp(a)}  [ACTIVE ${sp(ac)}, N ${ac.length}]`); }
if (WHICH === 0) {
  const pass = A.m.beta >= FLOOR && A.m.lo > 0 && A.m.p < 0.05 && A.top5 <= 0.5 && A.pl.beta < A.m.beta && A.pl.lo <= 0 && A.pl.hi >= 0;
  console.log(`\nVERDICT (A5): beta ${f2(A.m.beta)} CI [${f2(A.m.lo)}, ${f2(A.m.hi)}] p ${A.m.p.toFixed(4)}, top-5 day share ${f2(A.top5)}, placebo ${f2(A.pl.beta)} => ${pass ? 'PASS' : (A.m.beta < FLOOR || A.m.lo <= 0 ? 'DROP (beta under 5 or CI spans 0)' : 'NOT SHOWN (another condition failed)')}`);
} else {   // A6: replication on the older synthetic replay
  const pass = A.m.beta >= FLOOR && A.m.lo > 0 && A.m.p < 0.05 && A.top5 <= 0.5 && A.pl.beta < A.m.beta && A.pl.lo <= 0 && A.pl.hi >= 0, contradict = A.m.beta < FLOOR && A.m.hi < 10;
  console.log(`\nVERDICT (A6, EXPLORE-BACKFILL): beta ${f2(A.m.beta)} CI [${f2(A.m.lo)}, ${f2(A.m.hi)}] p ${A.m.p.toFixed(4)}, top-5 day share ${f2(A.top5)}, placebo ${f2(A.pl.beta)} => ${pass ? 'REPLICATES (pass)' : contradict ? 'CONTRADICTS (beta under 5 and the CI rejects a 10 dollar effect): drop' : 'UNINFORMATIVE (CI spans 0 and does not reject the forward effect): park, no retirement'}`);
}
process.exit(0);
