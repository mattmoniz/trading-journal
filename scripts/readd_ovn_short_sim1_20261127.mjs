#!/usr/bin/env node
/**
 * Deploy script (run by Claude at deploy with user go): lift SIM1_STEPDOWN demotion
 * for OVERNIGHT_ORDERFLOW_SHORT ONLY via an append-only row (hr-068) that breaks the
 * sticky_demoted chain in scripts/sim1_stepdown.mjs without touching OVERNIGHT_ORDERFLOW_LONG
 * (which stays DEMOTED per J119 Tier 3 quarantine + S2 BENCHED) or deleting/mutating any rows.
 *
 * Adding LONG later is a one-line config change in READD_TYPES below.
 *
 * Usage:
 *   node scripts/readd_ovn_short_sim1_20261127.mjs --dry-run
 *   node scripts/readd_ovn_short_sim1_20261127.mjs --confirm
 */
import pool, { query } from '../server/db.js';

const SIGNAL_TYPE = 'SIM1_STEPDOWN';
const WINDOW_DAYS = 0;

// One-line config: add 'OVERNIGHT_ORDERFLOW_LONG' here only with explicit user go.
export const READD_TYPES = Object.freeze([
  'OVERNIGHT_ORDERFLOW_SHORT',
]);

export const REASON = 'User go 2026-11-27 (J146/J145): re-add OVERNIGHT_ORDERFLOW_SHORT to Sim1 with profit lock; OVERNIGHT_ORDERFLOW_LONG remains demoted (J119 quarantine + S2 BENCHED)';

export async function runReadd({ queryFn = query, dryRun = true } = {}) {
  const before = await queryFn(`
    SELECT DISTINCT ON (signal_name) id, run_date::text AS run_date, signal_name, recommendation
    FROM performance_audit
    WHERE signal_type = $1 AND signal_name LIKE 'OVERNIGHT_ORDERFLOW_%'
    ORDER BY signal_name, run_date DESC, id DESC
  `, [SIGNAL_TYPE]);

  const rowsToInsert = READD_TYPES.map((setupType) => ({
    signal_type: SIGNAL_TYPE,
    window_days: WINDOW_DAYS,
    signal_name: setupType,
    recommendation: 'INSUFFICIENT',
    notes: {
      status: 'INSUFFICIENT',
      n: 0,
      total_post_freeze_n: 0,
      days: 0,
      ci80: null,
      ci90: null,
      reason: REASON,
      sticky_demoted: false,
      source: 'scripts/readd_ovn_short_sim1_20261127.mjs',
      at: new Date().toISOString(),
    },
  }));

  if (!dryRun) {
    for (const r of rowsToInsert) {
      await queryFn(`
        INSERT INTO performance_audit (run_date, window_days, signal_type, signal_name, sample_size, ev_per_trade, recommendation, notes)
        VALUES (CURRENT_DATE, $1, $2, $3, 0, NULL, $4, $5)
        ON CONFLICT (run_date, window_days, signal_type, signal_name)
        DO UPDATE SET
          sample_size = EXCLUDED.sample_size,
          ev_per_trade = EXCLUDED.ev_per_trade,
          recommendation = EXCLUDED.recommendation,
          notes = EXCLUDED.notes
      `, [r.window_days, r.signal_type, r.signal_name, r.recommendation, JSON.stringify(r.notes)]);
    }
  }

  return { dryRun, before: before.rows, rowsToInsert };
}

async function main() {
  const confirm = process.argv.includes('--confirm');
  const dryRun = !confirm;
  const out = await runReadd({ dryRun });
  console.log(JSON.stringify(out, null, 2));
  if (dryRun) {
    console.log('\nDRY RUN ONLY. Re-run with --confirm to insert the append-only SIM1_STEPDOWN row.');
  }
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main()
    .then(async () => { await pool.end(); process.exit(0); })
    .catch(async (err) => { console.error(err); await pool.end().catch(() => {}); process.exit(1); });
}
