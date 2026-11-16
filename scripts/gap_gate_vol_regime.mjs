// Does 'trade with the gap' flip when GARCH volatility is high? docs/GAP_GATE_VOL_REGIME_PREREG_20261116.md (look 357). Sealed window 2025-05-17..2026-06-14 events are dropped defensively.
// Usage: ulimit -v 6000000; node scripts/gap_gate_vol_regime.mjs
import fs from 'node:fs';
import { query } from '../server/db.js';
const CSV = new URL('../scratch/fable_review_20261112/globex_night_drivers_events.csv', import.meta.url).pathname, HIST = 250, MIN_PRIOR = 60, BOOT = 3000;
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN), f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
let seed = 1116; const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
const lines = fs.readFileSync(CSV, 'utf8').trim().split('\n'), head = lines[0].split(','), ix = Object.fromEntries(head.map((h, i) => [h, i]));
let ev = lines.slice(1).map((l) => { const c = l.split(','); return { corpus: c[ix.corpus], d: c[ix.date], gap: c[ix.gap], net: Number(c[ix.net]) }; }).filter((e) => Number.isFinite(e.net) && (e.gap === 'WITH' || e.gap === 'AGAINST'));
const sealed = ev.filter((e) => e.d >= '2025-05-17' && e.d <= '2026-06-14').length; ev = ev.filter((e) => !(e.d >= '2025-05-17' && e.d <= '2026-06-14'));
console.log(`events ${ev.length} (dropped ${sealed} inside the sealed window); corpora ${JSON.stringify(Object.fromEntries([...new Set(ev.map((e) => e.corpus))].map((c) => [c, ev.filter((e) => e.corpus === c).length])))}`);
const g = (await query(`SELECT signal_name d, (notes::jsonb ->> 'scale')::float s FROM performance_audit WHERE signal_type = 'GARCH_VOL_SCALE' AND signal_name ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' ORDER BY signal_name`)).rows.filter((r) => Number.isFinite(r.s));
const dates = g.map((r) => r.d), scale = new Map(g.map((r) => [r.d, r.s])); console.log(`GARCH scale rows ${g.length} (${dates[0]}..${dates[dates.length - 1]})`);
const terc = (d) => { const j = dates.indexOf(d); if (j < MIN_PRIOR) return null; const pool = dates.slice(Math.max(0, j - HIST), j).map((x) => scale.get(x)), v = scale.get(d); if (v == null) return null; const r = pool.filter((x) => x < v).length / pool.length; return r < 1 / 3 ? 'low' : r < 2 / 3 ? 'mid' : 'high'; };
for (const e of ev) { e.t = terc(e.d); e.sc = scale.get(e.d); } const usable = ev.filter((e) => e.t);
console.log(`usable (GARCH tercile known): ${usable.length}; no scale for ${ev.length - usable.length}`);
const sp = (a) => { const w = a.filter((e) => e.gap === 'WITH').map((e) => e.net), x = a.filter((e) => e.gap === 'AGAINST').map((e) => e.net); return w.length && x.length ? mean(w) - mean(x) : NaN; };
function boot(rows, fn) { const by = new Map(); for (const r of rows) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(r); } const days = [...by.values()], xs = [];
  for (let i = 0; i < BOOT; i++) { const s = []; for (let k = 0; k < days.length; k++) s.push(...days[Math.floor(rnd() * days.length)]); const v = fn(s); if (Number.isFinite(v)) xs.push(v); }
  xs.sort((a, b) => a - b); const le = xs.filter((x) => x <= 0).length, ge = xs.filter((x) => x >= 0).length; return { lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)], p: Math.min(1, 2 * (Math.min(le, ge) + 1) / (xs.length + 1)), days: days.length }; }
