// CRUDE_API_LONG / CRUDE_API_SHORT on Sim1 (2026-12-14, register row 542; user: "Yeah, let's have a sim seat for this bad boy"). Design: docs/CRUDE_API_SIM1_DESIGN_20261214.md (section 9 overrides
// the earlier sections). On an event Tuesday go WITH the 16:30-17:00 New York move in front-month crude: 1 MCL ($100/pt, tick 0.01), MARKET entry at 18:05:00 New York (after the 17:00-18:00 halt),
// hard stop CRUDE_API_STOP_MULT x ADR20 from the FILL, flat by clock at Wednesday 10:25:00 New York (before the 10:30 government report).
//   - The rule is NEVER re-implemented here (hr-022): scripts/gold_crude/crude_api_live.py `decide --write` writes the decision rows into crude_api_events (FIRE / NO_EVENT / ZERO_REACTION /
//     NEAR_EXPIRY / STALE / ERROR; append-only, hr-068). This file starts it at 17:15, 17:30 and 17:45 New York on Tuesdays (the first non-STALE answer wins; the feed is ~10 minutes late, so the
//     reader needs the newest CL bar of the day at or after 16:58) and turns each decision into ONE ordinary active_setups row or a GUARD SHADOW twin (never "no row", cv-125 / cv-127).
//   - Zero new order-submission code (cv-078): orderSweep.js sends the MARKET entry (CRUDE_API_ is in MARKET_ENTRY_PREFIXES + COLLAR_EXEMPT_PREFIXES; the MCL symbol comes from the reader's own file
//     scratch/gold_crude/live_crude/<Wednesday date>.json), protection.js rests the STOP at the FILL + the stored distance on the MCL tick, syncExits() marks a filled row RESOLVED at expires_at
//     (Wednesday 10:25:00) and sweepExits() flattens. P&L is the broker's (brokerPnlWriter, cv-069 / cv-124). The exit is NOT blocked by a HALTED kill switch (harness scenario).
//   - trade_date of the row = the WEDNESDAY session it trades in (design 9.9); the event row keeps the Tuesday (trade_date) and the session (session_date). fired_at 18:05:00 Tuesday.
//   - ENTRY AGE CAP: an event older than CRUDE_API_ENTRY_MAX_AGE_SEC at insert is SKIPPED_LATE and the sweep refuses to (re)try the entry past it.
//   - t1_level has no meaning (no target); a far PLACEHOLDER on the correct side is written as the gold seats do. It would become a REAL broker order only if SIERRA_USE_OCO_BRACKET were on, so the
//     service self-pauses when that env is set.
//   - SecurityDefinition check (design 9.8): nobody has sent an MCL order through this profile; a FIRE event's symbol is looked up (read-only) as soon as the event exists, and again at the entry. A null
//     answer raises CRUDE_SYMBOL (loud, non-pausing) and writes a SKIPPED_SYMBOL twin: no order, no position.
//   - Busy family MCL (BUSY_SETUP_SQL.MCL): an open MCL row or position blocks this seat, and it never blocks or is blocked by NQ / ES / MGC.
//   - ON (enabled:true; loaded at a flat restart, not before). Switch off with CRUDE_API_ORDERS_ENABLED=false in the environment (read at server start) or enabled:false below; with scanWhenDisabled the
//     reader still runs and every FIRE event becomes a SKIPPED_DISABLED SHADOW twin (the rehearsal).
import { execFile } from 'child_process';
import path from 'path';
import { promisify } from 'util';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, CRUDE_API_ENTRY_MAX_AGE_SEC, CRUDE_API_STOP_MULT } from '../config/setupTypes.js';
import { tickFor } from '../config/instruments.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { toTickPrice, getPriceMultiplier } from './sierraChart/priceMultiplier.js';
import { contractSymbolForSetupType } from './sierraChart/contractSymbol.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';
import { isSimProfile, etClock } from './openHalfHourOrders.js';
import { ocoBracketEnvTruthy } from './goldMonthOrders.js';   // one copy of the env predicate (cv-079)
import { globexAccountMatches } from './goldAuctionOrders.js';   // one copy: the overnight (is_rth=false) order account must be set and equal the logon account
import { hmsToSec } from '../lib/londonClock.js';

