/**
 * Loader (NOT RUN — Claude runs after audit):
 * Idempotently upserts scratch/fire_sim/fire_sim_outcomes.parquet into fire_sim_outcomes.
 *
 * Usage: node scripts/fire_sim/load_to_db.mjs [--sim scratch/fire_sim/fire_sim_outcomes.parquet]
 */
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { query } from '../../server/db.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');

function parseArgs(argv) {
  const out = { sim: path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet') };
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--sim') out.sim = path.resolve(ROOT, argv[++i]);
  }
  return out;
}

const UPSERT_SQL = `
INSERT INTO fire_sim_outcomes (
  setup_id, sim_version, trade_date, session_date, fired_at, expires_at, create_lag_min,
  setup_type, origin_status, is_cluster_primary, pass_real, pass_mtm,
  bet_class, strategy_family, base_level, direction, session, entry_kind,
  is_sim_forward, sim_forward_added_date, sim_exit_model, valid_geometry,
  filled_r, fill_mode_r, outcome_r, dollars_r, entry_r, exit_r, t_entry_r, t_exit_r, mae_pts_r, mfe_pts_r,
  filled_s, fill_mode_s, outcome_s, dollars_s, entry_s, exit_s, t_entry_s, t_exit_s, mae_pts_s, mfe_pts_s,
  filled_l, fill_mode_l, outcome_l, dollars_l, entry_l, exit_l, t_entry_l, t_exit_l, mae_pts_l, mfe_pts_l,
  simulated_at
)
SELECT
  (r->>'id')::int, r->>'sim_version', (r->>'trade_date')::date, (r->>'session_date')::date,
  (r->>'fired_at')::timestamp, NULLIF(r->>'expires_at', '')::timestamp, NULLIF(r->>'create_lag_min', '')::double precision,
  r->>'setup_type', r->>'origin_status', (r->>'is_cluster_primary')::boolean, (r->>'pass_real')::boolean, (r->>'pass_mtm')::boolean,
  r->>'bet_class', r->>'strategy_family', r->>'base_level', NULLIF(r->>'direction', ''), r->>'session', r->>'entry_kind',
  (r->>'is_sim_forward')::boolean, NULLIF(r->>'sim_forward_added_date', '')::date, COALESCE(NULLIF(r->>'sim_exit_model', ''), 'STOP_TARGET_EXPIRY'), (r->>'valid_geometry')::boolean,
  (r->>'filled_R')::boolean, r->>'fill_mode_R', r->>'outcome_R', NULLIF(r->>'dollars_R', '')::double precision,
  NULLIF(r->>'entry_R', '')::double precision, NULLIF(r->>'exit_R', '')::double precision,
  NULLIF(r->>'t_entry_R', '')::double precision, NULLIF(r->>'t_exit_R', '')::double precision,
  NULLIF(r->>'mae_pts_R', '')::double precision, NULLIF(r->>'mfe_pts_R', '')::double precision,
  (r->>'filled_S')::boolean, r->>'fill_mode_S', r->>'outcome_S', NULLIF(r->>'dollars_S', '')::double precision,
  NULLIF(r->>'entry_S', '')::double precision, NULLIF(r->>'exit_S', '')::double precision,
  NULLIF(r->>'t_entry_S', '')::double precision, NULLIF(r->>'t_exit_S', '')::double precision,
  NULLIF(r->>'mae_pts_S', '')::double precision, NULLIF(r->>'mfe_pts_S', '')::double precision,
  COALESCE((r->>'filled_LIVE')::boolean, false), r->>'fill_mode_LIVE', r->>'outcome_LIVE', NULLIF(r->>'dollars_LIVE', '')::double precision,
  NULLIF(r->>'entry_LIVE', '')::double precision, NULLIF(r->>'exit_LIVE', '')::double precision,
  NULLIF(r->>'t_entry_LIVE', '')::double precision, NULLIF(r->>'t_exit_LIVE', '')::double precision,
  NULLIF(r->>'mae_pts_LIVE', '')::double precision, NULLIF(r->>'mfe_pts_LIVE', '')::double precision,
  (r->>'simulated_at')::timestamptz
FROM jsonb_array_elements($1::jsonb) AS r
ON CONFLICT (setup_id, sim_version) DO UPDATE SET
  trade_date = EXCLUDED.trade_date,
  sim_exit_model = EXCLUDED.sim_exit_model,   -- Claude 2026-11-18: the update list omitted it, so a re-load never corrected the classification
  is_cluster_primary = EXCLUDED.is_cluster_primary,
  create_lag_min = EXCLUDED.create_lag_min,
  session_date = EXCLUDED.session_date,
  pass_real = EXCLUDED.pass_real,
  pass_mtm = EXCLUDED.pass_mtm,
  filled_r = EXCLUDED.filled_r,
  fill_mode_r = EXCLUDED.fill_mode_r,
  outcome_r = EXCLUDED.outcome_r,
  dollars_r = EXCLUDED.dollars_r,
  entry_r = EXCLUDED.entry_r,
  exit_r = EXCLUDED.exit_r,
  t_entry_r = EXCLUDED.t_entry_r,
  t_exit_r = EXCLUDED.t_exit_r,
  mae_pts_r = EXCLUDED.mae_pts_r,
  mfe_pts_r = EXCLUDED.mfe_pts_r,
  filled_s = EXCLUDED.filled_s,
  fill_mode_s = EXCLUDED.fill_mode_s,
  outcome_s = EXCLUDED.outcome_s,
  dollars_s = EXCLUDED.dollars_s,
  entry_s = EXCLUDED.entry_s,
  exit_s = EXCLUDED.exit_s,
  t_entry_s = EXCLUDED.t_entry_s,
  t_exit_s = EXCLUDED.t_exit_s,
  mae_pts_s = EXCLUDED.mae_pts_s,
  mfe_pts_s = EXCLUDED.mfe_pts_s,
  filled_l = EXCLUDED.filled_l,
  fill_mode_l = EXCLUDED.fill_mode_l,
  outcome_l = EXCLUDED.outcome_l,
  dollars_l = EXCLUDED.dollars_l,
  entry_l = EXCLUDED.entry_l,
  exit_l = EXCLUDED.exit_l,
  t_entry_l = EXCLUDED.t_entry_l,
  t_exit_l = EXCLUDED.t_exit_l,
  mae_pts_l = EXCLUDED.mae_pts_l,
  mfe_pts_l = EXCLUDED.mfe_pts_l,
  simulated_at = EXCLUDED.simulated_at
`;

async function main() {
  const args = parseArgs(process.argv);
  const pyBin = path.join(ROOT, 'scratch', '.venv', 'bin', 'python');
  const rawJson = execFileSync(pyBin, [
    '-c',
    `import sys, pandas as pd; print(pd.read_parquet(sys.argv[1]).to_json(orient='records'))`,
    args.sim,
  ], { maxBuffer: 100 * 1024 * 1024, encoding: 'utf8' });

  const rows = JSON.parse(rawJson);
  const BATCH = 500;
  let total = 0;
  for (let i = 0; i < rows.length; i += BATCH) {
    const chunk = rows.slice(i, i + BATCH);
    await query(UPSERT_SQL, [JSON.stringify(chunk)]);
    total += chunk.length;
  }
  console.log(`Upserted ${total} rows into fire_sim_outcomes from ${args.sim}.`);
}

main().then(() => process.exit(0)).catch((err) => {
  console.error(err);
  process.exit(1);
});
