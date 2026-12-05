#!/usr/bin/env node
// One-time idempotent migration: the 10:00 push health count of the 09:59 opening rule (register row 309; docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md part C).
// CREATE IF NOT EXISTS only (docs/DB_MIGRATION_PROTOCOL.md). One row per root (NQ / ES) per forward EVENT day of open_half_hour_forward: which way the first second after
// 10:00:00 went relative to the opening's side, from the raw trades. Writer scripts/edge_plan/opening_half_hour_push.py (nightly). No order, no setup row, nothing live reads it.
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS open_half_hour_push (
    root varchar(4) NOT NULL, trade_date date NOT NULL, side smallint NOT NULL, adr20 double precision NOT NULL,
    move_pct_adr double precision NOT NULL, direction smallint NOT NULL, burst double precision, logged_at timestamp NOT NULL DEFAULT NOW(),
    PRIMARY KEY (root, trade_date)
  )`);
const r = await query(`SELECT column_name FROM information_schema.columns WHERE table_name='open_half_hour_push' ORDER BY ordinal_position`);
console.log('open_half_hour_push', r.rows.length, 'columns:', r.rows.map((x) => x.column_name).join(', '));
process.exit(0);
