#!/usr/bin/env node
// One-time idempotent migration: the cash-hours break trade's LIVE events (register rows 325 / 328; docs/BREAK_RUN_SIM1_DESIGN_20261205.md). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md). One row per root, session and range (ON = the overnight range, IB = the first-hour range), written by server/services/breakRunOrders.js
// when that range's first break bar has closed or the watch has ended (every state, NO_BREAK included); the same service turns a fresh LONG / SHORT row into ONE
// active_setups row (Sim1) and records what it did in setup_id / link_status. Decision columns only: no outcome is ever stored here (the judged record is
// break_run_forward, the nightly paper log).
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS break_run_events (
    id serial PRIMARY KEY, root varchar(4) NOT NULL, trade_date date NOT NULL, range_kind varchar(4) NOT NULL, state varchar(20) NOT NULL, action varchar(10) NOT NULL,
    dir smallint, edge varchar(4), break_ts timestamp, fired_at timestamp, expires_at timestamp, range_high double precision, range_low double precision,
    px_ref double precision, px_from varchar(12), dist double precision, stop_px double precision, target_px double precision, contract varchar(12), n_range_bars integer,
    why text, detected_at timestamp NOT NULL DEFAULT (NOW()::timestamp), setup_id integer, link_status varchar(24), linked_at timestamp,
    UNIQUE (root, trade_date, range_kind)
  )`);
const r = await query(`SELECT column_name FROM information_schema.columns WHERE table_name='break_run_events' ORDER BY ordinal_position`);
console.log('break_run_events', r.rows.length, 'columns:', r.rows.map((x) => x.column_name).join(', '));
process.exit(0);
