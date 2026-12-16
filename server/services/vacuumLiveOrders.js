// Sim1 order wiring of the user's ORIGINAL expansion rule (2026-11-09, user: "why do you resist to wire them live"). Rule: scripts/vacuum_live/shadow.py logs ROC10 expansion onsets to vacuum_live_events (both Globex and RTH);
// the events it marks `taken` (one position per track at a time) become REAL orders on the SIMULATED account by writing ordinary active_setups rows -- NO new order-submission code, exactly like amtTellOrders.js:
// orderSweep.js sweepEntries() places the MARKET entry (VACUUM_EXP_ is in MARKET_ENTRY_PREFIXES), reconciliation.js places the protective STOP at stop_level after the fill, and when this service marks the row RESOLVED
// sweepExits() flattens at market. The generic resolver (resolveSetups.js VACUUM_EXP_ branch) walks the stop and backstops at expires_at (the hard flat); structural invalidation skips these rows.
//
// Rules (fixed in writing before any order): 1 MNQ, both tracks (Globex entries until 09:25, RTH 09:35-15:50, set by the detector), entry = next bar open ~ the fire (market), stop = signal close -/+ 2.5 x EMA10(TR) (the
// spec's V0 stop; the detector's `etr`), NO profit target (t1_level is an unreachable placeholder, SIERRA_USE_OCO_BRACKET must stay off), exit = 30 bars after the entry bar (the detector writes outcome_at when that bar exists)
// or the hard flat (09:29:50 Globex, 15:55 RTH, 13:10 on early closes) via expires_at, or the broker stop. SIM ONLY: the type is exempt from the roster gate only while DTC_AUTO_REARM_SAFE=true (setupTypes.js).
// NOT a validated edge: the research has no significant result; this is a forward test the user asked to see live.
//
// Safety: VACUUM_EXP_ORDERS.enabled is the kill switch; the service pauses ITSELF in memory (and for the day, via amt_tell_alarms kinds VAC_*) on any misfire (stuck ACTIVE row, generic mark-to-market resolution, double entry,
// unflattened position). An event is entered only while FRESH (age since the signal bar closed <= maxAgeSec), never on a restart/catch-up replay. Naive ET timestamp strings straight from the database, never JS Date-parsed.
import { FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { createStrategyService, isBusyAcrossFamilies, RESOLVE_SQL } from './strategyOrderCore.js';
import { getBetClass } from '../config/setupTypes.js';
import { LIVE_INSTRUMENT } from '../config/instruments.js';
import { getEarlyCloseMinute } from './marketCalendar.js';
import { query } from '../db.js';

// 2026-12-15 (user go after Look 1566 historical + live audit): paused on Sim1 (enabled: false). Live n=427 (-$4.3/tr, -$1,825, DD -$2,688; GBX -$10.7/tr);
// 2023-04..2025-05 history n=16,647 (480d): 0/50 positive cells across RTH & GBX at stops 0.04..0.16 ADR20 and holds 15..120m. Flip back to true + flat restart to re-enable.
export const VACUUM_EXP_ORDERS = { enabled: false, pollMs: 5000, stopMult: 2.5, t1PlaceholderDist: 5000, maxAgeSec: 150, tracks: { GBX: true, RTH: true },
  gbxRequireOpenLevel: true, levelClasses: ['GLOBEX_LEVEL', 'VALUE_FADE'], gbxRequireGapWith: true };
// tracks.GBX: briefly set false on 2026-11-23 midday and REVERTED before deploy (Hydrogen J32 review): n=21 over 6 nights is too thin (broker 90% CI -$63..+$11 / trade), and a SKIPPED_TRACK event
// gets no active_setups row, so scripts/fire_sim/extract_fires.mjs (active_setups only) would have starved the later-entry and tight-stop forward trackers. Any future track pause must keep those trackers fed first.
// gbxRequireOpenLevel (user go 2026-11-12 ~20:20 ET, 'Yea lets do one'; register row 108, docs/VACUUM_ENTRY_TIMING_PREREG_20261109.md A2): a GLOBEX event is ordered only while a same-direction level setup
// (bet class GLOBEX_LEVEL or VALUE_FADE, fired outside 09:30-16:00, ACTIVE / SHADOW, cluster-primary) is OPEN at the event's fired_at; the others are logged as SKIPPED_NOLEVEL (the detector still marks them taken,
// so the shadow outcome of both groups keeps accumulating for the frozen forward read). Fresh window 2026-10-10..11-12: inside +1.96 points (N 48) vs the rest -15.90 (N 97). NOT a validated edge. Fails closed.

// gbxRequireGapWith (user go 2026-11-12 ~21:45 ET, 'Yes, if thats where the edge is'; register row 111, prereg A54 LIVE GAP GATE): a GLOBEX event is also ordered only when its direction matches tonight's gap =
// the first trade of the Globex session (open of the first minute bar at or after 18:00 ET of the day before the trade date) minus the previous RTH session's last trade before 16:00 (close of the last minute bar
// stamped 09:30-15:59 before the session start; minutes are stamped at their start, cv-118). Same definition as scripts/fable_review_20261112/globex_night_drivers.py (500V bars), checked night by night.
export const GAP_SQL = `WITH s AS (SELECT ($1::date - 1)::timestamp + interval '18 hours' AS t0),
  o AS (SELECT open::float AS gbx_open, contract FROM price_bars_primary, s WHERE symbol = 'NQ' AND ts >= s.t0 AND ts < s.t0 + interval '2 hours' ORDER BY ts LIMIT 1)
  SELECT o.gbx_open, o.contract, (SELECT close::float FROM price_bars_primary p, s WHERE p.symbol = 'NQ' AND p.contract = o.contract AND p.ts >= s.t0 - interval '5 days' AND p.ts < s.t0
         AND p.ts::time >= '09:30' AND p.ts::time < '16:00' ORDER BY p.ts DESC LIMIT 1) AS prev_close FROM o`;   // same contract only (a roll night with no prior RTH bar of that contract gives null: fail closed)

/** ctx.gapWith for a Globex event: true / false, null when a price is missing or the query fails (decideEntry then skips: fail closed). */
export async function gapCtx(e, queryFn = query, cfg = VACUUM_EXP_ORDERS) {
  if (e.track !== 'GBX' || !cfg.gbxRequireGapWith) return {};
  try {
    const r = (await queryFn(GAP_SQL, [e.trade_date])).rows[0] || {};
    if (!(r.gbx_open > 0) || !(r.prev_close > 0)) return { gapWith: null };
    return { gapWith: Number(e.direction) * (r.gbx_open - r.prev_close) > 0, gapPts: Math.round((r.gbx_open - r.prev_close) * 100) / 100 };
  } catch (err) { console.error('[vacuumLiveOrders] gap check failed:', err.message); return { gapWith: null }; }
}

/** Same definition as the research (row34_globex_fresh.py) and the research board's row 108 count: is a same-direction level setup open at the event? $1 direction, $2 fired_at, $3 trade_date, $4 classes. */
export const OPEN_LEVEL_SQL = `SELECT EXISTS (SELECT 1 FROM active_setups a WHERE a.bet_class = ANY($4::text[]) AND a.origin_status IN ('ACTIVE', 'SHADOW') AND a.is_cluster_primary
  AND a.setup_type !~ '^VACUUM_EXP' AND a.trade_date >= ($3::date - 1) AND NOT (a.fired_at::time >= '09:30' AND a.fired_at::time < '16:00')
  AND (CASE WHEN a.setup_type ~ '_SHORT' THEN -1 ELSE 1 END) = $1::int AND a.fired_at < $2::timestamp AND (a.resolved_at IS NULL OR a.resolved_at > $2::timestamp)) AS open`;

/** Pure: the protective stop of an event: the signal close -/+ stopMult x EMA10(TR) (the detector's V0 stop, measured from the entry, which is the next open ~ the signal close). */
export const stopOf = (e, mult = VACUUM_EXP_ORDERS.stopMult) => Number(e.signal_close) - Number(e.direction) * mult * Number(e.etr);

/** Pure: should this logged event be ordered? e = vacuum_live_events row; ctx = { ageSec, busy, lastClose, armed }. */
export function decideEntry(e, ctx, cfg = VACUUM_EXP_ORDERS) {
  const dir = Number(e.direction);
  if (!(dir === 1 || dir === -1) || !(Number(e.etr) > 0) || !Number.isFinite(Number(e.signal_close))) return { action: 'SKIP', state: 'SKIPPED_NOSTOP' };
  if (!cfg.tracks[e.track]) return { action: 'SKIP', state: 'SKIPPED_TRACK' };
  if (!e.taken) return { action: 'SKIP', state: 'SKIPPED_NOTTAKEN' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };                // kill switch off: no order can be placed, so no ACTIVE row either (a ghost row would block the next event)
  if (e.outcome_at != null || ctx.ageSec == null || ctx.ageSec > cfg.maxAgeSec) return { action: 'SKIP', state: 'SKIPPED_STALE' };   // already finished or a catch-up/restart replay: never entered after the fact
  if (ctx.busy) return { action: 'SKIP', state: 'SKIPPED_BUSY' };                              // one position at a time (any open order position, any setup)
  if (e.track === 'GBX' && cfg.gbxRequireOpenLevel && ctx.openLevel !== true) return { action: 'SKIP', state: ctx.openLevel === false ? 'SKIPPED_NOLEVEL' : 'SKIPPED_LEVEL_UNKNOWN' };   // row 108 gate; unknown (query failed) fails closed
  if (e.track === 'GBX' && cfg.gbxRequireGapWith && ctx.gapWith !== true) return { action: 'SKIP', state: ctx.gapWith === false ? 'SKIPPED_GAP_AGAINST' : 'SKIPPED_GAP_UNKNOWN' };   // row 111 gap gate; fails closed
  if (ctx.lastClose != null) {
    const stop = stopOf(e);
    if (dir === 1 ? ctx.lastClose <= stop : ctx.lastClose >= stop) return { action: 'SKIP', state: 'SKIPPED_PRICE' };   // price already through the stop: the order would open at a loss
  }
  return { action: 'INSERT' };
}

/** Pure: the hard-flat clock of the row (naive ET string). Globex ends 09:29:50; RTH 15:55, or 13:10 on an early close. */
export function expiresAtOf(e) {
  const hhmmss = e.track === 'GBX' ? '09:29:50' : (getEarlyCloseMinute(e.trade_date) != null ? '13:10:00' : '15:55:00');
  return `${e.trade_date} ${hhmmss}`;
}

/** The active_setups INSERT (exported so scripts/test_vacuum_live_orders.mjs can dry-run the exact statement against the real schema in a rolled-back transaction). */
export function buildInsert(e, fireTags = null, cfg = VACUUM_EXP_ORDERS) {
  const dir = Number(e.direction), setupType = `VACUUM_EXP_${dir === 1 ? 'LONG' : 'SHORT'}`, entry = Number(e.signal_close), stop = Math.round(stopOf(e, cfg.stopMult) * 100) / 100;
  const expiresAt = expiresAtOf(e), t1 = dir === 1 ? entry + cfg.t1PlaceholderDist : entry - cfg.t1PlaceholderDist;
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, expiresAt, entry, stop, t1, 'NO_TARGET (30-bar hold / hard flat written by vacuumLiveOrders.js)', ...fireTagValues(fireTags || {}), getBetClass(setupType)];
  return { sql, params, setupType, entryAt: e.fired_at, expiresAt, t1, stop };
}
export { RESOLVE_SQL };   // shared (strategyOrderCore.js)

