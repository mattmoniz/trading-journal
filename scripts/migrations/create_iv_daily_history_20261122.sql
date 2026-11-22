-- Migration (NOT RUN — Claude runs after audit per docs/DB_MIGRATION_PROTOCOL.md):
-- Creates iv_daily_history for Tier 1 CBOE daily implied volatility indices
-- (VXN, VIX1D, VIX9D, VIX, VVIX) per docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md sec. 6.
--
-- Pre-migration protocol checks (2026-11-22):
--   1. information_schema.tables checked: no existing iv_daily_history or IV index table in public.
--   2. server/schema.sql and ARCHITECTURE.md checked: no duplicate table or column exists.
--   3. Timezone/type safety: trade_date is pure DATE (no naive TIMESTAMP comparison);
--      ingested_at is TIMESTAMPTZ NOT NULL DEFAULT NOW().
--   4. No existing tables are altered, updated, deleted, or backfilled; no foreign keys affected.
--   5. open, high, low are nullable because CBOE's VVIX_History.csv publishes only (DATE, VVIX)
--      with no intraday OHLC, and 47 pre-2007 VIX_History.csv rows have corrupted upstream OPEN
--      values outside [LOW, HIGH] (nulled on ingest rather than fabricated).
--
-- Post-migration checklist for Claude:
--   1. Run this migration against trading_journal.
--   2. Regenerate server/schema.sql (pg_dump --schema-only).
--   3. Run: node scripts/test_invariants.mjs
--   4. Run: scratch/.venv/bin/python scripts/ingest_cboe_iv.py --db
--   5. Spot-check:
--      SELECT symbol, COUNT(*), MIN(trade_date), MAX(trade_date)
--      FROM iv_daily_history GROUP BY symbol ORDER BY symbol;
--   6. Add iv_daily_history to ARCHITECTURE.md table inventory (why: MODEL_SPEC_V3 sec. 6 Tier 1).

CREATE TABLE IF NOT EXISTS iv_daily_history (
  trade_date  DATE        NOT NULL,
  symbol      VARCHAR(10) NOT NULL,
  open        NUMERIC,
  high        NUMERIC,
  low         NUMERIC,
  close       NUMERIC     NOT NULL,
  source      TEXT        NOT NULL DEFAULT 'cboe_csv',
  ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (trade_date, symbol),
  CONSTRAINT chk_iv_daily_history_close_pos CHECK (close > 0),
  CONSTRAINT chk_iv_daily_history_open_pos  CHECK (open IS NULL OR open > 0),
  CONSTRAINT chk_iv_daily_history_high_pos  CHECK (high IS NULL OR high > 0),
  CONSTRAINT chk_iv_daily_history_low_pos   CHECK (low IS NULL OR low > 0),
  CONSTRAINT chk_iv_daily_history_hl        CHECK (low IS NULL OR high IS NULL OR low <= high)
);

CREATE INDEX IF NOT EXISTS idx_iv_daily_history_symbol_date
  ON iv_daily_history (symbol, trade_date);
