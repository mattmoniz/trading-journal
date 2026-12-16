// GOLD_AUCTION_SHORT on Sim1 (2026-12-14, register rows 514 / 536; user: "Of course wire it in. There is alot more money going into gold the past few years").
// Design: docs/GOLD_AUCTION_SIM1_DESIGN_20261214.md. The five minutes before the London morning gold auction, 1 MGC, the rule frozen in rows 514 / 536 (nothing re-tuned):
//   - SHORT at 10:25:00 Europe/London, buy back by 10:29:55 London, hard stop GOLD_AUCTION_STOP_MULT x ADR20 from the FILL. Every gold session, no price condition. The LONDON clock is the rule: 10:25 London
//     is 05:25 ET for most of the year and 06:25 ET in the weeks the US and UK change clocks on different dates, so nothing here is a fixed New York time (server/lib/londonClock.js, Intl zones).
//   - The rule is NEVER re-implemented here (hr-022): scripts/gold_crude/gold_auction_live.py `fire --write` writes ONE gold_auction_events row per day (FIRE / STALE / NO_SESSION / ERROR). This file starts it
//     (10:24:40-10:24:55 London, once per London date) and turns each event into ONE ordinary active_setups row or a GUARD SHADOW twin (never "no row", cv-125 / cv-127).
//   - Zero new order-submission code (cv-078): orderSweep.js sends the MARKET entry (GOLD_AUCTION_ is in MARKET_ENTRY_PREFIXES + COLLAR_EXEMPT_PREFIXES; the MGC symbol comes from the reader's own file
//     scratch/gold_crude/live_auction/<date>.json, never from the month seat's 07:30 ET prep file), protection.js rests the STOP at the FILL + the stored distance, syncExits() marks a filled row RESOLVED at
//     expires_at (10:29:55 London) and sweepExits() flattens. P&L is the broker's (brokerPnlWriter, cv-069 / cv-124).
//   - ENTRY AGE CAP (design section 4): the edge is the five minutes, so an event older than GOLD_AUCTION_ENTRY_MAX_AGE_SEC at insert is SKIPPED_LATE and the sweep refuses to (re)try the entry past it.
//   - t1_level has no meaning (no target); a far PLACEHOLDER on the correct side (below, a short) is written as the gold month seat does. It would become a REAL broker order only if SIERRA_USE_OCO_BRACKET
//     were on, so the service self-pauses when that env is set.
//   - Busy family MGC: the gold month seat trades 08:20-13:30 ET so the two never overlap; the busy check still runs (any open MGC row or position, either side).
//   - ON (enabled:true, the user's word 2026-12-14). Switch off with GOLD_AUCTION_ORDERS_ENABLED=false in the environment (read at server start) or enabled:false below; with scanWhenDisabled the reader still runs
//     and every FIRE event becomes a SKIPPED_DISABLED SHADOW twin (the rehearsal).
//   - Early close: NYSE half days and holidays are gold sessions (the research sample includes them) and 05:25 ET is hours before any cutoff, so only the clock-based isEarlyCloseEntryBlocked() applies,
//     never isShortSession() (the gold month seat skips short days; this seat does not).
import { execFile } from 'child_process';
import path from 'path';
import { promisify } from 'util';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, GOLD_AUCTION_ENTRY_MAX_AGE_SEC, GOLD_AUCTION_STOP_MULT } from '../config/setupTypes.js';
import { tickFor } from '../config/instruments.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { toTickPrice } from './sierraChart/priceMultiplier.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';
import { isSimProfile } from './openHalfHourOrders.js';
import { ocoBracketEnvTruthy } from './goldMonthOrders.js';   // one copy of the env predicate (cv-079)
import { hmsToSec, londonClock, londonSecToEtNaive } from '../lib/londonClock.js';

const execFileAsync = promisify(execFile);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.join(__dirname, '..', '..');
const GUARD_SH = path.join(REPO_ROOT, 'scripts', 'msm', 'guard.sh');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'gold_crude', 'gold_auction_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');
const GUARD_FLOOR_MB = '1500';   // guard.sh <MB> is a free-memory FLOOR, not a job cap (cv-136)

