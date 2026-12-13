// GRIND_UP_LONG rows (2026-11-30, user: "Yea create a shaddow setup"; design docs/GRIND_UP_SHADOW_SETUP_DESIGN_20261130.md, register row 221) and, since 2026-12-06,
// ONE Sim1 TRIAL order a day (user: "Can we try this out?", then "Grind-up only"; design docs/GRIND_UP_SIM1_TRIAL_DESIGN_20261206.md, register row 336).
// scripts/grind_up/grind_live.py logs each live grind entry (2nd+ strict higher low in a quiet tape, 10:00-15:00 ET; the frozen research rule, looks 651 / 656:
// +0.226 / +0.201 U rest-of-day excess, NOT passed at the CI bar; flat on 2016-2022, look 776) to grind_live_events. This service turns each on-time event into ONE
// active_setups row so the event joins the candidate set every model judges (scripts/fire_sim/extract_fires.mjs reads ACTIVE + SHADOW origins).
//
// THE TRIAL (not a proven trade; the roster seat is the user's word): the day's first on-time event becomes an ordinary ACTIVE row. Zero new order-submission or
// flatten code: orderSweep.js places the MARKET entry (GRIND_UP_ is in MARKET_ENTRY_PREFIXES; the marketable-limit collar applies), reconciliation.js places the
// broker STOP after the fill, resolveSetups.js walks the stop and the 15:55 timeout on bars (the branch this type has used since 2026-11-30) and sweepExits() flattens.
// Every other on-time event gets the SHADOW row it always got, with a GUARD_ reason that says why no order went (cv-125 / cv-127): orders off (GUARD_SHADOW_ONLY,
// exactly the row before the trial), service self-paused, not a simulated profile, older than orderMaxAgeSec, a holiday or half day, kill switch not armed, a
// grind-up position already open today (the table's unique index allows one open row a type and day, so the tested "every signal" book is NOT what Sim1 trades),
// Sim1 holding a short, or off the Sim1 roster. NOT the judged record: the forward reads use grind_live_events and the minute bars only
// (docs/GRIND_UP_FORWARD_PREREG_20261130.md, Amendment 2), so no order can change them. Simulated profile only (isOrderEligible refuses it elsewhere too).
//
// Trade (fixed before any forward data; design review 2026-11-30): the TESTED rule = long at the close at T (fired_at = T = the entry bar's start, market entry in fire_sim),
// held to the close. The row carries only a CATASTROPHIC stop at entry - 4 U (U = the event's u_t; a driftless random walk touches it before 15:55 on ~4 percent of the
// research entries' clocks, outcome-blind), because a stop at the swing low's wick (median 0.63 U) would stop most rows out and score an untested trade. The wick-stop
// variant is logged by grind_live.py (min_low_to_close / wick_stop_hit) for the forward read. No target (t1 = unreachable placeholder); TIMEOUT_EXIT at 15:55 ET (13:10
// on early closes). The generic resolver (resolveSetups.js bar-walk branch, bars bounded at expires_at) walks the stop and the timeout.
// LATE events (more than maxAgeSec after T, e.g. after a sleep or a restart) get NO row (link_status SKIPPED_LATE): fire_sim would treat them as on time (hr-013 / hr-016).
// A bar the app has not stored yet is RETRIED on the next poll while the event is younger than barWaitSec (2026-12-06: 2 of the first 9 live events lost their row
// because the price check ran 7 to 10 s after T, before that minute's bar was in price_bars_primary, and a missing bar was final).
// The service pauses its ORDERS for the day (rows keep being written; exits keep being managed) on a generic resolution, an unflattened resolved row or a second open row.
import { query } from '../db.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, GRIND_UP_PREFIX } from '../config/setupTypes.js';
import { getEarlyCloseMinute, isShortSession } from './marketCalendar.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, etMinOf, isBusyAcrossFamilies, requestImmediateSweep } from './strategyOrderCore.js';
import { etClock, isSimProfile } from './openHalfHourOrders.js';

