// Shared skeleton of the three "strategy -> Sim1 orders" services (amtTellOrders.js, vacuumLiveOrders.js, turnSignalOrders.js). Fable audit F26, 2026-11-11.
// Each service writes ordinary active_setups rows and lets orderSweep.js / reconciliation.js / protection.js do everything broker-side; what they had in common was
// copied three times: the in-memory state + alarm + self-pause, the 4-step poll runner, the status shape, last NQ close, the generic misfire checks and (vacuum/turn)
// the event-table entry/exit loops. A fix to one (the F02 stuck-flag class of bug) had to be made three times. It now lives here ONCE.
// What stays in each service on purpose: the pure decideEntry / decideExit / buildInsert (the strategy), isBusy for the tell (its own scope), the tell's override and
// day-state logic, and the order of its reconcile checks. NOTHING in here submits an order. Behaviour is identical to the three originals (same SQL text, same order
// of steps, same log lines apart from the service name); scripts/test_{amt_tell,vacuum_live,turn_signal}_orders.mjs are the safety net.
import { query } from '../db.js';
import { computeFireTags } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { MAX_CONCURRENT_POSITIONS } from './sierraChart/reconciliation.js';
import { eventBlackoutNow, recordWouldBlock } from './eventBlackout.js';
import { getSim1StepdownState } from './setupEligibility.js';
import { isEarlyCloseEntryBlocked } from './earlyCloseFlatten.js';
import { symbolIsRootSql } from '../config/instruments.js';

export const RESOLVE_SQL = `UPDATE active_setups SET status = 'RESOLVED', resolution = $2, resolution_method = $3, actual_pnl = $4, price_at_resolution = $5, resolved_at = $6, updated_at = NOW()
                           WHERE id = $1 AND status = 'ACTIVE' AND resolved_at IS NULL RETURNING id`;
export const etMinOf = (ts) => Number(String(ts).slice(11, 13)) * 60 + Number(String(ts).slice(14, 16));

export async function lastNqClose() {
  const r = await query(`SELECT close::float AS c FROM price_bars_primary WHERE symbol='NQ' AND ts >= NOW()::timestamp - interval '10 minutes' AND ts <= NOW()::timestamp ORDER BY ts DESC LIMIT 1`);
  return r.rows[0]?.c ?? null;
}

/** Busy check for the vacuum and turn services (the tell keeps its own narrower isBusy). With no direction: busy while ANY vacuum / turn / tell row is ACTIVE or any
 * broker position is open (the original one-position-at-a-time rule). With a direction (1 / -1 / 'LONG' / 'SHORT'; user 2026-11-12: "If a trade is open and another fires in
 * the same direction ... let the second trade fire"): busy only when an ACTIVE row or an open position is in the OPPOSITE direction, so same-direction trades stack (each keeps
 * its own stop; reconciliation.checkEntryGates still blocks opposite positions and caps the count at MAX_CONCURRENT_POSITIONS). An open position whose side is unknown counts as busy. */
/** Pure (exported for the test): turn a strategy service's ACTIVE INSERT into its SHADOW-counterfactual twin with suppression_reason = GUARD_<STATE>; null if the shape is unexpected. */
export function guardShadowSql(sql, state) {
  if (typeof sql !== 'string' || typeof state !== 'string' || !state) return null;
  if (sql.split("'ACTIVE','ACTIVE'").length !== 2 || sql.split(',$5,NULL,').length !== 2) return null;
  const reason = state.startsWith('GUARD_') ? state : `GUARD_${state}`;
  if (!/^[A-Z0-9_]+$/.test(reason)) return null;
  return sql.replace("'ACTIVE','ACTIVE'", "'ACTIVE','SHADOW'").replace(',$5,NULL,', `,$5,'${reason}',`);
}
/** Pure (exported for the test): turn a strategy service's ACTIVE INSERT into its SHADOW-counterfactual twin for a Sim1-demoted type; null if the shape is unexpected. */
export function demotedShadowSql(sql) {
  return guardShadowSql(sql, 'SIM1_DEMOTED');
}
/** Fire-and-forget: one coalesced order sweep right after a strategy service has written its ACTIVE row, so the entry does not wait for the next sweep poll. Never throws
 * (the next poll places the order). One copy for every service (2026-12-06; openHalfHourOrders, breakRunOrders and grindUpShadow each delegate here). deps are for the tests. */
