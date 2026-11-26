// Migration 2026-11-26 (Claude): idx_as_unique_setup no longer counts GUARD shadow counterfactual rows.
// Why: the partial unique index (trade_date, setup_type, COALESCE(status,'')) WHERE status IN ('ACTIVE','SHADOW') keeps ONE open
// row per setup type per day (anti re-fire, see server/routes/acd.js ~913 and ~5955). J29 / J100 / ODTE write skipped / guard-blocked
// fires as origin_status='SHADOW' rows with status 'ACTIVE' until resolved (so the strategy exit syncers resolve them), and those
// open counterfactual rows were taking the slot: a later LIVE same-type fire that day hit ON CONFLICT DO NOTHING -> SKIPPED_DUP
// (a missed Sim1 trade; found 2026-11-26 during the demoted liquidity-pull backfill). GUARD rows are records, not trades, so they
// are excluded from the slot. idx_as_unique_touch_instant (trade_date, setup_type, fired_at) still blocks the same touch twice.
// Index-only change, no data touched. Applies to schemas public and harness. Usage: node scripts/migrate_unique_setup_exclude_guard_20261126.mjs [--apply]
import { getClient } from '../server/db.js';

const APPLY = process.argv.includes('--apply');
const PRED = `status IN ('ACTIVE','SHADOW') AND NOT (origin_status = 'SHADOW' AND COALESCE(suppression_reason,'') LIKE 'GUARD\\_%')`;
const c = await getClient();
try {
  for (const schema of ['public', 'harness']) {
    const has = (await c.query(`SELECT 1 FROM pg_indexes WHERE schemaname = $1 AND indexname = 'idx_as_unique_setup'`, [schema])).rows.length;
    if (!has) { console.log(`${schema}: idx_as_unique_setup not found, skip`); continue; }
    const before = (await c.query(`SELECT indexdef FROM pg_indexes WHERE schemaname = $1 AND indexname = 'idx_as_unique_setup'`, [schema])).rows[0].indexdef;
    console.log(`${schema} BEFORE: ${before}`);
    // would the new, narrower index be violated by current rows? (it cannot be: it is a subset of the old predicate)
    const dup = (await c.query(`SELECT trade_date, setup_type, COALESCE(status,'') s, count(*) n FROM ${schema}.active_setups WHERE ${PRED} GROUP BY 1,2,3 HAVING count(*) > 1 LIMIT 5`)).rows;
    console.log(`${schema}: rows violating the new predicate: ${dup.length}`);
    if (!APPLY) continue;
    await c.query(`CREATE UNIQUE INDEX IF NOT EXISTS idx_as_unique_setup_v2 ON ${schema}.active_setups (trade_date, setup_type, COALESCE(status, ''::character varying)) WHERE ${PRED}`);
    await c.query('BEGIN');
    await c.query(`DROP INDEX ${schema}.idx_as_unique_setup`);
    await c.query(`ALTER INDEX ${schema}.idx_as_unique_setup_v2 RENAME TO idx_as_unique_setup`);
    await c.query('COMMIT');
    const after = (await c.query(`SELECT indexdef FROM pg_indexes WHERE schemaname = $1 AND indexname = 'idx_as_unique_setup'`, [schema])).rows[0].indexdef;
    console.log(`${schema} AFTER: ${after}`);
  }
} catch (e) { try { await c.query('ROLLBACK'); } catch (_) {} console.error('FAILED', e.message); process.exitCode = 1; }
finally { c.release(); }
process.exit(process.exitCode || 0);
