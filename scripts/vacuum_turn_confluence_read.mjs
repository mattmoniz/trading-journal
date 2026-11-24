// Row 33 read (docs/LEVEL_CONFLUENCE_TAGS_PREREG_20261109.md amendment A3, frozen 2026-11-24 09:33 ET before any outcome): VACUUM clear air vs not, per session.
// Outcome = net_nostop (the setup's own 30-bar exit, $2 RT). First fire per minute+direction (cv-025, as the tell read). Day-block bootstrap. GBX two-sided, RTH one-sided; Holm step 1 = 0.0333.
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
const CUT = { GBX: 0.2912, RTH: 0.3840 };
console.log('look', await logLook({ family: 'level_confluence_vacuum_read_20261124', dataWindow: 'forward vacuum tags 2026-11-09..2026-11-23', kind: 'FORWARD', tests: 2, label: 'Row 33: vacuum clear air vs not, GBX two-sided + RTH one-sided (A3 frozen cutoffs)', script: 'scripts/vacuum_turn_confluence_read.mjs', prereg: 'docs/LEVEL_CONFLUENCE_TAGS_PREREG_20261109.md#A3', claimSlug: 'row33_vacuum_contrast_20261124', ref: 'row33_vacuum_contrast_read1' }));
const rows = (await query(`SELECT t.track, t.trade_date::text d, to_char(t.fired_at,'YYYY-MM-DD HH24:MI') f, t.direction::int dir, t.ahead_dist_adr::float ahead, t.behind_cross_min::float behind, v.net_nostop::float pnl
  FROM level_confluence_tags t JOIN vacuum_live_events v ON v.id = t.source_id WHERE t.setup = 'VACUUM' AND v.net_nostop IS NOT NULL ORDER BY t.fired_at`)).rows;
const mean = (a) => a.reduce((x, y) => x + y.pnl, 0) / a.length, f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
let seed = 20261124; const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
for (const track of ['GBX', 'RTH']) for (const nullClear of [false, true]) {
  const clear = (r) => (r.ahead == null ? nullClear : r.ahead > CUT[track]) || (r.behind != null && r.behind <= 3);
  const mins = new Map(); for (const r of rows.filter((x) => x.track === track)) { const k = `${r.f}|${r.dir}`; if (!mins.has(k)) mins.set(k, r); }
  const ev = [...mins.values()].map((r) => ({ d: r.d, g: clear(r) ? 'C' : 'N', pnl: r.pnl }));
  const C = ev.filter((e) => e.g === 'C'), N = ev.filter((e) => e.g === 'N'), delta = mean(C) - mean(N);
  const byDay = new Map(); for (const e of ev) { if (!byDay.has(e.d)) byDay.set(e.d, []); byDay.get(e.d).push(e); } const Dd = [...byDay.values()];
  const bs = []; for (let i = 0; i < 10000; i++) { const s = []; for (let k = 0; k < Dd.length; k++) s.push(...Dd[Math.floor(rnd() * Dd.length)]); const c = s.filter((e) => e.g === 'C'), n = s.filter((e) => e.g === 'N'); if (c.length && n.length) bs.push(mean(c) - mean(n)); } bs.sort((a, b) => a - b);
  const pLe = bs.filter((x) => x <= 0).length / bs.length, pGe = bs.filter((x) => x >= 0).length / bs.length, p = track === 'GBX' ? Math.min(1, 2 * Math.min(pLe, pGe)) : pLe;
  const half = Math.floor(ev.length / 2), h = (a) => { const c = a.filter((e) => e.g === 'C'), n = a.filter((e) => e.g === 'N'); return c.length && n.length ? mean(c) - mean(n) : NaN; };
  console.log(`\n${track} ${nullClear ? 'SENSITIVITY (no level ahead = clear)' : 'PRIMARY'}: events ${ev.length}; CLEAR N ${C.length} days ${new Set(C.map((e) => e.d)).size} mean ${f2(mean(C))} | NOT N ${N.length} days ${new Set(N.map((e) => e.d)).size} mean ${f2(mean(N))}`);
  console.log(`  CLEAR minus NOT ${f2(delta)} $/event; day-block 95% CI [${f2(bs[Math.floor(0.025 * bs.length)])}, ${f2(bs[Math.floor(0.975 * bs.length)])}]; ${track === 'GBX' ? 'two-sided' : 'one-sided'} p ${p.toFixed(4)} (Holm step 1 0.0333); halves ${f2(h(ev.slice(0, half)))} / ${f2(h(ev.slice(half)))}`);
  if (!nullClear) console.log(`  VERDICT ${track}: ${p < 0.0333 ? (delta > 0 ? 'CLEAR AIR BETTER (passes step 1)' : 'CLEAR AIR WORSE (significant)') : 'NOT SHOWN'}`);
}
process.exit(0);
