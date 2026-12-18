// STRONG_OPEN_LONG / _SHORT on Sim1 (2026-12-05, user: "I want to see this fire in Sierra chart" / "Lets do it sim1 for now"; register row 304,
// docs/OPENING_HALF_HOUR_SIM1_DESIGN_20261205.md). The 09:59 opening rule of register row 296 as REAL orders on the SIMULATED account.
// Zero new order-submission or flatten code: this service only (1) starts the live reader at 09:58:30 ET and (2) turns its event row into ONE ordinary
// active_setups row. orderSweep.js places the MARKET entry (STRONG_OPEN_ is in MARKET_ENTRY_PREFIXES), reconciliation.js places the broker STOP after the
// fill, resolveSetups.js walks stop / target / the 11:59 timeout on bars (the QUIET_WAKEUP_ branch) and sweepExits() flattens a resolved row.
//
// The trade (the tested ride): read at 09:59:00 on the bars 09:30-09:58 (scripts/edge_plan/opening_half_hour_live.py `fire`, the frozen functions), one MNQ in the
// opening's direction, stop and target 0.25 x ADR20 from the 09:58 close, out at 11:59 if neither. The target is NOT a resting order: the resolver sees the touch
// on one-minute bars and the position is flattened at market (only the stop draws as an order line on the Sierra chart).
//
// NOT the judged record: Sim1 fills are for seeing the trade. The judgment is the nightly paper log's pre-registered reads (register row 297). The type is exempt
// from the roster / SETUP_STATUS sets and from the Sim1 on/off switch on a simulated profile only (setupTypes.js isAmtTellSimExempt, sim1SwitchGate.js), is NOT in
// MARKET_MECHANICS_PREFIXES (so the nightly step-down never evaluates it) and is demoted in the tournament / B0 parity.
// Known interference, accepted by the user 2026-12-05: Sim1 blocks opposite-direction entries while a position is open, so on a fire day this trade blocks the
// main model's opposite-direction entries until it exits, and is itself skipped (SKIPPED_BUSY, SHADOW row) when Sim1 holds the other side at 09:59.
//
// Safety: fresh events only (maxAgeSec from 09:59:00: the tested trade is on before 10:00:00); the reader's price must agree with the app's own latest bar; the kill
// switch must be armed; every skip leaves a SHADOW row (GUARD_ reason) so the fire stays on record. The service pauses ITSELF for the day (no new entries; exits keep
// being managed) on a generic resolution, an unflattened resolved row or a double entry. All timestamps are naive ET strings from the database.
import { spawn } from 'child_process';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, STRONG_OPEN_PREFIX } from '../config/setupTypes.js';
import { INSTRUMENTS } from '../config/instruments.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.join(__dirname, '..', '..');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'edge_plan', 'opening_half_hour_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');

// enabled = the kill switch of this service (false + a restart: no new entries; open rows keep being managed). maxAgeSec: an event older than this is not entered.
// readerStartSec / readerLastStartSec: the reader is started once per session inside this window of the ET day (09:58:30 .. 09:59:40); it waits for 09:59:04 itself.
// maxPriceGapFrac: the reader's 09:58 close against the app's own latest bar, as a share of the stop distance (a wrong contract is hundreds of points off).
// maxStopUsd: null = no dollar cap (user 2026-12-14 16:16 ET: 'Uncap the strong open on Sim1 like the close rule'; the $200 prop-mirror cap of 12-12 benched it at
// ADR20 ~650-890, e.g. 12-14 09:59 GUARD_SKIPPED_STOP_CAP; cv-145). Sim1 only; the prop account is a separate decision.
export const STRONG_OPEN_ORDERS = { enabled: true, pollMs: 2000, root: 'NQ', maxAgeSec: 45, maxStopUsd: null, readerStartSec: 9 * 3600 + 58 * 60 + 30, readerLastStartSec: 9 * 3600 + 59 * 60 + 40,
  readerTimeoutMs: 120000, maxPriceGapFrac: 0.5, lastCloseMaxAgeMin: 5, allowSameDirectionStack: false, stackOntoWinners: true, immediateSweep: true };
export const T1_LABEL = 'RIDE 0.25 ADR20 / out 11:59 (openHalfHourOrders.js)';
export const setupTypeOf = (dir) => `${STRONG_OPEN_PREFIX}${Number(dir) === 1 ? 'LONG' : 'SHORT'}`;
const TYPE_LIKE = 'STRONG\\_OPEN\\_%';
/** The simulated-account opt-in every sim-only path uses (setupTypes.js isAmtTellSimExempt, sim1SwitchGate.js isSim1Profile). */
export const isSimProfile = () => String(process.env.DTC_AUTO_REARM_SAFE).toLowerCase() === 'true';

