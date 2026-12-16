// EXPIRY_WEEK_AM_LONG / EXPIRY_WEEK_AM_MES_LONG / EXPIRY_FRIDAY_SHORT / EXPIRY_FRIDAY_MES_SHORT on Sim1 (2026-12-13, register row 487; user: 'wire it into sierra chart to fire', 'fire in sim1').
// Design: docs/EXPIRY_TRADES_SIM1_DESIGN_20261213.md (section 2b: why every seat ships OFF). FROZEN rules, decided by the paper log's own functions (row 485 arms K1A / K1B):
//   - Mon-Thu of an expiry week: LONG 1 MNQ (NQ seat) / 1 MES (ES seat) at 10:00:00 if the 09:59 close is above the 09:30 open; out 11:30:00.
//   - The expiry Friday: SHORT at 10:00:00 if the 09:59 close is below the 09:30 open; out 16:00:00.
//   - Safety stop = a calibrated distance (0.25 / 0.50 x ADR20, already turned into points by the reader as stop_dist) measured from the ENTRY FILL, never from a bar (protection.js resolveStopPrice).
//   - The rule and the calendar live in scripts/mining/expiry_week_live.py (hr-022: never re-implemented here). This file only starts it (`fire --root NQ|ES --write`, once per ET date and root at 10:00:00)
//     and turns each event row of expiry_week_events into ONE ordinary active_setups row or a GUARD SHADOW twin (never "no row", cv-125 / cv-127). On a non-expiry day the reader writes nothing.
//   - Zero new order-submission code (cv-078): orderSweep.js sends the MARKET entry (EXPIRY_ prefixes are in MARKET_ENTRY_PREFIXES + COLLAR_EXEMPT_PREFIXES), reconciliation / protection.js place the broker STOP
//     from the fill, syncExits() below marks a filled row RESOLVED at expires_at so sweepExits() flattens, resolveSetups.js has a broker-only branch that never walks NQ bars.
//   - SEATS (2026-12-13, the user's pick): the two Friday shorts ON, the two morning longs OFF (paper only). Built with all four enabled:false. With scanWhenDisabled:true the readers still run and events are written; every OK event then becomes a SHADOW twin (SKIPPED_DISABLED), never an order.
//     That is the dress rehearsal. Switching a seat on is the user's call (which seats, inside or outside the Sim1 prop mirror), made only when truly flat.
//   - t1_level has no meaning (no target). resolveDirection() returns null when t1 is NULL and orderSweep would then never place the order, so a far PLACEHOLDER target is written on the correct side, the
//     same way goldMonthOrders.js / IB_LOW_PNR do (entry +/- 1000 points; nothing in the expiry branches ever reads it). It would become a REAL broker target order only if SIERRA_USE_OCO_BRACKET were on,
//     which is why the service self-pauses when that env is set (startup guard below). NOTE: 1000 points is ~1.1 x the NQ ADR20, so for the NQ seats "unreachable" is by convention (no code reads it), not by distance.
import { execFile } from 'child_process';
import path from 'path';
import { promisify } from 'util';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass } from '../config/setupTypes.js';
import { instrumentForSetupType } from '../config/instruments.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { scidContractCode } from './sierraChart/contractSymbol.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { isShortSession } from './marketCalendar.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';
import { etClock, isSimProfile } from './openHalfHourOrders.js';
import { ocoBracketEnvTruthy } from './goldMonthOrders.js';   // one copy of the env predicate (cv-079); same strictness as gold's: anything but off counts

const execFileAsync = promisify(execFile);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.join(__dirname, '..', '..');
const GUARD_SH = path.join(REPO_ROOT, 'scripts', 'msm', 'guard.sh');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'mining', 'expiry_week_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');
const GUARD_FLOOR_MB = '1500';   // guard.sh <MB> is a free-memory FLOOR, not a job cap (cv-136); the reader peaks near 200 MB

