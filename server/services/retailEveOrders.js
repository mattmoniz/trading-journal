// RETAIL_EVE_NQ_LONG (1 MNQ) / RETAIL_EVE_MES_LONG (1 MES) on Sim1 (2026-12-15, register row 595 cells RETAIL/ES and RETAIL/NQ DAY_BEFORE, held-back row 598 / look 1603; user ~21:00 ET: "Can't you just build it all now?", earlier the same evening "build something for everything that shows").
// A labelled Sim1 TRIAL (results hidden, own read, six-week cap), shipped OFF. On the session whose NEXT trading session is an advance-retail-sales day (08:30 ET) the seat is LONG, 1 micro, all day:
//   - Entry MARKET at 09:30:00 ET (the open of the 09:30 bar), clock exit 15:55:00 ET (the study's price_at(15:55)), catastrophe-guard stop RETAIL_EVE_STOP_MULT x the FULL-SESSION ADR20 from the FILL (the study had NO stop).
//   - Markets: MES is on by default; MNQ (RETAIL_EVE_NQ_LONG) only with RETAIL_EVE_MNQ_ORDERS=true. Why (held-back look 1603): MES +$14.78 a trade vs ordinary long days +$8.89 (better than being long any day); MNQ +$14.53 vs
//     ordinary long days +$31.97 (no better than being long any day), and an all-day MNQ position would block the whole MNQ roster under the one-MNQ rule. The MNQ event still writes a GUARD SHADOW twin (SKIPPED_ROOT_OFF).
//   - The rule is NEVER re-implemented here (hr-022): scripts/edge_plan/retail_eve_live.py `fire` writes ONE retail_eve_events row per market on an eve day (FLAT / STALE / NO_SESSION / ERROR included) and nothing on any
//     other day. This file starts it (09:27:00-09:28:30 ET, only when a RETAIL date lies within the next days, once per ET date) and turns each event into ONE ordinary active_setups row or a GUARD SHADOW twin (cv-125 / cv-127).
//   - Zero new order-submission code (cv-078): orderSweep.js sends the MARKET entry ('RETAIL_EVE_' is in MARKET_ENTRY_PREFIXES + COLLAR_EXEMPT_PREFIXES, with a 60 s entry age cap), protection.js rests the STOP at the FILL
//     -/+ the stored distance on the row's own root tick, syncExits() marks a filled row RESOLVED at expires_at and sweepExits() flattens it. P&L is the broker's (brokerPnlWriter, cv-069 / cv-124).
//   - TIME GATES this path passes through (listed in the build report): the reader window 09:27:00-09:28:30, the reader's own 09:30:00.5 decision (earlier is STALE EARLY_DECISION; later than 09:30:30 is STALE LATE_START),
//     fired_at <= NOW (09:30:00), the 60 s entry age (here and in the sweep), isEarlyCloseEntryBlocked / isShortSession, the kill switch. THE RTH-OPEN DEAD ZONE 09:30:00-09:34:59 (cv-057) DOES NOT APPLY: like GAP_REVERSAL_
//     this service inserts its own row directly (no runSetupDetection / shadowPersister / promotion gate in the path; a switch-exempt type skips passesSwitchHardSafetyGates), so isInRthOpenDeadZone() is NOT changed and decideEntry
//     has no time-window rung; the exception is scoped to these two types only (TRADE_PREVENTION_REGISTER). The 16:00-18:00 no-entry zone is past the 15:55 exit; the Globex 18:00-18:29 level-fade window is far away.
//   - t1_level has no meaning (no target): a far PLACEHOLDER on the correct side is written; it would become a REAL broker order only if SIERRA_USE_OCO_BRACKET were on, so the service self-pauses when that env is set.
//   - OFF at build (enabled:false; RETAIL_EVE_ORDERS_ENABLED=true in the environment turns it on at the next server start, after the owner's review and a flat restart). With scanWhenDisabled the reader still runs on an eve
//     morning and every tradeable event becomes a SKIPPED_DISABLED SHADOW twin (the rehearsal).
import { execFile } from 'child_process';
import fs from 'fs';
import path from 'path';
import { promisify } from 'util';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, RETAIL_EVE_ENTRY_MAX_AGE_SEC, RETAIL_EVE_STOP_MULT } from '../config/setupTypes.js';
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
const READER_PY = path.join(REPO_ROOT, 'scripts', 'edge_plan', 'retail_eve_live.py');
const DATES_CSV = path.join(REPO_ROOT, 'scripts', 'edge_plan', 'data', 'release_dates_forward.csv');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');
const GUARD_FLOOR_MB = '1500';   // guard.sh <MB> is a free-memory FLOOR, not a job cap (cv-136)
const LOOKAHEAD_DAYS = 10;   // the same look-ahead as the reader (retail_eve_live.py LOOKAHEAD_DAYS): the pre-filter may over-start the reader, never under-start it

