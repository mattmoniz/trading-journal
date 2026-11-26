-- Idempotent DDL for vol_clock_shadow_events (J117, 2026-11-26).
-- Audit & run by Claude per docs/DB_MIGRATION_PROTOCOL.md; regenerate server/schema.sql after running.
-- Stores append-only state-transition events from scripts/vol_clock_live/watcher.py (B_K20_M010).
-- Zero writes to active_setups or order_placements; strictly naive ET TIMESTAMP WITHOUT TIME ZONE
-- for trade/bar timestamps (matching active_setups & price_bars_primary) and DATE for session_date.

CREATE TABLE IF NOT EXISTS public.vol_clock_shadow_events (
  id BIGSERIAL PRIMARY KEY,
  setup_id INTEGER NOT NULL REFERENCES public.active_setups(id) ON DELETE RESTRICT,
  order_placement_id INTEGER REFERENCES public.order_placements(id) ON DELETE RESTRICT,
  position_slot SMALLINT,
  setup_type VARCHAR(60) NOT NULL,
  unit_dir VARCHAR(80) NOT NULL,
  session_date DATE NOT NULL,
  session_track VARCHAR(4) NOT NULL CHECK (session_track IN ('RTH', 'GLX')),
  direction SMALLINT NOT NULL CHECK (direction IN (-1, 1)),
  fill_ts TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  fill_price NUMERIC(12, 4) NOT NULL,
  stop_level NUMERIC(12, 4) NOT NULL,
  risk_pts NUMERIC(10, 4) NOT NULL,
  state VARCHAR(20) NOT NULL CHECK (state IN ('NOT_YET', 'WOULD_CLOSE', 'NO_DENOM', 'STALE', 'NO_RISK', 'MISSED_WHILE_STALE', 'CLOSED_BY_SYSTEM')),
  decision_minute TIMESTAMP WITHOUT TIME ZONE NOT NULL,
  last_bar_ts TIMESTAMP WITHOUT TIME ZONE,
  crossing_bar_ts TIMESTAMP WITHOUT TIME ZONE,
  price_at_decision NUMERIC(12, 4),
  s_pts DOUBLE PRECISION,
  d_pts DOUBLE PRECISION,
  m_min INTEGER,
  denom_src VARCHAR(16),
  denom_n INTEGER,
  sigma_elapsed DOUBLE PRECISION,
  mfe_pts DOUBLE PRECISION,
  mfe_r DOUBLE PRECISION,
  elapsed_min DOUBLE PRECISION,
  stale_minutes DOUBLE PRECISION,
  decision_latency_sec DOUBLE PRECISION,
  reason VARCHAR(64),
  rule_name VARCHAR(24) NOT NULL DEFAULT 'B_K20_M010',
  code_version VARCHAR(32) NOT NULL,
  observed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_vcse_setup_observed
  ON public.vol_clock_shadow_events (setup_id, decision_minute DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_vcse_session_state
  ON public.vol_clock_shadow_events (session_date, state);

CREATE UNIQUE INDEX IF NOT EXISTS idx_vcse_one_would_close
  ON public.vol_clock_shadow_events (setup_id)
  WHERE state = 'WOULD_CLOSE';

CREATE UNIQUE INDEX IF NOT EXISTS idx_vcse_one_missed_while_stale
  ON public.vol_clock_shadow_events (setup_id)
  WHERE state = 'MISSED_WHILE_STALE';

CREATE UNIQUE INDEX IF NOT EXISTS idx_vcse_one_closed
  ON public.vol_clock_shadow_events (setup_id)
  WHERE state = 'CLOSED_BY_SYSTEM';

CREATE UNIQUE INDEX IF NOT EXISTS idx_vcse_setup_min_state
  ON public.vol_clock_shadow_events (setup_id, decision_minute, state);

GRANT SELECT ON public.vol_clock_shadow_events TO gemini_readonly;