export const EXPIRY_WEEK_ORDERS = {
  seats: {
    EXPIRY_WEEK_AM_LONG:     { root: 'NQ', enabled: false, maxStopUsd: null },   // SHIPPED OFF (design 2b). maxStopUsd null = no cap; a number turns on SKIPPED_STOP_CAP (the user's option 4).
    EXPIRY_WEEK_AM_MES_LONG: { root: 'ES', enabled: false, maxStopUsd: null },
    EXPIRY_FRIDAY_SHORT:     { root: 'NQ', enabled: true, maxStopUsd: null },    // ON 2026-12-13 (user: Friday short on, NQ + ES, Sim1 OUTSIDE the prop mirror like gold; decision expiry_sim1_vs_prop_mirror_20261213). The two morning-long seats stay paper only.
    EXPIRY_FRIDAY_MES_SHORT: { root: 'ES', enabled: true, maxStopUsd: null },
  },
  scanWhenDisabled: true,   // the readers keep running while a seat is off, so the events and SHADOW twins are the dress rehearsal
  pollMs: 2000,
  readerStartSec: 10 * 3600,
  readerLastStartSec: 10 * 3600 + 40,
  readerTimeoutMs: 90000,
  maxAgeSec: 60,            // fired_at is 10:00:00 sharp; an event older than this at insert time is SKIPPED_LATE
  allowSameDirectionStack: false,
  immediateSweep: true,
};

// One label per type (t1_label is VARCHAR(100), cv-071; the unit test checks it).
export const T1_LABELS = {
  EXPIRY_WEEK_AM_LONG: 'EXPIRY WEEK AM LONG: confirmed 10:00 entry, out 11:30, stop from the fill (expiryWeekOrders.js)',
  EXPIRY_WEEK_AM_MES_LONG: 'EXPIRY WEEK AM MES LONG: confirmed 10:00 entry, out 11:30, stop from the fill (expiryWeekOrders.js)',
  EXPIRY_FRIDAY_SHORT: 'EXPIRY FRIDAY SHORT: confirmed 10:00 entry, out 16:00, stop from the fill (expiryWeekOrders.js)',
  EXPIRY_FRIDAY_MES_SHORT: 'EXPIRY FRIDAY MES SHORT: confirmed 10:00 entry, out 16:00, stop from the fill (expiryWeekOrders.js)',
};
export const T1_PLACEHOLDER_DIST = 1000;   // points; see the header. Same size as goldMonthOrders.js / ibLowPnrDetector.js.
const TYPE_LIKE = 'EXPIRY\\_%';
const NON_OK_ALARM = { STALE: 'EXP_STALE', NO_SCID: 'EXP_NO_SCID', NO_SESSION: 'EXP_NO_SESSION', ADR_STALE: 'EXP_ADR_STALE' };   // feed or nightly failed on an expiry day (NO_TRIGGER is normal and raises nothing)
const seatOf = (setupType, cfg = EXPIRY_WEEK_ORDERS) => (Object.hasOwn(cfg.seats, setupType) ? cfg.seats[setupType] : null);
const rootsOf = (cfg = EXPIRY_WEEK_ORDERS) => [...new Set(Object.values(cfg.seats).map((s) => s.root))];
const dirOfType = (setupType) => (String(setupType).endsWith('_LONG') ? 1 : String(setupType).endsWith('_SHORT') ? -1 : 0);

/** Pure: is a seat usable now (its own flag). */
export const seatEnabled = (setupType, cfg = EXPIRY_WEEK_ORDERS) => !!seatOf(setupType, cfg)?.enabled;

/** Pure: stop distance in dollars for an event (points x the row's own $/pt from instruments.js, hr-005); null when the event carries no usable distance. */
export function stopUsdOf(e) {
  const pts = e.stop_dist != null ? Number(e.stop_dist) : Math.abs(Number(e.px_ref) - Number(e.stop_px));
  if (!Number.isFinite(pts) || !(pts > 0)) return null;
  return pts * instrumentForSetupType(e.setup_type).dollarsPerPoint;
}

