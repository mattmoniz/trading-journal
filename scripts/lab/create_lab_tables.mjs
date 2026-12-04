// Research Lab P2: the persistent trial log (docs/RESEARCH_LAB_DESIGN_20261204.md v2 section 5.2). Idempotent (IF NOT EXISTS); additive only,
// no existing table touched, so no backup is needed (docs/DB_MIGRATION_PROTOCOL.md). Usage: node scripts/lab/create_lab_tables.mjs
import { query } from '../../server/db.js';

await query(`CREATE TABLE IF NOT EXISTS lab_trials (
  id            bigserial PRIMARY KEY,
  logged_at     timestamptz NOT NULL DEFAULT now(),
  domain        text NOT NULL,            -- 'market_explore' | 'setups_recent' | ... (maps to a scripts/quant/domain_groups.json group)
  data_window   text NOT NULL,            -- EXPLORE | RECENT | VAULT
  page          text NOT NULL,            -- factor_explorer | strategy_builder | ...
  config_hash   text NOT NULL,            -- sha1 of the canonical config (same config twice = one test in the rollup)
  config        jsonb NOT NULL,
  k_choices     integer NOT NULL DEFAULT 1, -- picked 1 of K (setups, buckets) -> charged K
  look_id       bigint                    -- research_looks.id once rolled up nightly (scripts/lab/rollup_trials.mjs)
)`);
await query('CREATE INDEX IF NOT EXISTS idx_lab_trials_unrolled ON lab_trials (domain, data_window) WHERE look_id IS NULL');
const r = await query(`SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'lab_trials' ORDER BY ordinal_position`);
console.log('[lab tables] lab_trials:', r.rows.map((x) => `${x.column_name} ${x.data_type}`).join(', '));
process.exit(0);
