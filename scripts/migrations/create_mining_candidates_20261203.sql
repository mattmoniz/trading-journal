-- Migration (NOT RUN against public — Claude runs after audit per docs/DB_MIGRATION_PROTOCOL.md):
-- Creates mining_candidates and append-only mining_candidate_history for continuous-mining
-- Build 2b (JOB J204; scratch/mining_design/opus_design.md sec. 6 "Build 2").
--
-- Pre-migration protocol checks (2026-12-02):
--   1. information_schema.tables checked: no existing mining_candidates or
--      mining_candidate_history tables in public.
--   2. Timezone/type safety:
--      - created_at, updated_at, and mining_candidate_history.at are TIMESTAMPTZ NOT NULL
--        DEFAULT NOW() (instant timestamps, never naive TIMESTAMP).
--   3. VARCHAR length checks (cv-071):
--      - prior_class: CHAR(1) IN ('A','B','C')
--      - payoff_shape: VARCHAR(24), max value 'symmetric_or_right' (18 chars)
--      - sessions: VARCHAR(10), max value 'GLOBEX' (6 chars)
--      - stage / from_stage / to_stage: VARCHAR(20), max value 'VERDICT_PASSED' (14 chars)
--   4. Unqualified table names are used so the migration runs cleanly against `public`
--      in production and against a scratch schema (`SET search_path TO j204_scratch;`)
--      during isolated testing.
--   5. mining_candidate_history is append-only; FK uses ON DELETE RESTRICT so history
--      is never silently cascade-deleted.
--
-- Post-migration checklist for Claude:
--   1. Run against trading_journal:
--      psql -h $DB_HOST -U $DB_USER -d $DB_NAME -f scripts/migrations/create_mining_candidates_20261203.sql
--   2. Regenerate server/schema.sql (pg_dump --schema-only ... > server/schema.sql).
--   3. Run: node scripts/test_invariants.mjs
--   4. Spot-check:
--      SELECT stage, COUNT(*) FROM mining_candidates GROUP BY stage ORDER BY stage;

CREATE TABLE IF NOT EXISTS mining_candidates (
  id              SERIAL PRIMARY KEY,
  slug            TEXT NOT NULL UNIQUE,
  cohort          TEXT NOT NULL,
  prior_class     CHAR(1) NOT NULL,
  weight          NUMERIC NOT NULL,
  family          TEXT NOT NULL,
  hypothesis      TEXT NOT NULL,
  sign            TEXT NOT NULL,
  target          TEXT NOT NULL,
  frozen_exit     JSONB,
  payoff_shape    VARCHAR(24) NOT NULL DEFAULT 'left',
  sessions        VARCHAR(10) NOT NULL,
  roots           TEXT[] NOT NULL DEFAULT '{}',
  mde_usd         NUMERIC NOT NULL,
  n_max_sessions  INTEGER NOT NULL,
  stage           VARCHAR(20) NOT NULL DEFAULT 'INTAKE',
  freeze_hash     TEXT,
  look_id         INTEGER,
  claim_slug      TEXT,
  kill_rule       TEXT NOT NULL,
  next_step_tree  JSONB,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CONSTRAINT chk_mining_candidates_prior_class CHECK (prior_class IN ('A', 'B', 'C')),
  CONSTRAINT chk_mining_candidates_weight CHECK (weight > 0),
  CONSTRAINT chk_mining_candidates_payoff_shape CHECK (payoff_shape IN ('symmetric_or_right', 'left')),
  CONSTRAINT chk_mining_candidates_sessions CHECK (sessions IN ('RTH', 'GLOBEX', 'BOTH')),
  CONSTRAINT chk_mining_candidates_mde_usd CHECK (mde_usd > 0),
  CONSTRAINT chk_mining_candidates_n_max CHECK (n_max_sessions > 0),
  CONSTRAINT chk_mining_candidates_stage CHECK (
    stage IN ('INTAKE', 'DRY_OK', 'FROZEN', 'SCREEN', 'FORWARD', 'VERDICT_PASSED', 'PARKED', 'RETIRED')
  )
);

CREATE INDEX IF NOT EXISTS idx_mining_candidates_stage
  ON mining_candidates (stage);

CREATE INDEX IF NOT EXISTS idx_mining_candidates_cohort_stage
  ON mining_candidates (cohort, stage);

CREATE TABLE IF NOT EXISTS mining_candidate_history (
  id            SERIAL PRIMARY KEY,
  candidate_id  INTEGER NOT NULL REFERENCES mining_candidates(id) ON DELETE RESTRICT,
  from_stage    VARCHAR(20),
  to_stage      VARCHAR(20) NOT NULL,
  at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  by            TEXT NOT NULL,
  note          TEXT,
  CONSTRAINT chk_mining_history_from_stage CHECK (
    from_stage IS NULL OR from_stage IN ('INTAKE', 'DRY_OK', 'FROZEN', 'SCREEN', 'FORWARD', 'VERDICT_PASSED', 'PARKED', 'RETIRED')
  ),
  CONSTRAINT chk_mining_history_to_stage CHECK (
    to_stage IN ('INTAKE', 'DRY_OK', 'FROZEN', 'SCREEN', 'FORWARD', 'VERDICT_PASSED', 'PARKED', 'RETIRED')
  )
);

CREATE INDEX IF NOT EXISTS idx_mining_candidate_history_cid
  ON mining_candidate_history (candidate_id, at);