/** Pure: start the reader for `root` now? Once per ET date and root, weekdays only, inside readerStartSec..readerLastStartSec, never on a short session, only when this root has a seat on
 *  (or scanWhenDisabled), on a simulated profile, and with no event row for (root, today) yet. */
export function shouldStartReader({ clock, root, startedDate, hasEvent, shortSession = false, sim = true }, cfg = EXPIRY_WEEK_ORDERS) {
  if (hasEvent || startedDate === clock.date || shortSession || sim !== true) return false;
  if (clock.dow === 0 || clock.dow === 6) return false;
  if (!(cfg.scanWhenDisabled || Object.values(cfg.seats).some((s) => s.root === root && s.enabled))) return false;
  return clock.sec >= cfg.readerStartSec && clock.sec <= cfg.readerLastStartSec;
}

/** Pure: the guard.sh argv. guard.sh starts its job with `setsid`, so Node's execFile timeout would leave python running as an orphan; coreutils `timeout` INSIDE the job kills python
 *  8 s before Node gives up (plus a KILL 5 s later), the same pattern as goldMonthOrders.readerArgs. */
export function readerArgs(root, { timeoutMs = EXPIRY_WEEK_ORDERS.readerTimeoutMs, contract = null } = {}) {
  const innerSec = Math.max(5, Math.floor(timeoutMs / 1000) - 8);
  return [GUARD_FLOOR_MB, 'timeout', '-k', '5', String(innerSec), PYTHON_BIN, '-I', '-W', 'ignore', READER_PY, 'fire', '--root', root, '--write', ...(contract ? ['--contract', contract] : [])];
}

/** One python call through the memory guard; the last stdout line is the event JSON. Throws on a non-zero exit or a timeout. */
async function runReader(root, { timeoutMs = EXPIRY_WEEK_ORDERS.readerTimeoutMs } = {}) {
  // 2026-12-14 (review): pin the reader to the ORDER contract, so on the switch Monday the 10:00 direction is not read off the old contract.
  const { stdout } = await execFileAsync(GUARD_SH, readerArgs(root, { timeoutMs, contract: scidContractCode(root) }), { cwd: REPO_ROOT, timeout: timeoutMs, maxBuffer: 8 * 1024 * 1024 });
  return JSON.parse(String(stdout).trim().split('\n').pop() || '{}');
}

/** Pure: the INSERT for an OK event (null when the geometry is wrong). NO NQ fire tags (those columns stay NULL). The SQL shape must keep `'ACTIVE','ACTIVE'` and `,$5,NULL,` exactly once
 *  each, or guardShadowSql() refuses it (then a skipped event would leave no row). The stop is px_ref -/+ stop_dist; protection.js re-measures the same distance from the FILL. */
export function buildInsert(e, cfg = EXPIRY_WEEK_ORDERS) {
  const setupType = e.setup_type, dir = Number(e.dir), entry = Number(e.px_ref), stop = Number(e.stop_px);
  if (!seatOf(setupType, cfg) || !Object.hasOwn(T1_LABELS, setupType) || dirOfType(setupType) !== dir) return null;
  if (!(dir === 1 || dir === -1) || e.px_ref == null || e.stop_px == null || !(entry > 0) || !(stop > 0)) return null;
  if (dir === 1 ? !(stop < entry) : !(stop > entry)) return null;
  const t1 = entry + dir * T1_PLACEHOLDER_DIST;   // unreachable placeholder on the correct side (long: above, short: below)
  if (!(t1 > 0)) return null;
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, e.expires_at, entry, stop, t1, T1_LABELS[setupType], ...fireTagValues({}), getBetClass(setupType)];
  return { sql, params, setupType, entry, stop, t1 };
}

/** Pure: wrap an INSERT (active row or GUARD twin) and the event link into ONE statement, so the row and its link commit or fail together (a data-modifying CTE is atomic).
 *  Extra params after the insert's own: $n+1 = event id, $n+2 = the link_status on success. If the INSERT hit ON CONFLICT (no row), the event is marked SKIPPED_DUP and setup_id stays NULL. */
