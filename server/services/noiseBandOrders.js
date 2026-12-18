// NOISE_BAND_LONG / NOISE_BAND_SHORT on Sim1 (2026-12-13, register rows 500 / 505; user: 'wire it in Sierra', a 200-dollar stop asked, then the stop became ADR-scaled).
// Design: docs/NOISE_BAND_SIM1_DESIGN_20261213.md (the decisions in the build brief override its stop, range-guard and overlap sections). Rule: docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md.
//   - The published whole-day trend rule: checks on the half hour 10:00..15:30 ET, flat -> long above the upper band / short below the lower; a long reverses below the lower band, else closes below
//     max(upper band, session VWAP); a short mirrored; flat at 16:00:00. The rule is NEVER re-implemented here (hr-022): scripts/edge_plan/noise_band_live.py `decide` runs it. This file starts the reader
//     once per (ET date, check), WRITES the noise_band_events row (the reader stays DB-free, Q8), and turns the decision into ordinary active_setups rows / a rule exit / a GUARD SHADOW twin.
//   - Zero new order-submission code (cv-078): orderSweep.js sends the MARKET entry (NOISE_BAND_ is in MARKET_ENTRY_PREFIXES + COLLAR_EXEMPT_PREFIXES), protection.js rests the STOP at the FILL -/+ the stored distance,
//     a rule exit or the 16:00 clock marks the row RESOLVED and sweepExits() flattens. P&L is the broker's (brokerPnlWriter, entry and exit fills, cv-069 / cv-124).
//   - STOP: stopAdrShare x the READER's adr20 for that check (RTH 09:30-15:59 20-session range, the function the backtest used), rounded to the tick, fixed when the entry row is written: it is stored as the
//     distance between px_ref (entry_zone_low) and stop_level; protection.js keeps the distance and re-measures it from the fill. No fixed-dollar stop, no range guard (decision, 2026-12-13).
//   - Ships OFF (enabled:false) with scanWhenDisabled:true: every check still writes its event and every would-be entry a SKIPPED_DISABLED twin (the dress rehearsal, which follows the PUBLISHED rule: with no
//     fill there is no seat state to step). Switching on is the user's call.
//   - t1_level has no meaning (no target); resolveDirection() needs one, so a far PLACEHOLDER on the correct side is written (as expiry / gold do). It would become a REAL broker order only if SIERRA_USE_OCO_BRACKET
//     were on, so the service self-pauses when that env is set.
import { execFile } from 'child_process';
import path from 'path';
import { promisify } from 'util';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass } from '../config/setupTypes.js';
import { tickFor } from '../config/instruments.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { scidContractCode } from './sierraChart/contractSymbol.js';
import { toTickPrice } from './sierraChart/priceMultiplier.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { isShortSession } from './marketCalendar.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';
import { etClock, isSimProfile } from './openHalfHourOrders.js';
import { ocoBracketEnvTruthy } from './goldMonthOrders.js';   // one copy of the env predicate (cv-079)

const execFileAsync = promisify(execFile);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.join(__dirname, '..', '..');
const GUARD_SH = path.join(REPO_ROOT, 'scripts', 'msm', 'guard.sh');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'edge_plan', 'noise_band_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');
const GUARD_FLOOR_MB = '1500';   // guard.sh <MB> is a free-memory FLOOR, not a job cap (cv-136)

export const NOISE_BAND_ORDERS = {
  enabled: true,            // ON since 2026-12-14 ~17:00 ET flat restart (user: 'Approved' 12-14 ~01:25, then 'Yes please do after the restart' 16:48; rehearsal 12-14 clean). Off again = false + a flat restart.
  scanWhenDisabled: true,   // the reader keeps running while the seat is off, so the events and SHADOW twins are the dress rehearsal
  root: 'NQ',
  pollMs: 2000,
  // The rule's own clock (noise_band_momentum.CHECKS, published): half-hour checks 10:00 .. 15:30 ET. The reader refuses anything else (BAD_AT).
  firstCheckMin: 10 * 60, lastCheckMin: 15 * 60 + 30, checkStepMin: 30,
  readerStartOffsetSec: 2,        // the reader starts T+2 s and waits to T+3 s itself (the T-1 bar is complete then)
  readerLastStartOffsetSec: 40,
  readerTimeoutMs: 90000,
  maxAgeSec: 60,                  // the check minute is HH:MM:00; an event older than this at insert time is SKIPPED_LATE (and a reversal that is still not flat is SKIPPED_NOT_FLAT)
  // Source: register row 505 and the prereg docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md sections 11.5 / 11.7 (the lead cites the figures, hr-019). A dated choice: recalibrate with the paper log's one read
  // (60 NQ trades or 2027-03-31, register row 501). The ONLY place either number is written.
  stopAdrShare: 0.25,             // stop distance = this share of the reader's adr20 for the check, on the tick, from the FILL
  dailyStopOutCap: 2,             // no new entries after this many PRICE stop-outs in the session (counted from stored rows)
  allowSameDirectionStack: false, // MAX 1 concurrent position per root across equity seats (no NQ over-stacking)
  stackOntoWinners: true,   // 2026-12-17 (row 651, user 'Yes build it'): same side may stack onto WINNING MNQ positions when STACK_ONTO_WINNERS.enabled (stackOntoWinners.js)
  immediateSweep: true,
};

