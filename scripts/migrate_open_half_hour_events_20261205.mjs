#!/usr/bin/env node
// One-time idempotent migration: the opening-half-hour LIVE events (register row 304; docs/OPENING_HALF_HOUR_SIM1_DESIGN_20261205.md). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md). One row per root per session, written at 09:59:04 ET by scripts/edge_plan/opening_half_hour_live.py `fire` (every state, NO TRADE included);
// server/services/openHalfHourOrders.js turns a fresh LONG / SHORT row into ONE active_setups row (Sim1) and records what it did in setup_id / link_status.
// Decision columns only: no outcome is ever stored here (the judged record is open_half_hour_forward, the nightly paper log).
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS open_half_hour_events (
    id serial PRIMARY KEY, root varchar(4) NOT NULL, trade_date date NOT NULL, fired_at timestamp NOT NULL, expires_at timestamp NOT NULL,
    state varchar(20) NOT NULL, action varchar(10) NOT NULL, dir smallint, pctl double precision, er double precision, is_outer boolean,
    adr20 double precision, barrier_pts double precision, px_ref double precision, stop_px double precision, target_px double precision,
    contract varchar(12), rule_sha varchar(16), why text, detected_at timestamp NOT NULL DEFAULT (NOW()::timestamp),
    setup_id integer, link_status varchar(24), linked_at timestamp,
    UNIQUE (root, trade_date)
  )`);
const r = await query(`SELECT column_name FROM information_schema.columns WHERE table_name='open_half_hour_events' ORDER BY ordinal_position`);
console.log('open_half_hour_events', r.rows.length, 'columns:', r.rows.map((x) => x.column_name).join(', '));
process.exit(0);