export function linkedInsertSql(insertSql, nParams) {
  return `WITH ins AS (${insertSql.trim()})
    UPDATE expiry_week_events SET setup_id = (SELECT id FROM ins), link_status = CASE WHEN EXISTS (SELECT 1 FROM ins) THEN $${nParams + 2}::varchar ELSE 'SKIPPED_DUP' END, linked_at = NOW()::timestamp
    WHERE id = $${nParams + 1} AND link_status IS NULL RETURNING setup_id, link_status`;
}

/** Pure ladder for ONE event. NONE = nothing to trade (state recorded on the event, no row); SKIP = a GUARD SHADOW twin with that state; INSERT = the live row. Order is fixed:
 *  disabled seat (or self-paused), not sim, late, early close, disarmed, stop cap, busy, roster log-only, insert. ctx = { off, sim, armed, earlyClose, busyRow, busyBroker, rosterLogOnly }. */
export function decideEntry(e, ctx, cfg = EXPIRY_WEEK_ORDERS) {
  if (e.state !== 'OK' || !(e.action === 'LONG' || e.action === 'SHORT')) return { action: 'NONE', state: String(e.state ?? 'NONE').slice(0, 24) };
  if (!buildInsert(e, cfg)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  const seat = seatOf(e.setup_type, cfg);
  if (ctx.off || !seat.enabled) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };
  if (e.age_sec == null || !(Number(e.age_sec) <= cfg.maxAgeSec)) return { action: 'SKIP', state: 'SKIPPED_LATE' };
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };
  if (seat.maxStopUsd != null) {
    const usd = stopUsdOf(e);
    if (usd == null || usd > seat.maxStopUsd) return { action: 'SKIP', state: 'SKIPPED_STOP_CAP' };
  }
  if (ctx.busyRow || ctx.busyBroker) return { action: 'SKIP', state: 'SKIPPED_BUSY' };
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };
  return { action: 'INSERT' };
}

const makeReaderState = () => ({ startedDate: null, running: false, lastExit: null, lastState: null, lastLine: null });
const readers = Object.fromEntries(rootsOf().map((r) => [r, makeReaderState()]));
const svcCfg = { get enabled() { return Object.values(EXPIRY_WEEK_ORDERS.seats).some((s) => s.enabled); }, get pollMs() { return EXPIRY_WEEK_ORDERS.pollMs; } };   // status.configuredEnabled = any seat on
const svc = createStrategyService({
  logName: 'expiryWeekOrders',
  cfg: svcCfg,
  pauseKindSql: "kind IN ('EXP_OCO_BRACKET', 'EXP_GENERIC_RESOLUTION', 'EXP_UNFLATTENED', 'EXP_DOUBLE_ENTRY')",   // the reader alarms (EXP_READER, EXP_STALE, EXP_NO_SCID, EXP_NO_SESSION, EXP_ADR_STALE, EXP_EXPIRING_CONTRACT) never pause
  statusExtra: () => ({ readers, seats: Object.fromEntries(Object.entries(EXPIRY_WEEK_ORDERS.seats).map(([k, v]) => [k, { root: v.root, enabled: v.enabled, maxStopUsd: v.maxStopUsd }])), scanWhenDisabled: EXPIRY_WEEK_ORDERS.scanWhenDisabled }),
});
const { state, raiseAlarm } = svc;

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('expiryWeekOrders', setupId, deps); }

/** The startup guard: SIERRA_USE_OCO_BRACKET would turn the placeholder target into a real broker order. Self-pauses (alarm EXP_OCO_BRACKET, pausing). Safe to call every poll. */
export async function guardOcoBracket(env = process.env) {
  if (!ocoBracketEnvTruthy(env)) return false;
  await raiseAlarm('EXP_OCO_BRACKET', { env: 'SIERRA_USE_OCO_BRACKET', why: 'the placeholder target would become a real broker order' }, true);
  return true;
}

