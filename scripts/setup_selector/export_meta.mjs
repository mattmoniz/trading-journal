// Exports the canonical REAL_TRADE_FILTER and each setup type's bet class for the Python selector (hr-022: the real definitions, never copies).
// Usage: node scripts/setup_selector/export_meta.mjs   (writes scratch/setup_selector/meta.json)
import { REAL_TRADE_FILTER } from '../backtest_setup_status.mjs';
import { getBetClass } from '../../server/config/setupTypes.js';
import { query } from '../../server/db.js';
const types = (await query(`SELECT DISTINCT setup_type FROM active_setups WHERE trade_date >= '2026-07-09'`)).rows.map((r) => r.setup_type);
const betClass = Object.fromEntries(types.map((t) => [t, getBetClass(t)]));
import { writeFileSync, mkdirSync } from 'node:fs';
mkdirSync('scratch/setup_selector', { recursive: true });
writeFileSync('scratch/setup_selector/meta.json', JSON.stringify({ REAL_TRADE_FILTER, betClass }));
console.log('types', types.length);
process.exit(0);
