// Break and run's long RETEST add-on (2026-12-08, user: go for option 1, the add-on; docs/BREAK_RETEST_SIM1_DESIGN_20261208.md; register rows 386 / 387).
// breakRunOrders.js writes the row (a LIMIT buy one tick through the broken high, resting 30 minutes from the entry bar's start); orderSweep.js places it as an ordinary
// LIMIT and never escalates it to market (NO_ESCALATION_PREFIXES); THIS module resolves it, called first for every BREAK_RETEST_ row by resolveSetups.js:
//   - ACTIVE (a real order was expected): unfilled at fired_at + 30 min -> EXPIRED NOT_FILLED (RETEST_UNFILLED), and sweepExits cancels the resting order (existing path).
//     Filled -> the walk starts at the FILL minute (the broker's own fill time, order_placements.latest_transaction_time, Unix seconds on real rows; only when that is
//     missing or not a Unix time (J252) the FILLED row's last_update_at, so a filled trade can never wait forever for a time).
//   - SHADOW / GUARD_ (no order): the fill is simulated on the bars exactly as the limit would fill (opens at or below the limit: at that open; else trades down to it: at it).
//   - After the fill (the tested rule, scripts/edge_plan/expand_retest.retest): stop first when stop and target touch one bar; on an INTRABAR fill the target does not count on
//     the fill minute (a gap fill at the open counts it); out at expires_at (16:00) on the last bar's close. The broker STOP is the real stop (placed by reconciliation).
// Known, accepted differences from the research rule: the limit is one tick through the high (fills on exactly the bars research fills on, one tick better); stop / target are
// fixed from the limit price (research recomputes them from a gap open); the order goes out about 20 s after the entry bar starts.
import { query } from '../db.js';
import { LIVE_INSTRUMENT } from '../config/instruments.js';

export const BREAK_RETEST = { waitMin: 30, tick: 0.25 };

const tsSec = (ts) => Date.UTC(+ts.slice(0, 4), +ts.slice(5, 7) - 1, +ts.slice(8, 10), +ts.slice(11, 13), +ts.slice(14, 16), +(ts.slice(17, 19) || 0)) / 1000;
/** Pure: naive ET 'YYYY-MM-DD HH:MM:SS' plus whole minutes. */
export const addMinEt = (ts, n) => new Date((tsSec(ts) + 60 * n) * 1000).toISOString().slice(0, 19).replace('T', ' ');
/** Pure: the 30-minute deadline of a retest row (fired_at = the entry bar's start). */
export const deadlineOf = (firedAt, cfg = BREAK_RETEST) => addMinEt(String(firedAt).slice(0, 19), cfg.waitMin);
/** Pure: floor a naive ET timestamp to its minute (cv-010). */
export const floorMinute = (ts) => `${String(ts).slice(0, 16)}:00`;

/** Pure: the simulated fill of a LONG limit at `limit` on bars (time order, from fired_at, ts < deadline). Returns null or { i, px, intrabar }. */
export function simulateFill(bars, limit, deadline) {
  for (let i = 0; i < bars.length; i++) {
    const b = bars[i];
    if (b.ts >= deadline) break;
    if (b.open <= limit) return { i, px: b.open, intrabar: false };      // opens at or through the limit: a resting limit fills at that open
    if (b.low <= limit) return { i, px: limit, intrabar: true };
  }
  return null;
}

/** Pure: the exit walk of a LONG from its fill bar (bars[0] = the fill minute). Returns null (still open) or { resolution, method, px, ts }. */
export function walkExit(bars, { stop, t1, intrabar, expiresAt, nowEt }) {
  for (let i = 0; i < bars.length; i++) {
    const b = bars[i];
    if (b.low <= stop) return { resolution: 'STOP_HIT', method: 'PRICE_CLEAN', px: stop, ts: b.ts };                       // stop first (conservative), counts on the fill bar
    if (t1 != null && b.high >= t1 && !(i === 0 && intrabar)) return { resolution: 'TARGET_HIT', method: 'PRICE_CLEAN', px: t1, ts: b.ts };
  }
  if (expiresAt && nowEt >= expiresAt && bars.length) { const last = bars[bars.length - 1]; return { resolution: 'TIME_EXPIRED', method: 'TIMEOUT_EXIT', px: last.close, ts: last.ts }; }
  return null;
}