const res = {};
for (const corpus of [...new Set(usable.map((e) => e.corpus))]) {
  const rows = usable.filter((e) => e.corpus === corpus); res[corpus] = {}; console.log(`\n=== ${corpus}: ${rows.length} events, ${new Set(rows.map((e) => e.d)).size} sessions`);
  for (const t of ['low', 'mid', 'high']) { const a = rows.filter((e) => e.t === t), b = boot(a, sp); res[corpus][t] = { s: sp(a), b, n: a.length }; console.log(`  ${t.padEnd(4)}: N ${String(a.length).padStart(4)} (with ${a.filter((e) => e.gap === 'WITH').length} / against ${a.filter((e) => e.gap === 'AGAINST').length})  mean with ${f2(mean(a.filter((e) => e.gap === 'WITH').map((e) => e.net)))}  against ${f2(mean(a.filter((e) => e.gap === 'AGAINST').map((e) => e.net)))}  SPREAD ${f2(sp(a))}  day-block CI [${f2(b.lo)}, ${f2(b.hi)}]`); }
  const t1 = boot(rows, (s) => sp(s.filter((e) => e.t === 'high')) - sp(s.filter((e) => e.t !== 'high'))), t2 = boot(rows, (s) => sp(s.filter((e) => e.t === 'high')) - sp(s.filter((e) => e.t === 'low')));
  res[corpus].t1 = { d: sp(rows.filter((e) => e.t === 'high')) - sp(rows.filter((e) => e.t !== 'high')), ...t1 }; res[corpus].t2 = { d: sp(rows.filter((e) => e.t === 'high')) - sp(rows.filter((e) => e.t === 'low')), ...t2 };
  console.log(`  T1 spread(HIGH) - spread(not HIGH) ${f2(res[corpus].t1.d)} CI [${f2(t1.lo)}, ${f2(t1.hi)}] p ${t1.p.toFixed(4)}    T2 spread(HIGH) - spread(LOW) ${f2(res[corpus].t2.d)} CI [${f2(t2.lo)}, ${f2(t2.hi)}] p ${t2.p.toFixed(4)}`);
}
console.log('\n=== VERDICT (both corpora must agree; Holm 0.10 over T1, T2 within each corpus) ===');
let ok = true; const names = Object.keys(res);
for (const c of names) { const r = res[c], ps = [{ k: 't1', p: r.t1.p }, { k: 't2', p: r.t2.p }].sort((a, b) => a.p - b.p), h = {}; let run = 0; ps.forEach((x, i) => { run = Math.max(run, Math.min(1, x.p * (2 - i))); h[x.k] = run; });
  const mde = 2.8 * (r.t2.hi - r.t2.lo) / 3.92, lower = r.t2.hi < 0 || (r.t2.d < 0 && h.t2 < 0.10), fresh = !/^EXPLORE/i.test(c) ? r.high.s <= 0 : true; console.log(`${c}: T1 HIGH-vs-rest ${f2(r.t1.d)} (Holm p ${h.t1.toFixed(3)}); T2 HIGH-vs-LOW ${f2(r.t2.d)} (Holm p ${h.t2.toFixed(3)}, 80%-power MDE about ${f2(mde)} points); HIGH spread ${f2(r.high.s)}  => ${lower && fresh ? 'consistent with a volatility switch' : 'no volatility switch shown'}`); ok = ok && lower && fresh; }
console.log(`OVERALL: ${ok ? 'PASS (the gap gate has a volatility switch in both corpora)' : 'NOT SHOWN (keep the gate as is, keep the counterfactual tally)'}`);
// descriptive: the live gate's tally since go-live (recorded counterfactual outcomes)
const t = (await query(`SELECT COALESCE(order_state, 'LINKED?') st, count(*)::int n, round(avg(net_stop25)::numeric, 1)::float m, round(sum(net_stop25)::numeric, 0)::float s FROM vacuum_live_events WHERE track = 'GBX' AND taken AND fired_at >= '2026-11-12 21:17' AND outcome_at IS NOT NULL GROUP BY 1 ORDER BY 1`)).rows;
console.log('\nlive gate tally since 2026-11-12 21:17 (recorded counterfactual outcomes, points):'); for (const r of t) console.log(`  ${r.st}: ${r.n} events, mean ${r.m}, sum ${r.s}`);
process.exit(0);