const execFileAsync = promisify(execFile);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.join(__dirname, '..', '..');
const GUARD_SH = path.join(REPO_ROOT, 'scripts', 'msm', 'guard.sh');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'gold_crude', 'crude_api_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');
const GUARD_FLOOR_MB = '1500';   // guard.sh <MB> is a free-memory FLOOR, not a job cap (cv-136)

export const CRUDE_API_ORDERS = {
  enabled: String(process.env.CRUDE_API_ORDERS_ENABLED ?? 'false').toLowerCase() === 'true',   // PAPER 2026-12-15 (user: 'leave delayed feed setups on paper'; NYMEX data delayed like COMEX). Env CRUDE_API_ORDERS_ENABLED=true turns it on at a server start
  scanWhenDisabled: true,   // the reader keeps running while the seat is off, so the events and SHADOW twins are the dress rehearsal
  root: 'MCL',              // the busy family and the instrument
  eventRoot: 'CL',          // crude_api_events.root
  pollMs: 2000,
  // New York wall clock (seconds after midnight). The reader runs at three slots (design 9.11); a slot's start window is readerSlotWindowSec long. fireSec / exitSec are the rule's own times.
  readerSlotsSec: [hmsToSec(17, 15), hmsToSec(17, 30), hmsToSec(17, 45)],
  readerSlotWindowSec: 240,
  eventDow: 2,              // Tuesday (0 = Sunday)
  fireSec: hmsToSec(18, 5, 0),
  exitSec: hmsToSec(10, 25, 0),
  decisionDeadlineSec: hmsToSec(17, 50),   // no decision row by this time on a Tuesday = CRUDE_NO_DECISION alarm (health: 'no event row by 17:50')
  readerTimeoutMs: 240000,   // the reader builds the day's CL bars first (minutes, not seconds); slots are 15 minutes apart
  maxAgeSec: CRUDE_API_ENTRY_MAX_AGE_SEC,   // one copy (setupTypes.js); an event older than this at insert time is SKIPPED_LATE
  stopMult: CRUDE_API_STOP_MULT,            // one copy (setupTypes.js); the reader carries the same number (its selftest compares the two files)
  immediateSweep: true,
};

export const T1_LABEL = 'CRUDE API: WITH the 16:30-17:00 move, 18:05 entry, out Wed 10:25 NY, stop from the fill (crudeApi)';
export const T1_PLACEHOLDER_FRAC = 0.5;   // the far placeholder target is this fraction of the reference price away (nothing reads it; a fixed point distance would go negative for a short at crude's price)
const TYPE_LIKE = 'CRUDE\\_API\\_%';
const DIR_OF = { LONG: 1, SHORT: -1 };
export const setupTypeOf = (side) => (side === 'LONG' || side === 'SHORT' ? `CRUDE_API_${side}` : null);
const NON_OK_ALARM = { STALE: 'CRUDE_STALE', ERROR: 'CRUDE_ERROR' };   // a failed read (amt_tell_alarms.kind is varchar(30)); NO_EVENT / ZERO_REACTION are normal and raise nothing

/** Pure: stop distance in points from the event, on the MCL tick (never below one tick). null when the event carries no usable distance (fail closed). */
export function stopDistanceOf(stopPoints, tick = tickFor('MCL')) {
  const a = stopPoints == null || stopPoints === '' ? NaN : Number(stopPoints);
  if (!Number.isFinite(a) || !(a > 0)) return null;
  const d = toTickPrice(a, tick);
  return Number.isFinite(d) && d >= tick ? d : tick;
}

/** Pure: does the event's stop distance equal stopMult x its own ADR20 on the tick (within one tick)? The reader and this service hold the multiplier separately, so a drift between them is refused. */
export function stopMatchesMultiplier(e, cfg = CRUDE_API_ORDERS, tick = tickFor('MCL')) {
  const adr = Number(e.adr20), dist = stopDistanceOf(e.stop_dist, tick);
  if (!(Number.isFinite(adr) && adr > 0) || dist == null) return false;
  return Math.abs(dist - toTickPrice(cfg.stopMult * adr, tick)) <= tick + 1e-9;
}