export const RETAIL_EVE_ORDERS = {
  enabled: String(process.env.RETAIL_EVE_ORDERS_ENABLED ?? 'false').toLowerCase() === 'true',   // OFF at build; env RETAIL_EVE_ORDERS_ENABLED=true turns it on at the next server start
  scanWhenDisabled: true,   // the reader keeps running on an eve morning while the seat is off, so the events and SHADOW twins are the dress rehearsal
  pollMs: 2000,
  readerStartSec: 9 * 3600 + 27 * 60,            // 09:27:00; the reader prepares the ADR20s, then waits for 09:30:00.5 itself
  readerLastStartSec: 9 * 3600 + 28 * 60 + 30,   // a start later than this risks the 09:30 decision (the reader says STALE LATE_START past 09:30:30)
  readerTimeoutMs: 300000,   // a start at 09:27:00-09:28:30 must survive the wait to 09:30:00.5 (up to 180.5 s) plus prep (the reader timeout covers wait + 60 s); inner timeout = this - 8 s
  maxAgeSec: RETAIL_EVE_ENTRY_MAX_AGE_SEC,   // one copy (setupTypes.js); fired_at is 09:30:00 sharp; an event older than this at insert time is SKIPPED_LATE
  allowSameDirectionStack: false,   // MAX 1 concurrent position per root
  immediateSweep: true,
  stopMult: RETAIL_EVE_STOP_MULT,
  // Markets that may become an order: MES only (see the header: held-back look 1603). RETAIL_EVE_MNQ_ORDERS=true adds the MNQ leg back at a server start.
  rootsOn: String(process.env.RETAIL_EVE_MNQ_ORDERS ?? 'false').toLowerCase() === 'true' ? ['ES', 'NQ'] : ['ES'],
};
// root of the event row (the research's market) -> the micro that trades it, its setup type base
export const MARKETS = {
  NQ: { micro: 'MNQ', stype: 'RETAIL_EVE_NQ',  label: 'MNQ' },
  ES: { micro: 'MES', stype: 'RETAIL_EVE_MES', label: 'MES' },
};
const DIR_OF_SIDE = { LONG: 1 };   // LONG only: the study's signal is +1 on every eve day
export const T1_LABELS = Object.fromEntries(Object.values(MARKETS).map((m) => [`${m.stype}_LONG`,
  `RETAIL EVE ${m.label} LONG: eve of the retail-sales report, 09:30 entry, out 15:55, stop from the fill`]));
export const T1_PLACEHOLDER_DIST = 1000;   // points; same convention as the other clock seats (nothing reads it; the correct side is what resolveDirection needs)
const TYPE_LIKE = 'RETAIL\\_EVE\\_%';
const NON_OK_ALARM = { STALE: 'RET_STALE', ERROR: 'RET_ERROR' };   // a failed read; FLAT (half day) and NO_SESSION are normal and raise nothing
const setupTypeOf = (root, side) => (MARKETS[root] && DIR_OF_SIDE[side] ? `${MARKETS[root].stype}_${side}` : null);