/** Start one reader (background). Raises EXP_READER (non-pausing) on a crash, a timeout or an unusable answer; the last event line and exit are kept for the status. readerFn is injectable. */
export async function startReader(clock, root, { readerFn = runReader, cfg = EXPIRY_WEEK_ORDERS } = {}) {
  const rd = readers[root] || (readers[root] = makeReaderState());
  Object.assign(rd, { startedDate: clock.date, running: true, lastExit: null, lastState: null, lastLine: null });
  try {
    const parsed = await readerFn(root, { timeoutMs: cfg.readerTimeoutMs });
    rd.lastExit = 'code 0'; rd.lastState = parsed?.state ?? null; rd.lastLine = JSON.stringify(parsed ?? {}).slice(0, 600);
    if (!parsed?.state || parsed.state === 'TOO_EARLY') await raiseAlarm('EXP_READER', { date: clock.date, root, why: `unusable reader answer: ${rd.lastLine.slice(0, 160)}` }, false);
    else if (parsed.state !== 'NOT_EXPIRY_DAY') console.log(`[expiryWeekOrders] reader (${root}) ${clock.date}: ${parsed.state} ${parsed.action ?? ''} ${parsed.setup_type ?? ''}`);
    return parsed;
  } catch (err) {
    rd.lastExit = `error: ${String(err.message).slice(0, 160)}`;
    await raiseAlarm('EXP_READER', { date: clock.date, root, error: String(err.message).slice(0, 200), stderr: String(err.stderr || '').trim().slice(-200) }, false);
    return null;
  } finally {
    rd.running = false;
  }
}

/** Once per ET date and root (weekdays, 10:00:00-10:00:40 ET): start `fire --root <root> --write` for every root with a seat on, or all roots while scanWhenDisabled. Returns the roots started. */
export async function maybeStartReaders(now = new Date(), { q = query, readerFn = runReader, simFn = isSimProfile, shortFn = isShortSession, cfg = EXPIRY_WEEK_ORDERS, awaitReaders = false } = {}) {
  const clock = etClock(now);
  if (clock.sec < cfg.readerStartSec || clock.sec > cfg.readerLastStartSec || clock.dow === 0 || clock.dow === 6) return [];
  const started = [];
  for (const root of rootsOf(cfg)) {
    const rd = readers[root] || (readers[root] = makeReaderState());
    if (rd.running || rd.startedDate === clock.date) continue;
    const hasEvent = (await q(`SELECT 1 FROM expiry_week_events WHERE root = $1 AND trade_date = $2::date LIMIT 1`, [root, clock.date])).rows.length > 0;
    if (!shouldStartReader({ clock, root, startedDate: rd.startedDate, hasEvent, shortSession: shortFn(clock.date), sim: simFn() }, cfg)) continue;
    started.push(root);
    const p = startReader(clock, root, { readerFn, cfg });
    if (awaitReaders) await p; else void p.catch((err) => console.error('[expiryWeekOrders] reader step failed:', err.message));
  }
  return started;
}

const BUSY_ROW_SQL = `SELECT 1 FROM active_setups WHERE setup_type = $1 AND trade_date = $2::date AND status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1`;   // idx_as_unique_setup allows ONE ACTIVE row per type per day: check it, never let the INSERT vanish