/** Pure: the times the reader must have written: Tuesday 18:05:00 and the Wednesday session's 10:25:00 (naive ET). */
export function expectedTimes(tradeDate, sessionDate, cfg = CRUDE_API_ORDERS) {
  const hms = (sec) => `${String(Math.floor(sec / 3600)).padStart(2, '0')}:${String(Math.floor((sec % 3600) / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`;
  return { firedAt: `${tradeDate} ${hms(cfg.fireSec)}`, expiresAt: `${sessionDate} ${hms(cfg.exitSec)}` };
}

/** Pure: the reader slot (index) whose start window contains the New York clock, or -1. clock = etClock(). Only on the event weekday. */
export function readerSlotOf(clock, cfg = CRUDE_API_ORDERS) {
  if (clock.dow !== cfg.eventDow) return -1;
  return cfg.readerSlotsSec.findIndex((s) => clock.sec >= s && clock.sec <= s + cfg.readerSlotWindowSec);
}

/** Pure: start the reader now? Once per slot, on a simulated profile, only while the seat is on or scanWhenDisabled, and with no non-STALE decision row for today yet. */
export function shouldStartReader({ clock, startedSlots, hasDecision, sim = true }, cfg = CRUDE_API_ORDERS) {
  const slot = readerSlotOf(clock, cfg);
  if (slot < 0 || hasDecision || sim !== true || !(cfg.enabled || cfg.scanWhenDisabled)) return false;
  return !(startedSlots && startedSlots.has(`${clock.date}#${slot}`));
}

/** Pure: the guard.sh argv. guard.sh starts its job with `setsid`, so Node's execFile timeout would leave python running as an orphan; coreutils `timeout` INSIDE the job kills python 8 s before Node gives
 *  up (plus a KILL 5 s later), the same pattern as the other seats. */
export function readerArgs({ timeoutMs = CRUDE_API_ORDERS.readerTimeoutMs } = {}) {
  const innerSec = Math.max(5, Math.floor(timeoutMs / 1000) - 8);
  return [GUARD_FLOOR_MB, 'timeout', '-k', '5', String(innerSec), PYTHON_BIN, '-I', '-W', 'ignore', READER_PY, 'decide', '--write'];
}

async function runReader({ timeoutMs = CRUDE_API_ORDERS.readerTimeoutMs } = {}) {
  const { stdout } = await execFileAsync(GUARD_SH, readerArgs({ timeoutMs }), { cwd: REPO_ROOT, timeout: timeoutMs, maxBuffer: 8 * 1024 * 1024 });
  return JSON.parse(String(stdout).trim().split('\n').pop() || '{}');
}

/** Pure: the INSERT for a tradeable event (FIRE, or NEAR_EXPIRY for its SHADOW twin; null when the geometry is wrong). e = { trade_date (the Tuesday), session_date, fired_at, expires_at, side, px_ref,
 *  stop_dist, delayed_feed }. NO NQ fire tags. The SQL shape must keep `'ACTIVE','ACTIVE'` and `,$5,NULL,` exactly once each, or guardShadowSql() refuses it. The row's trade_date = the WEDNESDAY session
 *  (design 9.9). stop_level = px_ref -/+ stop_dist; protection.js keeps that distance and re-measures it from the FILL. */
export function buildInsert(e) {
  const type = setupTypeOf(e.side), dir = DIR_OF[e.side], entry = Number(e.px_ref), dist = stopDistanceOf(e.stop_dist);
  if (!type || e.px_ref == null || !(entry > 0) || dist == null || !e.session_date) return null;
  const stop = toTickPrice(entry - dir * dist, tickFor('MCL')), t1 = toTickPrice(entry + dir * entry * T1_PLACEHOLDER_FRAC, tickFor('MCL'));
  if (!(dir > 0 ? stop < entry : stop > entry) || !(t1 > 0)) return null;
  const label = e.delayed_feed ? `${T1_LABEL} [DELAYED_FEED]` : T1_LABEL;   // design 9.7: a fill on a delayed feed is tagged, never mixed with a real-time one
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.session_date, type, e.fired_at, e.expires_at, entry, stop, t1, label, ...fireTagValues({}), getBetClass(type)];
  return { sql, params, setupType: type, entry, stop, t1, dist, dir };
}

