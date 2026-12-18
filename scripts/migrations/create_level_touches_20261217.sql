-- 2026-12-17: level touch log (server/services/levelTouchLog.js). Level fades write no trade rows any more
-- (LEVEL_FADE_ROWS_OFF); each touch of a fade level is recorded here with what price did there.
CREATE TABLE IF NOT EXISTS level_touches (
  id               bigserial PRIMARY KEY,
  trade_date       date NOT NULL,
  session          varchar(8) NOT NULL,          -- RTH | GLOBEX
  level_name       varchar(60) NOT NULL,         -- e.g. PD_HIGH, IB_LOW, PD_VAH
  level_price      numeric NOT NULL,
  touched_at       timestamp NOT NULL,           -- touch bar START (naive ET)
  approach         varchar(12) NOT NULL,         -- FROM_ABOVE | FROM_BELOW
  bounce_pts       numeric NOT NULL,             -- distance away that counts as a bounce (the fade's calibrated target)
  break_pts        numeric NOT NULL,             -- distance through that counts as a break (the fade's calibrated stop)
  outcome          varchar(12) NOT NULL,         -- OPEN | BOUNCED | BROKE | AMBIGUOUS | NO_DECISION
  resolved_at      timestamp,                    -- bar START of the deciding bar
  max_away_pts     numeric,
  max_through_pts  numeric,
  price_at_touch   numeric,
  ref_setup_type   varchar(60),                  -- the fade type this touch would have been (reference only)
  created_at       timestamp NOT NULL DEFAULT NOW(),
  updated_at       timestamp NOT NULL DEFAULT NOW(),
  CONSTRAINT level_touches_episode_uq UNIQUE (trade_date, session, level_name, touched_at)
);
CREATE INDEX IF NOT EXISTS idx_level_touches_date_outcome ON level_touches (trade_date, outcome);