/** Pure: how to resolve the row of a finished event. orders = { entryFilled, avgFill, stopFilled, guardShadow? } from order_placements (broker truth). Values fit resolution VARCHAR(20) / resolution_method VARCHAR(20); none is MARK_TO_MARKET. */
export function decideExit(e, orders) {
  if (!orders.entryFilled && !orders.guardShadow) return { resolution: 'NOT_FILLED', method: 'VAC_NO_FILL', pnl: null, exitPx: null };
  const dir = Number(e.direction), entry = Number(e.entry_open);
  const stopped = String(e.exit_note || '').includes('+stop') || orders.stopFilled;
  const flat = String(e.exit_note || '').includes('flat-clamped');
  // detector exit price: the 30-bar close (fwd30 is the dir-signed move from the entry open), or the stop (net_stop25 = signed move - 2.0 cost)
  const exitPx = stopped && e.net_stop25 != null ? entry + dir * (Number(e.net_stop25) + 2.0) : entry + dir * Number(e.fwd30);
  let pnl = null;
  if (orders.avgFill != null && Number.isFinite(exitPx)) pnl = Math.round((((exitPx - Number(orders.avgFill)) * dir) * LIVE_INSTRUMENT.dollarsPerPoint - LIVE_INSTRUMENT.commissionPerRoundTrip) * 100) / 100;   // real entry fill replaces the theoretical entry (resolveSetups.js convention)
  else if (e.net_nostop != null) pnl = Math.round(Number(stopped ? e.net_stop25 : e.net_nostop) * LIVE_INSTRUMENT.dollarsPerPoint * 100) / 100;   // no fill price recorded: the detector's own net (points, cost included) in dollars
  return { resolution: stopped ? 'STOP_HIT' : 'TIME_EXPIRED', method: stopped ? 'VAC_STOP' : (flat ? 'VAC_FLAT' : 'VAC_HOLD30'), pnl, exitPx: Number.isFinite(exitPx) ? exitPx : null };
}