/** Pure: wrap an INSERT (active row or GUARD twin) and the event link into ONE statement (a data-modifying CTE is atomic). Extra params after the insert's own: $n+1 = event id, $n+2 = the link_status on success. */
export function linkedInsertSql(insertSql, nParams) {
  return `WITH ins AS (${insertSql.trim()})
    UPDATE crude_api_events SET setup_id = (SELECT id FROM ins), link_status = CASE WHEN EXISTS (SELECT 1 FROM ins) THEN $${nParams + 2}::varchar ELSE 'SKIPPED_DUP' END, linked_at = NOW()::timestamp
    WHERE id = $${nParams + 1} AND link_status IS NULL RETURNING setup_id, link_status`;
}

/** Pure ladder for ONE event (the order is fixed; hr-064). NONE = nothing to trade (state on the event, no row); SKIP = a GUARD SHADOW twin with that state; INSERT = the live row.
 *  Not a FIRE / NEAR_EXPIRY with a side, a bad geometry (NONE) -> a stop that is not stopMult x its ADR20 -> NEAR_EXPIRY (twin only) -> disabled or self-paused -> not sim -> the Globex order account
 *  (an 18:05 row is is_rth=false) -> late (> maxAgeSec) -> the event's times are not 18:05 Tuesday / 10:25 Wednesday -> early close -> disarmed -> symbol unknown to the broker -> busy -> roster
 *  log-only -> INSERT. ctx = { off, sim, accountOk, armed, earlyClose, symbolOk, busyRow, busyBroker, rosterLogOnly }. */
export function decideEntry(e, ctx, cfg = CRUDE_API_ORDERS) {
  if (!((e.state === 'FIRE' || e.state === 'NEAR_EXPIRY') && (e.side === 'LONG' || e.side === 'SHORT'))) return { action: 'NONE', state: String(e.state ?? 'NONE').slice(0, 24) };
  if (!buildInsert(e)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  if (!stopMatchesMultiplier(e, cfg)) return { action: 'SKIP', state: 'SKIPPED_STOP_MULT' };   // a reader / service multiplier drift writes a twin + alarm, never a silent no-row (cv-125, hr-001)
  if (e.state === 'NEAR_EXPIRY') return { action: 'SKIP', state: 'SKIPPED_NEAR_EXPIRY' };
  if (ctx.off || !cfg.enabled) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };
  if (ctx.accountOk === false) return { action: 'SKIP', state: 'SKIPPED_ACCOUNT' };   // an 18:05 ET row is is_rth=false, so the sweep uses DTC_GLOBEX_TRADE_ACCOUNT; unset or different from the logon account = a silent sweep skip, made visible here
  if (e.age_sec == null || !(Number(e.age_sec) <= cfg.maxAgeSec)) return { action: 'SKIP', state: 'SKIPPED_LATE' };
  const want = expectedTimes(e.trade_date, e.session_date, cfg);
  if (String(e.fired_at).slice(0, 19) !== want.firedAt || String(e.expires_at).slice(0, 19) !== want.expiresAt) return { action: 'SKIP', state: 'SKIPPED_CLOCK' };
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };
  if (ctx.symbolOk === false) return { action: 'SKIP', state: 'SKIPPED_SYMBOL' };
  if (ctx.busyRow || ctx.busyBroker) return { action: 'SKIP', state: 'SKIPPED_BUSY' };
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };
  return { action: 'INSERT' };
}

const makeReaderState = () => ({ startedSlots: new Set(), running: false, lastExit: null, lastState: null, lastLine: null });
const reader = makeReaderState();
const svcCfg = { get enabled() { return CRUDE_API_ORDERS.enabled; }, get pollMs() { return CRUDE_API_ORDERS.pollMs; } };
// The self-pause restore keys on the SESSION start (18:00 ET), not midnight (design nit N1): a pausing alarm raised Tuesday evening must survive a Wednesday-morning restart. The DB clock is America/New_York.
const SESSION_START_SQL = `(CASE WHEN LOCALTIMESTAMP::time >= TIME '18:00' THEN CURRENT_DATE::timestamp + interval '18 hours' ELSE CURRENT_DATE::timestamp - interval '6 hours' END)`;
const svc = createStrategyService({
  logName: 'crudeApiOrders',
  cfg: svcCfg,
  pauseKindSql: "kind IN ('CRUDE_OCO_BRACKET', 'CRUDE_GENERIC_RESOLUTION', 'CRUDE_UNFLATTENED', 'CRUDE_DOUBLE_ENTRY')",   // the reader / data alarms (CRUDE_READER, CRUDE_STALE, CRUDE_ERROR, CRUDE_NO_DECISION, CRUDE_SYMBOL, CRUDE_GEOMETRY) never pause
  pauseSinceSql: SESSION_START_SQL,
  statusExtra: () => ({ reader: { ...reader, startedSlots: [...reader.startedSlots] }, scanWhenDisabled: CRUDE_API_ORDERS.scanWhenDisabled, maxAgeSec: CRUDE_API_ORDERS.maxAgeSec }),
});
const { state, raiseAlarm } = svc;
export { SESSION_START_SQL };

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('crudeApiOrders', setupId, deps); }

