// Prereg amendment A33: going WITH a decisive overnight break of a weekly / monthly level (the A31 placebo, +15 a trade on explore), tested on the fresh window
// 2026-06-15..2026-11-11 with the exact A31 trigger loop (collect, exported). 1 counted test. Stages: count | run.  Usage: node scripts/fable_review_20261112/overnight_breakout_continuation.mjs <stage>
import { collect } from './overnight_breakout_fade.mjs';
const FROM = '2026-06-15', TO = '2026-11-11', SEED = 20261112, DRAWS = 10000;
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length, q = (a, p) => { const v = [...a].sort((x, y) => x - y), k = (v.length - 1) * p, lo = Math.floor(k), hi = Math.ceil(k); return v[lo] + (v[hi] - v[lo]) * (k - lo); };
function boot(rows) {
  const nights = [...new Set(rows.map((r) => r.night))].sort(), by = new Map(nights.map((d) => [d, []])); for (const r of rows) by.get(r.night).push(r.flip);
  let s = SEED; const rnd = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; }; const out = [];
  for (let b = 0; b < DRAWS; b++) { let sum = 0, n = 0; for (let k = 0; k < nights.length; k++) { const v = by.get(nights[Math.floor(rnd() * nights.length)]); for (const x of v) { sum += x; n++; } } if (n) out.push(sum / n); }
  return out;
}
const st = process.argv[2] || 'count';
const F = await collect(st === 'run', FROM, TO);
console.log(`fresh window ${FROM}..${TO}: fires ${F.length} on ${new Set(F.map((r) => r.night)).size} nights | MONTHLY ${F.filter((r) => r.grp === 'MONTHLY').length} WEEKLY ${F.filter((r) => r.grp === 'WEEKLY').length} OTHER ${F.filter((r) => r.grp === 'OTHER').length}`);
if (st === 'run') {
  const v = F.map((r) => r.flip), B = boot(F), nights = [...new Set(F.map((r) => r.night))].sort(), half = nights[Math.floor(nights.length / 2)];
  const sums = new Map(); for (const r of F) sums.set(r.night, (sums.get(r.night) || 0) + r.flip); const best = [...sums].sort((a, b) => b[1] - a[1]).slice(0, 5).map((x) => x[0]);
  const h1 = mean(F.filter((r) => r.night < half).map((r) => r.flip)), h2 = mean(F.filter((r) => r.night >= half).map((r) => r.flip)), nb = mean(F.filter((r) => !best.includes(r.night)).map((r) => r.flip)), p = B.filter((x) => x <= 0).length / B.length;
  console.log(`\nCOUNTED T24 go with the breakout: ${mean(v).toFixed(2)} dollars a trade [${q(B, 0.05).toFixed(2)}, ${q(B, 0.95).toFixed(2)}] p ${p.toFixed(4)} | halves ${h1.toFixed(2)} / ${h2.toFixed(2)} | without the 5 best nights ${nb.toFixed(2)} | win share ${(v.filter((x) => x > 0).length / v.length).toFixed(2)}`);
  console.log(`LEAD by the A33 rule: ${p < 0.10 && h1 > 0 && h2 > 0 && nb > 0}`);
  console.log('\nDESCRIPTIVE');
  for (const g of ['MONTHLY', 'WEEKLY', 'OTHER']) { const x = F.filter((r) => r.grp === g); if (x.length) console.log(`  ${g.padEnd(8)} N ${x.length} go-with ${mean(x.map((r) => r.flip)).toFixed(2)} | fade ${mean(x.map((r) => r.fade)).toFixed(2)}`); }
  for (const [nm, f] of [['before 2026-10-12', (r) => r.night < '2026-10-12'], ['from 2026-10-12', (r) => r.night >= '2026-10-12']]) { const x = F.filter(f); if (x.length) console.log(`  ${nm}: N ${x.length} go-with ${mean(x.map((r) => r.flip)).toFixed(2)}`); }
}
process.exit(0);
