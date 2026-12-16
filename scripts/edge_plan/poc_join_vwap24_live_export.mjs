// Row 583: export the live POC join rows (frozen filter) and the NQ 1-min bars they need. Both bounds on price_bars_primary (cv-009).
import fs from 'fs';
import pool from '../../server/db.js';
const OUT = 'scratch/edge_plan/poc_join_vwap24_live';
const rows = await pool.query(`SELECT id, setup_type, fired_at::text AS fired_at, price_at_detection, actual_pnl, resolution_method
  FROM active_setups WHERE setup_type IN ('POC_ROTATION_JOIN_LONG','POC_ROTATION_JOIN_SHORT') AND origin_status IN ('ACTIVE','SHADOW')
  AND is_cluster_primary AND actual_pnl IS NOT NULL AND stale_entry_price_basis IS NOT TRUE
  AND fired_at >= '2026-08-31' AND fired_at < '2026-12-15 12:59:00' ORDER BY fired_at`);
const bars = await pool.query(`SELECT ts::text AS ts, high, low, close, volume FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= '2026-07-20' AND ts < '2026-12-15 13:00:00' ORDER BY ts`);
fs.writeFileSync(`${OUT}/rows.json`, JSON.stringify(rows.rows)); fs.writeFileSync(`${OUT}/bars.json`, JSON.stringify(bars.rows));
console.log(`rows ${rows.rows.length}, bars ${bars.rows.length} (${bars.rows[0]?.ts} .. ${bars.rows.at(-1)?.ts})`); await pool.end();
