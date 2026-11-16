// READ #1 of register row 33, TELL contrast (docs/LEVEL_CONFLUENCE_TAGS_PREREG_20261109.md amendment A2, rule 3): the cutoffs were frozen 2026-11-12 from the TAG distribution only:
// CLEAR AIR = ahead_dist_adr > 0.3784 OR behind_cross_min <= 3; NOT = everything else. Read ONCE on forward fires (V1 book, split bar rule, the setup's own exit = net_dollars), same-minute
// siblings collapsed to one event BEFORE resampling (cv-025), day-blocked bootstrap of the difference, judged at the first Holm step 0.10 / 3 = 0.0333 (two-sided). Reported as sum/N (hr-062).
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
import { dayBlockedBootstrapDeltaCI } from '../server/services/rigorDiagnostics.js';
const lookId = process.argv.includes('--no-look') ? null : await logLook({ family: 'level_confluence_tell_read_20261115', dataWindow: 'forward tell tags 2026-10-28..2026-11-13', kind: 'FORWARD', tests: 1, label: 'Row 33 read #1: tell, clear air vs not (A2 frozen cutoffs)', script: 'scripts/tell_clear_air_read.mjs', prereg: 'docs/LEVEL_CONFLUENCE_TAGS_PREREG_20261109.md#A2', ref: 'row33_tell_contrast_read1' });
console.log('look logged:', lookId);
const rows = (await query(`SELECT t.source_id, t.trade_date::text d, t.fired_at::text f, t.direction::int dir, t.ahead_dist_adr::float ahead, t.behind_cross_min::float behind, x.net_dollars::float pnl, x.status, x.exit_reason
  FROM level_confluence_tags t JOIN amt_tell_trades x ON x.id = t.source_id WHERE t.setup = 'TELL' AND x.net_dollars IS NOT NULL ORDER BY t.fired_at`)).rows;
const clear = (r) => (r.ahead != null && r.ahead > 0.3784) || (r.behind != null && r.behind <= 3);
// Three ways to collapse same-minute same-direction siblings (cv-025). A sibling pair CAN carry different tags (561 NOT -28.5 / 563 CLEAR +470, 2026-11-05 10:37), so averaging a pair
// into the first fire's tag was WRONG (found by Claude's independent SQL check, 2026-11-15) and is dropped. PRIMARY = FIRST fire of each minute+direction, its own tag and its own pnl (the first
// fire is the one a trader could take); SENSITIVITY = all fires uncollapsed (day-blocking still applies). The primary was chosen after seeing the mismatch, so all variants are printed.
const mins = new Map(); for (const r of rows) { const k = `${r.f.slice(0, 16)}|${r.dir}`; if (!mins.has(k)) mins.set(k, []); mins.get(k).push(r); }
const mk = (r) => ({ date: r.d, f: r.f, group: clear(r) ? 'CLEAR' : 'NOT', pnl: r.pnl });
const VARIANTS = { 'PRIMARY first fire per minute+direction': [...mins.values()].map((g) => mk(g[0])), 'SENSITIVITY all fires uncollapsed': rows.map(mk) };
const mean = (a) => (a.length ? a.reduce((x, y) => x + y.pnl, 0) / a.length : NaN), f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
const grp = (g, s) => s.filter((e) => e.group === g), days = (a) => new Set(a.map((e) => e.date)).size;
console.log(`tag rows with a tell outcome ${rows.length}`);
let primary = null;
for (const [name, ev] of Object.entries(VARIANTS)) {
  console.log(`\n=== ${name}: events ${ev.length}`);
  for (const g of ['CLEAR', 'NOT']) console.log(`${g}: N ${grp(g, ev).length} days ${days(grp(g, ev))} mean ${f2(mean(grp(g, ev)))} sum ${f2(grp(g, ev).reduce((a, e) => a + e.pnl, 0))} win% ${f2(100 * grp(g, ev).filter((e) => e.pnl > 0).length / grp(g, ev).length)}`);
  const delta = mean(grp('CLEAR', ev)) - mean(grp('NOT', ev)), ci = dayBlockedBootstrapDeltaCI(ev, `tell_clear_air_read1|${name}`, { groupA: 'NOT', groupB: 'CLEAR', iters: 5000 });
  const byDay = new Map(); for (const e of ev) { if (!byDay.has(e.date)) byDay.set(e.date, []); byDay.get(e.date).push(e); } const D = [...byDay.values()];
  let seed = 99; const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; }; let le = 0, ge = 0, ok = 0;
  for (let i = 0; i < 10000; i++) { const s = []; for (let k = 0; k < D.length; k++) s.push(...D[Math.floor(rnd() * D.length)]); const c = s.filter((e) => e.group === 'CLEAR'), n = s.filter((e) => e.group === 'NOT'); if (!c.length || !n.length) continue; ok++; const d = mean(c) - mean(n); if (d <= 0) le++; if (d >= 0) ge++; }
  const p2 = Math.min(1, 2 * Math.min(le, ge) / ok);
  console.log(`CLEAR minus NOT: ${f2(delta)} dollars/event; day-block 95% CI [${f2(ci.lo)}, ${f2(ci.hi)}]; two-sided p ${p2.toFixed(4)} (Holm step 1 = 0.0333)`);
  const half = Math.floor(ev.length / 2), h1 = ev.slice(0, half), h2 = ev.slice(half);
  console.log(`halves: first ${f2(mean(grp('CLEAR', h1)) - mean(grp('NOT', h1)))} (CLEAR ${grp('CLEAR', h1).length}/NOT ${grp('NOT', h1).length}), second ${f2(mean(grp('CLEAR', h2)) - mean(grp('NOT', h2)))} (CLEAR ${grp('CLEAR', h2).length}/NOT ${grp('NOT', h2).length})`);
  const top = [...byDay.entries()].map(([d, a]) => [d, a.reduce((x, e) => x + e.pnl, 0)]).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 5).map((x) => x[0]), rest = ev.filter((e) => !top.includes(e.date));
  console.log(`without the 5 largest |day| P&L days: ${f2(mean(grp('CLEAR', rest)) - mean(grp('NOT', rest)))} (CLEAR ${grp('CLEAR', rest).length}/NOT ${grp('NOT', rest).length}); without the single largest |trade|: ${(() => { const big = [...ev].sort((a, b) => Math.abs(b.pnl) - Math.abs(a.pnl))[0], r2 = ev.filter((e) => e !== big); return `${f2(mean(grp('CLEAR', r2)) - mean(grp('NOT', r2)))} (dropped ${big.group} ${f2(big.pnl)} on ${big.date})`; })()}`);
  if (!primary) primary = { pass: ci.lo > 0 && p2 < 0.0333, fail: ci.hi < 0 && p2 < 0.0333 };
}
console.log(`\nVERDICT (PRIMARY, Holm step 1): ${primary.pass ? 'PASS (clear air better)' : primary.fail ? 'CLEAR AIR WORSE (significant)' : 'NOT SHOWN'}`);
process.exit(0);
