// READ of the entry drift guard's log-only period, exactly as docs/ENTRY_DRIFT_GUARD_PREREG_20261112.md ("The read"): the first 30 guard rows (LOG_ONLY) whose setup has a FILLED entry order.
// miss = d * (avg fill - model price); large miss = miss > half the planned risk (|model - stop|); ENFORCE is recommended only if the would-skip set holds EVERY large miss AND the
// would-skip set's mean actual_pnl is not better than the kept set's by more than 1 dollar per signal. No large miss in the 30 = CONTINUE to 60. Counts all 40 rows beside it as printed context.
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
const lookId = process.argv.includes('--no-look') ? null : await logLook({ family: 'entry_drift_guard_read_20261115', dataWindow: 'forward, LOG_ONLY guard rows 2026-11-12..', kind: 'FORWARD', tests: 1, label: 'Entry drift guard read #1 at 30 filled entries', script: 'scripts/drift_guard_read.mjs', prereg: 'docs/ENTRY_DRIFT_GUARD_PREREG_20261112.md', ref: 'drift_guard_read_1' });
console.log('look logged:', lookId);
const rows = (await query(`SELECT g.setup_id, g.setup_type, g.checked_at::text checked_at, g.model_px::float model_px, g.stop_px::float stop_px, g.r, g.cut, g.would_skip, g.stale, g.ref_px::float ref_px,
    e.side, e.avg_fill_price::float fill, a.actual_pnl::float pnl, a.resolution_method
  FROM entry_drift_guard_log g JOIN LATERAL (SELECT side, avg_fill_price FROM order_placements o WHERE o.setup_id = g.setup_id AND o.purpose = 'ENTRY' AND o.status = 'FILLED' ORDER BY id LIMIT 1) e ON true
  JOIN active_setups a ON a.id = g.setup_id WHERE g.mode = 'LOG_ONLY' ORDER BY g.checked_at, g.id`)).rows;
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);
const ann = rows.map((r) => { const d = r.side === 'BUY' ? 1 : -1, risk = Math.abs(r.model_px - r.stop_px), miss = d * (r.fill - r.model_px); return { ...r, d, risk, miss, missShare: miss / risk, large: miss > 0.5 * risk }; });
const first = ann.slice(0, 30), f = (n) => (n == null ? 'n/a' : n.toFixed(2));
const report = (name, s) => {
  const large = s.filter((x) => x.large), skip = s.filter((x) => x.would_skip), kept = s.filter((x) => !x.would_skip), pnl = (a) => mean(a.filter((x) => x.pnl != null).map((x) => x.pnl));
  const allLargeFlagged = large.every((x) => x.would_skip), pnlOk = skip.length === 0 || (pnl(skip) ?? -Infinity) - (pnl(kept) ?? 0) <= 1;
  console.log(`\n${name}: n=${s.length}  large misses ${large.length}  would-skip ${skip.length}  stale ${s.filter((x) => x.stale).length}  pnl present ${s.filter((x) => x.pnl != null).length}`);
  console.log(`  miss share of planned risk: mean ${f(mean(s.map((x) => x.missShare)))}  max ${f(Math.max(...s.map((x) => x.missShare)))}  r: mean ${f(mean(s.map((x) => x.r)))} max ${f(Math.max(...s.map((x) => x.r)))}  cut ${f(s[0]?.cut)}`);
  console.log(`  mean pnl: large-miss ${f(pnl(large))} (n ${large.length}), others ${f(pnl(s.filter((x) => !x.large)))}, kept ${f(pnl(kept))}`);
  for (const x of large) console.log(`    LARGE setup ${x.setup_id} ${x.setup_type} ${x.checked_at.slice(0, 16)} r ${f(x.r)} (cut ${f(x.cut)}) miss ${f(x.miss)} pts = ${f(x.missShare)} of risk ${f(x.risk)}  pnl ${f(x.pnl)}`);
  const verdict = large.length === 0 ? 'CONTINUE to 60 (no large miss, nothing to test)' : (allLargeFlagged && pnlOk ? 'CONFIRM (ask the user for the ENFORCE go)' : `FAIL (large misses not flagged: ${large.filter((x) => !x.would_skip).length} of ${large.length}; skipped-vs-kept pnl condition ${pnlOk ? 'ok' : 'failed'})`);
  console.log(`  VERDICT: ${verdict}`);
};
report('PREREG READ (first 30 filled entries)', first); report('CONTEXT (all filled entries so far)', ann);
console.log('\nby family (all):'); for (const t of [...new Set(ann.map((x) => x.setup_type))]) { const s = ann.filter((x) => x.setup_type === t); console.log(`  ${t}: n ${s.length}, large ${s.filter((x) => x.large).length}, mean miss share ${f(mean(s.map((x) => x.missShare)))}`); }
process.exit(0);