/** The entry loop. deps are injectable so the order-path harness can run the WHOLE ladder against the scratch schema. */
export async function considerEntries(deps = {}) {
  const cfg = EXPIRY_WEEK_ORDERS;
  const {
    q = query, busyFn = isBusyAcrossFamilies,
    earlyCloseFn = (e) => isEarlyCloseEntryBlocked().blocked || isShortSession(e.trade_date), armedFn = () => killSwitch.isArmed(),
    simFn = isSimProfile, offFn = () => !!state.selfPaused,
    rosterFn = isSim1RosterLogOnly, sweepFn = requestImmediateSweep, timelineFn = dropToTimeline, alarmFn = raiseAlarm,
  } = deps;

  const rows = (await q(`
    SELECT id, root, trade_date::text AS trade_date, arm, setup_type, contract, expiring_contract, fired_at::text AS fired_at, expires_at::text AS expires_at,
           state, action, dir, px_ref::float AS px_ref, stop_px::float AS stop_px, stop_dist::float AS stop_dist, why,
           (EXTRACT(EPOCH FROM (NOW()::timestamp - COALESCE(fired_at, detected_at))))::float AS age_sec
    FROM expiry_week_events
    WHERE trade_date = CURRENT_DATE AND setup_id IS NULL AND link_status IS NULL
    ORDER BY id
  `)).rows;

  const idOf = async (e, setupType) => (await q(
    `SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`,
    [e.trade_date, e.fired_at, setupType]
  )).rows[0]?.id ?? null;

  for (const e of rows) {
    const mark = (status, setupId = null) => q(
      `UPDATE expiry_week_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`,
      [e.id, String(status).slice(0, 24), setupId]
    );
    // the charts are not on the next contract yet: only the direction is read from the reader and the stop is measured from the fill, so this never blocks, it only tells the user (non-pausing)
    if (e.expiring_contract === true) await alarmFn('EXP_EXPIRING_CONTRACT', { date: e.trade_date, root: e.root, contract: e.contract, why: 'the reader chose a contract that expires this week (Sierra charts not on the next contract)' }, false);
    const tradeable = e.state === 'OK' && (e.action === 'LONG' || e.action === 'SHORT');
    if (!tradeable) {
      if (NON_OK_ALARM[e.state]) await alarmFn(NON_OK_ALARM[e.state], { date: e.trade_date, root: e.root, why: String(e.why || '').slice(0, 160) }, false);
      await mark(e.state || 'NONE'); continue;   // NO_TRIGGER is normal; STALE / NO_SCID / NO_SESSION / ADR_STALE are alarmed above; no active_setups row
    }
    const existing = e.setup_type ? await idOf(e, e.setup_type) : null;
    if (existing) { await mark('LINKED', existing); state.linked++; continue; }

    const off = offFn(), sim = simFn(), seatOn = seatEnabled(e.setup_type, cfg);
    const needsCtx = !off && seatOn && sim === true && e.age_sec != null && Number(e.age_sec) <= cfg.maxAgeSec;   // the busy reads only matter for an event that could still become an order
    const earlyClose = needsCtx ? earlyCloseFn(e) : false;
    const ctx = {
      off, sim, armed: armedFn(), earlyClose,
      busyRow: needsCtx ? (await q(BUSY_ROW_SQL, [e.setup_type, e.trade_date])).rows.length > 0 : false,
      busyBroker: needsCtx ? await busyFn(e.dir, { root: e.root, allowSameDirection: !!cfg.allowSameDirectionStack }) : false,   // MAX 1 per root across index seats: MNQ and MES never block each other
      rosterLogOnly: needsCtx ? rosterFn(e.setup_type) : false,
    };
    const decision = decideEntry(e, ctx, cfg);
    if (decision.action === 'NONE') { await mark(decision.state); continue; }

    const ins = buildInsert(e, cfg);
    if (decision.action === 'SKIP') {
      const shadowSql = guardShadowSql(ins.sql, decision.state);
      let sid = null;
      if (shadowSql) {
        const r = await q(linkedInsertSql(shadowSql, ins.params.length), [...ins.params, e.id, String(decision.state).slice(0, 24)]);
        sid = r.rows[0]?.setup_id ?? await idOf(e, ins.setupType);
        if (sid && r.rows[0]?.setup_id == null) await mark(decision.state, sid);   // the twin existed already (ON CONFLICT): link it
      } else await mark(decision.state);
      state.skipped++;
      console.log(`[expiryWeekOrders] ${ins.setupType} ${decision.state} -> ${sid ? `SHADOW setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    const r = await q(linkedInsertSql(ins.sql, ins.params.length), [...ins.params, e.id, 'LINKED']);
    const id = r.rows[0]?.setup_id ?? await idOf(e, ins.setupType);
    if (!id) continue;   // SKIPPED_DUP was written on the event by the statement above
    if (r.rows[0]?.setup_id == null) await mark('LINKED', id);
    state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[expiryWeekOrders] ${ins.setupType} setup_id=${id} ref ~${ins.entry} stop ${ins.stop} (placeholder target ${ins.t1}) out ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try {
      await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABELS[ins.setupType], resolution: null, historical_win_rate: null });
    } catch { /* display only */ }
  }
}