export const T1_LABELS = {
  NOISE_BAND_LONG: 'NOISE BAND LONG: trend rule, check entry, stop from the fill, rule exit or 16:00 (noiseBand)',
  NOISE_BAND_SHORT: 'NOISE BAND SHORT: trend rule, check entry, stop from the fill, rule exit or 16:00 (noiseBand)',
};
export const T1_PLACEHOLDER_DIST = 1000;   // points; same convention as expiry / gold (nothing reads it; the correct side is what resolveDirection needs)
export const RULE_EXIT_METHOD = 'RULE_EXIT';   // resolution_method of a rule exit (VARCHAR(20)); a real broker-filled exit, never MARK_TO_MARKET
const TYPE_LIKE = 'NOISE\\_BAND\\_%';
const SETUP_OF_DIR = { 1: 'NOISE_BAND_LONG', '-1': 'NOISE_BAND_SHORT' };
const NON_OK_ALARM_SKIP = new Set(['OK', 'NOT_TRADING_DAY', 'SHORT_SESSION']);   // normal days raise nothing; every other reader status is a failed read and raises NB_<status> (non-pausing)

/** Pure: the check minutes of the day (minutes after midnight ET). */
export const checkMinutes = (cfg = NOISE_BAND_ORDERS) => { const out = []; for (let m = cfg.firstCheckMin; m <= cfg.lastCheckMin; m += cfg.checkStepMin) out.push(m); return out; };
export const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;

/** Pure: the check whose reader window is open now (T + readerStartOffsetSec .. T + readerLastStartOffsetSec), else null. clock = etClock(). */
export function currentCheck(clock, cfg = NOISE_BAND_ORDERS) {
  if (!clock || clock.dow === 0 || clock.dow === 6) return null;
  for (const m of checkMinutes(cfg)) if (clock.sec >= m * 60 + cfg.readerStartOffsetSec && clock.sec <= m * 60 + cfg.readerLastStartOffsetSec) return m;
  return null;
}

/** Pure: start the reader for this check now? Once per (ET date, check), only on a simulated profile, never on a short session, only while the seat is on or scanWhenDisabled, and with no event row yet. */
export function shouldStartReader({ clock, startedKey, hasEvent, shortSession = false, sim = true }, cfg = NOISE_BAND_ORDERS) {
  const m = currentCheck(clock, cfg);
  if (m == null || hasEvent || shortSession || sim !== true) return false;
  if (startedKey === `${clock.date}|${m}`) return false;
  return !!(cfg.enabled || cfg.scanWhenDisabled);
}

/** Pure: the guard.sh argv. guard.sh starts its job with `setsid`, so Node's execFile timeout would leave python running as an orphan; coreutils `timeout` INSIDE the job kills python 8 s before Node gives
 *  up (plus a KILL 5 s later), the same pattern as expiryWeekOrders.readerArgs. `state` (flat / long / short) is passed only when the SEAT's own position steps the rule; null = the published rule alone. */
export function readerArgs(root, at, state = null, { timeoutMs = NOISE_BAND_ORDERS.readerTimeoutMs, contract = null } = {}) {
  const innerSec = Math.max(5, Math.floor(timeoutMs / 1000) - 8);
  return [GUARD_FLOOR_MB, 'timeout', '-k', '5', String(innerSec), PYTHON_BIN, '-I', '-W', 'ignore', READER_PY, 'decide', '--root', root, '--at', at, ...(state ? ['--state', state] : []), ...(contract ? ['--contract', contract] : [])];
}

/** One python call through the memory guard; the last stdout line is the reading JSON. Throws on a non-zero exit, a timeout or no output. */
async function runReader(root, at, state, { timeoutMs = NOISE_BAND_ORDERS.readerTimeoutMs } = {}) {
  // 2026-12-14 (review): pin the reader to the ORDER contract, so on the switch Monday the direction is not read off the old contract.
  const { stdout } = await execFileAsync(GUARD_SH, readerArgs(root, at, state, { timeoutMs, contract: scidContractCode(root) }), { cwd: REPO_ROOT, timeout: timeoutMs, maxBuffer: 8 * 1024 * 1024 });
  return JSON.parse(String(stdout).trim().split('\n').pop() || '{}');
}

/** Pure: the stop distance in points = stopAdrShare x adr20, rounded to the instrument tick (never below one tick). null when adr20 is not a finite positive number (fail closed). */
export function stopDistanceOf(adr20, cfg = NOISE_BAND_ORDERS, tick = tickFor('MNQ')) {
  const a = adr20 == null || adr20 === '' ? NaN : Number(adr20);
  if (!Number.isFinite(a) || !(a > 0)) return null;
  const d = toTickPrice(cfg.stopAdrShare * a, tick);
  return Number.isFinite(d) && d >= tick ? d : tick;
}