// enabled = the whole service (false: no rows at all). orders = the Sim1 trial's own switch (false + a flat restart: every row is the SHADOW row of before the trial).
// maxAgeSec: an event older than this gets no row. orderMaxAgeSec: an event older than this gets its row and no order. barWaitSec: how long a missing bar is retried.
// orders: false 2026-12-06 evening (the user: 'Go', after outside review J218); true 2026-12-12 15:28 ET;
// false again 2026-12-12 19:17 ET (user go: Sim1 prop-mirror lineup — ONLY OOB_ORB + VOL_CONTROL_CLOSE MNQ <=$200 + STRONG_OPEN MNQ <=$200 firing on Sim1; GRIND_UP median stop $640-$1,489 is incompatible with -$2k LucidPro EOD and is -$532 in live shadow; keeps logging SHADOW rows).
export const GRIND_UP_SHADOW = { enabled: true, orders: false, pollMs: 2000, t1PlaceholderDist: 5000, tick: 0.25, catStopU: 4, maxAgeSec: 150, orderMaxAgeSec: 60, barWaitSec: 45, maxPriceGapU: 0.5, immediateSweep: true };
export const GRIND_SETUP_TYPE = `${GRIND_UP_PREFIX}LONG`;
export const GRIND_SUPPRESSION = 'GUARD_SHADOW_ONLY';
export const T1_LABEL = 'NO_TARGET (hold to 15:55, catastrophic 4 U stop; grindUpShadow.js)';
const TYPE_LIKE = 'GRIND\\_UP\\_%';

/** Pure: the hard exit (naive ET string). */
export function expiresAtOf(e) {
  return `${e.trade_date} ${getEarlyCloseMinute(e.trade_date) != null ? '13:10:00' : '15:55:00'}`;
}

/** Pure: the active_setups INSERT (exported so scripts/test_grind_up_shadow.mjs can dry-run it against the real schema in a rolled-back transaction).
 * active = the Sim1 trial's order row ('ACTIVE','ACTIVE', no suppression reason); otherwise the SHADOW row with a GUARD_ reason (the unique index exempts GUARD_ SHADOW rows). */
export function buildInsert(e, fireTags = null, cfg = GRIND_UP_SHADOW, { active = false, reason = GRIND_SUPPRESSION } = {}) {
  const entry = Number(e.px_t), u = Number(e.u_t);
  if (e.px_t == null || e.u_t == null || !(entry > 0) || !(u > 0)) return null;               // no price or no volatility unit (Number(null) is 0): not a valid row
  if (!active && !/^GUARD_[A-Z0-9_]+$/.test(String(reason))) return null;                     // a SHADOW row without a GUARD_ reason would take the day's one open slot
  const stop = Math.round(Math.floor((entry - cfg.catStopU * u) / cfg.tick) * cfg.tick * 100) / 100, t1 = entry + cfg.t1PlaceholderDist, expiresAt = expiresAtOf(e);
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,${active ? "'ACTIVE','ACTIVE'" : "'SHADOW','SHADOW'"},$5,$5,$6,$7,$8,$5,$9, ${FIRE_TAG_COLS.map((_, i) => `$${10 + i}`).join(', ')}, $${10 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, GRIND_SETUP_TYPE, e.fired_at, expiresAt, entry, stop, t1, T1_LABEL, active ? null : reason,
    ...fireTagValues(fireTags || {}), getBetClass(GRIND_SETUP_TYPE)];
  return { sql, params, entry, stop, t1, expiresAt, active: !!active };
}

/** Pure: an event at or after the hard exit (a 13:10-13:15 event on an early close) has no trade to simulate (final review should-fix 9). */
export function isAfterExit(e) { return String(e.fired_at).slice(0, 19) >= expiresAtOf(e); }

/** Pure: the detector's price at T must agree with the bar series the resolver walks (price_bars_primary close of the bar ending at T) within maxPriceGapU x U:
 * a wrong-contract price on a roll day would otherwise put a calendar-spread error into the row (final review must-fix 2 backstop). null close = cannot verify = skip. */
export function priceMismatch(e, barClose, cfg = GRIND_UP_SHADOW) {
  if (barClose == null || !Number.isFinite(Number(barClose))) return true;
  return Math.abs(Number(e.px_t) - Number(barClose)) > cfg.maxPriceGapU * Number(e.u_t);
}

/** Pure: the bar that ends at T is not stored yet and the event is still young: look again on the next poll instead of skipping it for good. */
export function shouldWaitForBar(e, barClose, cfg = GRIND_UP_SHADOW) {
  return barClose == null && e.age_sec != null && Number(e.age_sec) < cfg.barWaitSec;
}

/** Pure: an event detected, or reaching this service, more than maxAgeSec after its bar closed was not available live in time. */
export function isLate(e, cfg = GRIND_UP_SHADOW) {
  if (e.late_sec == null || e.age_sec == null) return true;                                   // unknown timing: treat as late (fail closed)
  return !(Number(e.late_sec) <= cfg.maxAgeSec) || !(Number(e.age_sec) <= cfg.maxAgeSec);
}

