#!/usr/bin/env node
// One-time idempotent migration: the break and run's FORWARD paper log (register row 328; docs/BREAK_RUN_SIM1_DESIGN_20261205.md section 8). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md). One row per root, session and range (cell ON_BO = the overnight range, IB_BO = the first-hour range), written nightly by
// scripts/edge_plan/break_run_forward.py through the frozen research functions; a row is frozen at its first insert. This is the JUDGED record of the forward test:
// its outcome columns (code, gross_pts) are read ONLY by that script's one registered read. picker_forecast / picker_taken = row 327's frozen picker, logged only.
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS break_run_forward (
    id serial PRIMARY KEY, root varchar(4) NOT NULL, trade_date date NOT NULL, cell varchar(8) NOT NULL, contract varchar(12), break_ns bigint NOT NULL, entry_at timestamptz NOT NULL,
    side smallint NOT NULL, range_high double precision, range_low double precision, adr20 double precision, entry_price double precision, dist_pts double precision,
    risk_pts double precision, code smallint, gross_pts double precision, held_min double precision, picker_forecast double precision, picker_taken boolean,
    forward boolean NOT NULL DEFAULT true, rule_sha varchar(16), logged_at timestamp NOT NULL DEFAULT (NOW()::timestamp),
    UNIQUE (root, trade_date, cell)
  )`);
// 2026-12-05 (register row 329): the plain rule's reading, logged only (true = the break bar closed in the half of yesterday's cash range on the break's side).
await query(`ALTER TABLE break_run_forward ADD COLUMN IF NOT EXISTS rule_near_half boolean`);
const r = await query(`SELECT column_name FROM information_schema.columns WHERE table_name='break_run_forward' ORDER BY ordinal_position`);
console.log('break_run_forward', r.rows.length, 'columns:', r.rows.map((x) => x.column_name).join(', '));
process.exit(0);
