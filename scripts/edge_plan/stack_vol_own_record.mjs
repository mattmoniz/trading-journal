// The stack volume break's OWN record (register row 318, section 10 of docs/GOOD_LIST_R2B_PREREG_20261205.md): how the app's own
// STACK_VOL_BREAK_LIVE_LONG / _SHORT rows have done since the detector went live (hr-057: active_setups answers "how does this system's own
// setup perform"; it is not a ten-year verdict). Described, post hoc, not a test. Logs its look first (hr-023). Not a blind stream.
// Filters: the pipeline's REAL_TRADE_FILTER (imported, hr-022), cluster primaries only (hr-007), rows fired 16:00-18:00 before 2026-09-17 dropped (cv-051);
// figures on each side of the 2026-10-12 boundary are printed apart (hr-061); $ per trade = sum / N, the day-block interval only for the range (hr-062).
// Usage: node scripts/edge_plan/stack_vol_own_record.mjs
import { query } from '../../server/db.js';
import { REAL_TRADE_FILTER } from '../backtest_setup_status.mjs';
import { dayBlockedBootstrapCI } from '../../server/services/rigorDiagnostics.js';
import { logLook } from '../lib/look_ledger.mjs';

const look = await logLook({ family: 'good_list_r2b_20261205', dataWindow: "active_setups STACK_VOL_BREAK_LIVE_* real rows (ACTIVE + SHADOW), 2026-07..2026-12-05 (the app's own log)", kind: 'EXPLORE', tests: 0,
  label: "Row 318: the stack volume break's own five-month record (described; the ten-year test needs the level table rebuilt)", script: 'scripts/edge_plan/stack_vol_own_record.mjs',
  prereg: 'docs/GOOD_LIST_R2B_PREREG_20261205.md', claimSlug: 'good_list_r2b_20261205', ref: 'good_list_r2b_20261205_stackvol_own1', notes: { post_hoc: true } });
console.log('look', look);
const all = (await query(`
  SELECT id, setup_type, trade_date::text AS date, origin_status, is_rth, is_cluster_primary, actual_pnl::float AS pnl, resolution,
         entry_zone_low::float AS entry, t1_level::float AS t1, stop_level::float AS stop,
         (EXTRACT(hour FROM fired_at) * 60 + EXTRACT(minute FROM fired_at))::int AS mod
  FROM active_setups WHERE setup_type LIKE 'STACK_VOL_BREAK_LIVE%' AND ${REAL_TRADE_FILTER} AND actual_pnl IS NOT NULL`)).rows;
const flood = (r) => r.date < '2026-09-17' && r.mod >= 960 && r.mod < 1080;
const rows = all.filter((r) => r.is_cluster_primary !== false && !flood(r));
console.log(`resolved real rows ${all.length}; dropped as cluster siblings ${all.filter((r) => r.is_cluster_primary === false).length}, as 16:00-18:00 rows before 09-17 ${all.filter(flood).length}; kept ${rows.length}`);
const tgt = rows.filter((r) => /T1|TARGET/i.test(r.resolution || '') && r.t1 != null && r.entry != null && Math.abs(r.t1 - r.entry) > 1).map((r) => Math.abs(r.pnl) / Math.abs(r.t1 - r.entry)).sort((a, b) => a - b);
console.log(`unit check: on ${tgt.length} target exits, |P&L| / |target - entry| has median ${tgt.length ? tgt[Math.floor(tgt.length / 2)].toFixed(2) : 'n/a'} (1 = points, 2 = dollars for one MNQ)`);
const line = (name, q) => {
  if (!q.length) { console.log(`   ${name}: n 0`); return; }
  const sum = q.reduce((a, r) => a + r.pnl, 0), wins = q.filter((r) => r.pnl > 0).length, days = new Set(q.map((r) => r.date)).size;
  const ci = q.length >= 20 ? dayBlockedBootstrapCI(q, `stackvol|${name}`, { level: 0.90 }) : null;
  const byDay = {}; for (const r of q) byDay[r.date] = (byDay[r.date] || 0) + r.pnl; const best = Object.values(byDay).sort((a, b) => b - a).slice(0, 5).reduce((a, c) => a + c, 0);
  console.log(`   ${name}: n ${q.length} on ${days} days | total ${sum.toFixed(1)} | per trade ${(sum / q.length).toFixed(2)}${ci ? ` [90% day-block ${Number(ci.lo ?? ci.low ?? ci[0]).toFixed(2)}, ${Number(ci.hi ?? ci.high ?? ci[1]).toFixed(2)}]` : ' (under 20: not decisive)'} | wins ${(wins / q.length).toFixed(2)} | without the 5 best days ${(sum - best).toFixed(1)}`);
};
line('ALL', rows);
for (const [nm, f] of [['long', (r) => r.setup_type.endsWith('LONG')], ['short', (r) => r.setup_type.endsWith('SHORT')], ['cash hours', (r) => r.is_rth === true], ['overnight', (r) => r.is_rth === false],
  ['took real Sim1 orders (ACTIVE)', (r) => r.origin_status === 'ACTIVE'], ['logged only (SHADOW)', (r) => r.origin_status === 'SHADOW'],
  ['before 2026-10-12', (r) => r.date < '2026-10-12'], ['from 2026-10-12', (r) => r.date >= '2026-10-12'], ['last six weeks (from 2026-10-24)', (r) => r.date >= '2026-10-24']]) line(nm, rows.filter(f));
console.log('   by month: ' + [...new Set(rows.map((r) => r.date.slice(0, 7)))].sort().map((m) => { const q = rows.filter((r) => r.date.startsWith(m)); return `${m}: n ${q.length}, ${q.reduce((a, r) => a + r.pnl, 0).toFixed(0)}`; }).join(' | '));
const st = (await query(`SELECT DISTINCT ON (signal_name) signal_name, run_date::text, sample_size, win_rate::float, ev_per_trade::float, recommendation FROM performance_audit
  WHERE signal_type = 'SETUP_STATUS' AND signal_name LIKE 'STACK_VOL_BREAK_LIVE%' ORDER BY signal_name, run_date DESC, id DESC`)).rows;
for (const s of st) console.log(`   pipeline SETUP_STATUS ${s.signal_name} (${s.run_date}): n ${s.sample_size}, wins ${s.win_rate}, per trade ${s.ev_per_trade}, ${s.recommendation}`);
process.exit(0);