/** Pure: New York wall clock of a Date as { date: 'YYYY-MM-DD', sec: seconds since midnight, dow: 0 (Sunday) .. 6 }. */
export function etClock(now = new Date()) {
  const s = now.toLocaleString('sv-SE', { timeZone: 'America/New_York' });           // 'YYYY-MM-DD HH:MM:SS'
  const [h, m, x] = s.slice(11, 19).split(':').map(Number);
  return { date: s.slice(0, 10), sec: h * 3600 + m * 60 + x, dow: new Date(`${s.slice(0, 10)}T12:00:00Z`).getUTCDay() };
}

/** Pure: start the reader now? Once per session, weekdays, inside the start window, only while enabled and with no event row for today yet. */
export function shouldStartReader({ clock, startedDate, hasEvent, enabled }, cfg = STRONG_OPEN_ORDERS) {
  if (!enabled || hasEvent || startedDate === clock.date) return false;
  if (clock.dow === 0 || clock.dow === 6) return false;                                // the reader itself refuses holidays (NO_SESSION_TODAY row)
  return clock.sec >= cfg.readerStartSec && clock.sec <= cfg.readerLastStartSec;
}

/** Pure: the active_setups INSERT (same shape as vacuumLiveOrders.js, so strategyOrderCore.guardShadowSql can turn it into its SHADOW twin). */
export function buildInsert(e, fireTags = null) {
  const dir = Number(e.dir), entry = Number(e.px_ref), stop = Number(e.stop_px), t1 = Number(e.target_px);
  if (!(dir === 1 || dir === -1) || e.px_ref == null || e.stop_px == null || e.target_px == null || !(entry > 0)) return null;
  if (dir === 1 ? !(stop < entry && t1 > entry) : !(stop > entry && t1 < entry)) return null;       // geometry must match the direction
  const setupType = setupTypeOf(dir);
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, e.expires_at, entry, stop, t1, T1_LABEL, ...fireTagValues(fireTags || {}), getBetClass(setupType)];
  return { sql, params, setupType, entry, stop, t1 };
}

/** Pure: the reader's price must agree with the app's own latest bar close within maxPriceGapFrac of the stop distance; null close = cannot verify = mismatch. */
export function priceMismatch(e, lastClose, cfg = STRONG_OPEN_ORDERS) {
  if (lastClose == null || !Number.isFinite(Number(lastClose))) return true;
  return Math.abs(Number(e.px_ref) - Number(lastClose)) > cfg.maxPriceGapFrac * Math.abs(Number(e.px_ref) - Number(e.stop_px));
}

/** Pure: what to do with an event row. e = open_half_hour_events row (+ late_sec, age_sec); ctx = { off, armed, busy, lastClose, earlyClose }.
 * ctx.sim = the active DTC profile is flagged simulation-safe.
 * NONE = nothing to trade (NO TRADE day or a reader state other than OK); SKIP = a fire that is not ordered (SHADOW twin); INSERT = order it. */
export function decideEntry(e, ctx, cfg = STRONG_OPEN_ORDERS) {
  if (e.state !== 'OK' || !(e.action === 'LONG' || e.action === 'SHORT')) return { action: 'NONE', state: e.state === 'OK' ? 'NO_TRADE' : `READER_${String(e.state).slice(0, 16)}` };
  if (!buildInsert(e)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  if (ctx.off) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };              // simulated account only (isOrderEligible refuses it too): never an order on an evaluation or live profile
  if (e.late_sec == null || e.age_sec == null || !(Number(e.late_sec) <= cfg.maxAgeSec) || !(Number(e.age_sec) <= cfg.maxAgeSec)) return { action: 'SKIP', state: 'SKIPPED_LATE' };   // not on before 10:00:00 = not the tested trade
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };          // kill switch off: no order can go out, so no ACTIVE row either
  if (cfg.maxStopUsd != null && (Math.abs(Number(e.px_ref) - Number(e.stop_px)) * INSTRUMENTS.MNQ.dollarsPerPoint) > cfg.maxStopUsd) {
    return { action: 'SKIP', state: 'SKIPPED_STOP_CAP' };                                 // 2026-12-12 prop-mirror cap: skip wide-ADR stops > $200 (writes SHADOW twin)
  }
  if (priceMismatch(e, ctx.lastClose, cfg)) return { action: 'SKIP', state: 'SKIPPED_PRICE_CHECK' };
  if (ctx.busy) return { action: 'SKIP', state: 'SKIPPED_BUSY' };                          // Sim1 holds the other side: the entry sweep would refuse the order
  return { action: 'INSERT' };
}

