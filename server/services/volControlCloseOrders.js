// VOL_CONTROL_CLOSE_LONG / _SHORT on Sim1 (2026-12-08, user: "Yes, go ahead and do it" to a Sim1 TRIAL; register row 400, docs/VOL_CONTROL_SIM1_DESIGN_20261208.md).
// The vol-control close rule (15:50-15:59 ET, one MNQ) as REAL orders on the SIMULATED account only.
// Zero new order-submission or flatten code: this service only (1) starts the live reader at 15:49:00-15:49:40 ET and (2) turns its event row into ONE ordinary
// active_setups row. orderSweep.js places the MARKET entry (VOL_CONTROL_CLOSE_ is in MARKET_ENTRY_PREFIXES and COLLAR_EXEMPT_PREFIXES), reconciliation.js places the
// protective broker STOP (0.15 x ADR20) after the fill, resolveSetups.js walks stop / far target (1.0 x ADR20) / the 16:00 timeout on bars (the QUIET_WAKEUP_ branch,
// bounded at expires_at) and sweepExits() flattens a resolved row right after the 15:59 bar closes.
//
// NOT the judged record: Sim1 fills are for seeing the trade and measuring close fills. The judgment stays with the nightly paper log (scripts/edge_plan/vol_control_forward.py,
// read at 60 NQ trades). The type is exempt from the roster / SETUP_STATUS sets and from the Sim1 on/off switch on a simulated profile only (setupTypes.js isAmtTellSimExempt,
// sim1SwitchGate.js), is on SIM1_TRADE_ROSTER as a trial, is NOT in MARKET_MECHANICS_PREFIXES (so the nightly step-down never evaluates it) and is demoted / blind-masked
// in the tournament / leaderboard / unified account.
//
// Safety: fresh events only (maxAgeSec 30 from 15:50:00); px_ref = the app's own latest NQ bar close (fresh within 2 minutes, else SKIPPED_PRICE_CHECK); the kill switch must
// be armed; early close blocked; busy (opposite position open) -> SKIPPED_BUSY SHADOW row; STALE reader row -> no trade + VCR_STALE alarm; every guard skip leaves a SHADOW
// row (GUARD_ reason) when a fresh bar price exists so the fire stays on record. Self-pauses for the day on VCR_GENERIC_RESOLUTION, VCR_UNFLATTENED, or VCR_DOUBLE_ENTRY.
import { spawn } from 'child_process';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, VOL_CONTROL_CLOSE_PREFIX } from '../config/setupTypes.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';
import { etClock, isSimProfile } from './openHalfHourOrders.js';

export { etClock, isSimProfile };

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.join(__dirname, '..', '..');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'edge_plan', 'vol_control_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');

export const VOL_CONTROL_CLOSE_ORDERS = {
  enabled: true,
  pollMs: 2000,
  root: 'NQ',
  maxAgeSec: 30,
  readerStartSec: 15 * 3600 + 49 * 60,
  readerLastStartSec: 15 * 3600 + 49 * 60 + 40,
  readerTimeoutMs: 120000,
  lastCloseMaxAgeMin: 2,
  stopAdrFrac: 0.15,
  targetAdrFrac: 1.0,
  tick: 0.25,
  immediateSweep: true,
};
export const T1_LABEL = 'VOL-CONTROL CLOSE: stop 0.15 ADR20, far 1.0 ADR20, out 16:00 (volControlCloseOrders.js)';
export const setupTypeOf = (dir) => `${VOL_CONTROL_CLOSE_PREFIX}${Number(dir) === 1 ? 'LONG' : 'SHORT'}`;
const TYPE_LIKE = 'VOL\\_CONTROL\\_CLOSE\\_%';
const roundTick = (x, tick = VOL_CONTROL_CLOSE_ORDERS.tick) => Math.round(Math.round(Number(x) / tick) * tick * 100) / 100;