export const GOLD_AUCTION_ORDERS = {
  enabled: String(process.env.GOLD_AUCTION_ORDERS_ENABLED ?? 'false').toLowerCase() === 'true',   // PAPER 2026-12-15 (user: 'leave delayed feed setups on paper'; 12-15 stuck MGC short, COMEX orders refused without real-time COMEX data). Env GOLD_AUCTION_ORDERS_ENABLED=true turns it back on at a server start
  scanWhenDisabled: true,   // the reader keeps running while the seat is off, so the events and SHADOW twins are the dress rehearsal
  root: 'MGC',              // the busy family and the instrument
  eventRoot: 'GC',          // gold_auction_events.root
  pollMs: 2000,
  // London wall clock (Europe/London seconds after midnight): the rule's own times. fireSec = the entry, exitSec = the flatten (design section 1).
  readerStartSec: hmsToSec(10, 24, 40),
  readerLastStartSec: hmsToSec(10, 24, 55),   // a start later than this cannot decide inside the reader's 10:24:58 limit
  fireSec: hmsToSec(10, 25, 0),
  exitSec: hmsToSec(10, 29, 55),
  readerTimeoutMs: 60000,
  maxAgeSec: GOLD_AUCTION_ENTRY_MAX_AGE_SEC,   // one copy (setupTypes.js); fired_at is 10:25:00 London sharp; an event older than this at insert time is SKIPPED_LATE
  stopMult: GOLD_AUCTION_STOP_MULT,            // one copy (setupTypes.js); the reader carries the same number (its selftest compares the two files)
  immediateSweep: true,
};

export const T1_LABEL = 'GOLD AUCTION SHORT: 10:25 London, out 10:29:55 London, stop from the fill (goldAuction)';
export const T1_PLACEHOLDER_DIST = 1000;   // points; same convention as the gold month seat / expiry / noise band (nothing reads it; the correct side is what resolveDirection needs)
export const SETUP_TYPE = 'GOLD_AUCTION_SHORT';
const TYPE_LIKE = 'GOLD\\_AUCTION\\_%';
const DIR = -1;   // a short
const NON_OK_ALARM = { STALE: 'AUCTION_STALE', ERROR: 'AUCTION_ERROR' };   // a failed read; NO_SESSION is normal and raises nothing (amt_tell_alarms.kind is varchar(30))

/** Pure: the two London wall-clock times of the session as naive ET timestamps (what the reader must have written). 05:25:00 / 05:29:55 normally, 06:25:00 / 06:29:55 in a US-summer / UK-winter week. */
export function expectedTimes(tradeDate, cfg = GOLD_AUCTION_ORDERS) {
  return { firedAt: londonSecToEtNaive(tradeDate, cfg.fireSec), expiresAt: londonSecToEtNaive(tradeDate, cfg.exitSec) };
}

/** Pure: stop distance in points from the event, on the MGC tick (never below one tick). null when the event carries no usable distance (fail closed). */
export function stopDistanceOf(stopPoints, tick = tickFor('MGC')) {
  const a = stopPoints == null || stopPoints === '' ? NaN : Number(stopPoints);
  if (!Number.isFinite(a) || !(a > 0)) return null;
  const d = toTickPrice(a, tick);
  return Number.isFinite(d) && d >= tick ? d : tick;
}

/** Pure: does the event's stop distance equal stopMult x its own ADR20 on the tick (within one tick)? The reader and this service hold the multiplier separately, so a drift between them is refused. */
export function stopMatchesMultiplier(e, cfg = GOLD_AUCTION_ORDERS, tick = tickFor('MGC')) {
  const adr = Number(e.adr20), dist = stopDistanceOf(e.stop_dist, tick);
  if (!(Number.isFinite(adr) && adr > 0) || dist == null) return false;
  return Math.abs(dist - toTickPrice(cfg.stopMult * adr, tick)) <= tick + 1e-9;
}

/** Pure: start the reader now? Once per London date, London weekdays, inside readerStartSec..readerLastStartSec (London clock), on a simulated profile, only while the seat is on or scanWhenDisabled,
 *  and with no event row for today yet. clock = londonClock(). */
export function shouldStartReader({ clock, startedDate, hasEvent, sim = true }, cfg = GOLD_AUCTION_ORDERS) {
  if (hasEvent || startedDate === clock.date || sim !== true) return false;
  if (clock.dow === 0 || clock.dow === 6) return false;
  if (!(cfg.enabled || cfg.scanWhenDisabled)) return false;
  return clock.sec >= cfg.readerStartSec && clock.sec <= cfg.readerLastStartSec;
}

/** Pure: the guard.sh argv. guard.sh starts its job with `setsid`, so Node's execFile timeout would leave python running as an orphan; coreutils `timeout` INSIDE the job kills python 8 s before Node gives up
 *  (plus a KILL 5 s later), the same pattern as the other seats. */
