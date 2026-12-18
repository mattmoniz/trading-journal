// VOL_CONTROL_CLOSE_LONG / _SHORT and VOL_CONTROL_CLOSE_MES_LONG / _SHORT on Sim1 (2026-12-08, register row 400, docs/VOL_CONTROL_SIM1_DESIGN_20261208.md,
// docs/VOL_CONTROL_MES_SIM1_DESIGN_20261208.md). Two separate seats on the SIMULATED account only:
//   - NQ seat:  1 MNQ ($2/pt), px_ref = latest NQ bar close, 0.15 x NQ ADR20 stop, 1.0 x NQ ADR20 far target, out 16:00.
//   - MES seat: 1 MES ($5/pt), same frozen rule & side, 0.15 x ES ADR20 protective stop from ENTRY FILL price, out 16:00 clock timeout (never walked on NQ bars);
//               actual_pnl from broker entry/exit fills ($5/pt - $2 RT) in the closing transaction.
// This service (1) starts both live readers (root 'NQ' and root 'ES') at 15:49:00-15:49:40 ET and (2) turns each event row into ONE ordinary active_setups row.
//
// NOT the judged record: Sim1 fills are for seeing the trade and measuring close fills. The judgment stays with the nightly paper log (scripts/edge_plan/vol_control_forward.py,
// read at 60 NQ trades). Both seats are exempt from the roster / SETUP_STATUS sets and from the Sim1 on/off switch on a simulated profile only (setupTypes.js isAmtTellSimExempt,
// sim1SwitchGate.js), are on SIM1_TRADE_ROSTER as trials, are NOT in MARKET_MECHANICS_PREFIXES, and are demoted / blind-masked in tournament / leaderboard / unified account.
//
// Safety: fresh events only (maxAgeSec 30 from 15:50:00); NQ px_ref = latest NQ bar close within 2 min (ES px_ref = live ESH/M/U/Z .scid close of the traded contract within 2 min, sierraChart/liveEsRef.js, since 2026-12-17; else SKIPPED_PRICE_CHECK);
// kill switch armed; early close blocked; per-root busy (an MNQ position never makes MES busy and vice versa) -> SKIPPED_BUSY SHADOW row; STALE reader row -> no trade + VCR_STALE alarm.
// Self-pauses for the day on VCR_GENERIC_RESOLUTION, VCR_UNFLATTENED, VCR_DOUBLE_ENTRY, or VCR_MES_MISSING_FILL.
import { spawn } from 'child_process';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { computeFireTags, FIRE_TAG_COLS, fireTagValues } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { getBetClass, VOL_CONTROL_CLOSE_MES_PREFIX, VOL_CONTROL_CLOSE_PREFIX } from '../config/setupTypes.js';
import { instrumentForSetupType } from '../config/instruments.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from './setupEligibility.js';
import { createStrategyService, guardShadowSql, isBusyAcrossFamilies, requestImmediateSweep as coreImmediateSweep } from './strategyOrderCore.js';
import { etClock, isSimProfile } from './openHalfHourOrders.js';
import { liveEsClose } from './sierraChart/liveEsRef.js';

export { etClock, isSimProfile };

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.join(__dirname, '..', '..');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'edge_plan', 'vol_control_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');

