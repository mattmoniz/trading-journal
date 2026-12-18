// One-time repair (2026-12-16). The 1-MGC short of setup 220968 (entry row 3843, filled 2026-12-15 05:25 at 3727.9) was closed BY HAND by the user ~09:25 ET
// on 2026-12-16 (broker reconcile 09:27: no MGC position), after every app exit / stop was rejected ("Order is not allowed based on the symbol").
// The app still reads: entry 3843 position_open = true, and EXIT 22012 (sent 05:59, before the hand close) SUBMITTED with no broker order
// -> reconciliation staleInApp (the red ORDER LIFECYCLE banner) and a false "open MGC short" on the Sierra card.
// Backs up both rows, then marks 22012 UNRESOLVED_BROKER_ABSENT (the 2026-10-07 convention: not a fill, not a cancel) and clears 3843's position_open.
// The hand-close price is not in the app's records; actual_pnl is NOT invented here.
// Usage: node scripts/repair_stale_gold_rows_20261216.mjs [--apply]   (default is dry run). Run only when no position is open on Sim1 besides this stale one.
import { query } from '../server/db.js';

const apply = process.argv.includes('--apply');
const BACKUP = 'order_placements_stale_gold_backup_20261216';
const exitQ = await query(`SELECT id, setup_id, purpose, status, filled_quantity FROM order_placements WHERE id = 22012 AND setup_id = 220968 AND purpose = 'EXIT' AND status = 'SUBMITTED' AND filled_quantity = 0`);
const entQ = await query(`SELECT id, setup_id, purpose, status, position_open FROM order_placements WHERE id = 3843 AND setup_id = 220968 AND purpose = 'ENTRY' AND status = 'FILLED' AND position_open`);
const other = await query(`SELECT id, setup_id, symbol FROM order_placements WHERE purpose = 'ENTRY' AND position_open AND id <> 3843`);
console.log('exit row', exitQ.rows, '\nentry row', entQ.rows, '\nother open entries', other.rows);
if (exitQ.rows.length !== 1 || entQ.rows.length !== 1) { console.error('ABORT: rows not in the expected state.'); process.exit(1); }
if (!apply) { console.log('dry run -- rerun with --apply to back up and update.'); process.exit(0); }
if (other.rows.length) { console.error('ABORT: another position is open on Sim1; wait until flat.'); process.exit(1); }

await query('BEGIN');
try {
  await query(`CREATE TABLE IF NOT EXISTS ${BACKUP} AS SELECT * FROM order_placements WHERE false`);
  await query(`INSERT INTO ${BACKUP} SELECT * FROM order_placements WHERE id IN (22012, 3843)`);
  const a = await query(`UPDATE order_placements SET status = 'UNRESOLVED_BROKER_ABSENT', last_update_at = now() WHERE id = 22012 AND status = 'SUBMITTED' AND filled_quantity = 0`);
  const b = await query(`UPDATE order_placements SET position_open = false, last_update_at = now() WHERE id = 3843 AND position_open`);
  if (a.rowCount !== 1 || b.rowCount !== 1) throw new Error(`updated ${a.rowCount} / ${b.rowCount}, expected 1 / 1`);
  await query('COMMIT');
  console.log(`updated 22012 -> UNRESOLVED_BROKER_ABSENT and 3843 position_open=false; backup in ${BACKUP}`);
} catch (err) {
  await query('ROLLBACK');
  console.error('ROLLED BACK:', err.message);
  process.exit(1);
}
process.exit(0);