export function readerArgs({ timeoutMs = GOLD_AUCTION_ORDERS.readerTimeoutMs } = {}) {
  const innerSec = Math.max(5, Math.floor(timeoutMs / 1000) - 8);
  return [GUARD_FLOOR_MB, 'timeout', '-k', '5', String(innerSec), PYTHON_BIN, '-I', '-W', 'ignore', READER_PY, 'fire', '--write'];
}

/** One python call through the memory guard; the last stdout line is the event JSON. Throws on a non-zero exit or a timeout. */
async function runReader({ timeoutMs = GOLD_AUCTION_ORDERS.readerTimeoutMs } = {}) {
  const { stdout } = await execFileAsync(GUARD_SH, readerArgs({ timeoutMs }), { cwd: REPO_ROOT, timeout: timeoutMs, maxBuffer: 8 * 1024 * 1024 });
  return JSON.parse(String(stdout).trim().split('\n').pop() || '{}');
}

/** Pure: the INSERT for a FIRE event (null when the geometry is wrong). e = { trade_date, fired_at, expires_at, side, px_ref, stop_dist }. NO NQ fire tags. The SQL shape must keep
 *  `'ACTIVE','ACTIVE'` and `,$5,NULL,` exactly once each, or guardShadowSql() refuses it. stop_level = px_ref + stop_dist (a short); protection.js keeps that distance and re-measures it from the FILL. */
export function buildInsert(e) {
  const entry = Number(e.px_ref), dist = stopDistanceOf(e.stop_dist);
  if (e.side !== 'SHORT' || e.px_ref == null || !(entry > 0) || dist == null) return null;
  const stop = entry - DIR * dist;
  if (!(stop > entry)) return null;
  const t1 = entry + DIR * T1_PLACEHOLDER_DIST;
  if (!(t1 > 0)) return null;
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, SETUP_TYPE, e.fired_at, e.expires_at, entry, stop, t1, T1_LABEL, ...fireTagValues({}), getBetClass(SETUP_TYPE)];
  return { sql, params, setupType: SETUP_TYPE, entry, stop, t1, dist };
}

/** Pure: wrap an INSERT (active row or GUARD twin) and the event link into ONE statement (a data-modifying CTE is atomic). Extra params after the insert's own: $n+1 = event id, $n+2 = the link_status on success. */
export function linkedInsertSql(insertSql, nParams) {
  return `WITH ins AS (${insertSql.trim()})
    UPDATE gold_auction_events SET setup_id = (SELECT id FROM ins), link_status = CASE WHEN EXISTS (SELECT 1 FROM ins) THEN $${nParams + 2}::varchar ELSE 'SKIPPED_DUP' END, linked_at = NOW()::timestamp
    WHERE id = $${nParams + 1} AND link_status IS NULL RETURNING setup_id, link_status`;
}

/** Pure ladder for ONE event (the order is fixed; hr-064). NONE = nothing to trade (state on the event, no row); SKIP = a GUARD SHADOW twin with that state; INSERT = the live row.
 *  Not a SHORT FIRE, a bad geometry or a stop that is not stopMult x its ADR20 (NONE) -> disabled or self-paused -> not sim -> late (> maxAgeSec) -> the event's times are not the London times (a drift
 *  between the reader's zoneinfo and this file's Intl) -> early close -> disarmed -> busy -> roster log-only -> INSERT. ctx = { off, sim, armed, earlyClose, busyRow, busyBroker, rosterLogOnly }. */
export function decideEntry(e, ctx, cfg = GOLD_AUCTION_ORDERS) {
  if (e.state !== 'FIRE' || e.side !== 'SHORT') return { action: 'NONE', state: String(e.state ?? 'NONE').slice(0, 24) };
  if (!buildInsert(e)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  if (!stopMatchesMultiplier(e, cfg)) return { action: 'SKIP', state: 'SKIPPED_STOP_MULT' };   // review 2026-12-14: a reader / service multiplier drift writes a twin + alarm, never a silent no-row (cv-125, hr-001)
  if (ctx.off || !cfg.enabled) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };
  if (ctx.accountOk === false) return { action: 'SKIP', state: 'SKIPPED_ACCOUNT' };   // review 2026-12-14: a 05:25 ET row is is_rth=false, so the sweep uses DTC_GLOBEX_TRADE_ACCOUNT; unset or different from the logon account = a silent sweep skip, made visible here
  if (e.age_sec == null || !(Number(e.age_sec) <= cfg.maxAgeSec)) return { action: 'SKIP', state: 'SKIPPED_LATE' };
  const want = expectedTimes(e.trade_date, cfg);
  if (String(e.fired_at).slice(0, 19) !== want.firedAt || String(e.expires_at).slice(0, 19) !== want.expiresAt) return { action: 'SKIP', state: 'SKIPPED_CLOCK' };
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };
  if (ctx.busyRow || ctx.busyBroker) return { action: 'SKIP', state: 'SKIPPED_BUSY' };
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };
  return { action: 'INSERT' };
}