export const VOL_CONTROL_CLOSE_ORDERS = {
  enabled: true,
  pollMs: 2000,
  root: 'NQ',
  roots: ['NQ', 'ES'],
  orderRoots: ['NQ', 'ES'],   // 2026-12-14 (user 'Approved' + 'Yes please do after the restart'): MES orders back on (was MNQ only since the 12-12 prop mirror)
  maxStopUsd: null,     // 2026-12-14 (same user word): uncapped on Sim1 (the 12-12 $200 prop-mirror cap benched it at ADR20 ~650-890; cv-145)
  maxAgeSec: 30,
  readerStartSec: 15 * 3600 + 49 * 60,
  readerLastStartSec: 15 * 3600 + 49 * 60 + 40,
  readerTimeoutMs: 120000,
  lastCloseMaxAgeMin: 2,
  stopAdrFrac: 0.15,
  targetAdrFrac: 1.0,
  tick: 0.25,
  allowSameDirectionStack: false,
  stackOntoWinners: true,   // 2026-12-17 (row 651, user 'Yes build it'): same side may stack onto WINNING MNQ positions when STACK_ONTO_WINNERS.enabled (stackOntoWinners.js)
  immediateSweep: true,
};
export const T1_LABEL = 'VOL-CONTROL CLOSE: stop 0.15 ADR20, far 1.0 ADR20, out 16:00 (volControlCloseOrders.js)';
export const T1_LABEL_MES = 'VOL-CONTROL CLOSE MES: stop 0.15 ES ADR20 from fill, out 16:00 (volControlCloseOrders.js)';
export const setupTypeOf = (dir, root = 'NQ') => `${root === 'ES' ? VOL_CONTROL_CLOSE_MES_PREFIX : VOL_CONTROL_CLOSE_PREFIX}${Number(dir) === 1 ? 'LONG' : 'SHORT'}`;
const TYPE_LIKE = 'VOL\\_CONTROL\\_CLOSE\\_%';
const MES_TYPE_LIKE = 'VOL\\_CONTROL\\_CLOSE\\_MES\\_%';
const roundTick = (x, tick = VOL_CONTROL_CLOSE_ORDERS.tick) => Math.round(Math.round(Number(x) / tick) * tick * 100) / 100;

/** Pure: start the reader now? Once per session, weekdays, inside 15:49:00-15:49:40 ET, only while enabled and with no event row for today yet. */
export function shouldStartReader({ clock, startedDate, hasEvent, enabled }, cfg = VOL_CONTROL_CLOSE_ORDERS) {
  if (!enabled || hasEvent || startedDate === clock.date) return false;
  if (clock.dow === 0 || clock.dow === 6) return false;
  return clock.sec >= cfg.readerStartSec && clock.sec <= cfg.readerLastStartSec;
}

/** Pure: the active_setups INSERT (NQ: px_ref = latest NQ bar close, stop = 0.15 x NQ ADR20, far target = 1.0 x NQ ADR20;
 *  MES: px_ref = latest ES reference close, stop distance = 0.15 x ES ADR20 applied from ENTRY FILL price in reconciliation/protection). */
export function buildInsert(e, lastClose, fireTags = null, cfg = VOL_CONTROL_CLOSE_ORDERS) {
  const dir = Number(e.dir), adr20 = Number(e.adr20);
  if (!(dir === 1 || dir === -1) || e.adr20 == null || !Number.isFinite(adr20) || !(adr20 > 0)) return null;
  if (lastClose == null || !Number.isFinite(Number(lastClose)) || !(Number(lastClose) > 0)) return null;
  const root = e.root || cfg.root;
  const entry = roundTick(lastClose, cfg.tick);
  const stop = roundTick(entry - dir * cfg.stopAdrFrac * adr20, cfg.tick);
  const t1 = roundTick(entry + dir * cfg.targetAdrFrac * adr20, cfg.tick);
  if (!(entry > 0) || (dir === 1 ? !(stop < entry && t1 > entry) : !(stop > entry && t1 < entry))) return null;
  const setupType = setupTypeOf(dir, root);
  const label = root === 'ES' ? T1_LABEL_MES : T1_LABEL;
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE','ACTIVE',$5,$5,$6,$7,$8,$5,NULL, ${FIRE_TAG_COLS.map((_, i) => `$${9 + i}`).join(', ')}, $${9 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [e.trade_date, setupType, e.fired_at, e.expires_at, entry, stop, t1, label, ...fireTagValues(fireTags || {}), getBetClass(setupType)];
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
  const root = e.root || cfg.root;
  if (Array.isArray(cfg.orderRoots) && !cfg.orderRoots.includes(root)) {
    return { action: 'SKIP', state: 'SKIPPED_MES_OFF' };
  }
  if (cfg.maxStopUsd != null) {
    const inst = instrumentForSetupType(setupTypeOf(e.dir, root));
    const stopUsd = cfg.stopAdrFrac * Number(e.adr20) * inst.dollarsPerPoint;
    if (stopUsd > cfg.maxStopUsd) return { action: 'SKIP', state: 'SKIPPED_STOP_CAP' };
  }
  if (ctx.lastClose == null || !Number.isFinite(Number(ctx.lastClose)) || !(Number(ctx.lastClose) > 0)) {
    return { action: 'SKIP', state: 'SKIPPED_PRICE_CHECK' };
  }
  if (ctx.busy) return { action: 'SKIP', state: 'SKIPPED_BUSY' };
  if (ctx.rosterLogOnly) return { action: 'SKIP', state: SIM1_TRADE_ROSTER.reason };
  return { action: 'INSERT' };
}

