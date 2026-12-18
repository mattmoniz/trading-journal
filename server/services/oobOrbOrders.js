// OOB_ORB_LONG / _SHORT (MNQ) and OOB_ORB_MES_LONG / _SHORT (MES) on Sim1 (2026-12-12, user: "Can you build it there in the same sort of pattern, so everything stays organized?").
// Out-of-Balance 30-Minute Opening Range Breakout (MNQ/MES Risk-Switch, $200 max stop):
//   - Only active on Out-of-Balance days (RTH open > PDH or RTH open < PDL on the same contract's prior RTH session).
//   - 30m OR [09:30..09:59 ET]: prefers 1 MNQ if OR <= 100 pts ($200), else 1 MES if OR <= 40 pts ($200), else skips.
//   - First completed 1m close outside [ORL, ORH] during 10:00..11:29 ET -> ONE ordinary active_setups row on SIMULATED profile only.
//   - Zero new order-submission or flatten code: orderSweep.js submits MARKET entry (OOB_ORB_ is in MARKET_ENTRY_PREFIXES and COLLAR_EXEMPT_PREFIXES),
//     reconciliation.js / protection.js places the broker STOP (1R), resolveSetups.js walks stop / 2R target / 15:55 timeout on NQ bars for MNQ,
//     syncExits() below watches live ES .scid ticks for MES 2R target / 15:55 exit and lets sweepExits() flatten (cv-078).
import { execFile } from 'child_process';
import path from 'path';
import { promisify } from 'util';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, OOB_ORB_MES_PREFIX, OOB_ORB_PREFIX } from '../config/setupTypes.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { isShortSession } from './marketCalendar.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';
import { etClock, isSimProfile } from './openHalfHourOrders.js';
import { scidContractCode } from './sierraChart/contractSymbol.js';
import { isOobProfitLockEnabled } from './sierraChart/ovnProfitLock.js';

const execFileAsync = promisify(execFile);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.join(__dirname, '..', '..');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'edge_plan', 'oob_orb_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');

export const OOB_ORB_ORDERS = {
  enabled: true,
  pollMs: 5000,
  scanEveryMs: 15000,
  scanStartSec: 10 * 3600 + 5,       // 10:00:05 ET (after 09:59 bar completes)
  scanEndSec: 11 * 3600 + 32 * 60,   // 11:32:00 ET (after 11:29 bar + grace)
  maxAgeSec: 90,
  maxPriceGapFrac: 0.5,
  lastCloseMaxAgeMin: 5,
  readerTimeoutMs: 30000,
  tick: 0.25,
  allowSameDirectionStack: false,
  stackOntoWinners: true,   // 2026-12-17 (row 651, user 'Yes build it'): same side may stack onto WINNING MNQ positions when STACK_ONTO_WINNERS.enabled (stackOntoWinners.js)
  immediateSweep: true,
};

export const T1_LABEL = 'OOB-ORB 30m: 2R target, 1R stop, out 15:55 (oobOrbOrders.js)';
export const T1_LABEL_EXT = 'OOB-ORB 30m: 3R target (lock >=1.5R @ 2R), 1R stop, 15:55';
export const T1_LABEL_MES = 'OOB-ORB 30m MES: 2R target, 1R stop from fill, out 15:55 (oobOrbOrders.js)';
export const setupTypeOf = (dir, root = 'NQ') => `${root === 'ES' ? OOB_ORB_MES_PREFIX : OOB_ORB_PREFIX}${Number(dir) === 1 ? 'LONG' : 'SHORT'}`;
const TYPE_LIKE = 'OOB\\_ORB\\_%';

export function t1LabelFor(root = 'NQ', lockEnabled = isOobProfitLockEnabled()) {
  if (root === 'ES') return T1_LABEL_MES;
  return lockEnabled ? T1_LABEL_EXT : T1_LABEL;
}

export function buildInsert(e, fireTags = null) {
  const dir = Number(e.dir), entry = Number(e.px_ref), stop = Number(e.stop_px), t1 = Number(e.target_px);
  if (!(dir === 1 || dir === -1) || e.px_ref == null || e.stop_px == null || e.target_px == null || !(entry > 0)) return null;
  if (dir === 1 ? !(stop < entry && t1 > entry) : !(stop > entry && t1 < entry)) return null;
  const root = e.root || 'NQ';
  const setupType = setupTypeOf(dir, root);
  const label = t1LabelFor(root);
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, e.expires_at, entry, stop, t1, label, ...fireTagValues(fireTags || {}), getBetClass(setupType)];
  return { sql, params, setupType, entry, stop, t1 };
}

