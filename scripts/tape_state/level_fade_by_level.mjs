// Descriptive: how the app's own level fades did by LEVEL, 2026-07-10..2026-12-09 (the TapeLens depth window).
// User 2026-12-10 'Which levels faired the best'. Real rows only (REAL_TRADE_FILTER, cluster primary, hr-006/007/012),
// cv-051 post-close flood excluded, split RTH / Globex (is_rth, cv-004). Logs a look first (hr-023).
import pool from '../../server/db.js';
import { REAL_TRADE_FILTER } from '../backtest_setup_status.mjs';
import { logLook } from '../lib/look_ledger.mjs';

const look = await logLook({ family: 'level_fade_by_level_20261210', dataWindow: '2026-07-10..2026-12-09', kind: 'EXPLORE', tests: 0,
  label: 'Level fades by level (descriptive, user question)', script: 'scripts/tape_state/level_fade_by_level.mjs',
  notes: 'Descriptive table for the user; no rule chosen from it. Feeds the TapeLens-at-levels execution plan.' });
console.error('look', look);

const { rows } = await pool.query(`
  WITH f AS (
    SELECT regexp_replace(setup_type, '_FADE_(LONG|SHORT).*$', '') AS level,
           CASE WHEN setup_type ~ '_FADE_LONG' THEN 'L' ELSE 'S' END AS side,
           is_rth, fired_at::date AS d, actual_pnl::float AS pnl
    FROM active_setups
    WHERE fired_at >= '2026-07-10' AND fired_at < '2026-12-10'
      AND setup_type ~ '_FADE_(LONG|SHORT)'
      AND ${REAL_TRADE_FILTER} AND is_cluster_primary
      AND actual_pnl IS NOT NULL
      AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00'))
  , dd AS (SELECT level, is_rth, d, sum(pnl) dp FROM f GROUP BY 1,2,3)
  SELECT f.level, f.is_rth, count(*)::int n, count(DISTINCT f.d)::int days,
         round(avg(f.pnl)::numeric,2)::float per_trade, round(sum(f.pnl)::numeric)::float total,
         round(100.0*avg((f.pnl>0)::int)::numeric)::int win_pct,
         sum((f.side='L')::int)::int longs, round(avg(f.pnl) FILTER (WHERE f.side='L')::numeric,1)::float long_pt,
         round(avg(f.pnl) FILTER (WHERE f.side='S')::numeric,1)::float short_pt,
         (SELECT round(100.0*avg((dp>0)::int)) FROM dd WHERE dd.level=f.level AND dd.is_rth=f.is_rth)::int day_pos_pct
  FROM f GROUP BY 1,2 ORDER BY 2 DESC, 5 DESC`);
console.log(JSON.stringify(rows));
await pool.end();