/** Pure: the decision of one reading. seatMode = the reader was run with the seat's own state (seat_* fields) else the published rule (rehearsal). Returns { exit, dir } where exit = close the held row and
 *  dir = the entry leg's side (1 / -1) or null. A non-OK reading decides nothing (fail closed, Q3). */
export function decisionOf(r) {
  if (!r || r.status !== 'OK') return { exit: false, dir: null };
  const seat = r.seat_state != null;
  const tr = seat ? r.seat_transition : r.transition, tgt = seat ? r.seat_target : r.target_position;
  const exit = tr === 'exit' || tr === 'reverse';
  const dir = (tr === 'enter' || tr === 'reverse') && (tgt === 1 || tgt === -1) ? tgt : null;
  return { exit, dir };
}

/** Pure: the INSERT for an entry leg (null when the geometry is wrong). e = { trade_date, fired_at, expires_at, dir, px_ref, stop_dist }. NO NQ fire tags. The SQL shape must keep `'ACTIVE','ACTIVE'` and `,$5,NULL,`
 *  exactly once each, or guardShadowSql() refuses it. stop_level = px_ref -/+ stop_dist; protection.js keeps that distance and re-measures it from the FILL. */
export function buildInsert(e) {
  const dir = Number(e.dir), setupType = SETUP_OF_DIR[dir], entry = Number(e.px_ref), dist = Number(e.stop_dist);
  if (!setupType || !Object.hasOwn(T1_LABELS, setupType) || e.px_ref == null || !(entry > 0) || !(dist > 0)) return null;
  const stop = entry - dir * dist;
  if (!(stop > 0) || (dir === 1 ? !(stop < entry) : !(stop > entry))) return null;
  const t1 = entry + dir * T1_PLACEHOLDER_DIST;
  if (!(t1 > 0)) return null;
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, e.expires_at, entry, stop, t1, T1_LABELS[setupType], ...fireTagValues({}), getBetClass(setupType)];
  return { sql, params, setupType, entry, stop, t1, dist };
}

/** Pure: wrap an INSERT (active row or GUARD twin) and the event link into ONE statement (a data-modifying CTE is atomic). Extra params after the insert's own: $n+1 = event id, $n+2 = the link_status on success. */
export function linkedInsertSql(insertSql, nParams) {
  return `WITH ins AS (${insertSql.trim()})
    UPDATE noise_band_events SET setup_id = (SELECT id FROM ins), link_status = CASE WHEN EXISTS (SELECT 1 FROM ins) THEN $${nParams + 2}::varchar ELSE 'SKIPPED_DUP' END, linked_at = NOW()::timestamp
    WHERE id = $${nParams + 1} AND (link_status IS NULL OR link_status = 'AWAIT_FLAT') RETURNING setup_id, link_status`;
}

/** Pure ladder for ONE entry leg (the order is fixed; hr-064). NONE = nothing to trade (state on the event, no row); SKIP = a GUARD SHADOW twin with that state; INSERT = the live row.
 *  0 reader not OK / bad adr20 / geometry (NONE) -> 1 disabled or self-paused -> 2 not sim -> 3 late -> 4 early close -> 5 disarmed -> 6 daily cap -> 7 not flat (reversal leg) -> 8 busy -> 9 roster log-only -> INSERT.
 *  ctx = { off, sim, armed, earlyClose, stopOuts, notFlat, busy, rosterLogOnly }. A reversal leg that never saw the account go flat reports NOT_FLAT, not LATE (the primary reason). */
export function decideEntry(e, ctx, cfg = NOISE_BAND_ORDERS) {
  if (e.state !== 'OK') return { action: 'NONE', state: String(e.state ?? 'NONE').slice(0, 24) };
  if (stopDistanceOf(e.adr20, cfg) == null) return { action: 'NONE', state: 'BAD_ADR20' };
  if (!buildInsert(e)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  if (ctx.off || !cfg.enabled) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };
  if (!ctx.notFlat && (e.age_sec == null || !(Number(e.age_sec) <= cfg.maxAgeSec))) return { action: 'SKIP', state: 'SKIPPED_LATE' };
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };
  if (!(Number(ctx.stopOuts) < cfg.dailyStopOutCap)) return { action: 'SKIP', state: 'SKIPPED_DAILY_CAP' };
  if (ctx.notFlat) return { action: 'SKIP', state: 'SKIPPED_NOT_FLAT' };
  if (ctx.busy) return { action: 'SKIP', state: 'SKIPPED_BUSY' };
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };
  return { action: 'INSERT' };
}

const makeReaderState = () => ({ startedKey: null, running: false, lastExit: null, lastState: null, lastLine: null, lastCheck: null });
const reader = makeReaderState();
const svcCfg = { get enabled() { return NOISE_BAND_ORDERS.enabled; }, get pollMs() { return NOISE_BAND_ORDERS.pollMs; } };
const svc = createStrategyService({
  logName: 'noiseBandOrders',
  cfg: svcCfg,
  pauseKindSql: "kind IN ('NB_OCO_BRACKET', 'NB_GENERIC_RESOLUTION', 'NB_UNFLATTENED', 'NB_DOUBLE_ENTRY')",   // the reader alarms (NB_READER, NB_STALE, NB_NO_SCID, ...) never pause
  statusExtra: () => ({ reader, scanWhenDisabled: NOISE_BAND_ORDERS.scanWhenDisabled, stopAdrShare: NOISE_BAND_ORDERS.stopAdrShare, dailyStopOutCap: NOISE_BAND_ORDERS.dailyStopOutCap }),
});
const { state, raiseAlarm } = svc;

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('noiseBandOrders', setupId, deps); }