/** Pure: start the reader now? Once per session, weekdays, inside 15:49:00-15:49:40 ET, only while enabled and with no event row for today yet. */
export function shouldStartReader({ clock, startedDate, hasEvent, enabled }, cfg = VOL_CONTROL_CLOSE_ORDERS) {
  if (!enabled || hasEvent || startedDate === clock.date) return false;
  if (clock.dow === 0 || clock.dow === 6) return false;
  return clock.sec >= cfg.readerStartSec && clock.sec <= cfg.readerLastStartSec;
}

/** Pure: the active_setups INSERT (px_ref = app's own latest NQ bar close, stop = 0.15 x ADR20, far target = 1.0 x ADR20). */
export function buildInsert(e, lastClose, fireTags = null, cfg = VOL_CONTROL_CLOSE_ORDERS) {
  const dir = Number(e.dir), adr20 = Number(e.adr20);
  if (!(dir === 1 || dir === -1) || e.adr20 == null || !Number.isFinite(adr20) || !(adr20 > 0)) return null;
  if (lastClose == null || !Number.isFinite(Number(lastClose)) || !(Number(lastClose) > 0)) return null;
  const entry = roundTick(lastClose, cfg.tick);
  const stop = roundTick(entry - dir * cfg.stopAdrFrac * adr20, cfg.tick);
  const t1 = roundTick(entry + dir * cfg.targetAdrFrac * adr20, cfg.tick);
  if (!(entry > 0) || (dir === 1 ? !(stop < entry && t1 > entry) : !(stop > entry && t1 < entry))) return null;
  const setupType = setupTypeOf(dir);
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, e.expires_at, entry, stop, t1, T1_LABEL, ...fireTagValues(fireTags || {}), getBetClass(setupType)];
  return { sql, params, setupType, entry, stop, t1 };
}

/** Pure: what to do with a vol_control_events row (+ late_sec, age_sec); ctx = { off, sim, armed, busy, lastClose, earlyClose, rosterLogOnly }. */
export function decideEntry(e, ctx, cfg = VOL_CONTROL_CLOSE_ORDERS) {
  if (e.state !== 'OK' || !(e.action === 'LONG' || e.action === 'SHORT')) {
    return { action: 'NONE', state: e.state === 'OK' ? 'FLAT' : `READER_${String(e.state).slice(0, 16)}` };
  }
  if (!(Number(e.dir) === 1 || Number(e.dir) === -1) || e.adr20 == null || !(Number(e.adr20) > 0)) {
    return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  }
  if (ctx.off) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };
  if (e.late_sec == null || e.age_sec == null || !(Number(e.late_sec) <= cfg.maxAgeSec) || !(Number(e.age_sec) <= cfg.maxAgeSec)) {
    return { action: 'SKIP', state: 'SKIPPED_LATE' };
  }
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };
  if (ctx.lastClose == null || !Number.isFinite(Number(ctx.lastClose)) || !(Number(ctx.lastClose) > 0)) {
    return { action: 'SKIP', state: 'SKIPPED_PRICE_CHECK' };
  }
  if (ctx.busy) return { action: 'SKIP', state: 'SKIPPED_BUSY' };
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };
  return { action: 'INSERT' };
}

const svc = createStrategyService({
  logName: 'volControlCloseOrders',
  cfg: VOL_CONTROL_CLOSE_ORDERS,
  pauseKindSql: "kind LIKE 'VCR\\_%' AND kind NOT IN ('VCR_READER', 'VCR_STALE')",
  statusExtra: () => ({ reader }),
});
const { state, raiseAlarm } = svc;
const reader = { startedDate: null, running: false, lastExit: null, lastLine: null };

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('volControlCloseOrders', setupId, deps); }

