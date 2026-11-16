// Gap-state flip test: docs/GAP_FILL_FLIP_PREREG_20261116.md (look 359). Sealed window 2025-05-17..2026-06-14 is never read.
// Usage: ulimit -v 6000000; node scripts/gap_fill_flip.mjs
import fs from 'node:fs';
import { query } from '../server/db.js';
const LARGE = process.argv[2] === 'large';   // prereg A1: only large-gap sessions, CURRENT-state flags (two consecutive closes beyond the level)
const CSV = new URL('../scratch/row34_20261112/row34_vac_onsets.csv', import.meta.url).pathname, BOOT = 3000;
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN), f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
let seed = 20261116; const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
const lines = fs.readFileSync(CSV, 'utf8').trim().split('\n'), ix = Object.fromEntries(lines[0].split(',').map((h, i) => [h, i]));
let ev = lines.slice(1).map((l) => { const c = l.split(','); return { corpus: c[ix.corpus], d: c[ix.date], trk: c[ix.trk], side: Number(c[ix.side]), ts: c[ix.ts], net: Number(c[ix.net]) }; }).filter((e) => e.trk === 'GBX' && (e.side === 1 || e.side === -1) && Number.isFinite(e.net) && !(e.d >= '2025-05-17' && e.d <= '2026-06-14'));
console.log(`Globex onsets ${ev.length}: ${JSON.stringify(Object.fromEntries([...new Set(ev.map((e) => e.corpus))].map((c) => [c, ev.filter((e) => e.corpus === c).length])))}`);
const sessStart = (ts) => { const d = ts.slice(0, 10), h = +ts.slice(11, 13), t = new Date(d + 'T00:00:00Z'); if (h < 18) t.setUTCDate(t.getUTCDate() - 1); return t.toISOString().slice(0, 10) + ' 18:00:00'; };
// bars for every needed session: from the previous RTH close through the session's end; month-free approach: one query per distinct session
const sessions = [...new Set(ev.map((e) => sessStart(e.ts)))].sort(), info = new Map();
for (const s0 of sessions) {
  const lo = new Date(s0.replace(' ', 'T') + 'Z'); lo.setUTCDate(lo.getUTCDate() - 4); const loS = lo.toISOString().slice(0, 10) + ' 00:00:00', hiD = new Date(s0.replace(' ', 'T') + 'Z'); hiD.setUTCHours(hiD.getUTCHours() + 16); const hiS = hiD.toISOString().slice(0, 19).replace('T', ' ');
  const bars = (await query(`SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS') t, open::float o, close::float c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp ORDER BY ts`, [loS, hiS])).rows;
  const before = bars.filter((b) => b.t < s0 && +b.t.slice(11, 13) * 60 + +b.t.slice(14, 16) >= 570 && +b.t.slice(11, 13) * 60 + +b.t.slice(14, 16) < 960), pcBar = before[before.length - 1], sess = bars.filter((b) => b.t >= s0);
  if (!pcBar || !sess.length) continue; info.set(s0, { pc: pcBar.c, o0: sess[0].o, sess });
}
const rows = []; let skipped = 0;
for (const e of ev) { const s = info.get(sessStart(e.ts)); if (!s) { skipped++; continue; } const g = Math.sign(s.o0 - s.pc); if (g === 0) { skipped++; continue; }
  const cutoff = new Date(e.ts.replace(' ', 'T').slice(0, 19) + 'Z'); cutoff.setUTCMinutes(cutoff.getUTCMinutes() - 1); const lim = cutoff.toISOString().slice(0, 16).replace('T', ' ');   // bars with ts <= floor(ts) - 1 minute
  const done = s.sess.filter((b) => b.t.slice(0, 16) <= lim), pm = s.o0 + (s.o0 - s.pc);
  const filled = done.some((b) => (g > 0 ? b.c <= s.pc : b.c >= s.pc)), extended = done.some((b) => (g > 0 ? b.c >= pm : b.c <= pm));
  const c1 = done[done.length - 1], c2 = done[done.length - 2], failNow = !!(c1 && c2 && (g > 0 ? c1.c <= s.pc && c2.c <= s.pc : c1.c >= s.pc && c2.c >= s.pc)), extNow = !!(c1 && c2 && (g > 0 ? c1.c >= pm && c2.c >= pm : c1.c <= pm && c2.c <= pm));
  rows.push({ corpus: e.corpus, d: e.d, net: e.net, w: e.side === g, filled: LARGE ? failNow : filled, extended: LARGE ? extNow : extended, gapAbs: Math.abs(s.o0 - s.pc), s0: sessStart(e.ts) }); }
if (LARGE) {   // keep only sessions whose |gap| is in the top third of the previous 60 sessions of the same corpus (past only)
  const keep = new Set(); for (const corpus of [...new Set(rows.map((r) => r.corpus))]) { const ss = [...new Map(rows.filter((r) => r.corpus === corpus).map((r) => [r.s0, r.gapAbs])).entries()].sort((a, b) => (a[0] < b[0] ? -1 : 1));
    ss.forEach(([s0, g], j) => { const pool = ss.slice(Math.max(0, j - 60), j).map((x) => x[1]).sort((a, b) => a - b); if (pool.length >= 30 && g >= pool[Math.floor(pool.length * 2 / 3)]) keep.add(s0); }); }
  const before = rows.length; for (let i = rows.length - 1; i >= 0; i--) if (!keep.has(rows[i].s0)) rows.splice(i, 1); console.log(`LARGE-GAP mode: ${keep.size} large-gap sessions, ${rows.length} of ${before} events kept; states are CURRENT (two consecutive closes beyond the level)`); }
