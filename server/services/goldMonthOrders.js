// GOLD_MONTH_LONG / _SHORT on Sim1 (2026-12-13, user: "I wanted to see the trade fire in Sim one, Sierra, like our other live trades").
// Design: docs/GOLD_MONTH_LEVEL_SIM1_DESIGN_20261213.md (read section 11). Register row 392 stage E, FROZEN rule: gold's monthly levels (MP, MR1, MS1, MR2, MS2, PMH, PML), first fresh pit touch
// 08:20-13:30 ET, trade WITH the move into the level, 1 MGC (dollars a point from instruments.js), out 13:29:50 ET, safety stop 0.75 x the 20-day average daily range measured from the fill. One gold row at a time.
//   - The rule lives in scripts/gold_crude/gold_month_live.py (hr-022: never re-implemented here). This file only calls it: `prep` once a day, `scan --write` every 15 s, `ref` for the price check.
//     Events land in gold_month_events (append-only, hr-068); considerEntries() turns each OK event into ONE ordinary active_setups row or a GUARD SHADOW twin (never "no row", cv-125 / cv-127).
//   - Zero new order-submission code (cv-078): orderSweep.js sends the MARKET entry (GOLD_MONTH_ is in MARKET_ENTRY_PREFIXES + COLLAR_EXEMPT_PREFIXES), reconciliation / protection.js place the broker STOP
//     from the fill on the MGC 0.10 tick, syncExits() below marks the row RESOLVED at expires_at so sweepExits() flattens, resolveSetups.js has a gold branch that never walks NQ bars.
//   - SHIPPED OFF: enabled:false. With scanWhenDisabled:true, prep and scan still run and events are written; every OK event then becomes a SHADOW twin (SKIPPED_DISABLED), never an order.
//     That is the dress rehearsal before the switch is flipped (with the user's OK, only when truly flat).
//   - t1_level has no meaning (no target). resolveDirection() returns null when t1 is NULL, and then orderSweep would never place the order, so a far PLACEHOLDER target is written on the correct
//     side, the same way IB_LOW_PNR does (ibLowPnrDetector.js T1_PLACEHOLDER_DIST = 1000): entry +/- 1000 points, ~25% of a ~4,000 gold price, unreachable inside one session and never checked by any
//     gold branch. It would become a REAL broker target order only if SIERRA_USE_OCO_BRACKET were on, which is why the service self-pauses when that env is set (startup guard below).
import { execFile } from 'child_process';
import fs from 'fs';
import path from 'path';
import { promisify } from 'util';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { GOLD_MONTH_PREFIX, getBetClass } from '../config/setupTypes.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { isShortSession } from './marketCalendar.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';
import { etClock, isSimProfile } from './openHalfHourOrders.js';

const execFileAsync = promisify(execFile);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.join(__dirname, '..', '..');
const GUARD_SH = path.join(REPO_ROOT, 'scripts', 'msm', 'guard.sh');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'gold_crude', 'gold_month_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');
const LIVE_DIR = path.join(REPO_ROOT, 'scratch', 'gold_crude', 'live');
const GUARD_FLOOR_MB = '1500';   // guard.sh <MB> is a free-memory FLOOR, not a job cap (cv-136); prep peaks near 1.9 GB

export const GOLD_MONTH_ORDERS = {
  enabled: false,            // PAPER 2026-12-15 (user: 'leave delayed feed setups on paper'): Sierra refuses COMEX orders without real-time COMEX data (12-15 stuck MGC short). Was ON 12-14. Flip to true once COMEX is real-time.
  scanWhenDisabled: true,    // prep + scan keep running while off, so the events and SHADOW twins are the dress rehearsal
  pollMs: 5000,
  prepAtSec: 7 * 3600 + 30 * 60,
  prepTimeoutMs: 180000,
  scanStartSec: 8 * 3600 + 21 * 60 + 5,   // the first possible touch minute is 08:20; it is known 60 s later (cv-118)
  scanEndSec: 13 * 3600 + 28 * 60,
  scanEveryMs: 15000,
  scanTimeoutMs: 45000,
  maxAgeSec: 90,
  noEntryBeforeExpirySec: 120,   // checked again at INSERT time (review F6): the reader's TOO_LATE is measured at the touch, and the insert can come up to maxAgeSec later
  maxPriceGapFrac: 0.5,
  refMaxAgeSec: 120,
  prepRetryMs: 5 * 60 * 1000,   // a failed prep is retried at most this often
  immediateSweep: true,
};