export function requestImmediateSweep(logName, setupId, { sweepFn = null, clientFn = null } = {}) {
  return (async () => {
    const sweep = sweepFn || (await import('./sierraChart/orderSweep.js')).sweepRealOrders;
    const client = clientFn ? clientFn() : (await import('./sierraChart/connectionManager.js')).getClient();
    await sweep(client);
  })().catch((err) => console.error(`[${logName}] immediate sweep after setup_id=${setupId} failed (the next poll will place it):`, err.message));
}
// Per-root busy lists (2026-12-13, gold step 1; 2026-12-14 all Sim1 index seats included + optional allowSameDirection=false for MAX 1 per root):
// MNQ, MES, MGC, MCL and M2K never block each other, neither by setup type nor by the broker position (order_placements.symbol).
// MCL (2026-12-14, docs/CRUDE_API_SIM1_DESIGN_20261214.md section 9 item 2) has its own list. A root this function does not know THROWS (fail closed): the old default sent every unknown root to the MNQ list, which is how a new instrument silently becomes MNQ.
const BUSY_ROOT_MAP = Object.freeze({ NQ: 'MNQ', MNQ: 'MNQ', ES: 'MES', MES: 'MES', GC: 'MGC', MGC: 'MGC', GOLD: 'MGC', CL: 'MCL', MCL: 'MCL', RTY: 'M2K', M2K: 'M2K' });   // RTY / M2K (2026-12-15, register row 593): the Russell micro has its own list, never the MNQ one
export const BUSY_ROOT_OF = (root) => {
  if (root == null) return 'MNQ';   // the caller passed no root (the legacy NQ-family default)
  const r = BUSY_ROOT_MAP[root];
  if (!r) throw new Error(`isBusyAcrossFamilies: unknown root ${JSON.stringify(root)} (add it to BUSY_ROOT_MAP / BUSY_SETUP_SQL)`);
  return r;
};
export const BUSY_SETUP_SQL = {
  MES: `SELECT setup_type FROM active_setups WHERE (setup_type LIKE 'VOL\\_CONTROL\\_CLOSE\\_MES\\_%' OR setup_type LIKE 'OOB\\_ORB\\_MES\\_%' OR setup_type LIKE 'EXPIRY\\_FRIDAY\\_MES\\_%' OR setup_type LIKE 'EXPIRY\\_WEEK\\_AM\\_MES\\_%' OR setup_type LIKE 'PAYROLLS\\_AM\\_MES\\_%' OR setup_type LIKE 'RETAIL\\_EVE\\_MES\\_%') AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`,
  M2K: `SELECT setup_type FROM active_setups WHERE setup_type LIKE 'PAYROLLS\\_AM\\_M2K\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`,
  MGC: `SELECT setup_type FROM active_setups WHERE (setup_type LIKE 'GOLD\\_MONTH\\_%' OR setup_type LIKE 'GOLD\\_AUCTION\\_%') AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`,
  MCL: `SELECT setup_type FROM active_setups WHERE setup_type LIKE 'CRUDE\\_API\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`,
  MNQ: `SELECT setup_type FROM active_setups WHERE (setup_type LIKE 'VACUUM\\_EXP\\_%' OR setup_type LIKE 'AMT\\_TELL\\_%' OR setup_type LIKE 'ODTE\\_ORB\\_%' OR setup_type LIKE 'OOB\\_ORB\\_%' OR setup_type LIKE 'NOISE\\_BAND\\_%' OR setup_type LIKE 'GAP\\_REVERSAL\\_%' OR setup_type LIKE 'BREAK\\_RUN\\_%' OR setup_type LIKE 'STRONG\\_OPEN\\_%' OR setup_type LIKE 'VOL\\_CONTROL\\_CLOSE\\_%' OR setup_type LIKE 'EXPIRY\\_FRIDAY\\_%' OR setup_type LIKE 'EXPIRY\\_WEEK\\_AM\\_%' OR setup_type LIKE 'PAYROLLS\\_AM\\_NQ\\_%' OR setup_type LIKE 'RETAIL\\_EVE\\_NQ\\_%') AND setup_type NOT LIKE 'OOB\\_ORB\\_MES\\_%' AND setup_type NOT LIKE 'VOL\\_CONTROL\\_CLOSE\\_MES\\_%' AND setup_type NOT LIKE 'EXPIRY\\_FRIDAY\\_MES\\_%' AND setup_type NOT LIKE 'EXPIRY\\_WEEK\\_AM\\_MES\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`,
};
// stackOntoWinners (2026-12-17, register row 651, server/services/stackOntoWinners.js): an opted-in seat on the MNQ root, with the one-position rule
// (allowSameDirection false), asks stackCheck instead: same side allowed only onto WINNING open positions. Off (STACK_ONTO_WINNERS.enabled false): unchanged.
// BREAK_RUN_ on the MNQ list (2026-12-17, the user's one-position rule for break and run): other seats see a break trade from its ACTIVE row, not only once it fills.
export async function isBusyAcrossFamilies(direction = null, { root = 'NQ', allowSameDirection = true, stackOntoWinners = false } = {}) {
  if (stackOntoWinners && !allowSameDirection && direction != null && BUSY_ROOT_OF(root) === 'MNQ') {
    const S = await import('./stackOntoWinners.js');   // dynamic: stackOntoWinners imports this module
    if (S.STACK_ONTO_WINNERS.enabled) return (await S.stackCheck(direction, { root })).busy;
  }
  const d = !allowSameDirection
    ? null
    : (direction === 1 || direction === 'LONG' ? 'LONG' : direction === -1 || direction === 'SHORT' ? 'SHORT' : null);
  const r = BUSY_ROOT_OF(root);
  const a = await query(BUSY_SETUP_SQL[r]);
  if (d == null) { if (a.rows.length) return true; }
  else if (a.rows.some((r) => !r.setup_type.endsWith(`_${d}`))) return true;                     // an opposite-direction (or unclassifiable) row is open
  const o = await query(`SELECT side, purpose FROM order_placements WHERE position_open = TRUE AND ${symbolIsRootSql(r)}`);   // per-symbol/root: MNQ, MES, MGC and MCL never block each other
  if (d == null) return o.rows.length > 0;
  const want = d === 'LONG' ? 'BUY' : 'SELL';
  return o.rows.some((r) => r.purpose !== 'ENTRY' || r.side !== want);                             // an opposite-side entry, or a non-entry row holding the position, blocks
}