/** Pure: stop distance in points from the event, on the market's own tick (never below one tick). null when the event carries no usable distance (fail closed). */
export function stopDistanceOf(stopPoints, tick = tickFor('MNQ')) {
  const a = stopPoints == null || stopPoints === '' ? NaN : Number(stopPoints);
  if (!Number.isFinite(a) || !(a > 0)) return null;
  const d = toTickPrice(a, tick);
  return Number.isFinite(d) && d >= tick ? d : tick;
}

/** Pure: the RETAIL dates of the forward release calendar csv text ('date,report,clock_et,source'), as 'YYYY-MM-DD' strings. */
export function parseRetailDates(csvText) {
  return String(csvText ?? '').split('\n').slice(1).map((l) => l.split(',')).filter((c) => String(c[1] ?? '').trim().toUpperCase() === 'RETAIL' && /^\d{4}-\d{2}-\d{2}$/.test(String(c[0]).trim())).map((c) => c[0].trim());
}
/** Pure: is any RETAIL date within (date, date + LOOKAHEAD_DAYS]? A CHEAP PRE-FILTER only (it decides whether python is started at all); the reader alone decides whether today is an eve (next trading session, holidays). */
export function maybeEveDay(date, retailDates) {
  const t = Date.UTC(+date.slice(0, 4), +date.slice(5, 7) - 1, +date.slice(8, 10));
  return retailDates.some((d) => { const x = Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10)); return x > t && x <= t + LOOKAHEAD_DAYS * 86400000; });
}
const readRetailDates = () => { try { return parseRetailDates(fs.readFileSync(DATES_CSV, 'utf8')); } catch { return []; } };

/** Pure: start the reader now? Once per ET date, weekdays only, ONLY when a retail date lies ahead (maybeEve), inside readerStartSec..readerLastStartSec, never on a short session, on a simulated profile, only while the
 *  seat is on or scanWhenDisabled, and with no event row for today yet. */
export function shouldStartReader({ clock, startedDate, hasEvent, maybeEve = false, shortSession = false, sim = true }, cfg = RETAIL_EVE_ORDERS) {
  if (!maybeEve || hasEvent || startedDate === clock.date || shortSession || sim !== true) return false;
  if (clock.dow === 0 || clock.dow === 6) return false;
  if (!(cfg.enabled || cfg.scanWhenDisabled)) return false;
  return clock.sec >= cfg.readerStartSec && clock.sec <= cfg.readerLastStartSec;
}

/** Pure: the guard.sh argv. guard.sh starts its job with `setsid`, so Node's execFile timeout would leave python running as an orphan; coreutils `timeout` INSIDE the job kills python 8 s before Node gives up
 *  (plus a KILL 5 s later), the same pattern as the other seats. contracts pins the reader to each market's ORDER contract ('NQH27,ESH27'; the prior sessions' ticks must be the same contract family, cv-133). */
export function readerArgs({ timeoutMs = RETAIL_EVE_ORDERS.readerTimeoutMs, contracts = null } = {}) {
  const innerSec = Math.max(5, Math.floor(timeoutMs / 1000) - 8);
  return [GUARD_FLOOR_MB, 'timeout', '-k', '5', String(innerSec), PYTHON_BIN, '-I', '-W', 'ignore', READER_PY, 'fire', ...(contracts ? ['--contracts', contracts] : [])];
}
const orderContracts = () => Object.keys(MARKETS).map((r) => scidContractCode(r)).join(',');

/** One python call through the memory guard; the last stdout line is { trade_date, eve, events: [...] }. Throws on a non-zero exit or a timeout. */
async function runReader({ timeoutMs = RETAIL_EVE_ORDERS.readerTimeoutMs } = {}) {
  const { stdout } = await execFileAsync(GUARD_SH, readerArgs({ timeoutMs, contracts: orderContracts() }), { cwd: REPO_ROOT, timeout: timeoutMs, maxBuffer: 8 * 1024 * 1024 });
  return JSON.parse(String(stdout).trim().split('\n').pop() || '{}');
}