/** The startup guard: SIERRA_USE_OCO_BRACKET would turn the placeholder target into a real broker order. Self-pauses (alarm NB_OCO_BRACKET, pausing). Safe to call every poll. */
export async function guardOcoBracket(env = process.env) {
  if (!ocoBracketEnvTruthy(env)) return false;
  await raiseAlarm('NB_OCO_BRACKET', { env: 'SIERRA_USE_OCO_BRACKET', why: 'the placeholder target would become a real broker order' }, true);
  return true;
}

// ---------------------------------------------------------------------------------------------------------------- state rebuilt from stored rows (it must survive a restart)
/** The seat's own state from STORED rows, never memory: a row of today whose ENTRY order has a fill and whose position is still open. 'flat' = none; 'long' / 'short' = one ACTIVE row held; 'flattening' = no ACTIVE row but a
 *  RESOLVED / EXPIRED row whose position has not been released yet (exiting); 'ambiguous' = more than one open position or an unreadable side (fail closed: no reader call). An ACTIVE row with NO fill is neither (Q4). */
export async function readSeatState(q = query) {
  const rows = (await q(`
    SELECT a.id, a.setup_type, a.status, o.side
    FROM active_setups a JOIN order_placements o ON o.setup_id = a.id AND o.purpose = 'ENTRY'
    WHERE a.setup_type LIKE '${TYPE_LIKE}' AND a.trade_date = CURRENT_DATE AND a.origin_status = 'ACTIVE'
      AND COALESCE(o.filled_quantity, 0) > 0 AND o.position_open = TRUE
    ORDER BY a.id`)).rows;
  if (!rows.length) return { state: 'flat', rows: [] };
  const active = rows.filter((r) => r.status === 'ACTIVE');
  if (!active.length) return { state: 'flattening', rows };   // an exit is in flight (rule exit, clock exit, reversal): the seat reads FLAT and every entry leg waits for the broker to go flat
  if (rows.length > 1) return { state: 'ambiguous', rows };
  const r = active[0], side = r.side === 'BUY' ? 'long' : r.side === 'SELL' ? 'short' : null;
  return side ? { state: side, rows } : { state: 'ambiguous', rows };
}

/** Price stop-outs today, from the broker's own FILLED STOP rows (never an in-memory counter): a fresh process sees the same number. A stop that fills as the rule also closes still counts (the conservative side);
 *  the rule's own exits, reversals and the clock exit never count. Real rows only (origin ACTIVE). */
export async function countStopOutsToday(q = query) {
  return (await q(`SELECT COUNT(DISTINCT a.id)::int AS n FROM active_setups a JOIN order_placements o ON o.setup_id = a.id AND o.purpose = 'STOP' AND o.status = 'FILLED'
                   WHERE a.setup_type LIKE '${TYPE_LIKE}' AND a.trade_date = CURRENT_DATE AND a.origin_status = 'ACTIVE'`)).rows[0]?.n ?? 0;
}

/** True while any NB position of today is still open at the broker (an ENTRY with position_open). */
export async function nbPositionOpen(q = query) {
  return (await q(`SELECT 1 FROM order_placements o JOIN active_setups a ON a.id = o.setup_id
                   WHERE a.setup_type LIKE '${TYPE_LIKE}' AND a.trade_date = CURRENT_DATE AND o.purpose = 'ENTRY' AND o.position_open = TRUE LIMIT 1`)).rows.length > 0;
}

/** The ACTIVE rows of today that hold a filled position (what a rule exit closes). */
async function heldRows(q) {
  return (await q(`
    SELECT a.id, a.setup_type FROM active_setups a JOIN order_placements o ON o.setup_id = a.id AND o.purpose = 'ENTRY'
    WHERE a.setup_type LIKE '${TYPE_LIKE}' AND a.trade_date = CURRENT_DATE AND a.status = 'ACTIVE' AND a.origin_status = 'ACTIVE'
      AND COALESCE(o.filled_quantity, 0) > 0 AND o.position_open = TRUE ORDER BY a.id`)).rows;
}

/** Q4: an ACTIVE seat row of an EARLIER check whose market entry never filled is closed through the resolver's own unfilled shape (status EXPIRED, NOT_FILLED / PRIMARY_UNFILLED, the same UPDATE as
 *  resolveSetups.js's primary fill gate); sweepExits() then cancels the resting / pending entry order (cancelUnfilledEntry). Without this the row would hold the seat busy until 16:00. */
