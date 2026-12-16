#!/usr/bin/env node
// One-time idempotent migration: payrolls-morning Sim1 TRIAL seat LIVE events (register row 593). CREATE IF NOT EXISTS only (docs/DB_MIGRATION_PROTOCOL.md): a new empty table,
// no existing table or row is touched. One row per (root, trade_date) per NFP day, written at ~08:35:00 ET by scripts/edge_plan/payrolls_am_live.py `fire` (every outcome, FLAT / STALE /
// NO_SESSION / ERROR included); server/services/payrollsAmOrders.js turns a fresh LONG / SHORT row into ONE active_setups row (Sim1) and records what it did in setup_id / link_status.
// Decision columns only: no outcome is stored here. NOT applied by the build agent: the owner runs it (node scripts/migrate_payrolls_am_events_20261215.mjs), then regenerates server/schema.sql.
export const PAYROLLS_AM_EVENTS_DDL = `
  CREATE TABLE IF NOT EXISTS payrolls_am_events (
    id serial PRIMARY KEY,
    root varchar(4) NOT NULL,
    trade_date date NOT NULL,
    contract varchar(16),
    p0 double precision,
    p5 double precision,
    reaction double precision,
    live_price double precision,
    price_age_s double precision,
    adr20_full double precision,
    adr20_cash double precision,
    adr20_book double precision,
    n_adr_sessions integer,
    adr_source varchar(32),
    side varchar(10) NOT NULL,
    reason varchar(24),
    stop_points double precision,
    fired_at timestamp,
    expires_at timestamp,
    why text,
    detected_at timestamp NOT NULL DEFAULT (NOW()::timestamp),
    setup_id integer,
    link_status varchar(24),
    linked_at timestamp,
    UNIQUE (root, trade_date)
  )`;
export const PAYROLLS_AM_EVENTS_INDEX = `CREATE INDEX IF NOT EXISTS idx_payrolls_am_events_pending ON payrolls_am_events (trade_date, id) WHERE link_status IS NULL`;

if (import.meta.url === `file://${process.argv[1]}`) {
  const { query } = await import('../server/db.js');
  await query(PAYROLLS_AM_EVENTS_DDL);
  await query(PAYROLLS_AM_EVENTS_INDEX);
  const r = await query(`SELECT column_name, data_type FROM information_schema.columns WHERE table_name='payrolls_am_events' ORDER BY ordinal_position`);
  console.log('payrolls_am_events', r.rows.length, 'columns:', r.rows.map((x) => `${x.column_name}:${x.data_type}`).join(', '));
  process.exit(0);
}
