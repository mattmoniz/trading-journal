/**
 * Migration (NOT RUN — Claude runs after audit per docs/DB_MIGRATION_PROTOCOL.md):
 * Creates fire_sim_outcomes table with PK (setup_id, sim_version) and indexes on trade_date, setup_type.
 * No ALTER of existing tables.
 *
 * Usage: node scripts/fire_sim/migrate_fire_sim_outcomes_20261118.mjs
 */
import { query } from '../../server/db.js';

const SQL = `
CREATE TABLE IF NOT EXISTS fire_sim_outcomes (
  setup_id           INTEGER NOT NULL,
  sim_version        TEXT NOT NULL,
  trade_date         DATE NOT NULL,
  session_date       DATE NOT NULL,
  fired_at           TIMESTAMP NOT NULL,
  expires_at         TIMESTAMP,
  create_lag_min     DOUBLE PRECISION,
  setup_type         TEXT NOT NULL,
  origin_status      TEXT NOT NULL,
  is_cluster_primary BOOLEAN NOT NULL DEFAULT FALSE,
  pass_real          BOOLEAN NOT NULL DEFAULT FALSE,
  pass_mtm           BOOLEAN NOT NULL DEFAULT FALSE,
  bet_class          TEXT NOT NULL,
  strategy_family    TEXT NOT NULL,
  base_level         TEXT NOT NULL,
  direction          TEXT,
  session            TEXT NOT NULL,
  entry_kind         TEXT NOT NULL,
  is_sim_forward     BOOLEAN NOT NULL DEFAULT FALSE,
  sim_forward_added_date DATE,
  sim_exit_model     TEXT NOT NULL DEFAULT 'STOP_TARGET_EXPIRY',
  valid_geometry     BOOLEAN NOT NULL DEFAULT TRUE,
  filled_r           BOOLEAN NOT NULL DEFAULT FALSE,
  fill_mode_r        TEXT,
  outcome_r          TEXT,
  dollars_r          DOUBLE PRECISION,
  entry_r            DOUBLE PRECISION,
  exit_r             DOUBLE PRECISION,
  t_entry_r          DOUBLE PRECISION,
  t_exit_r           DOUBLE PRECISION,
  mae_pts_r          DOUBLE PRECISION,
  mfe_pts_r          DOUBLE PRECISION,
  filled_s           BOOLEAN NOT NULL DEFAULT FALSE,
  fill_mode_s        TEXT,
  outcome_s          TEXT,
  dollars_s          DOUBLE PRECISION,
  entry_s            DOUBLE PRECISION,
  exit_s             DOUBLE PRECISION,
  t_entry_s          DOUBLE PRECISION,
  t_exit_s           DOUBLE PRECISION,
  mae_pts_s          DOUBLE PRECISION,
  mfe_pts_s          DOUBLE PRECISION,
  simulated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (setup_id, sim_version)
);

CREATE INDEX IF NOT EXISTS idx_fire_sim_outcomes_trade_date ON fire_sim_outcomes (trade_date);
CREATE INDEX IF NOT EXISTS idx_fire_sim_outcomes_setup_type ON fire_sim_outcomes (setup_type);
`;

async function main() {
  await query(SQL);
  console.log('Migration complete: fire_sim_outcomes created (if not exists).');
}

main().then(() => process.exit(0)).catch((err) => {
  console.error(err);
  process.exit(1);
});