export function priceMismatch(e, lastClose, cfg = OOB_ORB_ORDERS) {
  if (lastClose == null || !Number.isFinite(Number(lastClose))) return true;
  return Math.abs(Number(e.px_ref) - Number(lastClose)) > cfg.maxPriceGapFrac * Math.abs(Number(e.px_ref) - Number(e.stop_px));
}

export function decideEntry(e, ctx, cfg = OOB_ORB_ORDERS) {
  if (e.state !== 'OK' || !(e.action === 'LONG' || e.action === 'SHORT')) {
    return { action: 'NONE', state: e.state === 'OK' ? 'FLAT' : `READER_${String(e.state).slice(0, 16)}` };
  }
  if (!buildInsert(e)) return { action: 'NONE', state: 'SKIPPED_GEOMETRY' };
  if (ctx.off) return { action: 'SKIP', state: 'SKIPPED_DISABLED' };
  if (ctx.sim !== true) return { action: 'SKIP', state: 'SKIPPED_NOT_SIM' };
  if (e.age_sec == null || !(Number(e.age_sec) <= cfg.maxAgeSec)) return { action: 'SKIP', state: 'SKIPPED_LATE' };
  if (ctx.earlyClose) return { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' };
  if (ctx.armed === false) return { action: 'SKIP', state: 'SKIPPED_DISARMED' };
  if (priceMismatch(e, ctx.lastClose, cfg)) return { action: 'SKIP', state: 'SKIPPED_PRICE_CHECK' };
  if (ctx.busy) return { action: 'SKIP', state: 'SKIPPED_BUSY' };
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };
  return { action: 'INSERT' };
}

const scanState = { lastScanAt: 0, running: false, lastDate: null, lastStatus: null, lastError: null };
const svc = createStrategyService({
  logName: 'oobOrbOrders',
  cfg: OOB_ORB_ORDERS,
  pauseKindSql: "kind LIKE 'OOB\\_%' AND kind NOT IN ('OOB_READER')",
  statusExtra: () => ({ scan: scanState }),
});
const { state, raiseAlarm } = svc;

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('oobOrbOrders', setupId, deps); }

const frontMonthScidCode = (root, dateStr) => scidContractCode(root, dateStr);   // shared helper (contractSymbol.js, 2026-12-14)

async function fetchLiveEsRef(dateStr = etClock().date) {
  try {
    const esCode = frontMonthScidCode('ES', dateStr);
    const { stdout } = await execFileAsync(PYTHON_BIN, ['-I', '-W', 'ignore', READER_PY, 'ref-es', '--contract', esCode], { cwd: REPO_ROOT, timeout: 10000 });
    const parsed = JSON.parse(String(stdout).trim().split('\n').pop() || '{}');
    return parsed?.ok ? parsed : null;
  } catch { return null; }
}

async function lastBarClose(root = 'NQ', cfg = OOB_ORB_ORDERS) {
  if (root === 'ES') {
    const ref = await fetchLiveEsRef();
    return (ref && ref.age_sec <= cfg.lastCloseMaxAgeMin * 60 && Number.isFinite(Number(ref.close))) ? Number(ref.close) : null;
  }
  const r = await query(
    `SELECT close::float AS c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= NOW()::timestamp - make_interval(mins => $1) AND ts <= NOW()::timestamp ORDER BY ts DESC LIMIT 1`,
    [cfg.lastCloseMaxAgeMin]
  );
  return r.rows[0]?.c ?? null;
}