/** Pure: what to do with one retest row. order = its ENTRY order_placements row or null; fillTs = the broker's fill time as naive ET text (or null).
 * barsFrom(ts) is supplied by the caller (bars ts >= that minute, < expires_at, <= now). Returns { kind: 'WAIT' } | { kind: 'UNFILLED' } | { kind: 'EXIT', entry, ... }. */
export function decideRetest(row, { order, fillTs, bars, nowEt }, cfg = BREAK_RETEST) {
  const limit = Number(row.entry_zone_low), stop = Number(row.stop_level), t1 = row.t1_level == null ? null : Number(row.t1_level), deadline = deadlineOf(row.fired_at, cfg);
  const real = row.status === 'ACTIVE' && row.origin_status === 'ACTIVE' && !String(row.suppression_reason || '').startsWith('GUARD_');
  let fill = null, walkBars = null;
  if (real) {
    const filled = order && (order.status === 'FILLED' || Number(order.filled_quantity) > 0);
    if (!filled) return nowEt >= deadline ? { kind: 'UNFILLED' } : { kind: 'WAIT' };
    const px = order.avg_fill_price == null ? NaN : Number(order.avg_fill_price), at = fillTs ? floorMinute(fillTs) : null;   // Number(null) is 0: never an entry price (J252)
    if (!(Number.isFinite(px) && px > 0) || !at) return { kind: 'WAIT', why: 'filled, fill price or time not known yet' };
    fill = { px, intrabar: px >= limit - 1e-9 }; walkBars = bars.filter((b) => b.ts >= at);
  } else {
    const f = simulateFill(bars, limit, deadline);
    if (!f) return nowEt >= deadline ? { kind: 'UNFILLED' } : { kind: 'WAIT' };
    fill = f; walkBars = bars.slice(f.i);
  }
  const ex = walkExit(walkBars, { stop, t1, intrabar: fill.intrabar, expiresAt: row.expires_at, nowEt });
  return ex ? { kind: 'EXIT', entry: fill.px, ...ex } : { kind: 'WAIT' };
}

/** The resolver step for one BREAK_RETEST_ row (called by resolveSetups.js before every other branch). Returns 1 when the row changed, else 0. */
export async function resolveBreakRetestRow(row, { nowEt, io = null, q = query } = {}) {
  const o = (await q(`SELECT status, filled_quantity, avg_fill_price::float AS avg_fill_price,
      COALESCE(CASE WHEN latest_transaction_time > 1e9 THEN (to_timestamp(latest_transaction_time) AT TIME ZONE 'America/New_York')::text END,
        CASE WHEN status = 'FILLED' THEN last_update_at::text END) AS fill_et
    FROM order_placements WHERE setup_id = $1 AND purpose = 'ENTRY' ORDER BY id DESC LIMIT 1`, [row.id])).rows[0] || null;
  const end = row.expires_at || `${row.trade_date} 16:00:00`;
  const bars = (await q(`SELECT ts::text AS ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp AND ts <= NOW()::timestamp ORDER BY ts`, [floorMinute(row.fired_at), end])).rows;   // both bounds (cv-009)
  const d = decideRetest(row, { order: o, fillTs: o?.fill_et || null, bars, nowEt });
  if (d.kind === 'WAIT') return 0;
  if (d.kind === 'UNFILLED') {
    const r = await q(`UPDATE active_setups SET status='EXPIRED', resolution='NOT_FILLED', resolution_method='RETEST_UNFILLED', actual_outcome='NOT_FILLED', actual_pnl=NULL,
      resolved_at=NOW(), updated_at=NOW() WHERE id=$1 AND status=$2`, [row.id, row.status]);
    if (r.rowCount && row.status === 'ACTIVE' && io) io.emit('setup-expired', { setupId: row.id, setupType: row.setup_type, resolution: 'NOT_FILLED' });
    return r.rowCount ? 1 : 0;
  }
  const pnl = (d.px - d.entry) * LIVE_INSTRUMENT.dollarsPerPoint - LIVE_INSTRUMENT.commissionPerRoundTrip;   // LONG only
  const r = await q(`UPDATE active_setups SET status='RESOLVED', resolution=$2, resolution_method=$3, actual_pnl=$4, price_at_resolution=$5, resolved_at=$6, updated_at=NOW()
    WHERE id=$1 AND status=$7`, [row.id, d.resolution, d.method, Math.round(pnl * 100) / 100, d.px, d.ts, row.status]);
  if (r.rowCount && row.status === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution: d.resolution });
  return r.rowCount ? 1 : 0;
}
