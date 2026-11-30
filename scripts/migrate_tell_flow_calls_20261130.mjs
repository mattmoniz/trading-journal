#!/usr/bin/env node
// One-time idempotent migration: the tell + trade-flow call FORWARD log (register row 223; docs/TRADE_FLOW_CUE_FORWARD_PREREG_20261130.md). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md). One row per LIVE traded tell fire (amt_tell_trades book V1, bar_rule split); writer scripts/trade_flow_cue/forward_log.py (nightly).
// Decision columns (call, struct, the pause used, its wake score) are causal at the fire; the move columns are the market's move after it (unsigned; the read applies a side).
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS tell_flow_calls (
    tell_id bigint PRIMARY KEY, trade_date date NOT NULL, entry_at timestamp NOT NULL, t_e_sec numeric(10,3) NOT NULL, tell_dir smallint NOT NULL,
    entry_price numeric(10,2) NOT NULL, struct_side smallint, call_side smallint, pause_p_sec integer, pause_side smallint, pause_score double precision, pause_woken boolean,
    u numeric(9,3), move60_u double precision, move_day_u double precision, forward boolean NOT NULL, logged_at timestamp NOT NULL DEFAULT NOW()
  )`);
await query(`CREATE INDEX IF NOT EXISTS idx_tfc_date ON tell_flow_calls (trade_date)`);
const r = await query(`SELECT column_name FROM information_schema.columns WHERE table_name='tell_flow_calls' ORDER BY ordinal_position`);
console.log('tell_flow_calls', r.rows.length, 'columns:', r.rows.map((x) => x.column_name).join(', '));
process.exit(0);
