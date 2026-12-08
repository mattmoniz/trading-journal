#!/usr/bin/env node
// One-time idempotent migration: vol-control close rule LIVE events (register row 400; docs/VOL_CONTROL_SIM1_DESIGN_20261208.md). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md). One row per root per session, written at 15:50:02 ET by scripts/edge_plan/vol_control_live.py `fire` (every state, FLAT / STALE / NO_SESSION included);
// server/services/volControlCloseOrders.js turns a fresh LONG / SHORT row into ONE active_setups row (Sim1) and records what it did in setup_id / link_status.
// Decision columns only: no outcome is ever stored here (the judged record is scripts/edge_plan/vol_control_forward.py, read at 60 NQ trades).
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS vol_control_events (
    id serial PRIMARY KEY,
    root varchar(4) NOT NULL,
    trade_date date NOT NULL,
    fired_at timestamp NOT NULL,
    expires_at timestamp NOT NULL,
    state varchar(20) NOT NULL,
    action varchar(10) NOT NULL,
    dir smallint,
    adr20 double precision,
    s double precision,
    q20 double precision,
    q80 double precision,
    es_last_date date,
    why text,
    detected_at timestamp NOT NULL DEFAULT (NOW()::timestamp),
    setup_id integer,
    link_status varchar(24),
    linked_at timestamp,
    UNIQUE (root, trade_date)
  )`);
const r = await query(`SELECT column_name, data_type, character_maximum_length FROM information_schema.columns WHERE table_name='vol_control_events' ORDER BY ordinal_position`);
console.log('vol_control_events', r.rows.length, 'columns:', r.rows.map((x) => `${x.column_name}:${x.data_type}`).join(', '));
process.exit(0);
