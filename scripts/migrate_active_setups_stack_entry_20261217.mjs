#!/usr/bin/env node
// One-time idempotent migration (docs/DB_MIGRATION_PROTOCOL.md): active_setups.stack_entry jsonb, NULLABLE, no default, no backfill (an existing row never stacked
// under this rule: NULL is the true value for every one of them). Written only by server/services/stackOntoWinners.js applyStackTightStop (orderSweep, just before an
// opted-in MNQ seat's entry goes out while it ADDS to open same-side positions): holders + open results, fresh price, ADR20, tight stop, stop before / after.
// Register row 651; docs/STACK_ONTO_WINNERS_DESIGN_20261217.md. No INSERT site writes it (UPDATE only), so no INSERT needs wiring.
import { query } from '../server/db.js';
export const DDL = `ALTER TABLE active_setups ADD COLUMN IF NOT EXISTS stack_entry jsonb`;
if (process.argv[1] && process.argv[1].endsWith('migrate_active_setups_stack_entry_20261217.mjs')) {
  await query(DDL);
  const r = await query(`SELECT data_type FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'active_setups' AND column_name = 'stack_entry'`);
  console.log('active_setups.stack_entry:', r.rows[0]?.data_type ?? 'MISSING'); process.exit(r.rows[0]?.data_type === 'jsonb' ? 0 : 1);
}