/** Pure: order this on-time event on Sim1, or only log it? ctx = { paused, sim, shortSession, armed, open, busy, rosterLogOnly }. Every check fails CLOSED: a value that is
 * missing or unknown logs the event and sends nothing. The roster check is last, so an event another guard holds keeps that guard's reason (setupEligibility.js). */
export function decideEntry(e, ctx = {}, cfg = GRIND_UP_SHADOW) {
  const log = (reason) => ({ action: 'LOG', reason });
  if (cfg.orders !== true) return log(GRIND_SUPPRESSION);                                      // trial switched off: exactly the row of before 2026-12-06
  if (ctx.paused !== false) return log('GUARD_SKIPPED_PAUSED');                                // the service paused its own orders today (an alarm)
  if (ctx.sim !== true) return log('GUARD_SKIPPED_NOT_SIM');                                   // simulated account only: never an order on an evaluation or live profile
  if (e.late_sec == null || e.age_sec == null || !(Number(e.late_sec) <= cfg.orderMaxAgeSec) || !(Number(e.age_sec) <= cfg.orderMaxAgeSec)) return log('GUARD_SKIPPED_LATE');
  if (ctx.shortSession !== false) return log('GUARD_SKIPPED_SHORT_SESSION');                   // a holiday or half day: logged, not traded
  if (ctx.armed !== true) return log('GUARD_SKIPPED_DISARMED');                                // kill switch off: no order can go out, so no ACTIVE row either
  if (ctx.open !== false) return log('GUARD_SKIPPED_OPEN');                                    // one open grind-up position at a time
  if (ctx.busy !== false) return log('GUARD_SKIPPED_BUSY');                                    // Sim1 holds a short: the entry sweep would refuse the order
  if (ctx.rosterLogOnly !== false) return log(SIM1_TRADE_ROSTER.reason);                       // off the Sim1 roster: logged, not ordered
  return { action: 'ORDER' };
}

const svc = createStrategyService({ logName: 'grindUpShadow', cfg: GRIND_UP_SHADOW, pauseKindSql: "kind LIKE 'GRD\\_%'" });
const { state } = svc;
state.ordered = 0;

async function barCloseAt(firedAt, q = query) {
  return (await q(`SELECT close::float AS c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::timestamp - interval '1 minute' AND ts < $1::timestamp ORDER BY ts DESC LIMIT 1`, [firedAt])).rows[0]?.c ?? null;
}
async function hasOpenGrind(tradeDate, q = query) {
  return (await q(`SELECT 1 FROM active_setups WHERE trade_date = $1 AND setup_type = $2 AND status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1`, [tradeDate, GRIND_SETUP_TYPE])).rows.length > 0;
}

/** The entry loop. deps are injectable so scripts/test_grind_up_shadow.mjs can run the WHOLE loop against the real schema inside a rolled-back transaction with the
 * market-dependent reads stubbed. In the server every dep is the real one. */