export const T1_LABEL = 'GOLD MONTH LEVEL: with the move, out 13:29:50 ET, safety stop 0.75 x 20-day range';
export const T1_PLACEHOLDER_DIST = 1000;   // points; see the header. Same size as ibLowPnrDetector.js T1_PLACEHOLDER_DIST.
const TYPE_LIKE = 'GOLD\\_MONTH\\_%';
const BUSY_GOLD_SQL = `SELECT 1 FROM active_setups WHERE setup_type LIKE '${TYPE_LIKE}' AND status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1`;   // ANY open gold row, either side: one gold row at a time
export const setupTypeOf = (dir) => `${GOLD_MONTH_PREFIX}${Number(dir) === 1 ? 'LONG' : 'SHORT'}`;

/** Pure: is SIERRA_USE_OCO_BRACKET set to anything but off? Stricter than orderSweep (which tests === 'true'), on purpose: a placeholder target must never become a real order. */
export function ocoBracketEnvTruthy(env = process.env) {
  const v = String(env.SIERRA_USE_OCO_BRACKET ?? '').trim().toLowerCase();
  return v !== '' && v !== '0' && v !== 'false' && v !== 'no' && v !== 'off';
}

/** Pure: the INSERT for an OK event (null when the geometry is wrong). NO NQ fire tags (those columns stay NULL; the gold context lives in the event ctx). The SQL shape must keep
 *  `'ACTIVE','ACTIVE'` and `,$5,NULL,` exactly once each, or guardShadowSql() refuses it (then a skipped event would leave no row). */
export function buildInsert(e) {
  const dir = Number(e.dir), entry = Number(e.px_ref), stop = Number(e.stop_px);
  if (!(dir === 1 || dir === -1) || e.px_ref == null || e.stop_px == null || !(entry > 0) || !(stop > 0)) return null;
  if (dir === 1 ? !(stop < entry) : !(stop > entry)) return null;
  const t1 = entry + dir * T1_PLACEHOLDER_DIST;   // unreachable placeholder on the correct side (long: above, short: below)
  if (!(t1 > 0)) return null;
  const setupType = setupTypeOf(dir);
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, e.expires_at, entry, stop, t1, T1_LABEL, ...fireTagValues({}), getBetClass(setupType)];
  return { sql, params, setupType, entry, stop, t1 };
}

/** Pure: true = REFUSE. No live GC price, a stale one, or one that has moved more than maxPriceGapFrac of the planned risk away from the signal price. */
export function priceMismatch(e, ref, cfg = GOLD_MONTH_ORDERS) {
  if (!ref || !Number.isFinite(Number(ref.close)) || ref.age_sec == null || !(Number(ref.age_sec) <= cfg.refMaxAgeSec)) return true;
  return Math.abs(Number(e.px_ref) - Number(ref.close)) > cfg.maxPriceGapFrac * Math.abs(Number(e.px_ref) - Number(e.stop_px));
}

/** Pure ladder for ONE event. NONE = nothing to trade (state recorded on the event, no row); SKIP = a GUARD SHADOW twin with that state; INSERT = the live row. Order is fixed:
 *  disabled, not sim, late, early close, disarmed, price check, busy, roster log-only, insert. */
export function decideEntry(e, ctx, cfg = GOLD_MONTH_ORDERS) {
  if (e.state !== 'OK' || !(e.action === 'LONG' || e.action === 'SHORT')) return { action: 'NONE', state: String(e.state ?? 'NONE').slice(0, 24) };
  if (!buildInsert(e)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  if (ctx.off) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };
  if (e.age_sec == null || !(Number(e.age_sec) <= cfg.maxAgeSec)) return { action: 'SKIP', state: 'SKIPPED_LATE' };
  if (e.to_expiry_sec != null && !(Number(e.to_expiry_sec) >= cfg.noEntryBeforeExpirySec)) return { action: 'SKIP', state: 'SKIPPED_LATE' };
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };
  if (priceMismatch(e, ctx.ref, cfg)) return { action: 'SKIP', state: 'SKIPPED_PRICE_CHECK' };
  if (ctx.busyRow || ctx.busyBroker) return { action: 'SKIP', state: 'SKIPPED_BUSY' };
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };
  return { action: 'INSERT' };
}

