import pool from '../../server/db.js';
import fs from 'fs';
const r = await pool.query(`
  SELECT a.id, a.fired_at::text f, a.trade_date::text td, a.status, a.resolution, a.broker_pnl::float bp, a.actual_pnl::float ap, a.is_cluster_primary cp
  FROM active_setups a
  JOIN (SELECT DISTINCT setup_id FROM order_placements WHERE purpose = 'ENTRY' AND status = 'FILLED') e ON e.setup_id = a.id
  WHERE a.setup_type = 'GLOBEX_VWAP_FADE_SHORT' AND a.fired_at >= '2026-11-12 08:55:00' AND a.origin_status = 'ACTIVE' AND a.status IN ('RESOLVED','EXPIRED')
  ORDER BY a.fired_at`);
fs.writeFileSync('scratch/vwap_read_rows_20261215.json', JSON.stringify(r.rows));
console.log('rows', r.rows.length, 'broker_pnl null', r.rows.filter(x => x.bp == null).length, 'actual null', r.rows.filter(x => x.ap == null).length);
await pool.end();