export async function considerEntries(deps = {}) {
  const cfg = GRIND_UP_SHADOW;
  const { q = query, barCloseFn = barCloseAt, openFn = hasOpenGrind, busyFn = isBusyAcrossFamilies, shortFn = isShortSession, armedFn = () => killSwitch.isArmed(), simFn = isSimProfile,
    pausedFn = () => !!state.selfPaused, rosterFn = isSim1RosterLogOnly, fireTagsFn = computeFireTags, sweepFn = (id) => requestImmediateSweep('grindUpShadow', id), timelineFn = dropToTimeline } = deps;
  const rows = (await q(`SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, px_t::float AS px_t, swing_wick::float AS swing_wick, u_t::float AS u_t,
           (EXTRACT(EPOCH FROM (detected_at - fired_at)))::float AS late_sec, (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec
    FROM grind_live_events WHERE setup_id IS NULL AND link_status IS NULL AND trade_date >= CURRENT_DATE - 1 ORDER BY fired_at, id`)).rows;
  // events the service never reached in time (older than yesterday, e.g. the server was down) keep a trace instead of a silent NULL (final review note)
  await q(`UPDATE grind_live_events SET link_status = 'SKIPPED_LATE' WHERE setup_id IS NULL AND link_status IS NULL AND trade_date < CURRENT_DATE - 1`);
  for (const e of rows) {
    const skip = async (status) => { await q(`UPDATE grind_live_events SET link_status = $2 WHERE id = $1 AND link_status IS NULL`, [e.id, status]); state.skipped++; };
    const link = async (id) => { await q(`UPDATE grind_live_events SET setup_id = $2, link_status = 'LINKED', linked_at = NOW() WHERE id = $1 AND setup_id IS NULL`, [e.id, id]); state.linked++; };
    const idOf = async () => (await q(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, GRIND_SETUP_TYPE])).rows[0]?.id ?? null;
    const existing = await idOf();
    if (existing) { await link(existing); continue; }                                          // a crash between insert and link: re-link, never duplicate
    if (isLate(e)) { await skip('SKIPPED_LATE'); continue; }
    if (isAfterExit(e)) { await skip('SKIPPED_AFTER_EXIT'); continue; }
    const barClose = await barCloseFn(e.fired_at, q);
    if (shouldWaitForBar(e, barClose, cfg)) continue;                                          // the minute's bar is not stored yet: look again on the next poll
    if (priceMismatch(e, barClose, cfg)) { await skip('SKIPPED_PRICE_CHECK'); console.warn(`[grindUpShadow] event #${e.id} px_t ${e.px_t} vs bar close ${barClose}: SKIPPED_PRICE_CHECK`); continue; }
    if (!buildInsert(e)) { await skip('SKIPPED_GEOMETRY'); continue; }
    let decision = decideEntry(e, cfg.orders !== true ? {} : { paused: pausedFn(), sim: simFn(), shortSession: shortFn(e.trade_date), armed: armedFn(), open: await openFn(e.trade_date, q),
      busy: await busyFn('LONG'), rosterLogOnly: rosterFn(GRIND_SETUP_TYPE) }, cfg);
    const fireTags = await fireTagsFn(e.trade_date, 'RTH', etMinOf(e.fired_at));
    if (decision.action === 'ORDER') {
      const ins = buildInsert(e, fireTags, cfg, { active: true });
      const id = (await q(ins.sql, ins.params)).rows[0]?.id ?? null;
      if (id) {
        await link(id); state.ordered++;
        if (cfg.immediateSweep) sweepFn(id);
        console.log(`[grindUpShadow] ${GRIND_SETUP_TYPE} Sim1 TRIAL ORDER setup_id=${id} entry ~${ins.entry} stop ${ins.stop} out ${ins.expiresAt} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
        try { await timelineFn({ id, trade_date: e.trade_date, setup_type: GRIND_SETUP_TYPE, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABEL, resolution: null, historical_win_rate: null }); } catch { /* timeline is display only */ }
        continue;
      }
      decision = { action: 'LOG', reason: 'GUARD_SKIPPED_OPEN' };                              // the unique index refused a second open row (a race with the open check): log it
    }
    const ins = buildInsert(e, fireTags, cfg, { reason: decision.reason });
    const id = (await q(ins.sql, ins.params)).rows[0]?.id ?? await idOf();
    if (!id) { await skip('SKIPPED_DUP'); continue; }
    await link(id);
    console.log(`[grindUpShadow] ${GRIND_SETUP_TYPE} SHADOW row setup_id=${id} ${decision.reason} (event #${e.id}, entry ${ins.entry}, stop ${ins.stop})`);
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 9 * 3600 + 55 * 60 && sec <= 16 * 3600 + 10 * 60;   // the trade lives 10:00-15:55: check every poll then, every 15th poll (30 s) otherwise
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await svc.checkGenericResolution(TYPE_LIKE, 'GRD_GENERIC_RESOLUTION', { activeOriginOnly: true });   // SHADOW rows resolve on bars by design; only an ordered row is checked
  await svc.checkUnflattened(TYPE_LIKE, 'GRD_UNFLATTENED');
  await svc.checkDoubleEntry(TYPE_LIKE, 'GRD_DOUBLE_ENTRY');                                    // strict: one open row
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}
async function syncExits() { /* exits are the broker stop and the resolver's 15:55 timeout (resolveSetups.js) flattened by sweepExits(): nothing to write here */ }

export async function runGrindUpShadowOnce() {
  if (!GRIND_UP_SHADOW.enabled) return svc.status();
  await svc.runOnce({ reconcile, syncExits, considerEntries });
  return svc.status();
}

export function startGrindUpShadow() {
  svc.start(runGrindUpShadowOnce);
  console.log(`[grindUpShadow] started (poll ${GRIND_UP_SHADOW.pollMs} ms; rows for every on-time event, Sim1 trial orders=${GRIND_UP_SHADOW.orders === true})`);
}
export function stopGrindUpShadow() { svc.stop(); }
export function getGrindUpShadowStatus() { return { ...svc.status(), orders: GRIND_UP_SHADOW.orders === true, runs: state.runs, lastError: state.lastError, ordered: state.ordered }; }