const makeReaderState = () => ({ startedDate: null, running: false, lastExit: null, lastState: null, lastLine: null });
const reader = makeReaderState();
const svcCfg = { get enabled() { return GOLD_AUCTION_ORDERS.enabled; }, get pollMs() { return GOLD_AUCTION_ORDERS.pollMs; } };
const svc = createStrategyService({
  logName: 'goldAuctionOrders',
  cfg: svcCfg,
  pauseKindSql: "kind IN ('AUCTION_OCO_BRACKET', 'AUCTION_GENERIC_RESOLUTION', 'AUCTION_UNFLATTENED', 'AUCTION_DOUBLE_ENTRY')",   // the reader alarms (AUCTION_READER, AUCTION_STALE, AUCTION_ERROR) never pause
  statusExtra: () => ({ reader, scanWhenDisabled: GOLD_AUCTION_ORDERS.scanWhenDisabled, maxAgeSec: GOLD_AUCTION_ORDERS.maxAgeSec }),
});
const { state, raiseAlarm } = svc;

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('goldAuctionOrders', setupId, deps); }

/** The startup guard: SIERRA_USE_OCO_BRACKET would turn the placeholder target into a real broker order. Self-pauses (alarm AUCTION_OCO_BRACKET, pausing). Safe to call every poll. */
export async function guardOcoBracket(env = process.env) {
  if (!ocoBracketEnvTruthy(env)) return false;
  await raiseAlarm('AUCTION_OCO_BRACKET', { env: 'SIERRA_USE_OCO_BRACKET', why: 'the placeholder target would become a real broker order' }, true);
  return true;
}

/** Start the reader (background). Raises AUCTION_READER (non-pausing) on a crash, a timeout or an unusable answer; the last event line and exit are kept for the status. readerFn is injectable. */
export async function startReader(clock, { readerFn = runReader, cfg = GOLD_AUCTION_ORDERS } = {}) {
  Object.assign(reader, { startedDate: clock.date, running: true, lastExit: null, lastState: null, lastLine: null });
  try {
    const parsed = await readerFn({ timeoutMs: cfg.readerTimeoutMs });
    reader.lastExit = 'code 0'; reader.lastState = parsed?.state ?? null; reader.lastLine = JSON.stringify(parsed ?? {}).slice(0, 600);
    if (!parsed?.state) await raiseAlarm('AUCTION_READER', { date: clock.date, why: `unusable reader answer: ${reader.lastLine.slice(0, 160)}` }, false);
    else console.log(`[goldAuctionOrders] reader ${clock.date}: ${parsed.state} ${parsed.reason ?? ''} ${parsed.why ?? ''}`.slice(0, 300));
    return parsed;
  } catch (err) {
    reader.lastExit = `error: ${String(err.message).slice(0, 160)}`;
    await raiseAlarm('AUCTION_READER', { date: clock.date, error: String(err.message).slice(0, 200), stderr: String(err.stderr || '').trim().slice(-200) }, false);
    return null;
  } finally {
    reader.running = false;
  }
}

/** Once per London date (weekdays, 10:24:40-10:24:55 London): start `fire --write` while the seat is on, or scanWhenDisabled. Returns true when a reader was started. */
export async function maybeStartReader(now = new Date(), { q = query, readerFn = runReader, simFn = isSimProfile, cfg = GOLD_AUCTION_ORDERS, awaitReader = false } = {}) {
  const clock = londonClock(now);
  if (clock.sec < cfg.readerStartSec || clock.sec > cfg.readerLastStartSec || clock.dow === 0 || clock.dow === 6) return false;
  if (reader.running || reader.startedDate === clock.date) return false;
  const hasEvent = (await q(`SELECT 1 FROM gold_auction_events WHERE root = $1 AND trade_date = $2::date LIMIT 1`, [cfg.eventRoot, clock.date])).rows.length > 0;
  if (!shouldStartReader({ clock, startedDate: reader.startedDate, hasEvent, sim: simFn() }, cfg)) return false;
  const p = startReader(clock, { readerFn, cfg });
  if (awaitReader) await p; else void p.catch((err) => console.error('[goldAuctionOrders] reader step failed:', err.message));
  return true;
}

