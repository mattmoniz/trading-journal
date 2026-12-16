#!/usr/bin/env node
// One-time idempotent migration: gap-reversal Sim1 seat LIVE events (register rows 519 / 521; docs/GAP_REVERSAL_SIM1_DESIGN_20261214.md). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md): a new empty table, no existing table or row is touched. One row per (root, trade_date), written at ~09:29:50 ET by
// scripts/edge_plan/gap_reversal_live.py `fire` (every outcome, FLAT / STALE / NO_SESSION / ERROR included); server/services/gapReversalOrders.js turns a fresh LONG / SHORT row
// into ONE active_setups row (Sim1) and records what it did in setup_id / link_status. Decision columns only: no outcome is ever stored here (the judged record is row 520's paper log).
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS gap_reversal_events (
    id serial PRIMARY KEY,
    root varchar(4) NOT NULL DEFAULT 'NQ',
    trade_date date NOT NULL,
    contract varchar(16),
    prior_contract varchar(16),
    prior_close double precision,
    live_price double precision,
    price_age_s double precision,
    gap double precision,
    ratio double precision,
    cut double precision,
    cut_source varchar(10),
    n_hist_sessions integer,
    adr20_cash double precision,
    adr20_full double precision,
    rule_fired varchar(6),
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
  )`);
await query(`CREATE INDEX IF NOT EXISTS idx_gap_reversal_events_pending ON gap_reversal_events (trade_date, id) WHERE link_status IS NULL`);
const r = await query(`SELECT column_name, data_type, character_maximum_length FROM information_schema.columns WHERE table_name='gap_reversal_events' ORDER BY ordinal_position`);
console.log('gap_reversal_events', r.rows.length, 'columns:', r.rows.map((x) => `${x.column_name}:${x.data_type}`).join(', '));
process.exit(0);