async function maybeScanReader(now = new Date()) {
  const clock = etClock(now);
  if (clock.dow === 0 || clock.dow === 6) return;
  if (clock.sec < OOB_ORB_ORDERS.scanStartSec || clock.sec > OOB_ORB_ORDERS.scanEndSec) return;
  if (!OOB_ORB_ORDERS.enabled || state.selfPaused || !isSimProfile()) return;
  if (isShortSession(clock.date) || isEarlyCloseEntryBlocked().blocked) return;
  if (scanState.running || (Date.now() - scanState.lastScanAt) < OOB_ORB_ORDERS.scanEveryMs) return;

  // Stop scanning once today has any terminal decision recorded in memory or DB
  // (OK/NO_BREAK on either root, or a non-OK terminal row on ES, or terminal NQ with no ES switch needed).
  if (scanState.lastDate === clock.date && scanState.lastStatus === 'TERMINAL') return;
  const done = (await query(
    `SELECT 1 FROM oob_orb_events WHERE trade_date = $1::date AND (state IN ('OK','NO_BREAK') OR root = 'ES') LIMIT 1`,
    [clock.date]
  )).rows.length > 0;
  if (done) { scanState.lastDate = clock.date; scanState.lastStatus = 'TERMINAL'; return; }

  scanState.running = true;
  scanState.lastScanAt = Date.now();
  try {
    const nqCode = frontMonthScidCode('NQ', clock.date);
    const esCode = frontMonthScidCode('ES', clock.date);
    const mnqTargetR = isOobProfitLockEnabled() ? '3.0' : '2.0';
    const { stdout } = await execFileAsync(
      PYTHON_BIN,
      ['-I', '-W', 'ignore', READER_PY, 'scan', '--write', '--nq-contract', nqCode, '--es-contract', esCode, '--mnq-target-r', mnqTargetR],
      { cwd: REPO_ROOT, timeout: OOB_ORB_ORDERS.readerTimeoutMs }
    );
    const parsed = JSON.parse(String(stdout).trim().split('\n').pop() || '{}');
    const ch = parsed.chosen || {};
    scanState.lastDate = clock.date;
    scanState.lastStatus = parsed.terminal ? 'TERMINAL' : `${ch.root}:${ch.state}`;
    scanState.lastError = null;
    if (parsed.terminal) {
      console.log(`[oobOrbOrders] ${clock.date} terminal: ${ch.root} ${ch.state} ${ch.action} (${ch.why || ''})`);
    }
  } catch (err) {
    scanState.lastError = String(err.message).slice(0, 200);
    raiseAlarm('OOB_READER', { date: clock.date, error: scanState.lastError }, false);
  } finally {
    scanState.running = false;
  }
}

export async function considerEntries(deps = {}) {
  const cfg = OOB_ORB_ORDERS;
  const {
    q = query, lastCloseFn = lastBarClose, busyFn = isBusyAcrossFamilies,
    earlyCloseFn = () => isEarlyCloseEntryBlocked().blocked, armedFn = () => killSwitch.isArmed(),
    simFn = isSimProfile, offFn = () => !!state.selfPaused || !cfg.enabled,
    rosterFn = isSim1RosterLogOnly, fireTagsFn = computeFireTags,
    sweepFn = requestImmediateSweep, timelineFn = dropToTimeline,
  } = deps;

  const rows = (await q(`
    SELECT id, root, trade_date::text AS trade_date, fired_at::text AS fired_at, expires_at::text AS expires_at,
           state, action, dir, px_ref::float AS px_ref, stop_px::float AS stop_px, target_px::float AS target_px,
           (EXTRACT(EPOCH FROM (NOW()::timestamp - COALESCE(fired_at, detected_at))))::float AS age_sec,
           (trade_date < CURRENT_DATE - 1) AS is_old
    FROM oob_orb_events
    WHERE setup_id IS NULL AND link_status IS NULL
    ORDER BY id
  `)).rows;

  const idOf = async (e, setupType) => (await q(
    `SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`,
    [e.trade_date, e.fired_at, setupType]
  )).rows[0]?.id ?? null;

  for (const e of rows) {
    const mark = (status, setupId = null) => q(
      `UPDATE oob_orb_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`,
      [e.id, String(status).slice(0, 24), setupId]
    );
    if (e.is_old) { await mark('SKIPPED_LATE'); continue; }
    const tradeable = e.state === 'OK' && (e.action === 'LONG' || e.action === 'SHORT');
    if (tradeable) {
      const existing = await idOf(e, setupTypeOf(e.dir, e.root));
      if (existing) { await mark('LINKED', existing); state.linked++; continue; }
    }
    const off = offFn();
    const needsCtx = tradeable && !off;
    const setupType = tradeable ? setupTypeOf(e.dir, e.root) : null;
    const busy = needsCtx ? await busyFn(e.dir, { root: e.root, allowSameDirection: !!cfg.allowSameDirectionStack , stackOntoWinners: cfg.stackOntoWinners === true }) : false;

    const decision = decideEntry(e, {
      off, sim: simFn(), armed: armedFn(),
      earlyClose: needsCtx ? earlyCloseFn() : false,
      lastClose: needsCtx ? await lastCloseFn(e.root) : null,
      busy,
      rosterLogOnly: needsCtx ? rosterFn(setupType) : false,
    });
    if (decision.action === 'NONE') { await mark(decision.state); continue; }

    const firedMin = e.fired_at ? (Number(e.fired_at.slice(11, 13)) * 60 + Number(e.fired_at.slice(14, 16))) : 600;
    const fireTags = await fireTagsFn(e.trade_date, 'RTH', firedMin);
    const ins = buildInsert(e, fireTags);
    if (decision.action === 'SKIP') {
      const shadowSql = guardShadowSql(ins.sql, decision.state);
      let sid = null;
      if (shadowSql) { const sIns = await q(shadowSql, ins.params); sid = sIns.rows[0]?.id ?? await idOf(e, ins.setupType); }
      await mark(decision.state, sid); state.skipped++;
      console.log(`[oobOrbOrders] ${ins.setupType} ${decision.state} -> ${sid ? `SHADOW setup_id=${sid}` : 'no row'} (event #${e.id})`);
      continue;
    }
    const r = await q(ins.sql, ins.params);
    const id = r.rows[0]?.id ?? await idOf(e, ins.setupType);
    if (!id) { await mark('SKIPPED_DUP'); continue; }
    await mark('LINKED', id); state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[oobOrbOrders] ${ins.setupType} setup_id=${id} entry ~${ins.entry} stop ${ins.stop} target ${ins.t1} out ${e.expires_at} (event #${e.id})`);
    try {
      await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: t1LabelFor(e.root), resolution: null, historical_win_rate: null });
    } catch { /* display only */ }
  }
}

