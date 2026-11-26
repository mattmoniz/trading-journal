#!/usr/bin/env node
// One-time idempotent migration (CREATE TABLE IF NOT EXISTS only, docs/DB_MIGRATION_PROTOCOL.md):
// creates public.vol_clock_shadow_events for scripts/vol_clock_live/watcher.py (B_K20_M010 live log-only watcher).
// Audit and run by Claude after J117/J118 review; regenerate server/schema.sql after running.
import fs from 'node:fs';
import { query } from '../server/db.js';

const sqlPath = new URL('../sql/vol_clock_shadow_events_20261126.sql', import.meta.url);
const ddl = fs.readFileSync(sqlPath, 'utf8');
await query(ddl);

const r = await query(
  `SELECT column_name, data_type, character_maximum_length
   FROM information_schema.columns
   WHERE table_schema = 'public' AND table_name = 'vol_clock_shadow_events'
   ORDER BY ordinal_position`
);
console.log(`vol_clock_shadow_events: ${r.rows.length} columns`);
for (const row of r.rows) {
  console.log(`  ${row.column_name}: ${row.data_type}${row.character_maximum_length ? `(${row.character_maximum_length})` : ''}`);
}
process.exit(0);
