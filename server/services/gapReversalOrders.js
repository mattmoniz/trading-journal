// GAP_REVERSAL_LONG / GAP_REVERSAL_SHORT on Sim1 (2026-12-14, register rows 519 / 521; user: "if it's just a 930 thing, then just wire that", "build it").
// Design: docs/GAP_REVERSAL_SIM1_DESIGN_20261214.md; rule + the cut's warm-up: docs/AUTHORS_GAP_REVERSAL_PREREG_20261214.md sections 6 / 7a. The published overnight-gap reversal, 1 MNQ:
//   - At 09:29:50 ET the reader reads the last tick of the ORDER contract, compares it with the prior same-contract 16:00 close and fires when |gap points| / ADR20 > the cut (frozen 1.1429 until 120
//     usable sessions from 2026-10-01 exist, then trailing) OR |gap| > 2%. Side = against the gap. Entry MARKET at 09:30:00, clock exit 10:00:00, safety stop 0.75 x cash-hours ADR20 from the FILL.
//   - The rule is NEVER re-implemented here (hr-022): scripts/edge_plan/gap_reversal_live.py `fire` writes ONE gap_reversal_events row per day (FLAT / STALE / NO_SESSION / ERROR included).
//     This file starts it (09:29:00-09:29:40 ET, once per ET date) and turns each event into ONE ordinary active_setups row or a GUARD SHADOW twin (never "no row", cv-125 / cv-127).
//   - Zero new order-submission code (cv-078): orderSweep.js sends the MARKET entry (GAP_REVERSAL_ is in MARKET_ENTRY_PREFIXES + COLLAR_EXEMPT_PREFIXES), protection.js rests the STOP at the FILL -/+ the
//     stored distance, syncExits() marks a filled row RESOLVED at expires_at (10:00:00) and sweepExits() flattens. P&L is the broker's (brokerPnlWriter, cv-069 / cv-124).
//   - DEAD ZONE: the type's entry lives inside 09:30:00-09:34:59 (the user's exception, 2026-12-14, this type only). isInRthOpenDeadZone() is NOT changed: this service inserts its row directly
//     (no runSetupDetection / shadowPersister / promotion gate in the path, and a switch-exempt type skips passesSwitchHardSafetyGates), so no gate here reads a time window; decideEntry has none.
//   - t1_level has no meaning (no target); a far PLACEHOLDER on the correct side is written (as expiry / noise-band do). It would become a REAL broker order only if SIERRA_USE_OCO_BRACKET were on,
//     so the service self-pauses when that env is set.
//   - ON (enabled:true, the user's word 2026-12-14). Switch off with GAP_REVERSAL_ORDERS_ENABLED=false in the environment (read at server start) or enabled:false below; with scanWhenDisabled the
//     reader still runs and every OK event becomes a SKIPPED_DISABLED SHADOW twin (the rehearsal).
import { execFile } from 'child_process';
import path from 'path';
import { promisify } from 'util';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, GAP_REVERSAL_ENTRY_MAX_AGE_SEC } from '../config/setupTypes.js';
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
const READER_PY = path.join(REPO_ROOT, 'scripts', 'edge_plan', 'gap_reversal_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');
const GUARD_FLOOR_MB = '1500';   // guard.sh <MB> is a free-memory FLOOR, not a job cap (cv-136)

export const GAP_REVERSAL_ORDERS = {
  enabled: String(process.env.GAP_REVERSAL_ORDERS_ENABLED ?? 'true').toLowerCase() !== 'false',   // ON (user 2026-12-14); env GAP_REVERSAL_ORDERS_ENABLED=false turns it off at the next server start
  scanWhenDisabled: true,   // the reader keeps running while the seat is off, so the events and SHADOW twins are the dress rehearsal
  root: 'NQ',
  pollMs: 2000,
  readerStartSec: 9 * 3600 + 29 * 60,            // 09:29:00; the reader waits for 09:29:50 itself
  readerLastStartSec: 9 * 3600 + 29 * 60 + 40,   // a start later than this would miss the 09:30:00 entry
  readerTimeoutMs: 90000,
  maxAgeSec: GAP_REVERSAL_ENTRY_MAX_AGE_SEC,   // one copy (setupTypes.js); fired_at is 09:30:00 sharp; an event older than this at insert time is SKIPPED_LATE (design: stale event > 30 s)
  allowSameDirectionStack: false,   // MAX 1 concurrent position per root across equity seats
  stackOntoWinners: true,   // 2026-12-17 (row 651, user 'Yes build it'): same side may stack onto WINNING MNQ positions when STACK_ONTO_WINNERS.enabled (stackOntoWinners.js)
  immediateSweep: true,
};