const makeReaderState = () => ({ startedDate: null, running: false, lastExit: null, lastLine: null });
const readers = { NQ: makeReaderState(), ES: makeReaderState() };
const svc = createStrategyService({
  logName: 'volControlCloseOrders',
  cfg: VOL_CONTROL_CLOSE_ORDERS,
  pauseKindSql: "kind LIKE 'VCR\\_%' AND kind NOT IN ('VCR_READER', 'VCR_STALE')",
  statusExtra: () => ({ reader: readers.NQ, readers }),
});
const { state, raiseAlarm } = svc;

export function requestImmediateSweep(setupId, deps = {}) { return coreImmediateSweep('volControlCloseOrders', setupId, deps); }

/** Start the reader for today's session (waits for 15:50:02 ET, writes ONE vol_control_events row, exits). spawnFn is injectable for the test. */
export function startReader(clock, { spawnFn = spawn, cfg = VOL_CONTROL_CLOSE_ORDERS, root = cfg.root } = {}) {
  const rd = readers[root] || (readers[root] = makeReaderState());
  rd.startedDate = clock.date; rd.running = true; rd.lastExit = null; rd.lastLine = null;
  let child;
  try { child = spawnFn(PYTHON_BIN, ['-I', '-W', 'ignore', READER_PY, 'fire', '--root', root], { cwd: REPO_ROOT, stdio: ['ignore', 'pipe', 'pipe'] }); }
  catch (err) { rd.running = false; rd.lastExit = `spawn failed: ${err.message}`; raiseAlarm('VCR_READER', { date: clock.date, root, error: String(err.message).slice(0, 200) }, false); return null; }
  let out = '', errOut = '';
  const timer = setTimeout(() => { try { child.kill('SIGKILL'); } catch { /* already gone */ } }, cfg.readerTimeoutMs);
  child.stdout?.on('data', (b) => { out = (out + b).slice(-4000); });
  child.stderr?.on('data', (b) => { errOut = (errOut + b).slice(-2000); });
  child.on('error', (err) => { clearTimeout(timer); rd.running = false; rd.lastExit = `error: ${err.message}`; raiseAlarm('VCR_READER', { date: clock.date, root, error: String(err.message).slice(0, 200) }, false); });
  child.on('exit', (code, signal) => {
    clearTimeout(timer); rd.running = false; rd.lastExit = signal ? `signal ${signal}` : `code ${code}`; rd.lastLine = out.trim().split('\n').pop()?.slice(0, 600) || null;
    if (code === 0) console.log(`[volControlCloseOrders] reader (${root}) finished: ${rd.lastLine}`);
    else raiseAlarm('VCR_READER', { date: clock.date, root, exit: rd.lastExit, stderr: errOut.trim().slice(-300) }, false);
  });
  console.log(`[volControlCloseOrders] reader (${root}) started for ${clock.date} (pid ${child.pid}); it decides at 15:50:02 ET`);
  return child;
}

