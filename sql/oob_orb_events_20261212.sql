-- Out-of-Balance ORB-30m (MNQ / MES Risk-Switch) live event table on Sim1 (2026-12-12).
-- One row per (root, trade_date): every evaluated session records its reading (OK / IN_BALANCE / STOP_TOO_WIDE / NO_BREAK / STALE / NO_SESSION)
-- so skips and fires are both audited cleanly alongside open_half_hour_events and vol_control_events.
CREATE TABLE IF NOT EXISTS oob_orb_events (
  id           SERIAL PRIMARY KEY,
  root         VARCHAR(8) NOT NULL,
  trade_date   DATE NOT NULL,
  contract     VARCHAR(16),
  pdh          DOUBLE PRECISION,
  pdl          DOUBLE PRECISION,
  rth_open     DOUBLE PRECISION,
  is_oob       BOOLEAN,
  orh          DOUBLE PRECISION,
  orl          DOUBLE PRECISION,
  or_range     DOUBLE PRECISION,
  sl_usd       DOUBLE PRECISION,
  fired_at     TIMESTAMP,
  expires_at   TIMESTAMP,
  state        VARCHAR(24) NOT NULL,
  action       VARCHAR(16) NOT NULL,
  dir          SMALLINT,
  px_ref       DOUBLE PRECISION,
  stop_px      DOUBLE PRECISION,
  target_px    DOUBLE PRECISION,
  why          TEXT,
  detected_at  TIMESTAMP NOT NULL DEFAULT NOW()::timestamp,
  link_status  VARCHAR(24),
  setup_id     INTEGER,
  linked_at    TIMESTAMP,
  UNIQUE (root, trade_date)
);

CREATE INDEX IF NOT EXISTS idx_oob_orb_events_pending
  ON oob_orb_events (trade_date, id)
  WHERE setup_id IS NULL AND link_status IS NULL;
