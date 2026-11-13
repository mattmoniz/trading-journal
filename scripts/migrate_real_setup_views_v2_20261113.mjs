#!/usr/bin/env node
// Idempotent view update (docs/DB_MIGRATION_PROTOCOL.md; docs/SETUP_SCORING_CLOCK_EXITS_20261113.md): real_setups / real_primary_setups are rebuilt from the IMPORTED REAL_TRADE_FILTER
// (scripts/backtest_setup_status.mjs, one definition) instead of a hand-copied string, now that the filter keeps MARK_TO_MARKET exits taken at or before the row's own expiry (MTM_CLAUSE_V2).
// Views only: no table or data change. Same columns (SELECT * FROM active_setups), so CREATE OR REPLACE is valid. Undo: re-run scripts/migrate_real_setup_views_20261110.mjs (the V1 copy).
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
await query(`CREATE OR REPLACE VIEW real_setups AS SELECT * FROM active_setups WHERE ${REAL_TRADE_FILTER}`);
await query(`CREATE OR REPLACE VIEW real_primary_setups AS SELECT * FROM real_setups WHERE is_cluster_primary IS TRUE`);
await query(`COMMENT ON VIEW real_setups IS 'active_setups passing REAL_TRADE_FILTER (scripts/backtest_setup_status.mjs, imported, V2 clock-exit rule since 2026-11-13). Does not exclude the cv-051 flood window.'`);
console.log('views rebuilt from the imported REAL_TRADE_FILTER'); process.exit(0);