const svc = createStrategyService({ logName: 'openHalfHourOrders', cfg: STRONG_OPEN_ORDERS, pauseKindSql: "kind LIKE 'OHH\\_%' AND kind <> 'OHH_READER'", statusExtra: () => ({ reader }) });
const { state, raiseAlarm } = svc;
const reader = { startedDate: null, running: false, lastExit: null, lastLine: null };

/** Fire-and-forget: one coalesced order sweep right after the row exists (as amtTellOrders.requestImmediateSweep). Never throws. */
export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('openHalfHourOrders', setupId, deps); }

/** Start the reader for today's session (a child process that waits for 09:59:04 ET, writes ONE event row and exits). spawnFn is injectable for the test. */
export function startReader(clock, { spawnFn = spawn, cfg = STRONG_OPEN_ORDERS } = {}) {
  reader.startedDate = clock.date; reader.running = true; reader.lastExit = null; reader.lastLine = null;
  let child;
  try { child = spawnFn(PYTHON_BIN, ['-I', '-W', 'ignore', READER_PY, 'fire', '--root', cfg.root], { cwd: REPO_ROOT, stdio: ['ignore', 'pipe', 'pipe'] }); }
  catch (err) { reader.running = false; reader.lastExit = `spawn failed: ${err.message}`; raiseAlarm('OHH_READER', { date: clock.date, error: String(err.message).slice(0, 200) }, false); return null; }
  let out = '', errOut = '';
  const timer = setTimeout(() => { try { child.kill('SIGKILL'); } catch { /* already gone */ } }, cfg.readerTimeoutMs);
  child.stdout?.on('data', (b) => { out = (out + b).slice(-4000); });
  child.stderr?.on('data', (b) => { errOut = (errOut + b).slice(-2000); });
  child.on('error', (err) => { clearTimeout(timer); reader.running = false; reader.lastExit = `error: ${err.message}`; raiseAlarm('OHH_READER', { date: clock.date, error: String(err.message).slice(0, 200) }, false); });
  child.on('exit', (code, signal) => {
    clearTimeout(timer); reader.running = false; reader.lastExit = signal ? `signal ${signal}` : `code ${code}`; reader.lastLine = out.trim().split('\n').pop()?.slice(0, 600) || null;
    if (code === 0) console.log(`[openHalfHourOrders] reader finished: ${reader.lastLine}`);
    else raiseAlarm('OHH_READER', { date: clock.date, exit: reader.lastExit, stderr: errOut.trim().slice(-300) }, false);
  });
  console.log(`[openHalfHourOrders] reader started for ${clock.date} (pid ${child.pid}); it decides at 09:59:04 ET`);
  return child;
}

async function maybeStartReader(now = new Date()) {
  const clock = etClock(now);
  if (clock.sec < STRONG_OPEN_ORDERS.readerStartSec || clock.sec > STRONG_OPEN_ORDERS.readerLastStartSec) return;      // cheap exit outside the window (no query)
  const hasEvent = (await query(`SELECT 1 FROM open_half_hour_events WHERE root = $1 AND trade_date = $2::date LIMIT 1`, [STRONG_OPEN_ORDERS.root, clock.date])).rows.length > 0;
  if (shouldStartReader({ clock, startedDate: reader.startedDate, hasEvent, enabled: STRONG_OPEN_ORDERS.enabled && !state.selfPaused && isSimProfile() })) startReader(clock);
}

async function lastBarClose(cfg = STRONG_OPEN_ORDERS) {
  const r = await query(`SELECT close::float AS c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= NOW()::timestamp - make_interval(mins => $1) AND ts <= NOW()::timestamp ORDER BY ts DESC LIMIT 1`, [cfg.lastCloseMaxAgeMin]);
  return r.rows[0]?.c ?? null;
}

/** The entry loop. deps are injectable so scripts/test_open_half_hour_orders.mjs can run the WHOLE loop against the real schema inside a rolled-back transaction (q = that
 * transaction's query) with the market-dependent reads stubbed. In the server every dep is the real one. */