/** Start the reader for today's session (waits for 15:50:02 ET, writes ONE vol_control_events row, exits). spawnFn is injectable for the test. */
export function startReader(clock, { spawnFn = spawn, cfg = VOL_CONTROL_CLOSE_ORDERS } = {}) {
  reader.startedDate = clock.date; reader.running = true; reader.lastExit = null; reader.lastLine = null;
  let child;
  try { child = spawnFn(PYTHON_BIN, ['-I', '-W', 'ignore', READER_PY, 'fire', '--root', cfg.root], { cwd: REPO_ROOT, stdio: ['ignore', 'pipe', 'pipe'] }); }
  catch (err) { reader.running = false; reader.lastExit = `spawn failed: ${err.message}`; raiseAlarm('VCR_READER', { date: clock.date, error: String(err.message).slice(0, 200) }, false); return null; }
  let out = '', errOut = '';
  const timer = setTimeout(() => { try { child.kill('SIGKILL'); } catch { /* already gone */ } }, cfg.readerTimeoutMs);
  child.stdout?.on('data', (b) => { out = (out + b).slice(-4000); });
  child.stderr?.on('data', (b) => { errOut = (errOut + b).slice(-2000); });
  child.on('error', (err) => { clearTimeout(timer); reader.running = false; reader.lastExit = `error: ${err.message}`; raiseAlarm('VCR_READER', { date: clock.date, error: String(err.message).slice(0, 200) }, false); });
  child.on('exit', (code, signal) => {
    clearTimeout(timer); reader.running = false; reader.lastExit = signal ? `signal ${signal}` : `code ${code}`; reader.lastLine = out.trim().split('\n').pop()?.slice(0, 600) || null;
    if (code === 0) console.log(`[volControlCloseOrders] reader finished: ${reader.lastLine}`);
    else raiseAlarm('VCR_READER', { date: clock.date, exit: reader.lastExit, stderr: errOut.trim().slice(-300) }, false);
  });
  console.log(`[volControlCloseOrders] reader started for ${clock.date} (pid ${child.pid}); it decides at 15:50:02 ET`);
  return child;
}

async function maybeStartReader(now = new Date()) {
  const clock = etClock(now);
  if (clock.sec < VOL_CONTROL_CLOSE_ORDERS.readerStartSec || clock.sec > VOL_CONTROL_CLOSE_ORDERS.readerLastStartSec) return;
  const hasEvent = (await query(`SELECT 1 FROM vol_control_events WHERE root = $1 AND trade_date = $2::date LIMIT 1`, [VOL_CONTROL_CLOSE_ORDERS.root, clock.date])).rows.length > 0;
  if (shouldStartReader({ clock, startedDate: reader.startedDate, hasEvent, enabled: VOL_CONTROL_CLOSE_ORDERS.enabled && !state.selfPaused && isSimProfile() })) startReader(clock);
}

async function lastBarClose(cfg = VOL_CONTROL_CLOSE_ORDERS) {
  const r = await query(`SELECT close::float AS c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= NOW()::timestamp - make_interval(mins => $1) AND ts <= NOW()::timestamp ORDER BY ts DESC LIMIT 1`, [cfg.lastCloseMaxAgeMin]);
  return r.rows[0]?.c ?? null;
}