/** The startup guard: SIERRA_USE_OCO_BRACKET would turn the placeholder target into a real broker order. Self-pauses (alarm CRUDE_OCO_BRACKET, pausing). Safe to call every poll. */
export async function guardOcoBracket(env = process.env) {
  if (!ocoBracketEnvTruthy(env)) return false;
  await raiseAlarm('CRUDE_OCO_BRACKET', { env: 'SIERRA_USE_OCO_BRACKET', why: 'the placeholder target would become a real broker order' }, true);
  return true;
}

/** The order symbol the sweep would send for this event (the reader's Wednesday-keyed file, the profile's year digits and exchange), or { symbol: null, error }. Never throws. */
export function symbolOfEvent(e, resolveFn = contractSymbolForSetupType) {
  const type = setupTypeOf(e.side);
  if (!type) return { symbol: null, error: 'no side' };
  try { return { symbol: resolveFn(type, e.session_date), error: null }; } catch (err) { return { symbol: null, error: String(err.message).slice(0, 200) }; }
}

/** The read-only SecurityDefinition check (design 9.8): the symbol resolves AND the broker answers a DisplayPriceMultiplier for it. getPriceMultiplier caches an answer and retries a failure after 15 s.
 *  clientFn / multFn injectable. ok:false carries the reason. */
export async function checkSymbol(e, { resolveFn = contractSymbolForSetupType, clientFn = null, multFn = getPriceMultiplier } = {}) {
  const { symbol, error } = symbolOfEvent(e, resolveFn);
  if (!symbol) return { ok: false, symbol: null, why: `no order symbol: ${error}` };
  let client = null;
  try { client = clientFn ? clientFn() : (await import('./sierraChart/connectionManager.js')).getClient(); } catch { client = null; }
  const mult = await multFn(client, symbol).catch(() => null);
  return mult != null && Number.isFinite(Number(mult)) ? { ok: true, symbol, mult: Number(mult) } : { ok: false, symbol, why: `SecurityDefinition for ${symbol} not answered (unknown symbol / exchange, or the DTC client is not logged on)` };
}

/** Start the reader (background). Raises CRUDE_READER (non-pausing) on a crash, a timeout or an unusable answer; the last event line and exit are kept for the status. readerFn is injectable. */
export async function startReader(clock, slot, { readerFn = runReader, cfg = CRUDE_API_ORDERS } = {}) {
  Object.assign(reader, { running: true, lastExit: null, lastState: null, lastLine: null }); reader.startedSlots.add(`${clock.date}#${slot}`);
  try {
    const parsed = await readerFn({ timeoutMs: cfg.readerTimeoutMs });
    reader.lastExit = 'code 0'; reader.lastState = parsed?.state ?? null; reader.lastLine = JSON.stringify(parsed ?? {}).slice(0, 600);
    if (!parsed?.state) await raiseAlarm('CRUDE_READER', { date: clock.date, slot, why: `unusable reader answer: ${reader.lastLine.slice(0, 160)}` }, false);
    else console.log(`[crudeApiOrders] reader ${clock.date} slot ${slot}: ${parsed.state} ${parsed.reason ?? ''} ${parsed.why ?? ''}`.slice(0, 300));
    return parsed;
  } catch (err) {
    reader.lastExit = `error: ${String(err.message).slice(0, 160)}`;
    await raiseAlarm('CRUDE_READER', { date: clock.date, slot, error: String(err.message).slice(0, 200), stderr: String(err.stderr || '').trim().slice(-200) }, false);
    return null;
  } finally {
    reader.running = false;
  }
}