async function maybeStartReader(now = new Date()) {
  const clock = etClock(now);
  if (clock.sec < VOL_CONTROL_CLOSE_ORDERS.readerStartSec || clock.sec > VOL_CONTROL_CLOSE_ORDERS.readerLastStartSec) return;
  const enabled = VOL_CONTROL_CLOSE_ORDERS.enabled && !state.selfPaused && isSimProfile();
  for (const root of VOL_CONTROL_CLOSE_ORDERS.roots) {
    const rd = readers[root] || (readers[root] = makeReaderState());
    const hasEvent = (await query(`SELECT 1 FROM vol_control_events WHERE root = $1 AND trade_date = $2::date LIMIT 1`, [root, clock.date])).rows.length > 0;
    if (shouldStartReader({ clock, startedDate: rd.startedDate, hasEvent, enabled })) startReader(clock, { root });
  }
}

async function lastBarClose(root = 'NQ', cfg = VOL_CONTROL_CLOSE_ORDERS) {
  if (root === 'ES') {
    // 2026-12-17 (user 'Yes fix mes'; decision vol_control_mes_trigger_basis_20261217): the live ES close of the TRADED front-month contract from Sierra's .scid tail,
    // same freshness bound as the NQ path. Was the stitched research store's last close (back-adjusted, refreshed nightly): 12-10 7275 / 12-11 7040.25 / 12-15 7014
    // against ESH27 7132.50 / 7143.50 / 6987.25 at 15:49. No live price = null = SKIPPED_PRICE_CHECK (fail closed). The 15:50 reader (vol_control_live.py fire) is unchanged.
    return liveEsClose(etClock().date, { maxAgeSec: cfg.lastCloseMaxAgeMin * 60 });
  }
  const r = await query(`SELECT close::float AS c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= NOW()::timestamp - make_interval(mins => $1) AND ts <= NOW()::timestamp ORDER BY ts DESC LIMIT 1`, [cfg.lastCloseMaxAgeMin]);
  return r.rows[0]?.c ?? null;
}

