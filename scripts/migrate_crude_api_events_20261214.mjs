#!/usr/bin/env node
// One-time idempotent migration: crude API Sim1 seat LIVE events (register row 542; docs/CRUDE_API_SIM1_DESIGN_20261214.md). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md): a new empty table, no existing table or row is touched. NOT RUN by the build: Claude runs it before the first reader call.
// Written at 17:15 / 17:30 / 17:45 New York on Tuesdays by scripts/gold_crude/crude_api_live.py `decide --write` (every outcome, STALE / NO_EVENT / ERROR included; append-only, hr-068).
// UNIQUE (root, trade_date, attempt): a STALE row may be followed by a retry row (attempt + 1); the reader refuses to write once a non-STALE row exists for the date, so each date has ONE decision.
// server/services/crudeApiOrders.js turns a FIRE row into ONE active_setups row (Sim1, MCL) and records what it did in setup_id / link_status.
// trade_date = the Tuesday (the event); session_date = the Wednesday session the row trades in (design 9.9). fired_at / expires_at are naive ET: Tuesday 18:05:00 and Wednesday 10:25:00.
// Decision columns only; tape_1805 / tape_1025 are measurement columns, set once by `crude_api_live.py tape --write` (CL tape at the fill and exit clocks, design 9.7); no outcome is stored here.
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS crude_api_events (
    id serial PRIMARY KEY,
    root varchar(4) NOT NULL DEFAULT 'CL',
    trade_date date NOT NULL,
    attempt integer NOT NULL DEFAULT 1,
    session_date date,
    state varchar(16) NOT NULL,
    side varchar(10),
    reason varchar(24),
    r double precision,
    p_1630 double precision,
    p_1700 double precision,
    adr20 double precision,
    stop_mult double precision,
    stop_points double precision,
    cl_contract varchar(8),
    order_contract varchar(8),
    mcl_symbol varchar(12),
    ltd date,
    sessions_to_ltd integer,
    newest_record_et timestamp,
    delayed_feed boolean NOT NULL DEFAULT FALSE,
    fired_at timestamp,
    expires_at timestamp,
    why text,
    rule_sha varchar(16),
    tape_1805 double precision,
    tape_1025 double precision,
    detected_at timestamp NOT NULL DEFAULT (NOW()::timestamp),
    setup_id integer,
    link_status varchar(24),
    linked_at timestamp,
    UNIQUE (root, trade_date, attempt)
  )`);
await query(`CREATE INDEX IF NOT EXISTS idx_crude_api_events_pending ON crude_api_events (trade_date, id) WHERE link_status IS NULL`);
const r = await query(`SELECT column_name, data_type, character_maximum_length FROM information_schema.columns WHERE table_name='crude_api_events' ORDER BY ordinal_position`);
console.log('crude_api_events', r.rows.length, 'columns:', r.rows.map((x) => `${x.column_name}:${x.data_type}`).join(', '));
process.exit(0);
