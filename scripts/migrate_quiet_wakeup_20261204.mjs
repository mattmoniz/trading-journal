#!/usr/bin/env node
// One-time idempotent migration: live SHADOW log of the quiet-market wake-up (register row 284, docs/QUIET_WAKEUP_PREREG_20261204.md section 12).
// CREATE IF NOT EXISTS only (docs/DB_MIGRATION_PROTOCOL.md): no ALTER of an existing table, no backfill. Naive ET timestamps; fired_at = the trigger bar's
// close = the entry bar's start (fire_sim enters at market from there). Writers: scripts/edge_plan/quiet_wakeup_live.py (decision + frozen-rule outcome
// columns), server/services/quietWakeupShadow.js (setup_id / link_status / linked_at).
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS quiet_wakeup_events (
    id bigserial PRIMARY KEY,
    trade_date date NOT NULL, part varchar(4) NOT NULL, fired_at timestamp NOT NULL, dir smallint NOT NULL, contract varchar(10),
    px_t numeric(10,2) NOT NULL, z15 double precision, eff double precision, sigma double precision, q double precision,
    origin varchar(6) NOT NULL, pin_drop boolean, adr20 numeric(9,2), stop_px numeric(10,2), target_px numeric(10,2), expires_at timestamp,
    decision_hash varchar(16) NOT NULL, detected_at timestamp NOT NULL, late_sec numeric(9,1),
    setup_id integer, link_status varchar(24), linked_at timestamp,
    ride_a smallint, usd numeric(9,2), outcome_at timestamp,
    UNIQUE (trade_date, part, fired_at)
  )`);
await query(`CREATE INDEX IF NOT EXISTS idx_qwe_date ON quiet_wakeup_events (trade_date)`);
// one row per trade date: a skipped / fail-closed day leaves a queryable trace (hr-001)
await query(`
  CREATE TABLE IF NOT EXISTS quiet_wakeup_days (
    trade_date date PRIMARY KEY, state varchar(24) NOT NULL, history_last date, contract varchar(10), minutes_evaluated integer NOT NULL DEFAULT 0,
    events integer NOT NULL DEFAULT 0, last_eval timestamp, last_error text, updated_at timestamp NOT NULL DEFAULT NOW()
  )`);
for (const t of ['quiet_wakeup_events', 'quiet_wakeup_days']) {
  const r = await query(`SELECT column_name FROM information_schema.columns WHERE table_name=$1 ORDER BY ordinal_position`, [t]);
  console.log(t, r.rows.length, 'columns:', r.rows.map((x) => x.column_name).join(', '));
}
process.exit(0);
