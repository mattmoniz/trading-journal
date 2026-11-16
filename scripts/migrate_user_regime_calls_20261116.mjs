// Additive, idempotent: creates user_regime_calls (docs/REGIME_CALL_LOG_PREREG_20261116.md). Per docs/DB_MIGRATION_PROTOCOL.md: new table only, no existing data touched.
// Immutability: a trigger forbids UPDATE and DELETE (a call is evidence; it is never edited after the outcome). One PRE_OPEN per session; INTRADAY_SHIFT may repeat.
// Usage: node scripts/migrate_user_regime_calls_20261116.mjs
import { query } from '../server/db.js';
await query(`CREATE TABLE IF NOT EXISTS user_regime_calls (
  id SERIAL PRIMARY KEY,
  session_kind TEXT NOT NULL CHECK (session_kind IN ('RTH','GLOBEX')),
  session_key DATE NOT NULL,
  window_type TEXT NOT NULL CHECK (window_type IN ('PRE_OPEN','INTRADAY_SHIFT')),
  logged_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_bar_ts TIMESTAMP,
  call TEXT NOT NULL CHECK (call IN ('TRADE','SIT_OUT')),
  word TEXT NOT NULL CHECK (word IN ('BALANCED','PUSH_UP','PUSH_DOWN','TUSSLE','DEFENDED','THIN','EVENT','OTHER')),
  confidence SMALLINT NOT NULL CHECK (confidence BETWEEN 1 AND 3),
  note TEXT,
  context JSONB
)`);
await query(`CREATE UNIQUE INDEX IF NOT EXISTS idx_urc_one_pre_open ON user_regime_calls (session_kind, session_key) WHERE window_type = 'PRE_OPEN'`);
await query(`CREATE INDEX IF NOT EXISTS idx_urc_session ON user_regime_calls (session_key, session_kind)`);
await query(`CREATE OR REPLACE FUNCTION urc_forbid_change() RETURNS trigger AS $$ BEGIN RAISE EXCEPTION 'user_regime_calls is append-only: a logged call is never changed or deleted'; END; $$ LANGUAGE plpgsql`);
await query(`DROP TRIGGER IF EXISTS urc_no_change ON user_regime_calls`);
await query(`CREATE TRIGGER urc_no_change BEFORE UPDATE OR DELETE ON user_regime_calls FOR EACH ROW EXECUTE FUNCTION urc_forbid_change()`);
const r = await query(`SELECT count(*)::int n FROM user_regime_calls`); console.log('user_regime_calls ready, rows', r.rows[0].n);
process.exit(0);
