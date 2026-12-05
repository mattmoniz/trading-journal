#!/usr/bin/env node
// One-time idempotent migration: the opening-half-hour FORWARD paper log (register row 297; docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md). One row per root (NQ / ES / RTY) per completed session from 2026-12-07 that has a reading; writer scripts/edge_plan/opening_half_hour_forward.py
// (nightly, after scripts/lab/refresh_prices.sh). Decision columns (er .. barrier_pts) are known at 09:59:00 ET; ride / gross_pts / e_* are the OUTCOME (blind: counts only
// until a pre-registered read). No order, no setup row, nothing live reads this table.
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS open_half_hour_forward (
    root varchar(4) NOT NULL, trade_date date NOT NULL, contract varchar(12), decision_ns bigint NOT NULL, entry_at timestamptz NOT NULL,
    er double precision NOT NULL, mv double precision, fl double precision, pctl double precision NOT NULL, side smallint NOT NULL,
    is_event boolean NOT NULL, is_outer boolean NOT NULL, adr20 double precision NOT NULL, entry_price double precision NOT NULL, barrier_pts double precision NOT NULL,
    ride smallint NOT NULL, gross_pts double precision NOT NULL, e_high double precision, e_low double precision, e_close double precision,
    forward boolean NOT NULL, rule_sha varchar(16) NOT NULL, logged_at timestamp NOT NULL DEFAULT NOW(),
    PRIMARY KEY (root, trade_date)
  )`);
const r = await query(`SELECT column_name FROM information_schema.columns WHERE table_name='open_half_hour_forward' ORDER BY ordinal_position`);
console.log('open_half_hour_forward', r.rows.length, 'columns:', r.rows.map((x) => x.column_name).join(', '));
process.exit(0);