export async function closeUnfilledEntries(checkMin, { q = query, sweepFn = requestImmediateSweep } = {}) {
  const rows = (await q(`
    SELECT a.id FROM active_setups a
    WHERE a.setup_type LIKE '${TYPE_LIKE}' AND a.trade_date = CURRENT_DATE AND a.status = 'ACTIVE' AND a.origin_status = 'ACTIVE'
      AND a.fired_at < (CURRENT_DATE + $1::time)
      AND NOT EXISTS (SELECT 1 FROM order_placements o WHERE o.setup_id = a.id AND o.purpose = 'ENTRY' AND COALESCE(o.filled_quantity, 0) > 0)`, [`${hhmm(checkMin)}:00`])).rows;
  const closed = [];
  for (const row of rows) {
    const r = await q(
      `UPDATE active_setups SET status = 'EXPIRED', resolution = 'NOT_FILLED', resolution_method = 'PRIMARY_UNFILLED', actual_outcome = 'NOT_FILLED', actual_pnl = NULL, resolved_at = NOW()::timestamp, updated_at = NOW()
       WHERE id = $1 AND status = 'ACTIVE' AND NOT EXISTS (SELECT 1 FROM order_placements o WHERE o.setup_id = $1 AND o.purpose = 'ENTRY' AND COALESCE(o.filled_quantity, 0) > 0) RETURNING id`, [row.id]);
    if (r.rows.length) { closed.push(row.id); state.resolved++; console.log(`[noiseBandOrders] setup_id=${row.id} entry never filled by the next check -> NOT_FILLED / PRIMARY_UNFILLED; requesting immediate sweep (cancels the entry)`); sweepFn(row.id); }
  }
  return closed;
}

/** A rule exit (close or reverse at a check): mark every held row RESOLVED with its own label and let sweepExits() flatten (cv-078). The exit fill's P&L is written by the broker-P&L path in the closing
 *  transaction of the fill (reconciliation -> recordBrokerPnlForSetup), never from a bar. resolved_at is set (acdRiskGates reads resolved_at IS NULL). Status guard: a second poll cannot double-resolve. */
export async function markRuleExits({ q = query, sweepFn = requestImmediateSweep } = {}) {
  const out = [];
  for (const row of await heldRows(q)) {
    const r = await q(
      `UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = '${RULE_EXIT_METHOD}', actual_outcome = 'TIME_EXPIRED', resolved_at = NOW()::timestamp, updated_at = NOW() WHERE id = $1 AND status = 'ACTIVE' RETURNING id`,
      [row.id]);
    if (r.rows.length) { out.push(row.id); state.resolved++; console.log(`[noiseBandOrders] ${row.setup_type} setup_id=${row.id} -> RULE_EXIT (check); requesting immediate sweep`); sweepFn(row.id); }
  }
  return out;
}

// ---------------------------------------------------------------------------------------------------------------- the check: read, write the event
const fnum = (x) => (x == null || x === '' || !Number.isFinite(Number(x)) ? null : Number(x));
const fstr = (x, n) => (x == null ? null : String(x).slice(0, n));

/** Pure: the event row for a reading (`r` = the reader JSON, or null when the reader failed). `seatState` = the state passed to the reader (null = published rule). Decides the actions and, for a
 *  non-actionable event, the final link_status (so a hold or a failed read is never "pending"). */
export function buildEvent({ date, checkMin, root = NOISE_BAND_ORDERS.root, r, seatState, failure = null }, cfg = NOISE_BAND_ORDERS) {
  const at = hhmm(checkMin);
  const base = { root, trade_date: date, check_min: checkMin, at_time: at, fired_at: `${date} ${at}:00`, expires_at: `${date} 16:00:00` };
  if (!r || failure) return { ...base, state: 'READER_ERROR', status_why: fstr(failure || 'no reading', 300), act_exit: false, act_dir: null, link_status: 'READER_ERROR' };
  const state = fstr(r.status || 'READER_ERROR', 24), d = decisionOf(r);
  const act_dir = d.dir, stop_dist = act_dir ? stopDistanceOf(r.adr20, cfg) : null;
  const ev = {
    ...base, state, status_why: fstr(r.why, 300), contract: fstr(r.contract, 16), prior_contract: fstr(r.prior_contract, 16), gap_term: r.gap_term == null ? null : !!r.gap_term,
    price: fnum(r.price), upper: fnum(r.upper), lower: fnum(r.lower), vwap: fnum(r.vwap), open_px: fnum(r.open), adr20: fnum(r.adr20), stop_dist, bars: fnum(r.n_bars) == null ? null : Math.round(Number(r.n_bars)),
    tick_age_s: fnum(r.last_tick_age_s), prior_position: fnum(r.prior_position), target_position: fnum(r.target_position), transition: fstr(r.transition, 12),
    seat_state: fstr(seatState, 8), seat_target: fnum(r.seat_target), seat_transition: fstr(r.seat_transition, 12), act_exit: d.exit, act_dir,
  };
  ev.link_status = state !== 'OK' ? state : (d.exit || act_dir != null ? null : 'HOLD');   // NULL = pending (the entry loop handles it)
  return ev;
}