/** Pure: the overnight (is_rth=false) order account must be set and equal the logon account, or the sweep could not route the 05:25 ET entry to the profile that is connected. */
export function globexAccountMatches(env = process.env) {
  const g = String(env.DTC_GLOBEX_TRADE_ACCOUNT ?? '').trim(), t = String(env.DTC_TRADE_ACCOUNT ?? '').trim();
  return g !== '' && g === t;
}

const BUSY_ROW_SQL = `SELECT 1 FROM active_setups WHERE setup_type = $1 AND trade_date = $2::date AND status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1`;   // idx_as_unique_setup allows ONE ACTIVE row per type per day: check it, never let the INSERT vanish

/** The entry loop. deps are injectable so the order-path harness can run the WHOLE ladder against the scratch schema. A FIRE event is only handled from its fired_at (10:25:00 London) on, so the row is
 *  never written (and an order never sent) before the entry second; every other event is marked at once, and an event of an earlier date can never be traded (SKIPPED_LATE). */
export async function considerEntries(deps = {}) {
  const cfg = GOLD_AUCTION_ORDERS;
  const {
    q = query, busyFn = isBusyAcrossFamilies,
    earlyCloseFn = () => isEarlyCloseEntryBlocked().blocked, armedFn = () => killSwitch.isArmed(),
    simFn = isSimProfile, offFn = () => !!state.selfPaused, accountFn = globexAccountMatches,
    rosterFn = isSim1RosterLogOnly, sweepFn = requestImmediateSweep, timelineFn = dropToTimeline, alarmFn = raiseAlarm,
  } = deps;

  const rows = (await q(`
    SELECT id, root, trade_date::text AS trade_date, contract, fired_at::text AS fired_at, expires_at::text AS expires_at, state, side, reason, why,
           live_price::float AS px_ref, stop_points::float AS stop_dist, adr20::float AS adr20, price_age_s::float AS price_age_s,
           (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec, (trade_date < CURRENT_DATE) AS is_old
    FROM gold_auction_events
    WHERE setup_id IS NULL AND link_status IS NULL AND (trade_date < CURRENT_DATE OR fired_at <= NOW()::timestamp OR state <> 'FIRE')
    ORDER BY id
  `)).rows;

  const idOf = async (e) => (await q(
    `SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`,
    [e.trade_date, e.fired_at, SETUP_TYPE]
  )).rows[0]?.id ?? null;

  for (const e of rows) {
    const mark = (status, setupId = null) => q(
      `UPDATE gold_auction_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`,
      [e.id, String(status).slice(0, 24), setupId]
    );
    const tradeable = e.state === 'FIRE' && e.side === 'SHORT';
    if (!tradeable) {
      if (NON_OK_ALARM[e.state]) await alarmFn(NON_OK_ALARM[e.state], { date: e.trade_date, reason: e.reason, why: String(e.why || '').slice(0, 160) }, false);
      await mark(e.state || 'NONE'); continue;   // NO_SESSION is normal; STALE / ERROR are alarmed above; no active_setups row (nothing to size: there is no trade)
    }
    if (e.is_old) { await mark('SKIPPED_LATE'); continue; }   // a FIRE of an earlier date that nobody handled: never traded late. No twin by design: only a server death between the reader write and the link causes it, and the event row keeps the record
    const existing = await idOf(e);
    if (existing) { await mark('LINKED', existing); state.linked++; continue; }

    const off = offFn(), sim = simFn();
    const needsCtx = !off && cfg.enabled && sim === true && e.age_sec != null && Number(e.age_sec) <= cfg.maxAgeSec;   // the busy reads only matter for an event that could still become an order
    const ctx = {
      off, sim, accountOk: accountFn(), armed: armedFn(), earlyClose: needsCtx ? earlyCloseFn(e) : false,
      busyRow: needsCtx ? (await q(BUSY_ROW_SQL, [SETUP_TYPE, e.trade_date])).rows.length > 0 : false,
      busyBroker: needsCtx ? await busyFn(DIR, { root: cfg.root, allowSameDirection: false }) : false,   // ANY open MGC row or position blocks, either side (the month seat's rows included)
      rosterLogOnly: needsCtx ? rosterFn(SETUP_TYPE) : false,
    };
    const decision = decideEntry(e, ctx, cfg);
    if (decision.state === 'SKIPPED_GEOMETRY' || decision.state === 'SKIPPED_STOP_MULT') await alarmFn('AUCTION_GEOMETRY', { date: e.trade_date, state: decision.state, stop_dist: e.stop_dist, adr20: e.adr20, px_ref: e.px_ref }, false);   // non-pausing; visible every day it happens
    if (decision.action === 'NONE') { await mark(decision.state); continue; }

    const ins = buildInsert(e);
    if (decision.action === 'SKIP') {
      const shadowSql = guardShadowSql(ins.sql, decision.state);
      let sid = null;
      if (shadowSql) {
        const r = await q(linkedInsertSql(shadowSql, ins.params.length), [...ins.params, e.id, String(decision.state).slice(0, 24)]);
        sid = r.rows[0]?.setup_id ?? await idOf(e);
        if (sid && r.rows[0]?.setup_id == null) await mark(decision.state, sid);   // the twin existed already (ON CONFLICT): link it
      } else await mark(decision.state);
      state.skipped++;
      console.log(`[goldAuctionOrders] ${ins.setupType} ${decision.state} -> ${sid ? `SHADOW setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    const r = await q(linkedInsertSql(ins.sql, ins.params.length), [...ins.params, e.id, 'LINKED']);
    const id = r.rows[0]?.setup_id ?? await idOf(e);
    if (!id) continue;   // SKIPPED_DUP was written on the event by the statement above
    if (r.rows[0]?.setup_id == null) await mark('LINKED', id);
    state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[goldAuctionOrders] ${ins.setupType} setup_id=${id} ref ~${ins.entry} stop ${ins.stop} (${ins.dist} pts from the fill; placeholder target ${ins.t1}) out ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try {
      await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABEL, resolution: null, historical_win_rate: null });
    } catch { /* display only */ }
  }
}