const scanState = { lastScanAt: 0, running: false, lastDate: null, lastStatus: null, lastError: null, lastIssue: null, lastEvents: 0 };
const prepState = { date: null, done: false, running: false, lastAttemptAt: 0, lastError: null, lastContract: null, lastStopPts: null };
const svc = createStrategyService({
  logName: 'goldMonthOrders',
  cfg: GOLD_MONTH_ORDERS,
  pauseKindSql: "kind IN ('GOLD_OCO_BRACKET', 'GOLD_GENERIC_RESOLUTION', 'GOLD_UNFLATTENED', 'GOLD_DOUBLE_ENTRY')",   // the reader alarms (GOLD_PREP, GOLD_READER_STALE, GOLD_NO_SCID, GOLD_NO_PREP, GOLD_SCAN) never pause
  statusExtra: () => ({ scan: scanState, prep: prepState }),
});
const { state, raiseAlarm } = svc;

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('goldMonthOrders', setupId, deps); }

/** Pure: the guard.sh argv. guard.sh starts its job with `setsid`, so Node's execFile timeout (SIGTERM to guard.sh) would leave the python job running as an orphan;
 *  coreutils `timeout` INSIDE the job kills python itself 8 s before Node gives up (plus a KILL 5 s later), so a slow scan never piles up (audit 2026-12-13, builder's open item 2). */
export function readerArgs(stage, dateStr, { write = false, timeoutMs = 45000 } = {}) {
  const innerSec = Math.max(5, Math.floor(timeoutMs / 1000) - 8);
  return [GUARD_FLOOR_MB, 'timeout', '-k', '5', String(innerSec), PYTHON_BIN, '-I', '-W', 'ignore', READER_PY, stage, '--date', dateStr, ...(write ? ['--write'] : [])];
}

/** One python call through the memory guard; the last stdout line is the JSON answer. Throws on a non-zero exit or a timeout. */
async function runReader(stage, dateStr, { write = false, timeoutMs = 45000 } = {}) {
  const args = readerArgs(stage, dateStr, { write, timeoutMs });
  const { stdout } = await execFileAsync(GUARD_SH, args, { cwd: REPO_ROOT, timeout: timeoutMs, maxBuffer: 8 * 1024 * 1024 });
  return JSON.parse(String(stdout).trim().split('\n').pop() || '{}');
}

async function fetchGoldRef(dateStr, deps = {}) {
  try {
    const parsed = await (deps.readerFn || runReader)('ref', dateStr, { timeoutMs: 20000 });
    return parsed?.ok ? parsed : null;
  } catch { return null; }
}

/** The startup guard: SIERRA_USE_OCO_BRACKET would turn the placeholder target into a real broker order. Self-pauses (alarm GOLD_OCO_BRACKET, pausing). Safe to call every poll. */
export async function guardOcoBracket(env = process.env) {
  if (!ocoBracketEnvTruthy(env)) return false;
  await raiseAlarm('GOLD_OCO_BRACKET', { env: 'SIERRA_USE_OCO_BRACKET', why: 'the placeholder target would become a real broker order' }, true);
  return true;
}

const todayLivePrepExists = (dateStr) => { try { return fs.existsSync(path.join(LIVE_DIR, `${dateStr}.json`)); } catch { return false; } };

