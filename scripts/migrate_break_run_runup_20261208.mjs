#!/usr/bin/env node
/**
 * One-time idempotent DB migration adding nullable run-up reading columns to break_run_events (J261).
 * Follows docs/DB_MIGRATION_PROTOCOL.md:
 *   - runup_reading: (max high - min low in [breakTs - 30m, breakTs), same session) / ADR20
 *   - runup_cut:     2/3 quantile of the previous 250 breaks' run-up readings (null when < 100 prior readings)
 *   - runup_big:     runup_reading > runup_cut (null when reading or cut is unavailable)
 *
 * Usage: node scripts/migrate_break_run_runup_20261208.mjs
 */
import pool, { query } from '../server/db.js';

export const BREAK_RUN_RUNUP_MIGRATION_SQL = `
ALTER TABLE break_run_events
  ADD COLUMN IF NOT EXISTS runup_reading double precision,
  ADD COLUMN IF NOT EXISTS runup_cut double precision,
  ADD COLUMN IF NOT EXISTS runup_big boolean;
`;

async function main() {
  await query(BREAK_RUN_RUNUP_MIGRATION_SQL);
  const cols = await query(`
    SELECT column_name, data_type, is_nullable
    FROM information_schema.columns
    WHERE table_schema = current_schema()
      AND table_name = 'break_run_events'
      AND column_name IN ('runup_reading', 'runup_cut', 'runup_big')
    ORDER BY ordinal_position
  `);
  console.log('Migrated break_run_events columns:', JSON.stringify(cols.rows, null, 2));
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main()
    .then(async () => { await pool.end(); process.exit(0); })
    .catch(async (err) => { console.error(err); await pool.end().catch(() => {}); process.exit(1); });
}