/** The entry loop. deps are injectable so scripts/test_vol_control_close_orders.mjs can run the WHOLE loop against the real schema inside a rolled-back transaction. */
export async function considerEntries(deps = {}) {
  const cfg = VOL_CONTROL_CLOSE_ORDERS;
  const {
    q = query,
    lastCloseFn = lastBarClose,
    busyFn = isBusyAcrossFamilies,
    earlyCloseFn = () => isEarlyCloseEntryBlocked().blocked,
    armedFn = () => killSwitch.isArmed(),
    simFn = isSimProfile,
    offFn = () => !!state.selfPaused || !cfg.enabled,
    rosterFn = isSim1RosterLogOnly,
    fireTagsFn = computeFireTags,
    sweepFn = requestImmediateSweep,
    timelineFn = dropToTimeline,
    alarmFn = raiseAlarm,
  } = deps;
  const rows = (await q(`SELECT id, root, trade_date::text AS trade_date, fired_at::text AS fired_at, expires_at::text AS expires_at, state, action, dir, adr20::float AS adr20,
      s::float AS s, q20::float AS q20, q80::float AS q80, es_last_date::text AS es_last_date, why,
      (EXTRACT(EPOCH FROM (detected_at - fired_at)))::float AS late_sec, (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec, (trade_date < CURRENT_DATE - 1) AS is_old
    FROM vol_control_events WHERE root = $1 AND setup_id IS NULL AND link_status IS NULL ORDER BY fired_at, id`, [cfg.root])).rows;
  const idOf = async (e, setupType) => (await q(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, setupType])).rows[0]?.id ?? null;
  for (const e of rows) {
    const mark = (status, setupId = null) => q(`UPDATE vol_control_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`, [e.id, String(status).slice(0, 24), setupId]);
    if (e.state === 'STALE') {
      await alarmFn('VCR_STALE', { date: e.trade_date, es_last_date: e.es_last_date ?? null, why: e.why ?? 'ES stitched store stale' }, false);
    }
    if (e.is_old) { await mark('SKIPPED_LATE'); continue; }
    const tradeable = e.state === 'OK' && (e.action === 'LONG' || e.action === 'SHORT');
    if (tradeable) {
      const existing = await idOf(e, setupTypeOf(e.dir));
      if (existing) { await mark('LINKED', existing); state.linked++; continue; }
    }
    const off = offFn();
    const lastClose = tradeable ? await lastCloseFn() : null;
    const needsCtx = tradeable && !off;
    const decision = decideEntry(e, {
      off,
      sim: simFn(),
      armed: armedFn(),
      earlyClose: needsCtx ? earlyCloseFn() : false,
      lastClose,
      busy: needsCtx ? await busyFn(e.dir) : false,
      rosterLogOnly: needsCtx ? rosterFn(setupTypeOf(e.dir)) : false,
    });
    if (decision.action === 'NONE') { await mark(decision.state); continue; }
    const fireTags = await fireTagsFn(e.trade_date, 'RTH', 950);
    const ins = buildInsert(e, lastClose, fireTags);
    if (decision.action === 'SKIP') {
      let sid = null;
      if (ins) {
        const shadowSql = guardShadowSql(ins.sql, decision.state);
        if (shadowSql) { const sIns = await q(shadowSql, ins.params); sid = sIns.rows[0]?.id ?? await idOf(e, ins.setupType); }
      }
      await mark(decision.state, sid); state.skipped++;
      console.log(`[volControlCloseOrders] ${setupTypeOf(e.dir)} ${decision.state} -> ${sid ? `SHADOW row setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    if (!ins) { await mark('SKIPPED_GEOMETRY'); continue; }
    const r = await q(ins.sql, ins.params);
    const id = r.rows[0]?.id ?? await idOf(e, ins.setupType);
    if (!id) { await mark('SKIPPED_DUP'); continue; }
    await mark('LINKED', id); state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[volControlCloseOrders] ${ins.setupType} setup_id=${id} entry ~${ins.entry} stop ${ins.stop} target ${ins.t1} out ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try { await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: T1_LABEL, resolution: null, historical_win_rate: null }); } catch { /* timeline is display only */ }
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 15 * 3600 + 45 * 60 && sec <= 16 * 3600 + 10 * 60;
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await svc.checkGenericResolution(TYPE_LIKE, 'VCR_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'VCR_UNFLATTENED');
  await svc.checkDoubleEntry(TYPE_LIKE, 'VCR_DOUBLE_ENTRY');
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}
async function syncExits() { /* exits are the broker stop, and the resolver's far target / 16:00 timeout (resolveSetups.js) flattened by sweepExits(): nothing to write here */ }
async function entriesStep() { await maybeStartReader(); await considerEntries(); }

export async function runVolControlCloseOrdersOnce() { return svc.runOnce({ reconcile, syncExits, considerEntries: entriesStep }); }
export function startVolControlCloseOrders() { svc.start(runVolControlCloseOrdersOnce); console.log(`[volControlCloseOrders] started (poll ${VOL_CONTROL_CLOSE_ORDERS.pollMs} ms; Sim1 orders for the vol-control close rule, enabled=${VOL_CONTROL_CLOSE_ORDERS.enabled})`); }
export function stopVolControlCloseOrders() { svc.stop(); }
export function getVolControlCloseOrdersStatus() { return svc.status(); }
