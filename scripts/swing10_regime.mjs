// Swing10 tight-wall fade filter by regime: docs/SWING10_REGIME_PREREG_20261115.md (look 347). Sealed window 2025-05-17..2026-06-14 is never read.
// V2 (2026-11-15, after the Hydrogen High review of v1, kept at scratch/swing10_regime_v1_20261115.mjs): trailing volume is 60 MINUTES (time based, not 60 bars); a 15-minute bar is finalised when the next bucket starts
// (a missing last minute no longer drops it); swing lines, ATR state reset inside NQ roll weeks; the 21-bar pivot window counts bars like Sierra (no minute-contiguity test); rows without a regime rank are dropped.
// Usage: ulimit -v 6000000; node scripts/swing10_regime.mjs
import { query } from '../server/db.js';
import { NORM, LEN, HIST_DAYS, MIN_PRIOR_FIRES, PERIODS, med, mean, f2, rnd, terc, loadBars, features, loadFires } from './lib/swing10Features.mjs';

function stat(a) { return { n: a.length, days: new Set(a.map((x) => x.d)).size, mean: mean(a.map((x) => x.pnl)), win: a.length ? 100 * a.filter((x) => x.pnl > 0).length / a.length : NaN }; }
function spread(rows) {   // tight minus wide; day-block CI from the shared helper, two-sided bootstrap p from our own loop
  const tight = rows.filter((r) => r.tight), wide = rows.filter((r) => !r.tight), ev = rows.map((r) => ({ date: r.d, pnl: r.pnl, group: r.tight ? 'T' : 'W' }));
  const d = mean(tight.map((r) => r.pnl)) - mean(wide.map((r) => r.pnl));
  if (tight.length < 5 || wide.length < 5) return { tight: stat(tight), wide: stat(wide), d, lo: NaN, hi: NaN, p: NaN };
  // CI and p from ONE day-blocked bootstrap (v2 used the shared helper for the CI and a separate loop for p, and they could disagree; Hydrogen High review 2)
  const byDay = new Map(); for (const e of ev) { if (!byDay.has(e.date)) byDay.set(e.date, []); byDay.get(e.date).push(e); } const Dd = [...byDay.values()]; const xs = [];
  for (let i = 0; i < 4000; i++) { const smp = []; for (let k = 0; k < Dd.length; k++) smp.push(...Dd[Math.floor(rnd() * Dd.length)]); const t = smp.filter((e) => e.group === 'T'), w = smp.filter((e) => e.group === 'W'); if (!t.length || !w.length) continue; xs.push(mean(t.map((e) => e.pnl)) - mean(w.map((e) => e.pnl))); }
  xs.sort((x, y) => x - y); const ci = { lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)] }, le = xs.filter((x) => x <= 0).length, ge = xs.filter((x) => x >= 0).length, ok = xs.length;
  const dayPnl = new Map(); for (const r of tight) dayPnl.set(r.d, (dayPnl.get(r.d) || 0) + r.pnl); const dp = [...dayPnl.values()].sort((x, y) => y - x), posDays = dp.filter((x) => x > 0).reduce((q, x) => q + x, 0);   // top-5 DAYS share of the tight arm's positive total
  const tp = tight.map((r) => r.pnl).sort((a, b) => b - a), pos = tp.filter((x) => x > 0).reduce((a, x) => a + x, 0);
  return { tight: stat(tight), wide: stat(wide), d, lo: ci.lo, hi: ci.hi, p: Math.min(1, 2 * Math.min(le, ge) / Math.max(ok, 1)), top5: pos > 0 ? tp.slice(0, 5).filter((x) => x > 0).reduce((a, x) => a + x, 0) / pos : NaN, top5d: posDays > 0 ? dp.slice(0, 5).filter((x) => x > 0).reduce((q, x) => q + x, 0) / posDays : NaN };
}
const results = {};
for (const per of PERIODS) {
  const fires = await loadFires(per); console.log(`\n=== ${per.name}: ${fires.length} fade fires (bars ${per.bars[0]}..${per.bars[1]})`);
  const D = await loadBars(per.bars), feat = features(D, fires); console.log(`bars ${D.T.length}; fires with features ${feat.size}`);
  const rows = []; for (const f of fires) { const x = feat.get(f.id); if (x && (Number.isFinite(x.wall) || x.wall === Infinity) && x.rA != null && (f.session === 'RTH' || x.rV != null)) rows.push({ ...f, ...x }); }
  // rolling tight/wide cutoff: median wall of the same session's fires in the previous 60 calendar days (past only, >= MIN_PRIOR_FIRES)
  const kept = []; for (const r of rows) { const dMs = Date.parse(r.d + 'T00:00:00Z'), pool = rows.filter((q) => q.session === r.session && q.fired_at < r.fired_at && Date.parse(q.d + 'T00:00:00Z') >= dMs - HIST_DAYS * 86400000 && q.d < r.d).map((q) => (q.wall === Infinity ? 1e9 : q.wall));
    if (pool.length < MIN_PRIOR_FIRES) continue; kept.push({ ...r, tight: Number.isFinite(r.wall) && r.wall < med(pool) }); }
  console.log(`rows with a rolling cutoff and regime ranks available: ${kept.length}`);
  const cells = {};
  for (const sess of ['RTH', 'GLOBEX']) {
    const S = kept.filter((r) => r.session === sess); console.log(`\n${sess}: N=${S.length}  ALL regimes: tight-minus-wide ${JSON.stringify((({ tight, wide, d, lo, hi }) => ({ tN: tight.n, tMean: +f2(tight.mean), wN: wide.n, wMean: +f2(wide.mean), d: +f2(d), ci: [f2(lo), f2(hi)] }))(spread(S)))}`);
    for (const [label, key] of sess === 'RTH' ? [['ATR15', 'rA']] : [['ATR15', 'rA'], ['ACTIVITY', 'rV']]) for (const t of ['low', 'mid', 'high']) {
      const sub = S.filter((r) => terc(r[key]) === t), sp = spread(sub); cells[`${sess}|${label}|${t}`] = sp;
      console.log(`  ${label} ${t.padEnd(4)}: N=${String(sub.length).padStart(4)}  tight ${String(sp.tight.n).padStart(3)} (${f2(sp.tight.mean)})  wide ${String(sp.wide.n).padStart(3)} (${f2(sp.wide.mean)})  spread ${f2(sp.d)}  CI [${f2(sp.lo)}, ${f2(sp.hi)}]  p ${f2(sp.p)}  days ${sp.tight.days}/${sp.wide.days}`);
    }
  }
  // ROBUSTNESS (descriptive, added after the Hydrogen review; not counted tests): RTH only
  const R = kept.filter((r) => r.session === 'RTH'), gm = new Map(); for (const r of R) { const k = r.setup_type; if (!gm.has(k)) gm.set(k, []); gm.get(k).push(r.pnl); }
  const dem = R.map((r) => ({ ...r, pnl: r.pnl - mean(gm.get(r.setup_type)) }));   // pnl minus the setup type's own mean: removes setup mix
  const dayEq = (rows) => { const by = new Map(); for (const r of rows) { if (!by.has(r.d)) by.set(r.d, { t: [], w: [] }); by.get(r.d)[r.tight ? 't' : 'w'].push(r.pnl); } const ds = [...by.values()].filter((x) => x.t.length && x.w.length).map((x) => mean(x.t) - mean(x.w)); return { d: mean(ds), days: ds.length }; };
  const inter = (rows) => { const hi = rows.filter((r) => terc(r.rA) === 'high'), lo = rows.filter((r) => terc(r.rA) === 'low'); const sp = (a) => mean(a.filter((r) => r.tight).map((r) => r.pnl)) - mean(a.filter((r) => !r.tight).map((r) => r.pnl));
    const days = [...new Set(rows.map((r) => r.d))], by = new Map(days.map((d) => [d, rows.filter((r) => r.d === d)])); const o = [];
    for (let i = 0; i < 1500; i++) { const smp = []; for (let k = 0; k < days.length; k++) smp.push(...by.get(days[Math.floor(rnd() * days.length)])); const h2 = smp.filter((r) => terc(r.rA) === 'high'), l2 = smp.filter((r) => terc(r.rA) === 'low'); const v = sp(h2) - sp(l2); if (Number.isFinite(v)) o.push(v); }
    o.sort((a, b) => a - b); return { d: sp(hi) - sp(lo), lo: o[Math.floor(o.length * 0.025)], hi: o[Math.floor(o.length * 0.975)] }; };
  const sp1 = (rows) => { const x = spread(rows); return `${f2(x.d)} CI [${f2(x.lo)}, ${f2(x.hi)}] (N ${x.tight.n}/${x.wide.n})`; };
  console.log(`\nROBUSTNESS RTH ${per.name} (descriptive):`);
  console.log(`  demeaned within setup type: ${sp1(dem)}`);
  const de = dayEq(R); console.log(`  day-equal-weighted spread: ${f2(de.d)} over ${de.days} days with both groups`);
  const ix = inter(R); console.log(`  interaction (spread in HIGH ATR15 minus spread in LOW): ${f2(ix.d)} CI [${f2(ix.lo)}, ${f2(ix.hi)}]`);
  for (const o of [...new Set(R.map((r) => r.origin_status))]) console.log(`  origin ${o}: ${sp1(R.filter((r) => r.origin_status === o))}`);
  console.log(`  from 2026-08-01 only: ${sp1(R.filter((r) => r.d >= '2026-08-01'))}`);
  for (const [nm, a, b] of [['open 09:30-11:00', 570, 660], ['midday 11:00-14:00', 660, 840], ['close 14:00-16:00', 840, 960]]) console.log(`  ${nm}: ${sp1(R.filter((r) => { const m = +r.fired_at.slice(11, 13) * 60 + +r.fired_at.slice(14, 16); return m >= a && m < b; }))}`);
  results[per.name] = cells;
}
console.log('\n=== COUNTED TESTS (high tercile; Holm 0.10 over 3) ===');
const T3 = ['RTH|ATR15|high', 'GLOBEX|ATR15|high', 'GLOBEX|ACTIVITY|high'], fw = results['FORWARD-ERA'], ex = results['EXPLORE-BACKFILL'];
const ps = T3.map((k) => ({ k, p: fw[k]?.p })).filter((x) => Number.isFinite(x.p)).sort((a, b) => a.p - b.p), holm = new Map(); ps.forEach((x, i) => holm.set(x.k, 0.1 / (3 - i)));
for (const k of T3) { const a = fw[k], b = ex[k]; const pass = a && b && a.tight.n >= 20 && a.wide.n >= 20 && a.d > 0 && a.lo > 0 && a.p < (holm.get(k) ?? 0) && b.d > 0 && a.top5d < 0.5;   // the prereg's top-5 condition, now by DAYS (v1 and the first v2 run omitted it; the trade version was near-vacuous)
  console.log(`${k}: forward spread ${f2(a?.d)} CI [${f2(a?.lo)}, ${f2(a?.hi)}] p ${(a?.p ?? NaN).toFixed(4)} (Holm step ${(holm.get(k) ?? NaN).toFixed(4)}), top-5 trade share ${f2(a?.top5)}, top-5 DAY share ${f2(a?.top5d)}, N ${a?.tight.n}/${a?.wide.n}; explore spread ${f2(b?.d)} (N ${b?.tight.n}/${b?.wide.n})  => ${pass ? 'PASS' : 'NOT SHOWN'}`); }
process.exit(0);