/** Prep once per ET date at the first poll at or after prepAtSec (or when a scan said NO_PREP, force); a failure is retried at most every prepRetryMs and raises GOLD_PREP (non-pausing). */
export async function maybePrep(now = new Date(), { force = false, readerFn = runReader, existsFn = todayLivePrepExists, cfg = GOLD_MONTH_ORDERS } = {}) {
  const clock = etClock(now);
  if (clock.dow === 0 || clock.dow === 6) return 'WEEKEND';
  if (!(cfg.enabled || cfg.scanWhenDisabled)) return 'OFF';
  if (clock.sec > cfg.scanEndSec || (!force && clock.sec < cfg.prepAtSec)) return 'OUT_OF_WINDOW';
  if (isShortSession(clock.date)) return 'SHORT_SESSION';   // gold does not trade early-close days (design section 11)
  if (prepState.date !== clock.date) Object.assign(prepState, { date: clock.date, done: false, lastAttemptAt: 0, lastError: null });
  if (prepState.running) return 'RUNNING';
  if (prepState.done && !force) return 'DONE';
  if (!force && existsFn(clock.date)) { prepState.done = true; return 'DONE_EXISTING'; }
  if (Date.now() - prepState.lastAttemptAt < cfg.prepRetryMs) return 'WAIT_RETRY';
  prepState.running = true; prepState.lastAttemptAt = Date.now();
  try {
    const out = await readerFn('prep', clock.date, { timeoutMs: cfg.prepTimeoutMs });
    if (!out || out.error || !out.contract) throw new Error(`prep returned ${JSON.stringify(out).slice(0, 160)}`);
    prepState.done = true; prepState.lastError = null; prepState.lastContract = out.contract; prepState.lastStopPts = out.stop_pts ?? null;
    console.log(`[goldMonthOrders] ${clock.date} prep ok: ${out.contract}, levels ${out.levels ? Object.keys(out.levels).length : 0}, stop_pts ${out.stop_pts ?? 'n/a'}`);
    return 'PREPPED';
  } catch (err) {
    prepState.lastError = String(err.message).slice(0, 200);
    await raiseAlarm('GOLD_PREP', { date: clock.date, error: prepState.lastError }, false);
    return 'FAILED';
  } finally {
    prepState.running = false;
  }
}

/** Scan today's closed minutes (events are written by the reader with --write). NO_PREP triggers a forced prep; stale / missing data raises a non-pausing GOLD_ alarm and shows in status. */
export async function maybeScan(now = new Date(), { readerFn = runReader, cfg = GOLD_MONTH_ORDERS, prepFn = maybePrep } = {}) {
  const clock = etClock(now);
  if (clock.dow === 0 || clock.dow === 6) return 'WEEKEND';
  if (!(cfg.enabled || cfg.scanWhenDisabled)) return 'OFF';
  if (clock.sec < cfg.scanStartSec || clock.sec > cfg.scanEndSec) return 'OUT_OF_WINDOW';
  if (isShortSession(clock.date) || isEarlyCloseEntryBlocked(now).blocked) return 'SHORT_SESSION';
  if (scanState.running || prepState.running || (Date.now() - scanState.lastScanAt) < cfg.scanEveryMs) return 'BUSY';
  scanState.running = true; scanState.lastScanAt = Date.now();
  try {
    const parsed = await readerFn('scan', clock.date, { write: true, timeoutMs: cfg.scanTimeoutMs });
    scanState.lastDate = clock.date; scanState.lastError = null;
    const st = parsed?.state ?? (parsed?.ok === false ? 'ERROR' : 'UNKNOWN');
    scanState.lastStatus = st; scanState.lastEvents = Array.isArray(parsed?.events) ? parsed.events.length : 0;
    if (st === 'NO_PREP') { scanState.lastIssue = 'NO_PREP'; await raiseAlarm('GOLD_NO_PREP', { date: clock.date }, false); await prepFn(now, { force: true }); }
    else if (st === 'NO_SCID' || st === 'READER_STALE') { scanState.lastIssue = st; await raiseAlarm(`GOLD_${st}`, { date: clock.date, why: String(parsed.why || '').replace(/[0-9.]+ s old/, 'N s old').slice(0, 120) }, false); }
    else if (parsed?.ok === false) { scanState.lastIssue = String(st); await raiseAlarm('GOLD_SCAN', { date: clock.date, state: st, why: String(parsed.why || '').slice(0, 120) }, false); }
    else scanState.lastIssue = null;
    return st;
  } catch (err) {
    scanState.lastError = String(err.message).slice(0, 200); scanState.lastIssue = 'SCAN_ERROR';
    await raiseAlarm('GOLD_SCAN', { date: clock.date, error: scanState.lastError }, false);
    return 'ERROR';
  } finally {
    scanState.running = false;
  }
}

