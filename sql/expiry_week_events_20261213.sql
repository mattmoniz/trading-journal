-- Expiry-week Sim1 seats (register row 487, docs/EXPIRY_TRADES_SIM1_DESIGN_20261213.md), 2026-12-13.
-- One row per (root, trade_date) written by scripts/mining/expiry_week_live.py `fire --write` at 10:00 ET on an expiry-week day:
-- every read is recorded (OK / NO_TRIGGER / NO_SCID / NO_SESSION / STALE / ADR_STALE), so skips and fires are both audited.
-- server/services/expiryWeekOrders.js links an OK row to ONE active_setups row (setup_id) or a GUARD SHADOW twin (link_status).
CREATE TABLE IF NOT EXISTS expiry_week_events (
  id                 SERIAL PRIMARY KEY,
  root               VARCHAR(8) NOT NULL,
  trade_date         DATE NOT NULL,
  arm                VARCHAR(8),              -- K1A (Mon-Thu morning long) / K1B (expiry-Friday short)
  setup_type         VARCHAR(30),
  contract           VARCHAR(16),             -- the .scid contract read (the one with the most RTH ticks that day)
  expiring_contract  BOOLEAN,                 -- the read contract expires this week (charts not yet on the next contract)
  rth_open           DOUBLE PRECISION,
  c0959              DOUBLE PRECISION,
  n_bars             INTEGER,
  last_tick_et       TIMESTAMP,
  adr20              DOUBLE PRECISION,
  adr_based_on       VARCHAR(16),
  stop_mult          DOUBLE PRECISION,
  stop_dist          DOUBLE PRECISION,        -- points; the service places the stop this far from the ENTRY FILL
  fired_at           TIMESTAMP,
  expires_at         TIMESTAMP,
  state              VARCHAR(24) NOT NULL,
  action             VARCHAR(16) NOT NULL,
  dir                SMALLINT,
  px_ref             DOUBLE PRECISION,
  stop_px            DOUBLE PRECISION,        -- reference only (stop at px_ref); never sent as the order's stop
  why                TEXT,
  detected_at        TIMESTAMP NOT NULL DEFAULT NOW()::timestamp,
  link_status        VARCHAR(24),
  setup_id           INTEGER,
  linked_at          TIMESTAMP,
  UNIQUE (root, trade_date)
);

CREATE INDEX IF NOT EXISTS idx_expiry_week_events_pending
  ON expiry_week_events (trade_date, id)
  WHERE setup_id IS NULL AND link_status IS NULL;