/** Tuesdays at 17:15 / 17:30 / 17:45 New York: start `decide --write` while the seat is on, or scanWhenDisabled, until a decision other than STALE / ERROR exists (ERROR retried since the 2026-12-14 review). Returns true when a reader was started. */
export async function maybeStartReader(now = new Date(), { q = query, readerFn = runReader, simFn = isSimProfile, cfg = CRUDE_API_ORDERS, awaitReader = false } = {}) {
  const clock = etClock(now), slot = readerSlotOf(clock, cfg);
  if (slot < 0 || reader.running || reader.startedSlots.has(`${clock.date}#${slot}`)) return false;
  const hasDecision = (await q(`SELECT 1 FROM crude_api_events WHERE root = $1 AND trade_date = $2::date AND state NOT IN ('STALE', 'ERROR') LIMIT 1`, [cfg.eventRoot, clock.date])).rows.length > 0;
  if (!shouldStartReader({ clock, startedSlots: reader.startedSlots, hasDecision, sim: simFn() }, cfg)) return false;
  const p = startReader(clock, slot, { readerFn, cfg });
  if (awaitReader) await p; else void p.catch((err) => console.error('[crudeApiOrders] reader step failed:', err.message));
  return true;
}

const BUSY_ROW_SQL = `SELECT 1 FROM active_setups WHERE setup_type = $1 AND trade_date = $2::date AND status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1`;   // idx_as_unique_setup allows ONE ACTIVE row per type per day: check it, never let the INSERT vanish
const symbolSeen = new Map();   // event id -> checked (the pre-check alarms once per event)

/** Before the entry second: look the symbol of every unhandled FIRE event up once (read-only), so a wrong symbol / exchange is a loud alarm at 17:20, not a silent miss at 18:05 (design 9.8). */
export async function precheckSymbols(deps = {}) {
  const { q = query, checkFn = checkSymbol, alarmFn = raiseAlarm } = deps;
  const rows = (await q(`SELECT id, trade_date::text AS trade_date, session_date::text AS session_date, side FROM crude_api_events WHERE state = 'FIRE' AND link_status IS NULL AND fired_at > NOW()::timestamp - interval '1 hour' ORDER BY id`)).rows;
  for (const e of rows) {
    if (symbolSeen.has(e.id) && symbolSeen.get(e.id) === true) continue;
    const r = await checkFn(e); symbolSeen.set(e.id, r.ok === true);
    if (!r.ok) await alarmFn('CRUDE_SYMBOL', { date: e.trade_date, symbol: r.symbol, why: r.why }, false);   // non-pausing; the entry is then a SKIPPED_SYMBOL twin
  }
}

/** The entry loop. deps are injectable so the order-path harness can run the WHOLE ladder against the scratch schema. A FIRE event is only handled from its fired_at (18:05:00 Tuesday) on, so the row is
 *  never written (and an order never sent) before the entry second; every other event is marked at once, and a FIRE older than 12 hours can never be traded (SKIPPED_LATE). */