export async function considerEntries(deps = {}) {
  const cfg = GOLD_MONTH_ORDERS;
  const {
    q = query, refFn = fetchGoldRef, busyFn = isBusyAcrossFamilies,
    earlyCloseFn = (e) => isEarlyCloseEntryBlocked().blocked || isShortSession(e.trade_date), armedFn = () => killSwitch.isArmed(),
    simFn = isSimProfile, offFn = () => !!state.selfPaused || !cfg.enabled,
    rosterFn = isSim1RosterLogOnly, sweepFn = requestImmediateSweep, timelineFn = dropToTimeline,
  } = deps;

  const rows = (await q(`
    SELECT id, root, trade_date::text AS trade_date, contract, level_name, fired_at::text AS fired_at, expires_at::text AS expires_at,
           state, action, dir, px_ref::float AS px_ref, stop_px::float AS stop_px,
           (EXTRACT(EPOCH FROM (NOW()::timestamp - COALESCE(fired_at, detected_at))))::float AS age_sec,
           (EXTRACT(EPOCH FROM (expires_at - NOW()::timestamp)))::float AS to_expiry_sec,
           (trade_date < CURRENT_DATE - 1) AS is_old
    FROM gold_month_events
    WHERE setup_id IS NULL AND link_status IS NULL
    ORDER BY id
  `)).rows;

  const idOf = async (e, setupType) => (await q(
    `SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`,
    [e.trade_date, e.fired_at, setupType]
  )).rows[0]?.id ?? null;

  for (const e of rows) {
    const mark = (status, setupId = null) => q(
      `UPDATE gold_month_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`,
      [e.id, String(status).slice(0, 24), setupId]
    );
    if (e.is_old) { await mark('SKIPPED_LATE'); continue; }
    const tradeable = e.state === 'OK' && (e.action === 'LONG' || e.action === 'SHORT');
    if (!tradeable) { await mark(e.state || 'NONE'); continue; }   // NOT_FRESH / TOO_LATE / NO_STOP: logged on the event, no row
    const setupType = setupTypeOf(e.dir);
    const existing = await idOf(e, setupType);
    if (existing) { await mark('LINKED', existing); state.linked++; continue; }

    const off = offFn(), sim = simFn(), fresh = e.age_sec != null && Number(e.age_sec) <= cfg.maxAgeSec;
    const needsCtx = !off && sim === true && fresh;   // the python price check and the busy reads only matter for an event that could still become an order
    const earlyClose = needsCtx ? earlyCloseFn(e) : false;
    const ctx = {
      off, sim, armed: armedFn(), earlyClose,
      ref: needsCtx && !earlyClose ? await refFn(e.trade_date) : null,
      busyRow: needsCtx ? (await q(BUSY_GOLD_SQL)).rows.length > 0 : false,                 // the unique index idx_as_unique_setup allows ONE ACTIVE row per type per day; check it, never let the INSERT vanish
      busyBroker: needsCtx ? await busyFn(e.dir, { root: 'MGC' }) : false,                   // an opposite-side gold row or a gold broker position
      rosterLogOnly: needsCtx ? rosterFn(setupType) : false,
    };
    const decision = decideEntry(e, ctx);
    if (decision.action === 'NONE') { await mark(decision.state); continue; }

    const ins = buildInsert(e);
    if (decision.action === 'SKIP') {
      const shadowSql = guardShadowSql(ins.sql, decision.state);
      let sid = null;
      if (shadowSql) { const sIns = await q(shadowSql, ins.params); sid = sIns.rows[0]?.id ?? await idOf(e, ins.setupType); }
      await mark(decision.state, sid); state.skipped++;
      console.log(`[goldMonthOrders] ${ins.setupType} ${e.level_name} ${decision.state} -> ${sid ? `SHADOW setup_id=${sid}` : 'no row'} (event #${e.id})`);
      continue;
    }
    const r = await q(ins.sql, ins.params);
    const id = r.rows[0]?.id ?? await idOf(e, ins.setupType);
    if (!id) { await mark('SKIPPED_DUP'); continue; }
    await mark('LINKED', id); state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[goldMonthOrders] ${ins.setupType} ${e.level_name} setup_id=${id} entry ~${ins.entry} stop ${ins.stop} (placeholder target ${ins.t1}) out ${e.expires_at} (event #${e.id})`);
    try {
      await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABEL, resolution: null, historical_win_rate: null });
    } catch { /* display only */ }
  }
}