/** Clock watcher (cv-078): never places an order. Marks a FILLED open row RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT at expires_at (10:29:55 London) so sweepExits() flattens it (sweepExits also has its own
 *  expires_at clause, so the flatten does not depend on this poll). An UNFILLED row is left to resolveSetups' broker-only branch. The stop is the broker's resting STOP order.
 *  price_at_resolution stays NULL on purpose: the broker's exit fill is the P&L truth (cv-124) and no price is read here (a python call must never delay the flatten). */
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
    if (r.rows.length) { state.resolved++; console.log(`[goldAuctionOrders] ${row.setup_type} setup_id=${row.id} -> TIME_EXPIRED (clock); requesting immediate sweep`); sweepFn(row.id); }
  }
}

let tick = 0;
async function reconcile() {
  const sec = londonClock().sec, near = sec >= hmsToSec(10, 15) && sec <= hmsToSec(10, 45);
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await guardOcoBracket();
  await svc.checkGenericResolution(TYPE_LIKE, 'AUCTION_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'AUCTION_UNFLATTENED');
  await svc.checkDoubleEntry(TYPE_LIKE, 'AUCTION_DOUBLE_ENTRY');   // one seat, one row a day: two ACTIVE rows at once is a double entry (self-pauses)
  if (reader.lastExit && reader.lastExit !== 'code 0' && !state.problem) state.problem = `reader: ${reader.lastExit}`;
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}

export const reconcileGoldAuctionOrders = reconcile;   // for the order-path harness (the pausing alarms run against the scratch schema)

// the reader runs in the BACKGROUND (a run takes ~15 s incl. the 10:24:50 wait, its timeout is 60 s): the poll keeps running syncExits so the 10:29:55 exit never waits on python.
async function entriesStep() {
  await maybeStartReader(new Date());
  await considerEntries();
}

export async function runGoldAuctionOrdersOnce() { return svc.runOnce({ reconcile, syncExits: () => syncExits(), considerEntries: entriesStep }); }
export function startGoldAuctionOrders() {
  void guardOcoBracket().catch((err) => console.error('[goldAuctionOrders] OCO guard failed:', err.message));
  svc.start(runGoldAuctionOrdersOnce);
  console.log(`[goldAuctionOrders] started (poll ${GOLD_AUCTION_ORDERS.pollMs} ms; Sim1 gold auction short, 1 MGC, seat ${GOLD_AUCTION_ORDERS.enabled ? 'ON' : 'OFF (rehearsal)'}, scanWhenDisabled=${GOLD_AUCTION_ORDERS.scanWhenDisabled})`);
}
export function stopGoldAuctionOrders() { svc.stop(); }
export function getGoldAuctionOrdersStatus() { return svc.status(); }