/** Pure: the INSERT for a LONG event (null when the geometry is wrong). e = { root, trade_date, fired_at, expires_at, side, px_ref, stop_dist }. NO NQ fire tags. The SQL shape must keep
 *  `'ACTIVE','ACTIVE'` and `,$5,NULL,` exactly once each, or guardShadowSql() refuses it. stop_level = px_ref - stop_dist; protection.js keeps that distance and re-measures it from the FILL on the row's own tick. */
export function buildInsert(e) {
  const setupType = setupTypeOf(e.root, e.side), dir = DIR_OF_SIDE[e.side];
  if (!setupType || !Object.hasOwn(T1_LABELS, setupType)) return null;
  const tick = tickFor(MARKETS[e.root].micro), entry = Number(e.px_ref), dist = stopDistanceOf(e.stop_dist, tick);
  if (e.px_ref == null || !(entry > 0) || dist == null) return null;
  const stop = toTickPrice(entry - dir * dist, tick);
  if (!(stop > 0) || !(stop < entry)) return null;
  const t1 = toTickPrice(entry + dir * T1_PLACEHOLDER_DIST, tick);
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
    UPDATE retail_eve_events SET setup_id = (SELECT id FROM ins), link_status = CASE WHEN EXISTS (SELECT 1 FROM ins) THEN $${nParams + 2}::varchar ELSE 'SKIPPED_DUP' END, linked_at = NOW()::timestamp
    WHERE id = $${nParams + 1} AND link_status IS NULL RETURNING setup_id, link_status`;
}

/** Pure ladder for ONE event (the order is fixed; hr-064). NONE = nothing to trade (state on the event, no row); SKIP = a GUARD SHADOW twin with that state; INSERT = the live row.
 *  Not LONG or a bad geometry (NONE) -> disabled or self-paused -> market not switched on (rootsOn) -> not sim -> late (> maxAgeSec) -> early close -> disarmed -> busy -> roster log-only -> INSERT.
 *  There is NO time-window gate: the 09:30:00 entry is inside the RTH-open dead zone BY DESIGN (the same named exception as GAP_REVERSAL_, these two types only). ctx = { off, sim, armed, earlyClose, busyRow, busyBroker, rosterLogOnly }. */
export function decideEntry(e, ctx, cfg = RETAIL_EVE_ORDERS) {
  if (e.side !== 'LONG') return { action: 'NONE', state: String(e.side ?? 'NONE').slice(0, 24) };
  if (!buildInsert(e)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  if (ctx.off || !cfg.enabled) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (!(cfg.rootsOn ?? Object.keys(MARKETS)).includes(e.root)) return { action: 'SKIP', state: 'SKIPPED_ROOT_OFF' };   // MES only by default
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };
  if (e.age_sec == null || !(Number(e.age_sec) <= cfg.maxAgeSec)) return { action: 'SKIP', state: 'SKIPPED_LATE' };
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };
  if (ctx.busyRow || ctx.busyBroker) return { action: 'SKIP', state: 'SKIPPED_BUSY' };
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };
  return { action: 'INSERT' };
}

const makeReaderState = () => ({ startedDate: null, running: false, lastExit: null, lastState: null, lastLine: null });
const reader = makeReaderState();
const svcCfg = { get enabled() { return RETAIL_EVE_ORDERS.enabled; }, get pollMs() { return RETAIL_EVE_ORDERS.pollMs; } };
const svc = createStrategyService({
  logName: 'retailEveOrders',
  cfg: svcCfg,
  pauseKindSql: "kind IN ('RET_OCO_BRACKET', 'RET_GENERIC_RESOLUTION', 'RET_UNFLATTENED', 'RET_DOUBLE_ENTRY')",   // the reader alarms (RET_READER, RET_STALE, RET_ERROR) never pause
  statusExtra: () => ({ reader, scanWhenDisabled: RETAIL_EVE_ORDERS.scanWhenDisabled, maxAgeSec: RETAIL_EVE_ORDERS.maxAgeSec, rootsOn: RETAIL_EVE_ORDERS.rootsOn }),
});
const { state, raiseAlarm } = svc;

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('retailEveOrders', setupId, deps); }

/** The startup guard: SIERRA_USE_OCO_BRACKET would turn the placeholder target into a real broker order. Self-pauses (alarm RET_OCO_BRACKET, pausing). Safe to call every poll. */
export async function guardOcoBracket(env = process.env) {
  if (!ocoBracketEnvTruthy(env)) return false;
  await raiseAlarm('RET_OCO_BRACKET', { env: 'SIERRA_USE_OCO_BRACKET', why: 'the placeholder target would become a real broker order' }, true);
  return true;
}

/** Start the reader (background). Raises RET_READER (non-pausing) on a crash, a timeout or an unusable answer; the last answer and exit are kept for the status. readerFn is injectable. */
export async function startReader(clock, { readerFn = runReader, cfg = RETAIL_EVE_ORDERS } = {}) {
  Object.assign(reader, { startedDate: clock.date, running: true, lastExit: null, lastState: null, lastLine: null });
  try {
    const parsed = await readerFn({ timeoutMs: cfg.readerTimeoutMs });
    reader.lastExit = 'code 0'; reader.lastState = (parsed?.events ?? []).map((x) => `${x.root}:${x.side}`).join(' ') || (parsed?.eve === false ? 'not an eve day' : null); reader.lastLine = JSON.stringify(parsed ?? {}).slice(0, 600);
    if (!Array.isArray(parsed?.events) || (parsed.eve !== false && parsed.events.length === 0)) await raiseAlarm('RET_READER', { date: clock.date, why: `unusable reader answer: ${reader.lastLine.slice(0, 160)}` }, false);
    else console.log(`[retailEveOrders] reader ${clock.date}: ${reader.lastState}`);
    return parsed;
  } catch (err) {
    reader.lastExit = `error: ${String(err.message).slice(0, 160)}`;
    await raiseAlarm('RET_READER', { date: clock.date, error: String(err.message).slice(0, 200), stderr: String(err.stderr || '').trim().slice(-200) }, false);
    return null;
  } finally {
    reader.running = false;
  }
}

/** Once per ET date (weekdays, 09:27:00-09:28:30 ET, only when a retail date lies ahead): start `fire` while the seat is on, or scanWhenDisabled. Returns true when a reader was started. datesFn is injectable. */
export async function maybeStartReader(now = new Date(), { q = query, readerFn = runReader, simFn = isSimProfile, shortFn = isShortSession, cfg = RETAIL_EVE_ORDERS, datesFn = readRetailDates, awaitReader = false } = {}) {
  const clock = etClock(now);
  if (clock.sec < cfg.readerStartSec || clock.sec > cfg.readerLastStartSec || clock.dow === 0 || clock.dow === 6) return false;
  if (reader.running || reader.startedDate === clock.date) return false;
  const maybeEve = maybeEveDay(clock.date, datesFn());
  if (!maybeEve) { reader.startedDate = clock.date; return false; }   // no retail date ahead: nothing to read, and no re-check every 2 s for the next 90 s
  const hasEvent = (await q(`SELECT 1 FROM retail_eve_events WHERE trade_date = $1::date LIMIT 1`, [clock.date])).rows.length > 0;
  if (!shouldStartReader({ clock, startedDate: reader.startedDate, hasEvent, maybeEve, shortSession: shortFn(clock.date), sim: simFn() }, cfg)) return false;
  const p = startReader(clock, { readerFn, cfg });
  if (awaitReader) await p; else void p.catch((err) => console.error('[retailEveOrders] reader step failed:', err.message));
  return true;
}

const BUSY_ROW_SQL = `SELECT 1 FROM active_setups WHERE setup_type = $1 AND trade_date = $2::date AND status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1`;   // idx_as_unique_setup allows ONE ACTIVE row per type per day: check it, never let the INSERT vanish

/** The entry loop. deps are injectable so the order-path harness can run the WHOLE ladder against the scratch schema. A LONG event is only handled from its fired_at (09:30:00) on, so the row is
 *  never written (and an order never sent) before the entry minute; every other event is marked at once. */
export async function considerEntries(deps = {}) {
  const cfg = deps.cfg ?? RETAIL_EVE_ORDERS;   // injectable: the build ships OFF, the tests and the harness run the ON ladder
  const {
    q = query, busyFn = isBusyAcrossFamilies,
    earlyCloseFn = (e) => isEarlyCloseEntryBlocked().blocked || isShortSession(e.trade_date), armedFn = () => killSwitch.isArmed(),
    simFn = isSimProfile, offFn = () => !!state.selfPaused,
    rosterFn = isSim1RosterLogOnly, sweepFn = requestImmediateSweep, timelineFn = dropToTimeline, alarmFn = raiseAlarm,
  } = deps;

  const rows = (await q(`
    SELECT id, root, trade_date::text AS trade_date, report_date::text AS report_date, contract, fired_at::text AS fired_at, expires_at::text AS expires_at, side, reason, why,
           p_ref::float AS px_ref, stop_points::float AS stop_dist, live_price::float AS live_price, price_age_s::float AS price_age_s, adr20_full::float AS adr20_full, adr20_cash::float AS adr20_cash,
           (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec
    FROM retail_eve_events
    WHERE trade_date = CURRENT_DATE AND setup_id IS NULL AND link_status IS NULL AND (fired_at <= NOW()::timestamp OR side <> 'LONG')
    ORDER BY id
  `)).rows;

  const idOf = async (e, setupType) => (await q(
    `SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`,
    [e.trade_date, e.fired_at, setupType]
  )).rows[0]?.id ?? null;

  for (const e of rows) {
    const mark = (status, setupId = null) => q(
      `UPDATE retail_eve_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`,
      [e.id, String(status).slice(0, 24), setupId]
    );
    const tradeable = e.side === 'LONG' && !!MARKETS[e.root];
    if (!tradeable) {
      if (NON_OK_ALARM[e.side]) await alarmFn(NON_OK_ALARM[e.side], { date: e.trade_date, root: e.root, reason: e.reason, why: String(e.why || '').slice(0, 160) }, false);
      await mark(e.side || 'NONE'); continue;   // FLAT / NO_SESSION are normal; STALE / ERROR are alarmed above; no active_setups row (nothing was decided)
    }
    const setupType = setupTypeOf(e.root, e.side);
    const existing = await idOf(e, setupType);
    if (existing) { await mark('LINKED', existing); state.linked++; continue; }

    const off = offFn(), sim = simFn();
    const needsCtx = !off && cfg.enabled && sim === true && e.age_sec != null && Number(e.age_sec) <= cfg.maxAgeSec && (cfg.rootsOn ?? Object.keys(MARKETS)).includes(e.root);   // the busy reads only matter for an event that could still become an order
    const dir = DIR_OF_SIDE[e.side];
    const ctx = {
      off, sim, armed: armedFn(), earlyClose: needsCtx ? earlyCloseFn(e) : false,
      busyRow: needsCtx ? (await q(BUSY_ROW_SQL, [setupType, e.trade_date])).rows.length > 0 : false,
      busyBroker: needsCtx ? await busyFn(dir, { root: MARKETS[e.root].micro, allowSameDirection: !!cfg.allowSameDirectionStack }) : false,   // MAX 1 per root (MNQ / MES never block each other)
      rosterLogOnly: needsCtx ? rosterFn(setupType) : false,
    };
    const decision = decideEntry(e, ctx, cfg);
    if (decision.action === 'NONE') { await mark(decision.state); continue; }

    const ins = buildInsert(e);
    if (decision.action === 'SKIP') {
      const shadowSql = guardShadowSql(ins.sql, decision.state);
      let sid = null;
      if (shadowSql) {
        const r = await q(linkedInsertSql(shadowSql, ins.params.length), [...ins.params, e.id, String(decision.state).slice(0, 24)]);
        sid = r.rows[0]?.setup_id ?? await idOf(e, ins.setupType);
        if (sid && r.rows[0]?.setup_id == null) await mark(decision.state, sid);   // the twin existed already (ON CONFLICT): link it
      } else await mark(decision.state);
      state.skipped++;
      console.log(`[retailEveOrders] ${ins.setupType} ${decision.state} -> ${sid ? `SHADOW setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    const r = await q(linkedInsertSql(ins.sql, ins.params.length), [...ins.params, e.id, 'LINKED']);
    const id = r.rows[0]?.setup_id ?? await idOf(e, ins.setupType);
    if (!id) continue;   // SKIPPED_DUP was written on the event by the statement above
    if (r.rows[0]?.setup_id == null) await mark('LINKED', id);
    state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[retailEveOrders] ${ins.setupType} setup_id=${id} ref ~${ins.entry} stop ${ins.stop} (${ins.dist} pts from the fill; placeholder target ${ins.t1}) out ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try {
      await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABELS[ins.setupType], resolution: null, historical_win_rate: null });
    } catch { /* display only */ }
  }
}

/** Clock watcher (cv-078): never places an order. Marks a FILLED open row RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT at expires_at (15:55:00 ET) so sweepExits() flattens it (sweepExits also has its own
 *  expires_at clause, so the flatten does not depend on this poll). An UNFILLED row is left to resolveSetups' broker-only branch. The stop is the broker's resting STOP order.
 *  price_at_resolution stays NULL on purpose: the broker's exit fill is the P&L truth (cv-124) and none is read from the DB's NQ bars here. */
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
    if (r.rows.length) { state.resolved++; console.log(`[retailEveOrders] ${row.setup_type} setup_id=${row.id} -> TIME_EXPIRED (clock); requesting immediate sweep`); sweepFn(row.id); }
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 9 * 3600 + 15 * 60 && sec <= 16 * 3600 + 5 * 60;
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await guardOcoBracket();
  await svc.checkGenericResolution(TYPE_LIKE, 'RET_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'RET_UNFLATTENED');
  // One row per market a day: two ACTIVE rows of the SAME market at once is a double entry (self-pauses). Two markets = up to two live rows.
  const act = (await query(`SELECT setup_type FROM active_setups WHERE setup_type LIKE '${TYPE_LIKE}' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows;
  const perMarket = new Map(); for (const r of act) { const k = Object.values(MARKETS).find((m) => r.setup_type.startsWith(`${m.stype}_`))?.stype ?? 'UNKNOWN'; perMarket.set(k, (perMarket.get(k) || 0) + 1); }
  if (perMarket.has('UNKNOWN') || [...perMarket.values()].some((n) => n > 1)) await raiseAlarm('RET_DOUBLE_ENTRY', { active_rows: act.length, per_market: Object.fromEntries(perMarket) }, true);
  if (reader.lastExit && reader.lastExit !== 'code 0' && !state.problem) state.problem = `reader: ${reader.lastExit}`;
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}

export const reconcileRetailEveOrders = reconcile;   // for the order-path harness (the pausing alarms run against the scratch schema)

// the reader runs in the BACKGROUND (a run takes ~3 minutes incl. the wait for 09:30:00.5, its timeout is 300 s): the poll keeps running syncExits so a clock exit never waits on python.
async function entriesStep() {
  await maybeStartReader(new Date());
  await considerEntries();
}

export async function runRetailEveOrdersOnce() { return svc.runOnce({ reconcile, syncExits: () => syncExits(), considerEntries: entriesStep }); }
export function startRetailEveOrders() {
  void guardOcoBracket().catch((err) => console.error('[retailEveOrders] OCO guard failed:', err.message));
  svc.start(runRetailEveOrdersOnce);
  console.log(`[retailEveOrders] started (poll ${RETAIL_EVE_ORDERS.pollMs} ms; Sim1 retail-sales-eve trial, seat ${RETAIL_EVE_ORDERS.enabled ? 'ON' : 'OFF (rehearsal)'}, roots ${RETAIL_EVE_ORDERS.rootsOn.join('/')}, scanWhenDisabled=${RETAIL_EVE_ORDERS.scanWhenDisabled})`);
}
export function stopRetailEveOrders() { svc.stop(); }
export function getRetailEveOrdersStatus() { return svc.status(); }
