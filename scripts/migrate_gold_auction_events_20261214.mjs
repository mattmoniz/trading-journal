#!/usr/bin/env node
// One-time idempotent migration: gold auction Sim1 seat LIVE events (register rows 514 / 536; docs/GOLD_AUCTION_SIM1_DESIGN_20261214.md). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md): a new empty table, no existing table or row is touched. One row per (root, trade_date), written at ~10:24:50 London by
// scripts/gold_crude/gold_auction_live.py `fire --write` (every outcome, STALE / NO_SESSION / ERROR included; append-only, hr-068); server/services/goldAuctionOrders.js turns a FIRE row
// into ONE active_setups row (Sim1, MGC) and records what it did in setup_id / link_status. Decision columns only: no outcome is ever stored here (the judged record is row 514's paper log).
// fired_at / expires_at are naive ET timestamps of 10:25:00 / 10:29:55 London on trade_date (they differ from a fixed 05:25 ET in the weeks the US and UK change clocks on different dates).
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS gold_auction_events (
    id serial PRIMARY KEY,
    root varchar(4) NOT NULL DEFAULT 'GC',
    trade_date date NOT NULL,
    contract varchar(16),
    state varchar(10) NOT NULL,
    side varchar(10),
    reason varchar(24),
    live_price double precision,
    price_age_s double precision,
    adr20 double precision,
    stop_mult double precision,
    stop_points double precision,
    store_through date,
    fired_at timestamp,
    expires_at timestamp,
    why text,
    rule_sha varchar(16),
    detected_at timestamp NOT NULL DEFAULT (NOW()::timestamp),
    setup_id integer,
    link_status varchar(24),
    linked_at timestamp,
    UNIQUE (root, trade_date)
  )`);
await query(`CREATE INDEX IF NOT EXISTS idx_gold_auction_events_pending ON gold_auction_events (trade_date, id) WHERE link_status IS NULL`);
const r = await query(`SELECT column_name, data_type, character_maximum_length FROM information_schema.columns WHERE table_name='gold_auction_events' ORDER BY ordinal_position`);
console.log('gold_auction_events', r.rows.length, 'columns:', r.rows.map((x) => `${x.column_name}:${x.data_type}`).join(', '));
process.exit(0);