export async function considerEntries(deps = {}) {
  const cfg = CRUDE_API_ORDERS;
  const {
    q = query, busyFn = isBusyAcrossFamilies,
    earlyCloseFn = () => isEarlyCloseEntryBlocked().blocked, armedFn = () => killSwitch.isArmed(),
    simFn = isSimProfile, offFn = () => !!state.selfPaused, accountFn = globexAccountMatches, symbolFn = checkSymbol,
    rosterFn = isSim1RosterLogOnly, sweepFn = requestImmediateSweep, timelineFn = dropToTimeline, alarmFn = raiseAlarm,
  } = deps;

  const rows = (await q(`
    SELECT id, root, trade_date::text AS trade_date, session_date::text AS session_date, fired_at::text AS fired_at, expires_at::text AS expires_at, state, side, reason, why,
           p_1700::float AS px_ref, stop_points::float AS stop_dist, adr20::float AS adr20, delayed_feed,
           (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec, ((NOW()::timestamp - fired_at) > interval '12 hours') AS is_old
    FROM crude_api_events
    WHERE setup_id IS NULL AND link_status IS NULL AND (fired_at <= NOW()::timestamp OR state NOT IN ('FIRE'))
    ORDER BY id
  `)).rows;

  const idOf = async (e, type) => (await q(
    `SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`,
    [e.session_date, e.fired_at, type]
  )).rows[0]?.id ?? null;

  for (const e of rows) {
    const mark = (status, setupId = null) => q(
      `UPDATE crude_api_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`,
      [e.id, String(status).slice(0, 24), setupId]
    );
    const withSide = (e.state === 'FIRE' || e.state === 'NEAR_EXPIRY') && (e.side === 'LONG' || e.side === 'SHORT');
    if (!withSide) {
      if (NON_OK_ALARM[e.state] && e.state === 'ERROR') await alarmFn(NON_OK_ALARM[e.state], { date: e.trade_date, reason: e.reason, why: String(e.why || '').slice(0, 160) }, false);
      await mark(e.state || 'NONE'); continue;   // NO_EVENT / ZERO_REACTION are normal; ERROR is alarmed above; a STALE row is alarmed only when the day ends without a decision (reconcile); no row: there is no trade to size
    }
    if (e.is_old) { await mark('SKIPPED_LATE'); continue; }   // an event nobody handled: never traded late. No twin by design: only a server death between the reader write and the link causes it, and the event row keeps the record
    const type = setupTypeOf(e.side), existing = await idOf(e, type);
    if (existing) { await mark('LINKED', existing); state.linked++; continue; }

    const off = offFn(), sim = simFn();
    const needsCtx = e.state === 'FIRE' && !off && cfg.enabled && sim === true && e.age_sec != null && Number(e.age_sec) <= cfg.maxAgeSec;   // the reads only matter for an event that could still become an order
    const ctx = {
      off, sim, accountOk: accountFn(), armed: armedFn(), earlyClose: needsCtx ? earlyCloseFn(e) : false,
      symbolOk: needsCtx ? (await symbolFn(e)).ok : true,
      busyRow: needsCtx ? (await q(BUSY_ROW_SQL, [type, e.session_date])).rows.length > 0 : false,
      busyBroker: needsCtx ? await busyFn(DIR_OF[e.side], { root: cfg.root, allowSameDirection: false }) : false,   // ANY open MCL row or position blocks, either side (never an NQ / ES / MGC one)
      rosterLogOnly: needsCtx ? rosterFn(type) : false,
    };
    const decision = decideEntry(e, ctx, cfg);
    if (decision.state === 'SKIPPED_GEOMETRY' || decision.state === 'SKIPPED_STOP_MULT') await alarmFn('CRUDE_GEOMETRY', { date: e.trade_date, state: decision.state, stop_dist: e.stop_dist, adr20: e.adr20, px_ref: e.px_ref }, false);
    if (decision.state === 'SKIPPED_SYMBOL') await alarmFn('CRUDE_SYMBOL', { date: e.trade_date, why: 'entry skipped: the SecurityDefinition check failed at the entry second' }, false);
    if (decision.action === 'NONE') { await mark(decision.state); continue; }

    const ins = buildInsert(e);
    if (decision.action === 'SKIP') {
      const shadowSql = guardShadowSql(ins.sql, decision.state);
      let sid = null;
      if (shadowSql) {
        const r = await q(linkedInsertSql(shadowSql, ins.params.length), [...ins.params, e.id, String(decision.state).slice(0, 24)]);
        sid = r.rows[0]?.setup_id ?? await idOf(e, type);
        if (sid && r.rows[0]?.setup_id == null) await mark(decision.state, sid);   // the twin existed already (ON CONFLICT): link it
      } else await mark(decision.state);
      state.skipped++;
      console.log(`[crudeApiOrders] ${ins.setupType} ${decision.state} -> ${sid ? `SHADOW setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    const r = await q(linkedInsertSql(ins.sql, ins.params.length), [...ins.params, e.id, 'LINKED']);
    const id = r.rows[0]?.setup_id ?? await idOf(e, type);
    if (!id) continue;   // SKIPPED_DUP was written on the event by the statement above
    if (r.rows[0]?.setup_id == null) await mark('LINKED', id);
    state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[crudeApiOrders] ${ins.setupType} setup_id=${id} ref ~${ins.entry} stop ${ins.stop} (${ins.dist} pts from the fill; placeholder target ${ins.t1}) out ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try {
      await timelineFn({ id, trade_date: e.session_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABEL, resolution: null, historical_win_rate: null });
    } catch { /* display only */ }
  }
}

/** Clock watcher (cv-078): never places an order. Marks a FILLED open row RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT at expires_at (Wednesday 10:25:00 New York) so sweepExits() flattens it (sweepExits
 *  also has its own expires_at clause, so the flatten does not depend on this poll and a HALTED kill switch does not block it). An UNFILLED row is left to resolveSetups' broker-only branch. The stop is
 *  the broker's resting STOP order. price_at_resolution stays NULL on purpose: the broker's exit fill is the P&L truth (cv-124) and no price is read here. */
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
    if (r.rows.length) { state.resolved++; console.log(`[crudeApiOrders] ${row.setup_type} setup_id=${row.id} -> TIME_EXPIRED (clock); requesting immediate sweep`); sweepFn(row.id); }
  }
}

