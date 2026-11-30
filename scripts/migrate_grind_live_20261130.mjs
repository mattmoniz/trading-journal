#!/usr/bin/env node
// One-time idempotent migration: live SHADOW log of GRIND_UP_LONG (docs/GRIND_UP_SHADOW_SETUP_DESIGN_20261130.md; register row 221). CREATE IF NOT EXISTS only
// (docs/DB_MIGRATION_PROTOCOL.md): no ALTER of an existing table, no backfill. Naive ET timestamps (fired_at = the confirming 1-minute bar's close = the entry bar's start).
// Writers: scripts/grind_up/grind_live.py (decision + tested-rule outcome columns), server/services/grindUpShadow.js (setup_id / link_status / linked_at).
import { query } from '../server/db.js';
await query(`
  CREATE TABLE IF NOT EXISTS grind_live_events (
    id bigserial PRIMARY KEY,
    trade_date date NOT NULL, t_sec integer NOT NULL, fired_at timestamp NOT NULL, code varchar(8),
    px_t numeric(10,2) NOT NULL, swing_close numeric(10,2), swing_wick numeric(10,2) NOT NULL, prev_swing numeric(10,2),
    u_t numeric(9,3), sigma double precision, k smallint, htf boolean, depth numeric(7,4), quiet boolean,
    decision_hash varchar(16) NOT NULL, detected_at timestamp NOT NULL, late_sec numeric(9,1),
    setup_id integer, link_status varchar(24), linked_at timestamp,
    rth_close numeric(10,2), m_day numeric(9,4), usd_no_stop numeric(9,2), outcome_at timestamp,
    UNIQUE (trade_date, t_sec)
  )`);
await query(`CREATE INDEX IF NOT EXISTS idx_gle_date ON grind_live_events (trade_date)`);
// design review 2026-11-30: the wick-stop VARIANT outcome (the tested rule has no stop), filled after the close by grind_live.py
await query(`ALTER TABLE grind_live_events ADD COLUMN IF NOT EXISTS min_low_to_close numeric(10,2)`);
await query(`ALTER TABLE grind_live_events ADD COLUMN IF NOT EXISTS wick_stop_hit boolean`);
// one row per trade date: a skipped / fail-closed / no-tick day leaves a queryable trace (hr-001, cv-125); the nightly audit writes audit_ok / audit_detail
await query(`
  CREATE TABLE IF NOT EXISTS grind_live_days (
    trade_date date PRIMARY KEY, state varchar(24) NOT NULL, history_last date, contract varchar(10), minutes_evaluated integer NOT NULL DEFAULT 0,
    events integer NOT NULL DEFAULT 0, last_eval timestamp, last_error text, audit_ok boolean, audit_detail jsonb, updated_at timestamp NOT NULL DEFAULT NOW()
  )`);
for (const t of ['grind_live_events', 'grind_live_days']) {
  const r = await query(`SELECT column_name FROM information_schema.columns WHERE table_name=$1 ORDER BY ordinal_position`, [t]);
  console.log(t, r.rows.length, 'columns:', r.rows.map((x) => x.column_name).join(', '));
}
process.exit(0);
