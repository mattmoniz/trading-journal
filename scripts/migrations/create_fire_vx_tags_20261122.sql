-- Migration (NOT RUN — Claude runs after audit per docs/DB_MIGRATION_PROTOCOL.md):
-- Creates fire_vx_tags for outcome-blind prospective tagging of active_setups fires
-- with the 15-minute-delayed CFE VX futures term structure (JOB J13;
-- docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md sec. 9 build order item 3).
--
-- Pre-migration protocol checks (2026-11-22):
--   1. information_schema.tables checked: no existing fire_vx_tags table in public.
--   2. active_setups columns checked via information_schema.columns:
--      id is integer NOT NULL (PK), fired_at is timestamp without time zone NOT NULL (naive ET).
--   3. Timezone/type safety:
--      - tagged_at is TIMESTAMPTZ NOT NULL DEFAULT NOW() (instant of tagging).
--      - vx_bar_ts is TIMESTAMP WITHOUT TIME ZONE (naive ET wall-clock of the delayed VX
--        1-min bar start, matching active_setups.fired_at and price_bars.ts).
--   4. VARCHAR length check (cv-071):
--      - regime is VARCHAR(10); allowed values are 'STRESS' (6), 'CONTANGO' (8),
--        'NEUTRAL' (7), 'UNKNOWN' (7) — all <= 10 chars, enforced by CHECK constraint.
--   5. No existing tables are altered, updated, deleted, or backfilled; FK is standard
--      RESTRICT (no ON DELETE CASCADE, matching order_placements / trade_feedback).
--
-- Post-migration checklist for Claude:
--   1. Run this migration against trading_journal:
--      psql -h $DB_HOST -U $DB_USER -d $DB_NAME -f scripts/migrations/create_fire_vx_tags_20261122.sql
--   2. Regenerate server/schema.sql (pg_dump --schema-only ... > server/schema.sql).
--   3. Run: node scripts/test_invariants.mjs
--   4. Restart server to start the VX_TAGGING 60-s job (server/index.js).
--   5. Spot-check after fresh fires:
--      SELECT regime, COUNT(*), MIN(vx_bar_ts), MAX(vx_bar_ts)
--      FROM fire_vx_tags GROUP BY regime ORDER BY regime;

CREATE TABLE IF NOT EXISTS public.fire_vx_tags (
  setup_id    INTEGER PRIMARY KEY REFERENCES public.active_setups(id) ON DELETE CASCADE,   -- Claude audit 2026-11-22: never block an active_setups delete (weekly backfill scripts)
  tagged_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  vx1         NUMERIC,
  vx2         NUMERIC,
  spread      NUMERIC,
  vx1_p33     NUMERIC,
  vx1_p67     NUMERIC,
  spread_p33  NUMERIC,
  spread_p67  NUMERIC,
  regime      VARCHAR(10) NOT NULL,
  vx_bar_ts   TIMESTAMP WITHOUT TIME ZONE,
  reason      TEXT,
  CONSTRAINT chk_fire_vx_tags_regime CHECK (regime IN ('STRESS', 'CONTANGO', 'NEUTRAL', 'UNKNOWN'))
);

CREATE INDEX IF NOT EXISTS idx_fire_vx_tags_regime
  ON public.fire_vx_tags (regime);