/** MES 2R target & 15:55 ET exit watcher (cv-078): never places orders directly — marks RESOLVED so sweepExits() flattens. */
async function syncExits() {
  const openMes = (await query(`
    SELECT a.id, a.setup_type, a.t1_level::float AS t1_level, a.expires_at::text AS expires_at,
           (NOW()::timestamp >= a.expires_at) AS is_expired
    FROM active_setups a
    WHERE a.setup_type LIKE 'OOB\\_ORB\\_MES\\_%' AND a.status = 'ACTIVE' AND a.origin_status = 'ACTIVE'
  `)).rows;
  if (!openMes.length) return;

  const ref = await fetchLiveEsRef();
  for (const row of openMes) {
    const isLong = row.setup_type.endsWith('_LONG');
    let res = null, method = null, px = null;
    if (ref && ref.age_sec <= 60 && row.t1_level != null) {
      const hitTp = isLong ? (ref.high_tail >= row.t1_level || ref.close >= row.t1_level) : (ref.low_tail <= row.t1_level || ref.close <= row.t1_level);
      if (hitTp) { res = 'TARGET_HIT'; method = 'PRICE_CLEAN'; px = row.t1_level; }
    }
    if (!res && row.is_expired) {
      res = 'TIME_EXPIRED'; method = 'TIMEOUT_EXIT'; px = ref?.close ?? null;
    }
    if (res) {
      await query(
        `UPDATE active_setups SET status = 'RESOLVED', resolution = $2, resolution_method = $3, actual_outcome = $2, price_at_resolution = COALESCE($4, price_at_resolution), resolved_at = NOW()::timestamp, updated_at = NOW() WHERE id = $1 AND status = 'ACTIVE'`,
        [row.id, res, method, px]
      );
      console.log(`[oobOrbOrders] ${row.setup_type} setup_id=${row.id} -> ${res} (${px ?? 'clock'}); requesting immediate sweep`);
      requestImmediateSweep(row.id);
    }
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 9 * 3600 + 55 * 60 && sec <= 16 * 3600 + 5 * 60;
  if (!near && (tick++ % 12) !== 0) return;
  state.problem = null;
  await svc.checkGenericResolution(TYPE_LIKE, 'OOB_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'OOB_UNFLATTENED');
  await svc.checkDoubleEntry(TYPE_LIKE, 'OOB_DOUBLE_ENTRY');
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}

async function entriesStep() { await maybeScanReader(); await considerEntries(); }

export async function runOobOrbOrdersOnce() { return svc.runOnce({ reconcile, syncExits, considerEntries: entriesStep }); }
export function startOobOrbOrders() {
  svc.start(runOobOrbOrdersOnce);
  console.log(`[oobOrbOrders] started (poll ${OOB_ORB_ORDERS.pollMs} ms; Sim1 Out-of-Balance ORB-30m MNQ/MES Risk-Switch, enabled=${OOB_ORB_ORDERS.enabled})`);
}
export function stopOobOrbOrders() { svc.stop(); }
export function getOobOrbOrdersStatus() { return svc.status(); }
