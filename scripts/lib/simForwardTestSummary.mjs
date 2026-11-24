// Sim1 forward test progress (prereg A30 / A30b / A30c, register row 85) and the entry drift guard's log-only read (register row 75), for the Monitor & Learning
// page (cv-110): key `simForwardTest` of public/learning_monitor.json. COUNTS ONLY: no P&L is shown before each stream's single read (A30: "No look before 60").
// Streams = the SIM_FORWARD_TEST map in server/services/setupEligibility.js (STOP_SWEEP long and short pooled). Display only; places no orders.
import { query } from '../../server/db.js';
import { SIM_FORWARD_TEST } from '../../server/services/setupEligibility.js';

export const START = '2026-11-12 08:55:00';     // the restart that made A30 live (A30b types from 09:02; the read counts rows fired after their own start)
export const READ_AT = 60;
const STREAMS = [
  { name: 'IB high fade short', types: ['IB_HIGH_FADE_SHORT'], session: 'RTH' },
  { name: 'Stop sweep (long + short)', types: ['STOP_SWEEP_LONG', 'STOP_SWEEP_SHORT'], session: 'RTH' },
  { name: 'Floor pivot fade short (overnight)', types: ['FLOOR_PIVOT_FADE_SHORT_OVERNIGHT'], session: 'Globex' },
  { name: 'Globex VWAP fade short', types: ['GLOBEX_VWAP_FADE_SHORT'], session: 'both' },
  // A30c / A30d (2026-11-13): counted from the restart that loaded them (perf_snapshots DEPLOY cd65d22db0+ at 07:55:48 ET); read targets from SIM_FORWARD_TEST
  ...['MAJOR_PIVOT_DEFENDED_BREAK_SHORT', 'OPEN_DRIVE_LONG', 'FLOOR_R1_FADE_SHORT_OVERNIGHT', 'VALUE_AREA_RESPONSIVE_SHORT', 'PD_SESSION_MID_FADE_SHORT_OVERNIGHT', 'CAM_S1_FADE_LONG', 'FLOOR_R3_FADE_SHORT']
    .map((t) => ({ name: t.toLowerCase().replace(/_/g, ' ').replace(/ overnight$/, ' (overnight)').replace(/^pd /, 'PD ').replace(/^cam s1/, 'Cam S1').replace(/^floor r(\d)/, 'Floor R$1').replace(/^./, (c) => c.toUpperCase()),
      types: [t], session: /OVERNIGHT/.test(t) ? 'Globex' : 'RTH', start: '2026-11-13 07:55:48', readAt: SIM_FORWARD_TEST.get(t)?.readAt })),
  // A30e (2026-11-23, user keep-list): counted from the evening restart that loaded it; no Sim1 order of this type can exist before that restart.
  { name: 'PD low fade short', types: ['PD_LOW_FADE_SHORT'], session: 'RTH', start: '2026-11-23 21:00:00', readAt: SIM_FORWARD_TEST.get('PD_LOW_FADE_SHORT')?.readAt },
];
export const NEXT = [
  `Each stream is read ONCE at its own target (${READ_AT}; major pivot defended break short at 30, A30c) of resolved live trades with a broker fill, counted from its own start (A30/A30b 11-12 08:55, A30c/A30d 11-13 07:55 ET): positive mean, interval above zero and still positive without the 5 best days = keep on Sim1 and register for Q1 2027; otherwise back to shadow.`,
  'Fires that stay SHADOW (another position open, an opposite-direction trade, a gate) do not count; the card shows how many, so a stream that never gets orders is visible.',
  'Day regime log (A34): read once at 60 forward days: dense-map days at least 200 dollars a day worse than sparse ones, or gap-down days at least 200 better, each with the interval clear of zero = a day-filter candidate.',
  `The drift guard is read once at 30 filled market entries: enforce only if it flags the large misses and the skipped trades did not do better (docs/ENTRY_DRIFT_GUARD_PREREG_20261112.md).`,
];

const STREAM_SQL = `
  SELECT count(*)::int AS fires,
         count(*) FILTER (WHERE a.origin_status = 'ACTIVE')::int AS live,
         count(*) FILTER (WHERE a.origin_status = 'SHADOW')::int AS shadowed,
         count(*) FILTER (WHERE a.origin_status = 'ACTIVE' AND e.setup_id IS NOT NULL)::int AS filled,
         count(*) FILTER (WHERE a.origin_status = 'ACTIVE' AND e.setup_id IS NOT NULL AND a.status IN ('RESOLVED', 'EXPIRED'))::int AS resolved_filled,
         count(*) FILTER (WHERE a.origin_status = 'ACTIVE' AND e.setup_id IS NULL AND a.status IN ('RESOLVED', 'EXPIRED'))::int AS closed_without_fill,
         max(a.fired_at)::text AS last_fire
  FROM active_setups a
  LEFT JOIN (SELECT DISTINCT setup_id FROM order_placements WHERE purpose = 'ENTRY' AND status = 'FILLED') e ON e.setup_id = a.id
  WHERE a.setup_type = ANY($1) AND a.fired_at >= $2::timestamp AND COALESCE(a.is_cluster_primary, true)`;
const GUARD_SQL = `
  SELECT count(*)::int AS checks, count(*) FILTER (WHERE g.would_skip)::int AS would_skip, count(*) FILTER (WHERE g.stale)::int AS stale,
         count(DISTINCT g.setup_id) FILTER (WHERE EXISTS (SELECT 1 FROM order_placements o WHERE o.setup_id = g.setup_id AND o.purpose = 'ENTRY' AND o.status = 'FILLED'))::int AS filled_entries
  FROM entry_drift_guard_log g WHERE g.mode = 'LOG_ONLY'`;

export async function simForwardTestSummary(queryFn = query) {
  const exempt = new Set(SIM_FORWARD_TEST.keys()), streams = [];
  for (const s of STREAMS) {
    const r = (await queryFn(STREAM_SQL, [s.types, s.start || START])).rows[0];
    streams.push({ ...s, active: s.types.every((t) => exempt.has(t)), ...r, toRead: Math.max(0, (s.readAt || READ_AT) - (r.resolved_filled || 0)) });
  }
  const guard = (await queryFn(GUARD_SQL)).rows[0];
  // A34 day-regime log (counts only): forward days logged, and how many fall in the gap-down / dense cells (dense = above the median of the previous 60 logged days).
  const dr = (await queryFn(`SELECT d.forward, d.gap_adr < 0 AS gap_down, d.cluster_near_open > (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY p.cluster_near_open) FROM (SELECT cluster_near_open FROM day_regime_log p2
      WHERE p2.trade_date < d.trade_date ORDER BY p2.trade_date DESC LIMIT 60) p) AS dense FROM day_regime_log d`)).rows.filter((r) => r.forward);
  const dayRegime = { forwardDays: dr.length, readAt: 60, gapDown: dr.filter((r) => r.gap_down).length, dense: dr.filter((r) => r.dense).length };
  return { state: 'OK', generatedAt: new Date().toISOString(), start: START, readAt: READ_AT, streams, guard: { ...guard, readAt: 30 }, dayRegime, next: NEXT };
}