const EVENT_COLS = ['root', 'trade_date', 'check_min', 'at_time', 'state', 'status_why', 'contract', 'prior_contract', 'gap_term', 'price', 'upper', 'lower', 'vwap', 'open_px', 'adr20', 'stop_dist', 'bars', 'tick_age_s',
  'prior_position', 'target_position', 'transition', 'seat_state', 'seat_target', 'seat_transition', 'act_exit', 'act_dir', 'fired_at', 'expires_at', 'link_status'];
async function insertEvent(q, ev) {
  const sql = `INSERT INTO noise_band_events (${EVENT_COLS.join(', ')}, linked_at) VALUES (${EVENT_COLS.map((_, i) => `$${i + 1}`).join(', ')}, CASE WHEN $${EVENT_COLS.length}::varchar IS NULL THEN NULL ELSE NOW()::timestamp END)
               ON CONFLICT (root, trade_date, check_min) DO NOTHING RETURNING id`;
  return (await q(sql, EVENT_COLS.map((c) => (ev[c] === undefined ? null : ev[c])))).rows[0]?.id ?? null;
}

/** One check, end to end: close an earlier check's unfilled entry (Q4), read the seat state from stored rows, run the reader (with --state only when the seat's own position steps the rule), write the ONE event
 *  row. A failed reading holds nothing, touches nothing (Q3) and raises a non-pausing alarm. deps are injectable for the tests and the harness. */
export async function processCheck(clock, checkMin, deps = {}) {
  const { q = query, readerFn = runReader, sweepFn = requestImmediateSweep, alarmFn = raiseAlarm, cfg = NOISE_BAND_ORDERS } = deps;
  const at = hhmm(checkMin), root = cfg.root;
  await closeUnfilledEntries(checkMin, { q, sweepFn });
  const seat = await readSeatState(q);
  const off = !!state.selfPaused || !cfg.enabled;
  if (seat.state === 'ambiguous') {   // no reader call: the rule cannot be stepped from an unknown position (fail closed); the broker stop and the 16:00 clock protect it
    const code = 'SEAT_STATE_AMBIGUOUS';
    await alarmFn(`NB_${code}`, { date: clock.date, at, ids: seat.rows.map((r) => r.id) }, false);
    const ev = { ...buildEvent({ date: clock.date, checkMin, root, r: null, seatState: null, failure: code }, cfg), state: code, link_status: code };
    await insertEvent(q, ev); return ev;
  }
  const stateArg = seat.state === 'flat' ? (off ? null : 'flat') : seat.state === 'flattening' ? 'flat' : seat.state;   // a held ACTIVE row is stepped from its own state; an exiting seat reads FLAT (its entry leg then waits for the broker to go flat); a flat OFF seat reads the published rule (rehearsal)
  let r = null, failure = null;
  reader.lastCheck = `${clock.date} ${at}`;
  try {
    r = await readerFn(root, at, stateArg, { timeoutMs: cfg.readerTimeoutMs });
    reader.lastExit = 'code 0'; reader.lastState = r?.status ?? null; reader.lastLine = JSON.stringify(r ?? {}).slice(0, 600);
    if (!r?.status || r.status === 'TOO_EARLY') { failure = `unusable reader answer: ${reader.lastLine.slice(0, 160)}`; r = null; }
  } catch (err) {
    reader.lastExit = `error: ${String(err.message).slice(0, 160)}`; failure = String(err.message).slice(0, 200) + (err.stderr ? ` | ${String(err.stderr).trim().slice(-120)}` : '');
  }
  const ev = buildEvent({ date: clock.date, checkMin, root, r, seatState: stateArg, failure }, cfg);
  if (failure) await alarmFn('NB_READER', { date: clock.date, at, why: failure.slice(0, 200) }, false);
  else if (!NON_OK_ALARM_SKIP.has(ev.state)) await alarmFn(`NB_${ev.state}`, { date: clock.date, at, why: String(r?.why || '').slice(0, 160) }, false);   // a failed read (stale feed, no scid, ...): the seat keeps whatever it holds (Q3)
  await insertEvent(q, ev);
  console.log(`[noiseBandOrders] check ${clock.date} ${at}: ${ev.state}${ev.act_exit ? ' EXIT' : ''}${ev.act_dir != null ? ` ENTER ${ev.act_dir === 1 ? 'LONG' : 'SHORT'}` : ''} (state passed: ${stateArg ?? 'published rule'})`);
  return ev;
}

/** Once per (ET date, check): start the reader in the background when its window is open. Returns the check minute started or null. */
export async function maybeStartReader(now = new Date(), deps = {}) {
  const { q = query, simFn = isSimProfile, shortFn = isShortSession, cfg = NOISE_BAND_ORDERS, awaitReader = false } = deps;
  const clock = etClock(now), m = currentCheck(clock, cfg);
  if (m == null || reader.running || reader.startedKey === `${clock.date}|${m}`) return null;
  const hasEvent = (await q(`SELECT 1 FROM noise_band_events WHERE root = $1 AND trade_date = $2::date AND check_min = $3 LIMIT 1`, [cfg.root, clock.date, m])).rows.length > 0;
  if (!shouldStartReader({ clock, startedKey: reader.startedKey, hasEvent, shortSession: shortFn(clock.date), sim: simFn() }, cfg)) return null;
  reader.startedKey = `${clock.date}|${m}`; reader.running = true;
  const p = processCheck(clock, m, deps).catch((err) => { reader.lastExit = `error: ${String(err.message).slice(0, 160)}`; console.error('[noiseBandOrders] check step failed:', err.message); }).finally(() => { reader.running = false; });
  if (awaitReader) await p;
  return m;
}