/** Pure: the gap-state flags for the passive forward log. o0 = first Globex open, pc = prior RTH close, c1 / c2 = the last TWO completed 1-minute closes before the event (c1 newest). FAILED_NOW = both closes on the far side
 * of pc from the gap; EXTENDED_NOW = both beyond the mirror level pm = o0 + (o0 - pc) (the same-distance placebo of docs/GAP_FILL_FLIP_PREREG_20261116.md A1). Null when a price is missing or the gap is 0. */
export function gapFlags(o0, pc, c1, c2) {
  if (![o0, pc, c1, c2].every((x) => Number.isFinite(x) && x > 0)) return null; const g = Math.sign(o0 - pc); if (g === 0) return null; const pm = o0 + (o0 - pc);
  return { failedNow: g > 0 ? c1 <= pc && c2 <= pc : c1 >= pc && c2 >= pc, extendedNow: g > 0 ? c1 >= pm && c2 >= pm : c1 <= pm && c2 <= pm };
}
/** PASSIVE, immutable log of the gap context on a Globex event (columns gap_* of vacuum_live_events, migration scripts/migrate_vacuum_gap_log_20261116.mjs): written once, never read by any order decision, never throws. */
export async function logGapContext(e, openLevel, queryFn = query) {
  if (e.track !== 'GBX') return;
  try {
    const r = (await queryFn(GAP_SQL, [e.trade_date])).rows[0] || {};
    const cl = (await queryFn(`SELECT close::float AS c FROM price_bars_primary WHERE symbol = 'NQ' AND contract = $2 AND ts < date_trunc('minute', $1::timestamp) AND ts >= date_trunc('minute', $1::timestamp) - interval '10 minutes' ORDER BY ts DESC LIMIT 2`, [e.fired_at, r.contract])).rows;
    const fl = gapFlags(r.gbx_open, r.prev_close, cl[0]?.c, cl[1]?.c);
    await queryFn(`UPDATE vacuum_live_events SET gap_o0 = $2, gap_pc = $3, gap_failed_now = $4, gap_extended_now = $5, gap_open_level = $6, gap_logged_at = NOW()::timestamp WHERE id = $1 AND gap_logged_at IS NULL`,
      [e.id, r.gbx_open ?? null, r.prev_close ?? null, fl ? fl.failedNow : null, fl ? fl.extendedNow : null, typeof openLevel === 'boolean' ? openLevel : null]);
  } catch (err) { console.error('[vacuumLiveOrders] gap log failed (ignored):', err.message); }
}
const svc = createStrategyService({ logName: 'vacuumLiveOrders', cfg: VACUUM_EXP_ORDERS, pauseKindSql: "kind LIKE 'VAC\\_%'", statusExtra: () => ({ tracks: VACUUM_EXP_ORDERS.tracks }) });

