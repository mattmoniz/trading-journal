-- Gold month-level rule (register row 392 stage E, frozen) live event table for the Sim1 order service (2026-12-13).
-- Design docs/GOLD_MONTH_LEVEL_SIM1_DESIGN_20261213.md. Written ONLY by scripts/gold_crude/gold_month_live.py (scan --write); read by
-- server/services/goldMonthOrders.js, which sets link_status / setup_id / linked_at. Every other column is append-only (hr-068).
-- One row per (trade_date, level_name): the level's pit first touch that session, whatever its state
-- (OK = tradeable / NOT_FRESH / TOO_LATE / NO_STOP), so the skips are audited next to the fires. Brand-new table: nothing to back up.
CREATE TABLE IF NOT EXISTS gold_month_events (
  id           SERIAL PRIMARY KEY,
  root         VARCHAR(8) NOT NULL DEFAULT 'GC',
  trade_date   DATE NOT NULL,
  contract     VARCHAR(16) NOT NULL,          -- the GC contract the signal used (roll.py latch); the MGC order month is derived from it
  level_name   VARCHAR(8) NOT NULL,           -- MP / MR1 / MS1 / MR2 / MS2 / PMH / PML
  level_px     DOUBLE PRECISION NOT NULL,
  touch_min    SMALLINT NOT NULL,             -- minute index from 18:00 ET (stage H's grid)
  touch_et     VARCHAR(5) NOT NULL,           -- HH:MM ET of the touch minute's start
  dir          SMALLINT NOT NULL,             -- +1 met from below (long), -1 from above (short)
  fired_at     TIMESTAMP NOT NULL,            -- decision time = the touch minute's END (cv-118)
  expires_at   TIMESTAMP NOT NULL,            -- the 13:29:50 ET flatten
  state        VARCHAR(24) NOT NULL,
  action       VARCHAR(16) NOT NULL,          -- LONG / SHORT / NONE
  px_ref       DOUBLE PRECISION NOT NULL,     -- the touch minute's close (stage E's entry price)
  stop_px      DOUBLE PRECISION,              -- px_ref -/+ stop_pts (OK rows only)
  stop_pts     DOUBLE PRECISION,              -- 0.75 x the 20-day average daily range (the user's pick 2026-12-13)
  adr20        DOUBLE PRECISION,
  ctx          JSONB,                         -- intraday context at the fire (session open, distance, pit open); daily contexts are joined nightly by date
  why          TEXT,
  rule_sha     VARCHAR(16),                   -- gold_month_forward.rule_sha(): the code that produced the row
  detected_at  TIMESTAMP NOT NULL DEFAULT NOW()::timestamp,
  link_status  VARCHAR(24),
  setup_id     INTEGER,
  linked_at    TIMESTAMP,
  UNIQUE (trade_date, level_name)
);

CREATE INDEX IF NOT EXISTS idx_gold_month_events_pending
  ON gold_month_events (trade_date, id)
  WHERE setup_id IS NULL AND link_status IS NULL;
