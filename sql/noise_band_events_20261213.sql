-- Noise-band trend rule on Sim1 (register rows 500 / 505, docs/NOISE_BAND_SIM1_DESIGN_20261213.md), 2026-12-13. A NEW, empty table; nothing existing is altered (docs/DB_MIGRATION_PROTOCOL.md).
-- One row per (root, trade_date, check_min) = one per half-hour check 10:00 .. 15:30 ET, written by server/services/noiseBandOrders.js (the reader scripts/edge_plan/noise_band_live.py stays DB-free).
-- EVERY check writes exactly one row, including a hold and every fail-closed reader status, so the audit trail has no hole (hr-001, cv-125).
-- The service links an event to an active_setups row (setup_id = the entry row or its GUARD twin) and/or the row a rule exit closed (exit_setup_id).
-- Widths (cv-071): state / link_status 24 (longest written: CALENDAR_UNAVAILABLE 20, SKIPPED_EARLY_CLOSE 19, SEAT_STATE_AMBIGUOUS 20); transition / seat_transition 12 (enter / exit / reverse); seat_state 8 (flat / long / short).
CREATE TABLE IF NOT EXISTS noise_band_events (
  id                SERIAL PRIMARY KEY,
  root              VARCHAR(8) NOT NULL,
  trade_date        DATE NOT NULL,
  check_min         SMALLINT NOT NULL,        -- minutes after midnight ET of the check (600 = 10:00 ... 930 = 15:30)
  at_time           VARCHAR(5) NOT NULL,      -- 'HH:MM'
  state             VARCHAR(24) NOT NULL,     -- the reader status (OK / STALE / NO_SCID / ...) or READER_ERROR / SEAT_NOT_FLAT / SEAT_STATE_AMBIGUOUS
  status_why        TEXT,
  contract          VARCHAR(16),              -- the .scid contract read
  prior_contract    VARCHAR(16),
  gap_term          BOOLEAN,
  price             DOUBLE PRECISION,         -- the T-1 close (reference only; the stop is measured from the FILL)
  upper             DOUBLE PRECISION,
  lower             DOUBLE PRECISION,
  vwap              DOUBLE PRECISION,
  open_px           DOUBLE PRECISION,
  adr20             DOUBLE PRECISION,         -- the READER's adr20 (RTH 09:30-15:59 20-session range) used for this check
  stop_dist         DOUBLE PRECISION,         -- points: stopAdrShare x adr20 rounded to the tick; the distance protection.js re-measures from the fill
  bars              INTEGER,
  tick_age_s        DOUBLE PRECISION,
  prior_position    SMALLINT,                 -- the published rule's position before this check
  target_position   SMALLINT,                 -- ... and after it
  transition        VARCHAR(12),              -- published: enter / exit / reverse
  seat_state        VARCHAR(8),               -- the state passed to the reader (flat / long / short); NULL = published-rule rehearsal read
  seat_target       SMALLINT,
  seat_transition   VARCHAR(12),
  act_exit          BOOLEAN,                  -- the decision: close the held row at this check
  act_dir           SMALLINT,                 -- the decision: the entry leg's side (1 long / -1 short), NULL = no entry leg
  fired_at          TIMESTAMP,                -- the check minute HH:MM:00 (the entry row's fired_at: idx_as_unique_touch_instant)
  expires_at        TIMESTAMP,                -- 16:00:00 of the trade date
  setup_id          INTEGER,
  exit_setup_id     INTEGER,
  link_status       VARCHAR(24),              -- NULL = pending; AWAIT_FLAT = a reversal waiting for the account to go flat; LINKED / SKIPPED_* / HOLD / EXITED / a non-OK state = done
  linked_at         TIMESTAMP,
  detected_at       TIMESTAMP NOT NULL DEFAULT NOW()::timestamp,
  UNIQUE (root, trade_date, check_min)
);

CREATE INDEX IF NOT EXISTS idx_noise_band_events_pending
  ON noise_band_events (trade_date, id)
  WHERE link_status IS NULL OR link_status = 'AWAIT_FLAT';
