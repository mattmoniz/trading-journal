-- Migration (NOT RUN — Claude runs after audit per docs/DB_MIGRATION_PROTOCOL.md):
-- Adds *_l (LIVE delay band) columns to public.fire_sim_outcomes matching the exact 10-column
-- set of *_r and *_s (JOB J18; claim fire_sim_delay_sensitivity_20261122).
--
-- Pre-migration protocol checks (2026-11-22):
--   1. information_schema.columns checked on public.fire_sim_outcomes:
--      43 columns exist, including filled_r (boolean NOT NULL DEFAULT false), fill_mode_r (text),
--      outcome_r (text), dollars_r (double precision), entry_r (double precision),
--      exit_r (double precision), t_entry_r (double precision), t_exit_r (double precision),
--      mae_pts_r (double precision), mfe_pts_r (double precision), and matching *_s columns.
--   2. Grep across server/ and scripts/ confirmed scripts/fire_sim/load_to_db.mjs is the ONLY
--      INSERT / UPDATE writer to fire_sim_outcomes (updated in the same commit to populate *_l).
--   3. Timezone/type safety: no date/timestamp columns added or altered.
--   4. Non-destructive additive ALTER: existing rows receive filled_l = FALSE and NULL for
--      the nullable numeric/text *_l columns until load_to_db.mjs upserts the LIVE re-simulation.
--
-- Post-migration checklist for Claude:
--   1. Run this migration against trading_journal:
--      psql -h $DB_HOST -U $DB_USER -d $DB_NAME -f scripts/migrations/add_fire_sim_live_band_20261122.sql
--   2. Regenerate server/schema.sql (pg_dump --schema-only ... > server/schema.sql).
--   3. Run: node scripts/test_invariants.mjs
--   4. Run one-time LIVE band back-fill (streaming by session, resumable) and upsert to DB:
--      node scripts/fire_sim/live_lag.mjs
--      scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/simulate_fires.py --backfill-band LIVE
--      node scripts/fire_sim/load_to_db.mjs
--   5. Spot-check:
--      SELECT COUNT(*) AS total,
--             COUNT(*) FILTER (WHERE dollars_l IS NOT NULL) AS has_live,
--             COUNT(*) FILTER (WHERE filled_l) AS filled_live,
--             COUNT(*) FILTER (WHERE filled_r) AS filled_r
--      FROM public.fire_sim_outcomes;

ALTER TABLE public.fire_sim_outcomes
  ADD COLUMN IF NOT EXISTS filled_l    BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS fill_mode_l TEXT,
  ADD COLUMN IF NOT EXISTS outcome_l   TEXT,
  ADD COLUMN IF NOT EXISTS dollars_l   DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS entry_l     DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS exit_l      DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS t_entry_l   DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS t_exit_l    DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS mae_pts_l   DOUBLE PRECISION,
  ADD COLUMN IF NOT EXISTS mfe_pts_l   DOUBLE PRECISION;