/** Pure: on an event Tuesday past the decision deadline with no non-STALE decision row, which alarm? 'NO_DECISION' (no row at all: the reader never ran or crashed) or 'STALE' (only STALE rows), else null. */
export function missingDecisionKind({ clock, rows }, cfg = CRUDE_API_ORDERS) {
  if (clock.dow !== cfg.eventDow || clock.sec < cfg.decisionDeadlineSec || clock.sec > hmsToSec(23, 59)) return null;
  if (rows.some((r) => r.state !== 'STALE')) return null;
  return rows.length ? 'STALE' : 'NO_DECISION';
}

let tick = 0;
async function reconcile() {
  const clock = etClock(), near = (clock.sec >= hmsToSec(17, 10) && clock.sec <= hmsToSec(18, 30)) || (clock.sec >= hmsToSec(10, 15) && clock.sec <= hmsToSec(10, 45));
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await guardOcoBracket();
  await svc.checkGenericResolution(TYPE_LIKE, 'CRUDE_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'CRUDE_UNFLATTENED');
  await svc.checkDoubleEntry(TYPE_LIKE, 'CRUDE_DOUBLE_ENTRY');   // one seat, one row a day: two ACTIVE rows at once is a double entry (self-pauses)
  await precheckSymbols();
  if (clock.dow === CRUDE_API_ORDERS.eventDow && clock.sec >= CRUDE_API_ORDERS.decisionDeadlineSec) {
    const rows = (await query(`SELECT state FROM crude_api_events WHERE root = $1 AND trade_date = $2::date`, [CRUDE_API_ORDERS.eventRoot, clock.date])).rows;
    const kind = missingDecisionKind({ clock, rows });
    if (kind) await raiseAlarm(kind === 'STALE' ? 'CRUDE_STALE' : 'CRUDE_NO_DECISION', { date: clock.date, rows: rows.length, why: kind === 'STALE' ? 'every reader call was STALE (no decision, no order)' : 'no event row by 17:50 (reader did not run or crashed)' }, false);
  }
  if (reader.lastExit && reader.lastExit !== 'code 0' && !state.problem) state.problem = `reader: ${reader.lastExit}`;
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}

export const reconcileCrudeApiOrders = reconcile;   // for the order-path harness (the pausing alarms run against the scratch schema)

// the reader runs in the BACKGROUND (a run builds bars for minutes): the poll keeps running syncExits so the Wednesday 10:25 exit never waits on python.
async function entriesStep() {
  await maybeStartReader(new Date());
  await considerEntries();
}

export async function runCrudeApiOrdersOnce() { return svc.runOnce({ reconcile, syncExits: () => syncExits(), considerEntries: entriesStep }); }
export function startCrudeApiOrders() {
  void guardOcoBracket().catch((err) => console.error('[crudeApiOrders] OCO guard failed:', err.message));
  svc.start(runCrudeApiOrdersOnce);
  console.log(`[crudeApiOrders] started (poll ${CRUDE_API_ORDERS.pollMs} ms; Sim1 crude after the API report, 1 MCL, seat ${CRUDE_API_ORDERS.enabled ? 'ON' : 'OFF (rehearsal)'}, scanWhenDisabled=${CRUDE_API_ORDERS.scanWhenDisabled})`);
}
export function stopCrudeApiOrders() { svc.stop(); }
export function getCrudeApiOrdersStatus() { return svc.status(); }