// ---------------------------------------------------------------------------------------------------------------- the entry loop
/** Handle every pending event (link_status NULL or AWAIT_FLAT). A rule exit marks the held row RESOLVED first (and a reversal then waits, persisted as AWAIT_FLAT, until the account is flat: the new row is
 *  NEVER inserted while the old position is open). Then the entry leg runs the ladder: a refusal writes its GUARD_ SHADOW twin (cv-125 / cv-127), never "no row". deps are injectable (harness). */
export async function considerEntries(deps = {}) {
  const cfg = deps.cfg || NOISE_BAND_ORDERS;
  const {
    q = query, busyFn = isBusyAcrossFamilies,
    earlyCloseFn = (e) => isEarlyCloseEntryBlocked().blocked || isShortSession(e.trade_date), armedFn = () => killSwitch.isArmed(),
    simFn = isSimProfile, offFn = () => !!state.selfPaused,
    rosterFn = isSim1RosterLogOnly, sweepFn = requestImmediateSweep, timelineFn = dropToTimeline,
  } = deps;

  const rows = (await q(`
    SELECT id, root, trade_date::text AS trade_date, check_min, at_time, state, contract, price::float AS px_ref, adr20::float AS adr20, stop_dist::float AS stop_dist, act_exit, act_dir,
           fired_at::text AS fired_at, expires_at::text AS expires_at, link_status, exit_setup_id,
           (EXTRACT(EPOCH FROM (NOW()::timestamp - COALESCE(fired_at, detected_at))))::float AS age_sec
    FROM noise_band_events
    WHERE trade_date = CURRENT_DATE AND (link_status IS NULL OR link_status = 'AWAIT_FLAT')
    ORDER BY id
  `)).rows;

  const idOf = async (e, setupType) => (await q(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, setupType])).rows[0]?.id ?? null;

  for (const e of rows) {
    const mark = (status, setupId = null) => q(
      `UPDATE noise_band_events SET link_status = $2, setup_id = COALESCE($3, setup_id), linked_at = NOW()::timestamp WHERE id = $1 AND (link_status IS NULL OR link_status = 'AWAIT_FLAT')`,
      [e.id, String(status).slice(0, 24), setupId]
    );
    let awaiting = e.link_status === 'AWAIT_FLAT';
    // 1. the exit leg (once): close the held row at this check. Exits are managed even when the seat is off or self-paused.
    if (!awaiting && e.act_exit) {
      const closed = await markRuleExits({ q, sweepFn });
      if (closed.length) await q(`UPDATE noise_band_events SET exit_setup_id = $2 WHERE id = $1`, [e.id, closed[0]]);
      if (e.act_dir == null) { await mark(closed.length ? 'EXITED' : 'EXIT_NO_ROW'); continue; }
    }
    if (e.act_dir == null) { await mark('HOLD'); continue; }
    const setupType = SETUP_OF_DIR[e.act_dir];
    const existing = setupType ? await idOf(e, setupType) : null;
    if (existing) { await mark('LINKED', existing); state.linked++; continue; }   // a crash between the insert and the link: re-link, never duplicate

    // 2. EVERY entry leg waits for the NB position to be flat (a reversal's, and any entry while an exit is still in flight): never insert while one is open. The wait is the event's link_status AWAIT_FLAT,
    //    picked up by the normal poll (no blocking loop) and by a restarted process; past the age limit it is the SKIPPED_NOT_FLAT twin. The daily cap below is read AFTER the wait (the old row's stop may fill during it).
    const notFlat = await nbPositionOpen(q);
    if (notFlat && !(Number(e.age_sec) > cfg.maxAgeSec)) {
      if (!awaiting) await q(`UPDATE noise_band_events SET link_status = 'AWAIT_FLAT' WHERE id = $1 AND link_status IS NULL`, [e.id]);
      continue;   // still within the age limit: look again next poll
    }

    const off = offFn(), sim = simFn();
    const needsCtx = !off && cfg.enabled && sim === true && (notFlat || (e.age_sec != null && Number(e.age_sec) <= cfg.maxAgeSec));   // the busy / stop-out reads only matter for an event that could still become an order
    const ctx = {
      off, sim, armed: armedFn(), notFlat,
      earlyClose: needsCtx ? earlyCloseFn(e) : false,
      stopOuts: needsCtx ? await countStopOutsToday(q) : 0,
      busy: needsCtx && !notFlat ? await busyFn(e.act_dir, { root: cfg.root, allowSameDirection: !!cfg.allowSameDirectionStack , stackOntoWinners: cfg.stackOntoWinners === true }) : false,   // any active row / open position on the MNQ root yields when allowSameDirectionStack is false
      rosterLogOnly: needsCtx ? rosterFn(setupType) : false,
    };
    const decision = decideEntry({ ...e, state: e.state, dir: e.act_dir }, ctx, cfg);
    if (decision.action === 'NONE') { await mark(decision.state); continue; }

    const ins = buildInsert({ ...e, dir: e.act_dir });
    if (decision.action === 'SKIP') {
      const shadowSql = guardShadowSql(ins.sql, decision.state);
      let sid = null;
      if (shadowSql) {
        const r = await q(linkedInsertSql(shadowSql, ins.params.length), [...ins.params, e.id, String(decision.state).slice(0, 24)]);
        sid = r.rows[0]?.setup_id ?? await idOf(e, ins.setupType);
        if (sid && r.rows[0]?.setup_id == null) await mark(decision.state, sid);   // the twin existed already (ON CONFLICT): link it
      } else await mark(decision.state);
      state.skipped++;
      console.log(`[noiseBandOrders] ${ins.setupType} ${decision.state} -> ${sid ? `SHADOW setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    const r = await q(linkedInsertSql(ins.sql, ins.params.length), [...ins.params, e.id, 'LINKED']);
    const id = r.rows[0]?.setup_id ?? await idOf(e, ins.setupType);
    if (!id) continue;   // SKIPPED_DUP was written on the event by the statement above
    if (r.rows[0]?.setup_id == null) await mark('LINKED', id);
    state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[noiseBandOrders] ${ins.setupType} setup_id=${id} ref ~${ins.entry} stop distance ${ins.dist} (stop_level ${ins.stop}, placeholder target ${ins.t1}) out at the next rule exit or ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try {
      await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABELS[ins.setupType], resolution: null, historical_win_rate: null });
    } catch { /* display only */ }
  }
}

