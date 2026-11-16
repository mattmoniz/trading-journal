// Additive, nullable columns on vacuum_live_events for PASSIVE forward counting of the large-gap / gap-failed cell (docs/GAP_FILL_FLIP_PREREG_20261116.md A1; user 2026-11-16 'Ok do both'). No backfill, no default,
// no change to any existing column: server/services/vacuumLiveOrders.js writes them ONCE per Globex event (immutable afterwards). Idempotent. Usage: node scripts/migrate_vacuum_gap_log_20261116.mjs [--dry]
import { query } from '../server/db.js';
const DRY = process.argv.includes('--dry');
const COLS = [['gap_o0', 'numeric(10,2)'], ['gap_pc', 'numeric(10,2)'], ['gap_failed_now', 'boolean'], ['gap_extended_now', 'boolean'], ['gap_open_level', 'boolean'], ['gap_logged_at', 'timestamp without time zone']];
const have = new Set((await query(`SELECT column_name FROM information_schema.columns WHERE table_name = 'vacuum_live_events'`)).rows.map((r) => r.column_name));
console.log(`vacuum_live_events has ${have.size} columns; missing: ${COLS.filter(([c]) => !have.has(c)).map(([c]) => c).join(', ') || 'none'}${DRY ? ' (dry run)' : ''}`);
if (!DRY) for (const [c, t] of COLS) if (!have.has(c)) await query(`ALTER TABLE vacuum_live_events ADD COLUMN ${c} ${t}`);
const after = (await query(`SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'vacuum_live_events' AND column_name LIKE 'gap\\_%' ORDER BY column_name`)).rows; console.log(JSON.stringify(after));
process.exit(0);