/**
 * The service shell. cfg = the service's own config object (read live: .enabled, .pollMs); pauseKindSql = the WHERE fragment over amt_tell_alarms.kind that restores the
 * day's self-pause after a restart; statusExtra() = fields added to the status object (tracks / override);
 * pauseSinceSql = the lower bound of the restore (default: today's midnight; an overnight seat passes its SESSION start, 18:00 ET, so a pause raised Tuesday evening survives a Wednesday restart).
 */
export function createStrategyService({ logName, cfg, pauseKindSql, statusExtra = () => ({}), onStart = null, pauseSinceSql = 'CURRENT_DATE::timestamp' }) {
  const state = { lastRunAt: null, lastError: null, selfPaused: null, runs: 0, linked: 0, skipped: 0, resolved: 0, problem: null };
  const alarmSeen = new Map();
  let timer = null, running = false;

  async function raiseAlarm(kind, detail, pause) {
    const key = kind + JSON.stringify(detail);
    if (!alarmSeen.has(key)) {
      alarmSeen.set(key, Date.now());
      console.error(`[${logName}] ALARM ${kind}`, detail);
      await query(`INSERT INTO amt_tell_alarms (at, kind, detail) VALUES (NOW()::timestamp, $1, $2)`, [kind.slice(0, 30), JSON.stringify(detail)]).catch(() => {});   // shared alarm table
    }
    state.problem = `${kind} ${JSON.stringify(detail)}`;
    if (pause && !state.selfPaused) { state.selfPaused = `${kind} at ${new Date().toISOString()}`; console.error(`[${logName}] SELF-PAUSED (no new entries; exits keep being managed): ${state.selfPaused}`); }
  }

  // The self-pause survives a restart: any pausing alarm raised today (ET) re-pauses the service until the next trading day (clear it deliberately by deleting today's alarm rows).
  async function loadPause() {
    if (state.selfPaused) return;
    const r = (await query(`SELECT kind FROM amt_tell_alarms WHERE ${pauseKindSql} AND at >= ${pauseSinceSql} ORDER BY at DESC LIMIT 1`)).rows[0];
    if (r) { state.selfPaused = `${r.kind} (restored from today's alarms)`; console.error(`[${logName}] SELF-PAUSED on start: ${state.selfPaused}`); }
  }

  /** Generic misfire checks (same SQL as the three originals); a service composes its reconcile() from these in its own order. */
  async function checkGenericResolution(typeLike, kind, { activeOriginOnly = false } = {}) {   // activeOriginOnly (J80 fix 4): ODTE_ORB writes SHADOW rows into active_setups; a SHADOW MTM must not self-pause live entries
    const generic = (await query(`SELECT id, resolution, resolution_method FROM active_setups WHERE setup_type LIKE '${typeLike}' AND trade_date >= CURRENT_DATE - 1 AND status IN ('RESOLVED','EXPIRED','INVALIDATED')${activeOriginOnly ? " AND origin_status = 'ACTIVE'" : ''}
                                AND (resolution_method IN ('MARK_TO_MARKET','RECOVERY_MTM') OR resolution = 'INVALIDATED')`)).rows;
    for (const r of generic) await raiseAlarm(kind, { setup_id: r.id, resolution: r.resolution, method: r.resolution_method }, true);
  }
  async function checkUnflattened(typeLike, kind) {
    const unflat = (await query(`SELECT a.id FROM active_setups a JOIN order_placements o ON o.setup_id = a.id AND o.purpose = 'ENTRY' WHERE a.setup_type LIKE '${typeLike}' AND a.status IN ('RESOLVED','EXPIRED')
                                AND o.position_open = TRUE AND a.resolved_at < NOW()::timestamp - interval '3 minutes'`)).rows;   // resolved, entry filled, but the broker position is still open: the flatten never went out
    for (const r of unflat) await raiseAlarm(kind, { setup_id: r.id }, true);
  }
  // allowSameDirection (2026-11-15, outside review by Gemini Hydrogen High): the busy rule has let same-direction vacuum / turn rows stack since 2026-11-12 (user), so a second ACTIVE row in
  // the SAME direction is no misfire; the old `> 1` check would have self-paused the service for the day on the first stack. With it set, a double entry is an OPPOSITE-direction pair or
  // more rows than the position cap. The tell keeps its strict one-row rule (its own isBusy).
  async function checkDoubleEntry(typeLike, kind, { allowSameDirection = false } = {}) {
    const rows = (await query(`SELECT setup_type FROM active_setups WHERE setup_type LIKE '${typeLike}' AND status = 'ACTIVE' AND origin_status = 'ACTIVE'`)).rows;
    if (!allowSameDirection) { if (rows.length > 1) await raiseAlarm(kind, { active_rows: rows.length }, true); return; }
    const longs = rows.filter((r) => r.setup_type.endsWith('_LONG')).length, shorts = rows.filter((r) => r.setup_type.endsWith('_SHORT')).length;
    if ((longs > 0 && shorts > 0) || rows.length > MAX_CONCURRENT_POSITIONS) await raiseAlarm(kind, { active_rows: rows.length, longs, shorts }, true);
  }
  async function checkStuckActive(eventTable, kind) {
    const stuck = (await query(`SELECT a.id FROM active_setups a JOIN ${eventTable} e ON e.active_setup_id = a.id WHERE a.status = 'ACTIVE' AND e.outcome_at IS NOT NULL AND e.outcome_at < NOW()::timestamp - interval '3 minutes'`)).rows;
    for (const r of stuck) await raiseAlarm(kind, { setup_id: r.id }, true);
  }

  /** Event-table exit loop (vacuum, turn): resolve every ACTIVE row whose event outcome the detector has written. */
  async function syncEventExits(eventTable, decideExit) {
    const rows = (await query(`
      SELECT e.id, e.direction, e.entry_open::float AS entry_open, e.fwd30::float AS fwd30, e.net_nostop::float AS net_nostop, e.net_stop25::float AS net_stop25, e.exit_note, e.outcome_at::text AS outcome_at, a.id AS setup_id, a.origin_status, a.suppression_reason
      FROM ${eventTable} e JOIN active_setups a ON a.id = e.active_setup_id
      WHERE a.status = 'ACTIVE' AND a.resolved_at IS NULL AND e.outcome_at IS NOT NULL`)).rows;
    for (const e of rows) {
      const o = (await query(`SELECT purpose, status, filled_quantity, avg_fill_price::float AS avg_fill_price FROM order_placements WHERE setup_id = $1 AND purpose IN ('ENTRY','STOP')`, [e.setup_id])).rows;
      const entryRow = o.find((x) => x.purpose === 'ENTRY' && Number(x.filled_quantity) > 0);
      const guardShadow = e.origin_status === 'SHADOW' && String(e.suppression_reason || '').startsWith('GUARD_');
      const d = decideExit(e, { entryFilled: !!entryRow, avgFill: entryRow?.avg_fill_price ?? null, stopFilled: o.some((x) => x.purpose === 'STOP' && x.status === 'FILLED'), guardShadow });
      const r = await query(RESOLVE_SQL, [e.setup_id, d.resolution, d.method, d.pnl, d.exitPx, e.outcome_at]);   // TOCTOU-safe: the resolver backstop may have got there first
      if (r.rows.length) { state.resolved++; console.log(`[${logName}] resolved setup_id=${e.setup_id} ${d.resolution}/${d.method} pnl ${d.pnl}`); }
    }
  }

  /** Event-table entry loop (vacuum, turn). setupTypes = the two setup_type names this service writes; extraWhere = e.g. "AND kind = 'S2_IGNITION'". */
  async function considerEventEntries({ eventTable, extraWhere = '', setupTypes, decideEntry, buildInsert, isBusy, ctxExtra = null }) {   // ctxExtra (2026-11-12): optional async (e) => {...} merged into decideEntry's ctx
    const rows = (await query(`
      SELECT id, trade_date::text AS trade_date, track, direction, taken, fired_at::text AS fired_at, signal_close::float AS signal_close, entry_open::float AS entry_open, etr::float AS etr, outcome_at, (EXTRACT(EPOCH FROM (NOW()::timestamp - fired_at)))::float AS age_sec
      FROM ${eventTable} WHERE taken ${extraWhere} AND active_setup_id IS NULL AND order_state IS NULL AND trade_date >= CURRENT_DATE - 1 ORDER BY fired_at, id`)).rows;
    for (const e of rows) {
      const existing = (await query(`SELECT id FROM active_setups WHERE trade_date = $1 AND fired_at = $2 AND setup_type IN (${setupTypes.map((t) => `'${t}'`).join(', ')})`, [e.trade_date, e.fired_at])).rows[0];
      if (existing) { await query(`UPDATE ${eventTable} SET active_setup_id = $2, order_state = 'LINKED' WHERE id = $1 AND active_setup_id IS NULL`, [e.id, existing.id]); state.linked++; continue; }   // a crash between insert and link: re-link, never duplicate
      const off = state.selfPaused || !cfg.enabled;
      const earlyBlock = off ? null : isEarlyCloseEntryBlocked();
      const evb = (off || earlyBlock?.blocked) ? null : await eventBlackoutNow(); if (evb?.wouldBlock) await recordWouldBlock((e.direction === -1 || e.direction === 'SHORT' ? setupTypes.find((t) => t.endsWith('_SHORT')) : setupTypes.find((t) => t.endsWith('_LONG')) || setupTypes[0]) || setupTypes[0], evb.reason);   // 2026-11-15: scheduled-release blackout (eventBlackout.js); state fits order_state
      const decision = off ? { action: 'SKIP', state: 'SKIPPED_DISABLED' }
        : earlyBlock?.blocked ? { action: 'SKIP', state: 'SKIPPED_EARLY_CLOSE' }
        : evb?.blocked ? { action: 'SKIP', state: 'SKIPPED_EVENT' }
        : decideEntry(e, { ageSec: e.age_sec, busy: await isBusy(e.direction), lastClose: await lastNqClose(), armed: killSwitch.isArmed(), ...(ctxExtra ? await ctxExtra(e) : {}) });   // 2026-11-12: the event's direction (same-direction stacking)
      if (decision.action === 'SKIP') {
        const validGeom = (Number(e.direction) === 1 || Number(e.direction) === -1) && Number(e.etr) > 0 && Number.isFinite(Number(e.signal_close));
        if (validGeom && decision.state !== 'SKIPPED_NOSTOP' && decision.state !== 'SKIPPED_NOTTAKEN') {
          const fireTags = await computeFireTags(e.trade_date, e.track === 'RTH' ? 'RTH' : 'GLOBEX', etMinOf(e.fired_at));
          const { sql, params, setupType, entryAt } = buildInsert(e, fireTags);
          const shadowSql = guardShadowSql(sql, decision.state);
          if (shadowSql) {
            const sIns = await query(shadowSql, params);
            const sid = sIns.rows[0]?.id ?? (await query(`SELECT id FROM active_setups WHERE trade_date = $1 AND setup_type = $2 AND fired_at = $3`, [e.trade_date, setupType, entryAt])).rows[0]?.id;
            await query(`UPDATE ${eventTable} SET order_state = $2, active_setup_id = $3 WHERE id = $1 AND order_state IS NULL`, [e.id, decision.state, sid ?? null]);
            state.skipped++; console.log(`[${logName}] ${setupType} ${decision.state} -> SHADOW row setup_id=${sid} (event #${e.id})`); continue;
          }
        }
        await query(`UPDATE ${eventTable} SET order_state = $2 WHERE id = $1 AND order_state IS NULL`, [e.id, decision.state]); state.skipped++; continue;
      }
      const fireTags = await computeFireTags(e.trade_date, e.track === 'RTH' ? 'RTH' : 'GLOBEX', etMinOf(e.fired_at));
      const { sql, params, setupType, entryAt, stop, t1 } = buildInsert(e, fireTags);
      // Hydrogen J24 QA finding 2 (2026-11-22): never insert an ACTIVE row for a Sim1 step-down DEMOTED type (the order would be refused and the orphan ACTIVE row would block other trades via isBusy).
      // 2026-11-25 (user: demoted liquidity pulls were invisible as shadow trades and to every model, cv-125): a DEMOTED type still gets its row,
      // written as a SHADOW counterfactual (origin SHADOW, suppression GUARD_SIM1_DEMOTED) so it is never ordered, never counts in isBusy (origin ACTIVE only),
      // and syncEventExits resolves it with the detector's outcome (guardShadow path). If the INSERT shape is not the expected one, fall back to the old skip.
      if (getSim1StepdownState().demoted.has(setupType)) {
        const shadowSql = demotedShadowSql(sql);
        if (!shadowSql) { await query(`UPDATE ${eventTable} SET order_state = 'SKIPPED_DEMOTED' WHERE id = $1 AND order_state IS NULL`, [e.id]); state.skipped++; continue; }
        const sIns = await query(shadowSql, params);
        const sid = sIns.rows[0]?.id ?? (await query(`SELECT id FROM active_setups WHERE trade_date = $1 AND setup_type = $2 AND fired_at = $3`, [e.trade_date, setupType, entryAt])).rows[0]?.id;
        await query(`UPDATE ${eventTable} SET order_state = 'SKIPPED_DEMOTED', active_setup_id = $2 WHERE id = $1 AND order_state IS NULL`, [e.id, sid ?? null]);
        state.skipped++; console.log(`[${logName}] ${setupType} DEMOTED -> SHADOW row setup_id=${sid} (event #${e.id})`); continue;
      }
      const ins = await query(sql, params);
      const id = ins.rows[0]?.id ?? (await query(`SELECT id FROM active_setups WHERE trade_date = $1 AND setup_type = $2 AND fired_at = $3`, [e.trade_date, setupType, entryAt])).rows[0]?.id;
      if (!id) { await query(`UPDATE ${eventTable} SET order_state = 'SKIPPED_DUP' WHERE id = $1`, [e.id]); continue; }
      await query(`UPDATE ${eventTable} SET active_setup_id = $2, order_state = 'LINKED' WHERE id = $1 AND active_setup_id IS NULL`, [e.id, id]);
      state.linked++; console.log(`[${logName}] ${setupType} setup_id=${id} ${e.track} entry ~${e.signal_close} stop ${stop} (event #${e.id}, age ${Math.round(e.age_sec)} s)`);
      try { await dropToTimeline({ id, trade_date: e.trade_date, setup_type: setupType, fired_at: entryAt, entry_zone_low: e.signal_close, stop_level: stop, t1_level: t1, t1_label: 'NO_TARGET', resolution: null, historical_win_rate: null }); } catch { /* timeline is display only */ }
    }
  }

  /** steps = { reconcile, syncExits, considerEntries }; reconcile first: a fresh misfire must pause BEFORE any new entry is considered. */
  async function runOnce(steps) {
    if (running) return; running = true;
    try { await loadPause(); await steps.reconcile(); await steps.syncExits(); await steps.considerEntries(); state.lastError = null; }
    catch (e) { state.lastError = e.message; console.error(`[${logName}]`, e); }
    finally { running = false; state.lastRunAt = Date.now(); state.runs++; }
  }
  function start(runFn) { if (!timer) { timer = setInterval(runFn, cfg.pollMs); if (onStart) onStart(); } }
  function stop() { if (timer) { clearInterval(timer); timer = null; } }
  function status() {
    return { enabled: !!cfg.enabled && !state.selfPaused, configuredEnabled: !!cfg.enabled, ...statusExtra(), selfPaused: state.selfPaused, problem: state.problem || (state.lastError ? `orders service error: ${state.lastError}` : null),
             lastRunAgeSec: state.lastRunAt ? Math.round((Date.now() - state.lastRunAt) / 1000) : null, linked: state.linked, skipped: state.skipped, resolved: state.resolved };
  }
  return { state, raiseAlarm, loadPause, checkGenericResolution, checkUnflattened, checkDoubleEntry, checkStuckActive, syncEventExits, considerEventEntries, runOnce, start, stop, status };
}
