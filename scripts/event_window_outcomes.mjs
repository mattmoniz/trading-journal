// Do OUR setups make or lose money inside the scheduled-release window? (user 2026-11-15: volatility provides edge, how to approach it.) Descriptive, 0 counted tests, outside the sealed
// window. Per period: fires (is_cluster_primary, actual_pnl not null) whose fired_at lies in an event's measured window (event_window_profile) vs all other fires of the same period,
// split by offset bucket. Forward period uses ACTIVE+SHADOW only (BACKFILL is synthetic, hr-006); explore period (<= 2025-05-16) is the system's own replay.
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
const PERIODS = [['explore <=2025-05-16', '2023-03-07', '2025-05-16', `a.origin_status IS NOT NULL`], ['forward >=2026-06-15', '2026-06-15', '2099-01-01', `a.origin_status IN ('ACTIVE','SHADOW')`]];
const lookId = await logLook({ family: 'event_window_outcomes_20261115', dataWindow: 'explore <=2025-05-16 and forward >=2026-06-15 (sealed window untouched)', kind: 'EXPLORE', tests: 0, label: 'Setup outcomes inside scheduled-release windows (descriptive)', script: 'scripts/event_window_outcomes.mjs', prereg: 'docs/EVENT_WINDOW_PLAN_20261115.md' });
console.log('look logged:', lookId);
const w = (await query(`SELECT DISTINCT ON (event_type) event_type, from_min, to_min FROM event_window_profile ORDER BY event_type, computed_at DESC, id DESC`)).rows;
const wsql = w.map((x) => `(e.event_type = '${x.event_type}' AND rel BETWEEN ${x.from_min} AND ${x.to_min})`).join(' OR ');
for (const [name, a, b, filt] of PERIODS) {
  const r = (await query(`
    WITH f AS (SELECT a.id, a.trade_date, a.actual_pnl::float p, a.setup_type, a.fired_at FROM active_setups a WHERE a.is_cluster_primary AND a.actual_pnl IS NOT NULL AND a.trade_date BETWEEN $1::date AND $2::date AND ${filt}),
    tag AS (SELECT f.*, ev.event_type, ev.rel FROM f LEFT JOIN LATERAL (SELECT e.event_type, (EXTRACT(HOUR FROM f.fired_at) * 60 + EXTRACT(MINUTE FROM f.fired_at) - (split_part(e.event_time_et, ':', 1)::int * 60 + split_part(e.event_time_et, ':', 2)::int))::int rel
      FROM event_calendar e WHERE e.event_date = f.trade_date AND e.event_type IN ('CPI','NFP','FOMC_DECISION') LIMIT 1) ev ON true)
    SELECT CASE WHEN event_type IS NULL THEN 'no event today' WHEN ${wsql.replace(/e\.event_type/g, 'event_type')} THEN CASE WHEN rel < 0 THEN 'in window, before release' WHEN rel < 6 THEN 'in window, first 5 min' ELSE 'in window, later' END ELSE 'event day, outside window' END bucket,
      count(*)::int n, count(DISTINCT trade_date)::int days, round(avg(p)::numeric, 2) mean, round((percentile_cont(0.5) WITHIN GROUP (ORDER BY p))::numeric, 2) med, round((100.0 * avg((p > 0)::int))::numeric, 0) win_pct
    FROM tag GROUP BY 1 ORDER BY 1`, [a, b])).rows;
  console.log(`\n${name}`); console.table(r);
}
process.exit(0);
