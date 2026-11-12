// Execution ledger (2026-11-11, work spec S6): how late and how far off every live MARKET entry is, for the Monitor & Learning page (cv-110): key `execLedger` of public/learning_monitor.json.
// It is the standing version of the hand computation scripts/fable_review_20261111/exec_latency.py (SQL = tell_exec.sql, without \copy). Display only; reads no outcome; places NO orders.
// Delays are seconds, differences taken in SQL on the naive ET timestamp columns (fill stamp LastFillDateTime is converted to naive ET exactly as tell_exec.sql does). gap_pts = direction x (fill price - model price), positive = filled worse than the model.
// The turn signal is left out on purpose: turn_signal_events.active_setup_id is set on no row (0 of 137 on 2026-11-11), so there is no order to measure; `turn` is always null.
import { query } from '../../server/db.js';

export const NEXT = [
  'Not enough history: keep logging until a signal has 10 earlier days.',
  "A flagged day: Claude reads that day's entries and writes the cause (our delay, the gap, or the broker) in OPEN_THREADS.",
  'This ledger is the input of the entry drift guard (strategy review work plan step 2), which Claude builds.',
];
const LAST_N = 30, SHOW_N = 10, MIN_DAYS = 10;
const COLS = ['fire_to_detect', 'detect_to_submit', 'fire_to_submit', 'submit_to_fill', 'gap_pts'];

// Same fields for both signals; only the model price / risk expressions differ. Delays in seconds computed in SQL.
const COMMON = (a) => `to_char(${a}.fired_at, 'YYYY-MM-DD HH24:MI:SS') AS t, ${a}.trade_date::text AS d, ${a}.direction::int AS dir,
  EXTRACT(EPOCH FROM (${a}.detected_at - ${a}.fired_at))::float AS fire_to_detect,
  EXTRACT(EPOCH FROM (o.submitted_at - ${a}.detected_at))::float AS detect_to_submit,
  EXTRACT(EPOCH FROM (o.submitted_at - ${a}.fired_at))::float AS fire_to_submit,
  EXTRACT(EPOCH FROM ((to_timestamp((o.raw_last_order_update->>'LastFillDateTime')::numeric) AT TIME ZONE 'America/New_York') - o.submitted_at))::float AS submit_to_fill,
  (${a}.direction * (o.avg_fill_price - MODEL))::float AS gap_pts`;
const TELL_SQL = `SELECT t.id::int AS id, ${COMMON('t').replace('MODEL', 't.entry_price')}, t.risk_points::float AS risk
  FROM amt_tell_trades t JOIN order_placements o ON o.setup_id = t.active_setup_id AND o.purpose = 'ENTRY'
  WHERE t.active_setup_id IS NOT NULL ORDER BY t.fired_at, t.id`;
const VAC_SQL = `SELECT v.id::int AS id, v.track, ${COMMON('v').replace('MODEL', 'v.entry_open')}, (2.5 * v.etr)::float AS risk
  FROM vacuum_live_events v JOIN order_placements o ON o.setup_id = v.active_setup_id AND o.purpose = 'ENTRY'
  WHERE v.active_setup_id IS NOT NULL ORDER BY v.fired_at, v.id`;   // risk = the live stop distance 2.5 x ETR (etr is not in the vac SELECT of tell_exec.sql; added here, needed for the share of risk)

const fin = (x) => typeof x === 'number' && Number.isFinite(x);
// Linear-interpolation percentile (pandas quantile / percentile_cont), the method of exec_latency.py.
export function quantile(a, p) {
  const s = a.filter(fin).sort((x, y) => x - y); if (!s.length) return null;
  const h = (s.length - 1) * p, lo = Math.floor(h), hi = Math.ceil(h); return s[lo] + (s[hi] - s[lo]) * (h - lo);
}
const medP90 = (a) => { const v = a.filter(fin); return { n: v.length, med: quantile(v, 0.5), p90: quantile(v, 0.9) }; };
const both = (rows, f) => ({ all: medP90(rows.map(f)), last30: medP90(rows.slice(-LAST_N).map(f)) });

// A day is flagged when its median absolute gap is above the 90th percentile of that signal's EARLIER daily medians; evaluated only once 10 earlier days exist.
// Returns null ("not enough history") until some day has 10 earlier days, else the array of flagged days (possibly empty). The count of logged days is `days` on the signal.
export function flaggedDays(rows) {
  const by = new Map();
  for (const r of rows) if (fin(r.gap_pts)) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(Math.abs(r.gap_pts)); }
  const days = [...by.keys()].sort().map((d) => ({ date: d, n: by.get(d).length, medAbsGap: quantile(by.get(d), 0.5) }));
  if (days.length <= MIN_DAYS) return null;
  const flagged = [];
  for (let i = MIN_DAYS; i < days.length; i++) {
    const thr = quantile(days.slice(0, i).map((x) => x.medAbsGap), 0.9);
    if (days[i].medAbsGap > thr) flagged.push({ date: days[i].date, n: days[i].n, medAbsGap: days[i].medAbsGap, threshold: thr });
  }
  return flagged;
}

export function summarizeSignal(rows) {
  const stats = Object.fromEntries(COLS.map((c) => [c, both(rows, (r) => r[c])]));
  const share = (r) => (fin(r.gap_pts) && fin(r.risk) && r.risk > 0 ? r.gap_pts / r.risk : null);
  const days = [...new Set(rows.map((r) => r.d))].sort();
  return { n: rows.length, days: days.length, firstDate: days[0] || null, lastDate: days[days.length - 1] || null, stats, gapShareOfRisk: both(rows, share),
    last10: rows.slice(-SHOW_N).reverse().map((r) => ({ t: r.t, side: r.dir === 1 ? 'LONG' : 'SHORT', track: r.track ?? null, ...Object.fromEntries(COLS.map((c) => [c, r[c]])) })),
    flaggedDays: flaggedDays(rows) };
}

export async function loadExecRows() {
  const tell = (await query(TELL_SQL)).rows, vac = (await query(VAC_SQL)).rows;
  return { tell, vacuum: vac };
}

export async function execLedgerSummary() {
  const { tell, vacuum } = await loadExecRows();
  return { state: 'OK', generatedAt: new Date().toISOString(), tell: summarizeSignal(tell), vacuum: summarizeSignal(vacuum), turn: null,
    definitions: { gap_pts: 'direction x (fill price - model price); positive = filled worse than the model assumed', gap_share_of_risk: 'tell: gap_pts / risk_points; liquidity pull: gap_pts / (2.5 x ETR)', last30: 'the last 30 entries by fire time', flaggedDays: 'median |gap| of the day above the 90th percentile of earlier daily medians; null until 10 earlier days exist' },
    next: NEXT };
}