// Fable audit F26 (2026-11-11): the state/alarm/pause/runner/status skeleton and the event-table entry and exit loops live in strategyOrderCore.js; only the strategy stays here.
/** ctx.openLevel for a Globex event: true / false from OPEN_LEVEL_SQL, null when the query fails (decideEntry then skips: fail closed). RTH events get nothing (the gate is Globex only). */
export async function openLevelCtx(e, queryFn = query, cfg = VACUUM_EXP_ORDERS) {
  if (e.track !== 'GBX' || !cfg.gbxRequireOpenLevel) return {};
  try { return { openLevel: (await queryFn(OPEN_LEVEL_SQL, [Number(e.direction), e.fired_at, e.trade_date, cfg.levelClasses])).rows[0].open === true }; } catch (err) { console.error('[vacuumLiveOrders] open-level check failed:', err.message); return { openLevel: null }; }
}
async function considerEntries() { return svc.considerEventEntries({ eventTable: 'vacuum_live_events', extraWhere: "", setupTypes: ['VACUUM_EXP_LONG', 'VACUUM_EXP_SHORT'], decideEntry, buildInsert, isBusy: isBusyAcrossFamilies, ctxExtra: async (e) => { const ol = await openLevelCtx(e), gp = await gapCtx(e); await logGapContext(e, ol.openLevel); return { ...ol, ...gp }; } }); }   // 2026-11-16: logGapContext is a passive, failure-proof write; the gate context returned is unchanged
async function syncExits() { return svc.syncEventExits('vacuum_live_events', decideExit); }

async function reconcile() {
  svc.state.problem = null;
  await svc.checkStuckActive('vacuum_live_events', 'VAC_STUCK_ACTIVE');
  await svc.checkGenericResolution('VACUUM\\_EXP\\_%', 'VAC_GENERIC_RESOLUTION');
  await svc.checkUnflattened('VACUUM\\_EXP\\_%', 'VAC_UNFLATTENED');
  await svc.checkDoubleEntry('VACUUM\\_EXP\\_%', 'VAC_DOUBLE_ENTRY', { allowSameDirection: true });
  if (svc.state.selfPaused && !svc.state.problem) svc.state.problem = `self-paused: ${svc.state.selfPaused}`;
}

export async function runVacuumLiveOrdersOnce() { return svc.runOnce({ reconcile, syncExits, considerEntries }); }
export function startVacuumLiveOrders() { svc.start(runVacuumLiveOrdersOnce); }
export function stopVacuumLiveOrders() { svc.stop(); }
export function getVacuumLiveOrdersStatus() { return svc.status(); }