export const T1_LABELS = {
  GAP_REVERSAL_LONG: 'GAP REVERSAL LONG: gap-down fade, 09:30 entry, out 10:00, stop from the fill (gapReversal)',
  GAP_REVERSAL_SHORT: 'GAP REVERSAL SHORT: gap-up fade, 09:30 entry, out 10:00, stop from the fill (gapReversal)',
};
export const T1_PLACEHOLDER_DIST = 1000;   // points; same convention as expiry / noise band (nothing reads it; the correct side is what resolveDirection needs)
const TYPE_LIKE = 'GAP\\_REVERSAL\\_%';
const SETUP_OF_SIDE = { LONG: 'GAP_REVERSAL_LONG', SHORT: 'GAP_REVERSAL_SHORT' };
const DIR_OF_SIDE = { LONG: 1, SHORT: -1 };
const NON_OK_ALARM = { STALE: 'GAP_STALE', ERROR: 'GAP_ERROR' };   // a failed read; FLAT (no trigger, other contract, half day) and NO_SESSION are normal and raise nothing

/** Pure: stop distance in points from the event, on the tick (never below one tick). null when the event carries no usable distance (fail closed). */
export function stopDistanceOf(stopPoints, tick = tickFor('MNQ')) {
  const a = stopPoints == null || stopPoints === '' ? NaN : Number(stopPoints);
  if (!Number.isFinite(a) || !(a > 0)) return null;
  const d = toTickPrice(a, tick);
  return Number.isFinite(d) && d >= tick ? d : tick;
}

/** Pure: start the reader now? Once per ET date, weekdays only, inside readerStartSec..readerLastStartSec, never on a short session, on a simulated profile, only while the seat is on or
 *  scanWhenDisabled, and with no event row for today yet. */
export function shouldStartReader({ clock, startedDate, hasEvent, shortSession = false, sim = true }, cfg = GAP_REVERSAL_ORDERS) {
  if (hasEvent || startedDate === clock.date || shortSession || sim !== true) return false;
  if (clock.dow === 0 || clock.dow === 6) return false;
  if (!(cfg.enabled || cfg.scanWhenDisabled)) return false;
  return clock.sec >= cfg.readerStartSec && clock.sec <= cfg.readerLastStartSec;
}

/** Pure: the guard.sh argv. guard.sh starts its job with `setsid`, so Node's execFile timeout would leave python running as an orphan; coreutils `timeout` INSIDE the job kills python 8 s before Node
 *  gives up (plus a KILL 5 s later), the same pattern as the other seats. contract pins the reader to the ORDER contract (the prior close must be the same contract, cv-133). */
export function readerArgs({ timeoutMs = GAP_REVERSAL_ORDERS.readerTimeoutMs, contract = null } = {}) {
  const innerSec = Math.max(5, Math.floor(timeoutMs / 1000) - 8);
  return [GUARD_FLOOR_MB, 'timeout', '-k', '5', String(innerSec), PYTHON_BIN, '-I', '-W', 'ignore', READER_PY, 'fire', ...(contract ? ['--contract', contract] : [])];
}

/** One python call through the memory guard; the last stdout line is the event JSON. Throws on a non-zero exit or a timeout. */
async function runReader({ timeoutMs = GAP_REVERSAL_ORDERS.readerTimeoutMs } = {}) {
  const { stdout } = await execFileAsync(GUARD_SH, readerArgs({ timeoutMs, contract: scidContractCode(GAP_REVERSAL_ORDERS.root) }), { cwd: REPO_ROOT, timeout: timeoutMs, maxBuffer: 8 * 1024 * 1024 });
  return JSON.parse(String(stdout).trim().split('\n').pop() || '{}');
}