console.log(`events with gap context ${rows.length} (skipped ${skipped}: no bars or zero gap)`);
const m = (a) => mean(a.map((r) => r.net));
const spr = (rs, flag) => { const s = rs.filter((r) => r[flag] && !(r.filled && r.extended)); return m(s.filter((r) => !r.w)) - m(s.filter((r) => r.w)); };
const alwStatic = (rs) => rs.filter((r) => r.w), alwDyn = (rs) => rs.filter((r) => (r.w && !r.filled) || (!r.w && r.filled));
function boot(rs, fn) { const by = new Map(); for (const r of rs) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(r); } const days = [...by.values()], xs = [];
  for (let i = 0; i < BOOT; i++) { const s = []; for (let k = 0; k < days.length; k++) s.push(...days[Math.floor(rnd() * days.length)]); const v = fn(s); if (Number.isFinite(v)) xs.push(v); }
  xs.sort((a, b) => a - b); const le = xs.filter((x) => x <= 0).length, ge = xs.filter((x) => x >= 0).length; return { lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)], p: Math.min(1, 2 * (Math.min(le, ge) + 1) / (xs.length + 1)), days: days.length }; }
const res = {};
for (const corpus of [...new Set(rows.map((r) => r.corpus))]) {
  const rs = rows.filter((r) => r.corpus === corpus); console.log(`\n=== ${corpus}: ${rs.length} events, ${new Set(rs.map((r) => r.d)).size} sessions; filled at the event ${rs.filter((r) => r.filled).length} (${(100 * rs.filter((r) => r.filled).length / rs.length).toFixed(0)}%), extended ${rs.filter((r) => r.extended).length}`);
  const cell = (nm, s) => console.log(`   ${nm.padEnd(26)} N ${String(s.length).padStart(4)}  mean net ${f2(m(s))}`);
  cell('WITH, not filled', rs.filter((r) => r.w && !r.filled)); cell('AGAINST, not filled', rs.filter((r) => !r.w && !r.filled)); cell('WITH, FILLED', rs.filter((r) => r.w && r.filled && !r.extended)); cell('AGAINST, FILLED', rs.filter((r) => !r.w && r.filled && !r.extended));
  cell('WITH, EXTENDED (placebo)', rs.filter((r) => r.w && r.extended && !r.filled)); cell('AGAINST, EXTENDED (placebo)', rs.filter((r) => !r.w && r.extended && !r.filled));
  if (rs.length < 20) { console.log('   too few events for a test'); continue; }
  const t1 = boot(rs, (s) => spr(s, 'filled')), dd = boot(rs, (s) => spr(s, 'filled') - spr(s, 'extended')), t2 = boot(rs, (s) => m(alwDyn(s)) - m(alwStatic(s)));
  const sf = spr(rs, 'filled'), se = spr(rs, 'extended'), d2 = m(alwDyn(rs)) - m(alwStatic(rs)), mde = 2.8 * (t1.hi - t1.lo) / 3.92;
  console.log(`   T1a spread_fill (AGAINST - WITH after a real fill) ${f2(sf)}  CI [${f2(t1.lo)}, ${f2(t1.hi)}] p ${t1.p.toFixed(4)}   (80%-power MDE about ${f2(mde)} pts)`);
  console.log(`   placebo spread_ext (after the mirror level) ${f2(se)}   T1b spread_fill - spread_ext ${f2(sf - se)}  CI [${f2(dd.lo)}, ${f2(dd.hi)}] p ${dd.p.toFixed(4)}`);
  console.log(`   T2 mean net per event, DYNAMIC allowed (${alwDyn(rs).length}) minus STATIC allowed (${alwStatic(rs).length}) ${f2(d2)}  CI [${f2(t2.lo)}, ${f2(t2.hi)}] p ${t2.p.toFixed(4)}`);
  const nights = (f) => { const by = new Map(); for (const r of f(rs)) by.set(r.d, (by.get(r.d) || 0) + r.net); return mean([...by.values()]); }; console.log(`   (descriptive) mean per-night total: dynamic ${f2(nights(alwDyn))}  static ${f2(nights(alwStatic))}`);
  res[corpus] = { sf, se, t1, dd, t2, d2 };
}
console.log('\n=== VERDICT (both corpora must agree; Holm 0.10 over T1, T2 within a corpus) ===');
let ok = true; for (const c of Object.keys(res)) { const r = res[c], p1 = Math.max(r.t1.p, r.dd.p), ps = [{ k: 't1', p: p1 }, { k: 't2', p: r.t2.p }].sort((a, b) => a.p - b.p), h = {}; let run = 0; ps.forEach((x, i) => { run = Math.max(run, Math.min(1, x.p * (2 - i))); h[x.k] = run; });
  const t1ok = r.t1.lo > 0 && r.dd.lo > 0 && h.t1 < 0.10, t2ok = r.t2.lo > 0 && h.t2 < 0.10; console.log(`${c}: T1 ${t1ok ? 'PASS' : 'not shown'} (Holm ${h.t1.toFixed(3)}), T2 ${t2ok ? 'PASS' : 'not shown'} (Holm ${h.t2.toFixed(3)})`); ok = ok && t1ok && t2ok; }
console.log(`OVERALL: ${ok ? 'PASS (a fill-aware gate beats the static gate in both corpora)' : 'NOT SHOWN (the gate stays; 2026-11-15 is recorded as one case)'}`);
process.exit(0);