/** The entry loop. deps are injectable so scripts/test_vol_control_close_orders.mjs can run the WHOLE loop against the real schema inside a rolled-back transaction. */
export async function considerEntries(deps = {}) {
  const cfg = VOL_CONTROL_CLOSE_ORDERS;
  const {
    q = query,
    roots = cfg.roots,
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
    FROM vol_control_events WHERE root = ANY($1) AND setup_id IS NULL AND link_status IS NULL ORDER BY fired_at, id`, [roots])).rows;
  const idOf = async (e, setupType) => (await q(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type = $3`, [e.trade_date, e.fired_at, setupType])).rows[0]?.id ?? null;
  for (const e of rows) {
    const mark = (status, setupId = null) => q(`UPDATE vol_control_events SET link_status = $2, setup_id = $3, linked_at = NOW()::timestamp WHERE id = $1 AND link_status IS NULL`, [e.id, String(status).slice(0, 24), setupId]);
    if (e.state === 'STALE') {
      await alarmFn('VCR_STALE', { date: e.trade_date, root: e.root, es_last_date: e.es_last_date ?? null, why: e.why ?? 'ES stitched store stale' }, false);
    }
    if (e.is_old) { await mark('SKIPPED_LATE'); continue; }
    const tradeable = e.state === 'OK' && (e.action === 'LONG' || e.action === 'SHORT');
    const setupType = tradeable ? setupTypeOf(e.dir, e.root) : null;
    if (tradeable) {
      const existing = await idOf(e, setupType);
      if (existing) { await mark('LINKED', existing); state.linked++; continue; }
    }
    const off = offFn();
    const lastClose = tradeable ? await lastCloseFn(e.root) : null;
    const needsCtx = tradeable && !off;
    const decision = decideEntry(e, {
      off,
      sim: simFn(),
      armed: armedFn(),
      earlyClose: needsCtx ? earlyCloseFn() : false,
      lastClose,
      busy: needsCtx ? await busyFn(e.dir, { root: e.root, allowSameDirection: !!cfg.allowSameDirectionStack , stackOntoWinners: cfg.stackOntoWinners === true }) : false,
      rosterLogOnly: needsCtx ? rosterFn(setupType) : false,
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
      console.log(`[volControlCloseOrders] ${setupType} ${decision.state} -> ${sid ? `SHADOW row setup_id=${sid}` : 'no row'} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      continue;
    }
    if (!ins) { await mark('SKIPPED_GEOMETRY'); continue; }
    const r = await q(ins.sql, ins.params);
    const id = r.rows[0]?.id ?? await idOf(e, ins.setupType);
    if (!id) { await mark('SKIPPED_DUP'); continue; }
    await mark('LINKED', id); state.linked++;
    if (cfg.immediateSweep) sweepFn(id);
    console.log(`[volControlCloseOrders] ${ins.setupType} setup_id=${id} entry ~${ins.entry} stop ${ins.stop} target ${ins.t1} out ${e.expires_at} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
    try { await timelineFn({ id, trade_date: e.trade_date, setup_type: ins.setupType, fired_at: e.fired_at, entry_zone_low: ins.entry, stop_level: ins.stop, t1_level: ins.t1, t1_label: e.root === 'ES' ? T1_LABEL_MES : T1_LABEL, resolution: null, historical_win_rate: null }); } catch { /* timeline is display only */ }
  }
}

let tick = 0;
async function reconcile() {
  const sec = etClock().sec, near = sec >= 15 * 3600 + 45 * 60 && sec <= 16 * 3600 + 10 * 60;
  if (!near && (tick++ % 15) !== 0) return;
  state.problem = null;
  await svc.checkGenericResolution(TYPE_LIKE, 'VCR_GENERIC_RESOLUTION', { activeOriginOnly: true });
  await svc.checkUnflattened(TYPE_LIKE, 'VCR_UNFLATTENED');
  // Check double entry PER SEAT so an NQ seat + an MES seat open simultaneously is never flagged as a double entry.
  const nqActive = (await query(`SELECT id FROM active_setups WHERE setup_type IN ('VOL_CONTROL_CLOSE_LONG', 'VOL_CONTROL_CLOSE_SHORT') AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows;
  if (nqActive.length > 1) await raiseAlarm('VCR_DOUBLE_ENTRY', { seat: 'NQ', active_rows: nqActive.length }, true);
  const mesActive = (await query(`SELECT id FROM active_setups WHERE setup_type IN ('VOL_CONTROL_CLOSE_MES_LONG', 'VOL_CONTROL_CLOSE_MES_SHORT') AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows;
  if (mesActive.length > 1) await raiseAlarm('VCR_DOUBLE_ENTRY', { seat: 'MES', active_rows: mesActive.length }, true);
  const missingMes = (await query(`SELECT a.id FROM active_setups a JOIN order_placements e ON e.setup_id = a.id AND e.purpose = 'ENTRY' WHERE a.setup_type LIKE '${MES_TYPE_LIKE}' AND a.origin_status = 'ACTIVE' AND a.status = 'ACTIVE' AND e.status = 'FILLED' AND a.expires_at IS NOT NULL AND a.expires_at < NOW()::timestamp - interval '3 minutes'`)).rows;
  for (const r of missingMes) await raiseAlarm('VCR_MES_MISSING_FILL', { setup_id: r.id }, true);
  if (state.selfPaused && !state.problem) state.problem = `self-paused: ${state.selfPaused}`;
}
async function syncExits() { /* NQ exits: broker stop + resolveSetups.js QUIET branch; MES exits: broker stop (0.15 ES ADR20 from entry fill) + 16:00 clock flatten by sweepExits() */ }
async function entriesStep() { await maybeStartReader(); await considerEntries(); }

export async function runVolControlCloseOrdersOnce() { return svc.runOnce({ reconcile, syncExits, considerEntries: entriesStep }); }
export function startVolControlCloseOrders() { svc.start(runVolControlCloseOrdersOnce); console.log(`[volControlCloseOrders] started (poll ${VOL_CONTROL_CLOSE_ORDERS.pollMs} ms; Sim1 orders for the vol-control close rule NQ+MES, enabled=${VOL_CONTROL_CLOSE_ORDERS.enabled})`); }
export function stopVolControlCloseOrders() { svc.stop(); }
export function getVolControlCloseOrdersStatus() { return svc.status(); }
