#!/usr/bin/env node
/**
 * One-time idempotent DB migration for live OVN Profit Lock state + append-only event log (JOB J146, R6).
 * Follows docs/DB_MIGRATION_PROTOCOL.md:
 *   - ovn_profit_lock_state: durable per-setup peak/trigger/lock_stop/last_bar_ts (restart-safe)
 *   - ovn_profit_lock_events: append-only audit trail (hr-068)
 *
 * Usage: node scripts/migrate_ovn_profit_lock_20261127.mjs
 */
import pool, { query } from '../server/db.js';

export const OVN_PROFIT_LOCK_MIGRATION_SQL = `
CREATE TABLE IF NOT EXISTS ovn_profit_lock_state (
  setup_id integer PRIMARY KEY,
  peak_fav_pts numeric NOT NULL DEFAULT 0,
  triggered_at timestamp without time zone,
  lock_stop_price numeric,
  last_bar_ts timestamp without time zone,
  updated_at timestamp without time zone NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ovn_profit_lock_events (
  id serial PRIMARY KEY,
  setup_id integer NOT NULL,
  event_type varchar(40) NOT NULL,
  peak_fav_pts numeric,
  lock_stop_price numeric,
  prev_stop_price numeric,
  bar_ts timestamp without time zone,
  live_price numeric,
  reason text,
  created_at timestamp without time zone NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ovn_profit_lock_events_setup
  ON ovn_profit_lock_events (setup_id, id);
`;

async function main() {
  await query(OVN_PROFIT_LOCK_MIGRATION_SQL);
  const cols = await query(`
    SELECT table_name, column_name, data_type, character_maximum_length
    FROM information_schema.columns
    WHERE table_schema = current_schema()
      AND table_name IN ('ovn_profit_lock_state', 'ovn_profit_lock_events')
    ORDER BY table_name, ordinal_position
  `);
  console.log('Migrated tables/columns:', JSON.stringify(cols.rows, null, 2));
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main()
    .then(async () => { await pool.end(); process.exit(0); })
    .catch(async (err) => { console.error(err); await pool.end().catch(() => {}); process.exit(1); });
}