/** Clock watcher (cv-078): never places an order. Marks a FILLED open expiry row RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT at expires_at (11:30 / 16:00 ET) so sweepExits() flattens it
 *  (sweepExits also has its own expires_at clause, so the flatten does not depend on this poll). An UNFILLED row is left to resolveSetups' PRIMARY_UNFILLED path. The stop is the broker's resting STOP order.
 *  price_at_resolution stays NULL on purpose: the broker's exit fill is the P&L truth (cv-124) and the DB's NQ bars may be the expiring contract, so none is read here. */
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
    if (r.rows.length) { state.resolved++; console.log(`[expiryWeekOrders] ${row.setup_type} setup_id=${row.id} -> TIME_EXPIRED (clock); requesting immediate sweep`); sweepFn(row.id); }
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 9 * 3600 + 30 * 60 && sec <= 16 * 3600 + 30 * 60;
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await guardOcoBracket();
  await svc.checkGenericResolution(TYPE_LIKE, 'EXP_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'EXP_UNFLATTENED');
  // Double entry PER ROOT: an NQ seat and an ES seat may be open together (they never interfere), so the one-row rule is per seat family, never across all four names.
  for (const root of rootsOf()) {
    const names = Object.entries(EXPIRY_WEEK_ORDERS.seats).filter(([, s]) => s.root === root).map(([k]) => k);
    const act = (await query(`SELECT id FROM active_setups WHERE setup_type = ANY($1) AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`, [names])).rows;
    if (act.length > 1) await raiseAlarm('EXP_DOUBLE_ENTRY', { root, active_rows: act.length }, true);
  }
  const bad = Object.values(readers).find((r) => r.lastExit && r.lastExit !== 'code 0');
  if (bad && !state.problem) state.problem = `reader: ${bad.lastExit}`;
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}

export const reconcileExpiryWeekOrders = reconcile;   // for the order-path harness (the pausing alarms run against the scratch schema)

// the readers run in the BACKGROUND (a run takes ~5 s, its timeout is 90 s): the poll keeps running syncExits so the 11:30 / 16:00 exit never waits on python.
async function entriesStep() {
  await maybeStartReaders(new Date());
  await considerEntries();
}

export async function runExpiryWeekOrdersOnce() { return svc.runOnce({ reconcile, syncExits: () => syncExits(), considerEntries: entriesStep }); }
export function startExpiryWeekOrders() {
  void guardOcoBracket().catch((err) => console.error('[expiryWeekOrders] OCO guard failed:', err.message));
  svc.start(runExpiryWeekOrdersOnce);
  const on = Object.entries(EXPIRY_WEEK_ORDERS.seats).filter(([, s]) => s.enabled).map(([k]) => k);
  console.log(`[expiryWeekOrders] started (poll ${EXPIRY_WEEK_ORDERS.pollMs} ms; Sim1 expiry-week trades, seats on: ${on.length ? on.join(', ') : 'none (shipped off)'}, scanWhenDisabled=${EXPIRY_WEEK_ORDERS.scanWhenDisabled})`);
}
export function stopExpiryWeekOrders() { svc.stop(); }
export function getExpiryWeekOrdersStatus() { return svc.status(); }