/** Pure: the INSERT for a LONG / SHORT event (null when the geometry is wrong). e = { trade_date, fired_at, expires_at, side, px_ref, stop_dist }. NO NQ fire tags. The SQL shape must keep
 *  `'ACTIVE','ACTIVE'` and `,$5,NULL,` exactly once each, or guardShadowSql() refuses it. stop_level = px_ref -/+ stop_dist; protection.js keeps that distance and re-measures it from the FILL. */
export function buildInsert(e) {
  const setupType = SETUP_OF_SIDE[e.side], dir = DIR_OF_SIDE[e.side], entry = Number(e.px_ref), dist = stopDistanceOf(e.stop_dist);
  if (!setupType || !Object.hasOwn(T1_LABELS, setupType) || e.px_ref == null || !(entry > 0) || dist == null) return null;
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
    UPDATE gap_reversal_events SET setup_id = (SELECT id FROM ins), link_status = CASE WHEN EXISTS (SELECT 1 FROM ins) THEN $${nParams + 2}::varchar ELSE 'SKIPPED_DUP' END, linked_at = NOW()::timestamp
    WHERE id = $${nParams + 1} AND link_status IS NULL RETURNING setup_id, link_status`;
}

/** Pure ladder for ONE event (the order is fixed; hr-064). NONE = nothing to trade (state on the event, no row); SKIP = a GUARD SHADOW twin with that state; INSERT = the live row.
 *  Not LONG / SHORT or a bad geometry (NONE) -> disabled or self-paused -> not sim -> late (> maxAgeSec) -> early close -> disarmed -> busy -> roster log-only -> INSERT.
 *  There is NO time-window gate: the 09:30:00-09:34:59 dead zone does not apply to this type (user 2026-12-14). ctx = { off, sim, armed, earlyClose, busyRow, busyBroker, rosterLogOnly }. */
export function decideEntry(e, ctx, cfg = GAP_REVERSAL_ORDERS) {
  if (!(e.side === 'LONG' || e.side === 'SHORT')) return { action: 'NONE', state: String(e.side ?? 'NONE').slice(0, 24) };
  if (!buildInsert(e)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  if (ctx.off || !cfg.enabled) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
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
const svcCfg = { get enabled() { return GAP_REVERSAL_ORDERS.enabled; }, get pollMs() { return GAP_REVERSAL_ORDERS.pollMs; } };
const svc = createStrategyService({
  logName: 'gapReversalOrders',
  cfg: svcCfg,
  pauseKindSql: "kind IN ('GAP_OCO_BRACKET', 'GAP_GENERIC_RESOLUTION', 'GAP_UNFLATTENED', 'GAP_DOUBLE_ENTRY')",   // the reader alarms (GAP_READER, GAP_STALE, GAP_ERROR) never pause
  statusExtra: () => ({ reader, scanWhenDisabled: GAP_REVERSAL_ORDERS.scanWhenDisabled, maxAgeSec: GAP_REVERSAL_ORDERS.maxAgeSec }),
});
const { state, raiseAlarm } = svc;

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('gapReversalOrders', setupId, deps); }

/** The startup guard: SIERRA_USE_OCO_BRACKET would turn the placeholder target into a real broker order. Self-pauses (alarm GAP_OCO_BRACKET, pausing). Safe to call every poll. */
export async function guardOcoBracket(env = process.env) {
  if (!ocoBracketEnvTruthy(env)) return false;
  await raiseAlarm('GAP_OCO_BRACKET', { env: 'SIERRA_USE_OCO_BRACKET', why: 'the placeholder target would become a real broker order' }, true);
  return true;
}

/** Start the reader (background). Raises GAP_READER (non-pausing) on a crash, a timeout or an unusable answer; the last event line and exit are kept for the status. readerFn is injectable. */
export async function startReader(clock, { readerFn = runReader, cfg = GAP_REVERSAL_ORDERS } = {}) {
  Object.assign(reader, { startedDate: clock.date, running: true, lastExit: null, lastState: null, lastLine: null });
  try {
    const parsed = await readerFn({ timeoutMs: cfg.readerTimeoutMs });
    reader.lastExit = 'code 0'; reader.lastState = parsed?.side ?? null; reader.lastLine = JSON.stringify(parsed ?? {}).slice(0, 600);
    if (!parsed?.side) await raiseAlarm('GAP_READER', { date: clock.date, why: `unusable reader answer: ${reader.lastLine.slice(0, 160)}` }, false);
    else console.log(`[gapReversalOrders] reader ${clock.date}: ${parsed.side} ${parsed.reason ?? ''} ${parsed.rule_fired ?? ''}`);
    return parsed;
  } catch (err) {
    reader.lastExit = `error: ${String(err.message).slice(0, 160)}`;
    await raiseAlarm('GAP_READER', { date: clock.date, error: String(err.message).slice(0, 200), stderr: String(err.stderr || '').trim().slice(-200) }, false);
    return null;
  } finally {
    reader.running = false;
  }
}

/** Once per ET date (weekdays, 09:29:00-09:29:40 ET): start `fire` while the seat is on, or scanWhenDisabled. Returns true when a reader was started. */
export async function maybeStartReader(now = new Date(), { q = query, readerFn = runReader, simFn = isSimProfile, shortFn = isShortSession, cfg = GAP_REVERSAL_ORDERS, awaitReader = false } = {}) {
  const clock = etClock(now);
  if (clock.sec < cfg.readerStartSec || clock.sec > cfg.readerLastStartSec || clock.dow === 0 || clock.dow === 6) return false;
  if (reader.running || reader.startedDate === clock.date) return false;
  const hasEvent = (await q(`SELECT 1 FROM gap_reversal_events WHERE root = $1 AND trade_date = $2::date LIMIT 1`, [cfg.root, clock.date])).rows.length > 0;
  if (!shouldStartReader({ clock, startedDate: reader.startedDate, hasEvent, shortSession: shortFn(clock.date), sim: simFn() }, cfg)) return false;
  const p = startReader(clock, { readerFn, cfg });
  if (awaitReader) await p; else void p.catch((err) => console.error('[gapReversalOrders] reader step failed:', err.message));
  return true;
}

const BUSY_ROW_SQL = `SELECT 1 FROM active_setups WHERE setup_type = $1 AND trade_date = $2::date AND status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1`;   // idx_as_unique_setup allows ONE ACTIVE row per type per day: check it, never let the INSERT vanish

/** The entry loop. deps are injectable so the order-path harness can run the WHOLE ladder against the scratch schema. A LONG / SHORT event is only handled from its fired_at (09:30:00) on, so the row is
 *  never written (and an order never sent) before the open; every other event is marked at once. */
export async function considerEntries(deps = {}) {
  const cfg = GAP_REVERSAL_ORDERS;
  const {
    q = query, busyFn = isBusyAcrossFamilies,
    earlyCloseFn = (e) => isEarlyCloseEntryBlocked().blocked || isShortSession(e.trade_date), armedFn = () => killSwitch.isArmed(),
    simFn = isSimProfile, offFn = () => !!state.selfPaused,
    rosterFn = isSim1RosterLogOnly, sweepFn = requestImmediateSweep, timelineFn = dropToTimeline, alarmFn = raiseAlarm,
  } = deps;

  const rows = (await q(`
    SELECT id, root, trade_date::text AS trade_date, contract, prior_contract, fired_at::text AS fired_at, expires_at::text AS expires_at, side, reason, rule_fired, why,
           live_price::float AS px_ref, stop_points::float AS stop_dist, price_age_s::float AS price_age_s,
           (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec
    FROM gap_reversal_events
    WHERE trade_date = CURRENT_DATE AND setup_id IS NULL AND link_status IS NULL AND (fired_at <= NOW()::timestamp OR side NOT IN ('LONG', 'SHORT'))
    ORDER BY id
  `)).rows;

  const idOf = async (e, setupType) => (await q(
    `SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`,
    [e.trade_date, e.fired_at, setupType]
  )).rows[0]?.id ?? null;

  for (const e of rows) {
    const mark = (status, setupId = null) => q(
      `UPDATE gap_reversal_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`,
      [e.id, String(status).slice(0, 24), setupId]
    );
    const tradeable = e.side === 'LONG' || e.side === 'SHORT';
    if (!tradeable) {
      if (NON_OK_ALARM[e.side]) await alarmFn(NON_OK_ALARM[e.side], { date: e.trade_date, reason: e.reason, why: String(e.why || '').slice(0, 160) }, false);
      await mark(e.side || 'NONE'); continue;   // FLAT / NO_SESSION are normal; STALE / ERROR are alarmed above; no active_setups row (nothing to size: there is no direction)
    }
    const setupType = SETUP_OF_SIDE[e.side];
    const existing = await idOf(e, setupType);
    if (existing) { await mark('LINKED', existing); state.linked++; continue; }

    const off = offFn(), sim = simFn();
    const needsCtx = !off && cfg.enabled && sim === true && e.age_sec != null && Number(e.age_sec) <= cfg.maxAgeSec;   // the busy reads only matter for an event that could still become an order
    const dir = DIR_OF_SIDE[e.side];
    const ctx = {
      off, sim, armed: armedFn(), earlyClose: needsCtx ? earlyCloseFn(e) : false,
      busyRow: needsCtx ? (await q(BUSY_ROW_SQL, [setupType, e.trade_date])).rows.length > 0 : false,
      busyBroker: needsCtx ? await busyFn(dir, { root: cfg.root, allowSameDirection: !!cfg.allowSameDirectionStack , stackOntoWinners: cfg.stackOntoWinners === true }) : false,   // MAX 1 per root across index seats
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
      console.log(`[gapReversalOrders] ${ins.setupType} ${decision.state} -> ${sid ? `SHADOW setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    const r = await q(linkedInsertSql(ins.sql, ins.params.length), [...ins.params, e.id, 'LINKED']);
    const id = r.rows[0]?.setup_id ?? await idOf(e, ins.setupType);
    if (!id) continue;   // SKIPPED_DUP was written on the event by the statement above
    if (r.rows[0]?.setup_id == null) await mark('LINKED', id);
    state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[gapReversalOrders] ${ins.setupType} setup_id=${id} ref ~${ins.entry} stop ${ins.stop} (${ins.dist} pts from the fill; placeholder target ${ins.t1}) out ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try {
      await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABELS[ins.setupType], resolution: null, historical_win_rate: null });
    } catch { /* display only */ }
  }
}

/** Clock watcher (cv-078): never places an order. Marks a FILLED open row RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT at expires_at (10:00:00 ET) so sweepExits() flattens it (sweepExits also has its own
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
    if (r.rows.length) { state.resolved++; console.log(`[gapReversalOrders] ${row.setup_type} setup_id=${row.id} -> TIME_EXPIRED (clock); requesting immediate sweep`); sweepFn(row.id); }
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 9 * 3600 + 25 * 60 && sec <= 10 * 3600 + 30 * 60;
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await guardOcoBracket();
  await svc.checkGenericResolution(TYPE_LIKE, 'GAP_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'GAP_UNFLATTENED');
  // One seat, one row a day: two ACTIVE rows of the family at once is a double entry (self-pauses).
  const act = (await query(`SELECT id FROM active_setups WHERE setup_type LIKE '${TYPE_LIKE}' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows;
  if (act.length > 1) await raiseAlarm('GAP_DOUBLE_ENTRY', { active_rows: act.length }, true);
  if (reader.lastExit && reader.lastExit !== 'code 0' && !state.problem) state.problem = `reader: ${reader.lastExit}`;
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}

export const reconcileGapReversalOrders = reconcile;   // for the order-path harness (the pausing alarms run against the scratch schema)

// the reader runs in the BACKGROUND (a run takes ~10 s incl. the 09:29:50 wait, its timeout is 90 s): the poll keeps running syncExits so the 10:00:00 exit never waits on python.
async function entriesStep() {
  await maybeStartReader(new Date());
  await considerEntries();
}

export async function runGapReversalOrdersOnce() { return svc.runOnce({ reconcile, syncExits: () => syncExits(), considerEntries: entriesStep }); }
export function startGapReversalOrders() {
  void guardOcoBracket().catch((err) => console.error('[gapReversalOrders] OCO guard failed:', err.message));
  svc.start(runGapReversalOrdersOnce);
  console.log(`[gapReversalOrders] started (poll ${GAP_REVERSAL_ORDERS.pollMs} ms; Sim1 gap reversal, seat ${GAP_REVERSAL_ORDERS.enabled ? 'ON' : 'OFF (rehearsal)'}, scanWhenDisabled=${GAP_REVERSAL_ORDERS.scanWhenDisabled})`);
}
export function stopGapReversalOrders() { svc.stop(); }
export function getGapReversalOrdersStatus() { return svc.status(); }
