#!/usr/bin/env node
// One-time idempotent migration (docs/DB_MIGRATION_PROTOCOL.md): forward log of the day structure at each liquidity pull (formerly 'vacuum') fire, plus the structure-hold ("hang on") outcome, on vacuum_live_events.
// Pre-registration: docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md amendment A17. ADD COLUMN IF NOT EXISTS only (additive, nullable, no default, no rewrite, no backfill here).
// Class columns (otf_*, side_class, ib_high, ib_low, sess_vwap, ctx_src, ctx_at) are written by scripts/vacuum_live/shadow.py (ctx_src 'LIVE') and scripts/vacuum_live/backfill_structure_20261111.py (ctx_src 'BACKFILL').
// sh_* columns (the hang-on outcome) are written ONLY by shadow.py for LIVE rows and are BLIND until the single read at 60 taken RTH WITH rows: nothing prints or aggregates them. No order code reads any of these columns.
import { query } from '../server/db.js';
const cols = [['otf_state', 'smallint'], ['otf_class', 'varchar(8)'], ['side_class', 'varchar(8)'], ['ib_high', 'numeric(10,2)'], ['ib_low', 'numeric(10,2)'], ['sess_vwap', 'numeric(10,2)'], ['ctx_src', 'varchar(8)'], ['ctx_at', 'timestamp'],
  ['sh_stop', 'numeric(10,2)'], ['sh_net', 'numeric(9,2)'], ['sh_exit_bar', 'integer'], ['sh_held_min', 'numeric(7,1)'], ['sh_stopped', 'boolean'], ['sh_at', 'timestamp']];
for (const [c, t] of cols) await query(`ALTER TABLE vacuum_live_events ADD COLUMN IF NOT EXISTS ${c} ${t}`);
const names = cols.map(c => c[0]);
const r = await query(`SELECT column_name, data_type, character_maximum_length, numeric_precision, numeric_scale, is_nullable, column_default FROM information_schema.columns WHERE table_name='vacuum_live_events' AND column_name = ANY($1) ORDER BY ordinal_position`, [names]);
console.log(JSON.stringify(r.rows)); process.exit(0);