export async function considerEntries(deps = {}) {
  const cfg = STRONG_OPEN_ORDERS;
  const { q = query, lastCloseFn = lastBarClose, busyFn = isBusyAcrossFamilies, earlyCloseFn = () => isEarlyCloseEntryBlocked().blocked, armedFn = () => killSwitch.isArmed(), simFn = isSimProfile,
    offFn = () => !!state.selfPaused || !cfg.enabled, fireTagsFn = computeFireTags, sweepFn = requestImmediateSweep, timelineFn = dropToTimeline } = deps;
  const rows = (await q(`SELECT id, root, trade_date::text AS trade_date, fired_at::text AS fired_at, expires_at::text AS expires_at, state, action, dir, px_ref::float AS px_ref, stop_px::float AS stop_px,
      target_px::float AS target_px, (EXTRACT(EPOCH FROM (detected_at - fired_at)))::float AS late_sec, (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec, (trade_date < CURRENT_DATE - 1) AS is_old
    FROM open_half_hour_events WHERE root = $1 AND setup_id IS NULL AND link_status IS NULL ORDER BY fired_at, id`, [cfg.root])).rows;
  const idOf = async (e, setupType) => (await q(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, setupType])).rows[0]?.id ?? null;
  for (const e of rows) {
    const mark = (status, setupId = null) => q(`UPDATE open_half_hour_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`, [e.id, String(status).slice(0, 24), setupId]);
    if (e.is_old) { await mark('SKIPPED_LATE'); continue; }                               // never act on an old row (and never write a row for it)
    const tradeable = e.state === 'OK' && (e.action === 'LONG' || e.action === 'SHORT');
    if (tradeable) {                                                                       // a crash between insert and link: re-link, never duplicate
      const existing = await idOf(e, setupTypeOf(e.dir));
      if (existing) { await mark('LINKED', existing); state.linked++; continue; }
    }
    const off = offFn();
    const needsCtx = tradeable && !off;
    const decision = decideEntry(e, { off, sim: simFn(), armed: armedFn(), earlyClose: needsCtx ? earlyCloseFn() : false,
      lastClose: needsCtx ? await lastCloseFn() : null, busy: needsCtx ? await busyFn(e.dir, { root: cfg.root, allowSameDirection: !!cfg.allowSameDirectionStack , stackOntoWinners: cfg.stackOntoWinners === true }) : false });
    if (decision.action === 'NONE') { await mark(decision.state); continue; }
    const fireTags = await fireTagsFn(e.trade_date, 'RTH', 599);
    const ins = buildInsert(e, fireTags);
    if (decision.action === 'SKIP') {
      const shadowSql = guardShadowSql(ins.sql, decision.state);
      let sid = null;
      if (shadowSql) { const sIns = await q(shadowSql, ins.params); sid = sIns.rows[0]?.id ?? await idOf(e, ins.setupType); }
      await mark(decision.state, sid); state.skipped++;
      console.log(`[openHalfHourOrders] ${ins.setupType} ${decision.state} -> ${sid ? `SHADOW row setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    const r = await q(ins.sql, ins.params);
    const id = r.rows[0]?.id ?? await idOf(e, ins.setupType);
    if (!id) { await mark('SKIPPED_DUP'); continue; }
    await mark('LINKED', id); state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[openHalfHourOrders] ${ins.setupType} setup_id=${id} entry ~${ins.entry} stop ${ins.stop} target ${ins.t1} out ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try { await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABEL, resolution: null, historical_win_rate: null }); } catch { /* timeline is display only */ }
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 9 * 3600 + 55 * 60 && sec <= 12 * 3600 + 10 * 60;   // the trade lives 09:59-11:59: check every poll then, every 15th poll (30 s) otherwise
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await svc.checkGenericResolution(TYPE_LIKE, 'OHH_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'OHH_UNFLATTENED');
  await svc.checkDoubleEntry(TYPE_LIKE, 'OHH_DOUBLE_ENTRY');
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}
async function syncExits() { /* exits are the broker stop, and the resolver's target / 11:59 timeout (resolveSetups.js) flattened by sweepExits(): nothing to write here */ }
async function entriesStep() { await maybeStartReader(); await considerEntries(); }

export async function runOpenHalfHourOrdersOnce() { return svc.runOnce({ reconcile, syncExits, considerEntries: entriesStep }); }
export function startOpenHalfHourOrders() { svc.start(runOpenHalfHourOrdersOnce); console.log(`[openHalfHourOrders] started (poll ${STRONG_OPEN_ORDERS.pollMs} ms; Sim1 orders for the 09:59 opening rule, enabled=${STRONG_OPEN_ORDERS.enabled})`); }
export function stopOpenHalfHourOrders() { svc.stop(); }
export function getOpenHalfHourOrdersStatus() { return svc.status(); }