/** Clock watcher (cv-078): never places an order. Marks a FILLED open row RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT at expires_at (16:00:00 ET) so sweepExits() flattens it (sweepExits also has its own
 *  expires_at clause, so the flatten does not depend on this poll). An UNFILLED row is closed by closeUnfilledEntries() at the next check or by resolveSetups' PRIMARY_UNFILLED path at expires_at. */
export async function syncExits(deps = {}) {
  const { q = query, sweepFn = requestImmediateSweep } = deps;
  const open = (await q(`
    SELECT a.id, a.setup_type, (NOW()::timestamp >= a.expires_at) AS is_expired
    FROM active_setups a
    WHERE a.setup_type LIKE '${TYPE_LIKE}' AND a.status = 'ACTIVE' AND a.origin_status = 'ACTIVE' AND a.expires_at IS NOT NULL
      AND EXISTS (SELECT 1 FROM order_placements o WHERE o.setup_id = a.id AND o.purpose = 'ENTRY' AND COALESCE(o.filled_quantity, 0) > 0)
  `)).rows.filter((r) => r.is_expired);
  for (const row of open) {
    const r = await q(
      `UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT', actual_outcome = 'TIME_EXPIRED', resolved_at = NOW()::timestamp, updated_at = NOW() WHERE id = $1 AND status = 'ACTIVE' RETURNING id`,
      [row.id]
    );
    if (r.rows.length) { state.resolved++; console.log(`[noiseBandOrders] ${row.setup_type} setup_id=${row.id} -> TIME_EXPIRED (clock); requesting immediate sweep`); sweepFn(row.id); }
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 9 * 3600 + 30 * 60 && sec <= 16 * 3600 + 30 * 60;
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await guardOcoBracket();
  await svc.checkGenericResolution(TYPE_LIKE, 'NB_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'NB_UNFLATTENED');
  await svc.checkDoubleEntry(TYPE_LIKE, 'NB_DOUBLE_ENTRY');   // strict: more than ONE ACTIVE seat row alarms and PAUSES (a reversal inserts only after the old row is RESOLVED and the account is flat)
  if (reader.lastExit && reader.lastExit !== 'code 0' && !state.problem) state.problem = `reader: ${reader.lastExit}`;
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}

export const reconcileNoiseBandOrders = reconcile;   // for the order-path harness (the pausing alarms run against the scratch schema)

// the reader runs in the BACKGROUND (a run takes ~5 s, its timeout is 90 s): the poll keeps running syncExits and the pending events so a 16:00 exit or a reversal's wait never waits on python.
async function entriesStep() {
  await maybeStartReader(new Date());
  await considerEntries();
}

export async function runNoiseBandOrdersOnce() { return svc.runOnce({ reconcile, syncExits: () => syncExits(), considerEntries: entriesStep }); }
export function startNoiseBandOrders() {
  void guardOcoBracket().catch((err) => console.error('[noiseBandOrders] OCO guard failed:', err.message));
  svc.start(runNoiseBandOrdersOnce);
  console.log(`[noiseBandOrders] started (poll ${NOISE_BAND_ORDERS.pollMs} ms; Sim1 noise-band trend rule, ${NOISE_BAND_ORDERS.enabled ? 'seat ON' : 'seat off (shipped off)'}, scanWhenDisabled=${NOISE_BAND_ORDERS.scanWhenDisabled})`);
}
export function stopNoiseBandOrders() { svc.stop(); }
export function getNoiseBandOrdersStatus() { return svc.status(); }