/** 13:29:50 ET clock watcher (cv-078): never places an order. Marks a FILLED open gold row RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT so sweepExits() flattens it (sweepExits also has its own
 *  expires_at clause, so the flatten does not depend on this poll). An UNFILLED row is left to resolveSetups' PRIMARY_UNFILLED path. The stop is the broker's resting STOP order. */
export async function syncExits(deps = {}) {
  const { q = query, refFn = fetchGoldRef, sweepFn = requestImmediateSweep } = deps;
  const open = (await q(`
    SELECT a.id, a.setup_type, a.trade_date::text AS trade_date, (NOW()::timestamp >= a.expires_at) AS is_expired
    FROM active_setups a
    WHERE a.setup_type LIKE '${TYPE_LIKE}' AND a.status = 'ACTIVE' AND a.origin_status = 'ACTIVE' AND a.expires_at IS NOT NULL
      AND EXISTS (SELECT 1 FROM order_placements o WHERE o.setup_id = a.id AND o.purpose = 'ENTRY' AND COALESCE(o.filled_quantity, 0) > 0)
  `)).rows.filter((r) => r.is_expired);
  if (!open.length) return;
  // Resolve FIRST, then sweep, and only then read the GC price for the record (review F3, 2026-12-13): the python `ref` takes ~4 s (20 s at its timeout) and must never delay the flatten.
  const resolved = [];
  for (const row of open) {
    const r = await q(
      `UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT', actual_outcome = 'TIME_EXPIRED', resolved_at = NOW()::timestamp, updated_at = NOW() WHERE id = $1 AND status = 'ACTIVE' RETURNING id`,
      [row.id]
    );
    if (r.rows.length) { state.resolved++; resolved.push(row); console.log(`[goldMonthOrders] ${row.setup_type} setup_id=${row.id} -> TIME_EXPIRED (clock); requesting immediate sweep`); sweepFn(row.id); }
  }
  if (!resolved.length) return;
  const ref = await refFn(resolved[0].trade_date);   // the exit record only; may be null (stale feed): the broker's own exit fill is the P&L
  const px = ref && Number.isFinite(Number(ref.close)) ? Number(ref.close) : null;
  if (px == null) return;
  for (const row of resolved) {
    await q(`UPDATE active_setups SET price_at_resolution = $2 WHERE id = $1 AND price_at_resolution IS NULL`, [row.id, px]);
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 7 * 3600 && sec <= 14 * 3600;
  if (!near && (tick++ % 12) !== 0) return;
  state.problem = null;
  await guardOcoBracket();
  await svc.checkGenericResolution(TYPE_LIKE, 'GOLD_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'GOLD_UNFLATTENED');
  await svc.checkDoubleEntry(TYPE_LIKE, 'GOLD_DOUBLE_ENTRY');
  if (scanState.lastIssue && !state.problem) state.problem = `reader: ${scanState.lastIssue}`;
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}

// prep and scan run in the BACKGROUND (a scan may take 45 s, a prep 3 min): the poll must keep running syncExits so the 13:29:50 exit never waits on python.
async function entriesStep() {
  const now = new Date();
  void maybePrep(now).then(() => maybeScan(now)).catch((err) => console.error('[goldMonthOrders] reader step failed:', err.message));
  await considerEntries();
}

export async function runGoldMonthOrdersOnce() { return svc.runOnce({ reconcile, syncExits: () => syncExits(), considerEntries: entriesStep }); }
export function startGoldMonthOrders() {
  void guardOcoBracket().catch((err) => console.error('[goldMonthOrders] OCO guard failed:', err.message));
  svc.start(runGoldMonthOrdersOnce);
  console.log(`[goldMonthOrders] started (poll ${GOLD_MONTH_ORDERS.pollMs} ms; Sim1 gold month-level rule, MGC; enabled=${GOLD_MONTH_ORDERS.enabled}, scanWhenDisabled=${GOLD_MONTH_ORDERS.scanWhenDisabled})`);
}
export function stopGoldMonthOrders() { svc.stop(); }
export function getGoldMonthOrdersStatus() { return svc.status(); }
