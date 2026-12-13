// Sim1 live order path for the 0DTE 'brick by brick' opening-range breakout forward test (hr-031 phase 2).
// Frozen rules + Amendment 1: docs/ODTE_ORB_SIM1_FORWARD_PREREG_20261125.md
// Design: scratch/hydrogen_queue_reports/J76.md
//
// Zero new order-submission or flatten code: writes ordinary active_setups rows and lets
// orderSweep.js (MARKET entry), reconciliation.js / protection.js (STOP at opposite OR), and
// resolveSetups.js / orderSweep.js sweepExits() (15:55 ET / early-close-5m flatten) execute on Sim1.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { query } from '../db.js';
import { etToday, shiftDays } from '../lib/dateMath.js';
import { getEarlyCloseMinute, getMarketStatus } from './marketCalendar.js';
import { getBetClass } from '../config/setupTypes.js';
import { LIVE_INSTRUMENT, symbolIsRootSql } from '../config/instruments.js';
import { FIRE_TAG_COLS, fireTagValues, computeFireTags } from './fireTags.js';
import { dropToTimeline } from './acdShared.js';
import { killSwitch } from './sierraChart/orderEligibility.js';
import { eventBlackoutNow, recordWouldBlock } from './eventBlackout.js';
import { SIM1_TRADE_ROSTER, getSim1StepdownState, isSim1RosterLogOnly } from './setupEligibility.js';
import { createStrategyService, etMinOf, RESOLVE_SQL } from './strategyOrderCore.js';
import { evaluateOdteRegimeGate, ODTE_REGIME_SUPPRESSION_REASON } from './odteRegimeGate.js';
const ODTE_REGIME_RETRY_SEC = 60;   // < maxAgeSec 150, so a failed-open order is still fresh

export { RESOLVE_SQL };

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ERRORS_FILE = path.resolve(__dirname, '../../scratch/server_errors.jsonl');

export const ODTE_ORB_ORDERS = {
  enabled: true,
  pollMs: 5000,
  maxTries: 2,
  dailyCapUsd: 500,
  t1PlaceholderDist: 5000,
  maxAgeSec: 150,
  lookbackIvDays: 60,
  topThirdQuantile: 2 / 3,
  orStartMin: 570,    // 09:30 ET
  orEndMin: 599,      // 09:59 ET
  entryStartMin: 600, // 10:00 ET
  entryEndMin: 930,   // 15:30 ET
  flatTimeET: '15:55:00',
  earlyCloseOffsetMin: 5, // Amendment 1: flatten 5 minutes before early close
};

const pad2 = (n) => String(n).padStart(2, '0');

export function minToHhmmss(totalMin) {
  const h = Math.floor(totalMin / 60);
  const m = totalMin % 60;
  return `${pad2(h)}:${pad2(m)}:00`;
}

/** Add 1 minute to a naive ET timestamp string 'YYYY-MM-DD HH:MM:SS'. */
export function addOneMinuteEt(tsStr) {
  const s = String(tsStr).slice(0, 19);
  const d = new Date(`${s.replace(' ', 'T')}Z`);
  d.setUTCMinutes(d.getUTCMinutes() + 1);
  return `${d.toISOString().slice(0, 10)} ${d.toISOString().slice(11, 19)}`;
}

/** Floor a naive ET timestamp string 'YYYY-MM-DD HH:MM:SS...' to minute start 'YYYY-MM-DD HH:MM:00'. */
export function floorMinuteEt(tsStr) {
  return `${String(tsStr).slice(0, 16)}:00`;
}

/** Epoch seconds of a naive ET timestamp string (treated consistently in UTC). */
export function etSecOf(tsStr) {
  return Math.floor(new Date(`${String(tsStr).slice(0, 19).replace(' ', 'T')}Z`).getTime() / 1000);
}

/** Expected prior NYSE trading date strictly before tradeDate, skipping weekends and market holidays. */
export function expectedPriorTradingDate(tradeDate) {
  let d = shiftDays(tradeDate, -1);
  for (let i = 0; i < 14; i++) {
    const dow = new Date(`${d}T12:00:00Z`).getUTCDay();
    const status = getMarketStatus(d);
    if (dow !== 0 && dow !== 6 && status?.type !== 'HOLIDAY') return d;
    d = shiftDays(d, -1);
  }
  return d;
}

/**
 * Pure: compute VIX1D/VIX top-third flag with pct_trailing(60) parity against scripts/vx_flow/daily_doors.py:61:
 *   pct = mean(x[:-1] < x[-1]) over 60 strictly prior dates vs expectedPriorDate.
 * Fails closed (ok: false) if expectedPriorDate is missing or fewer than 61 valid dates exist.
 */
export function computeDayFlag(ivRows, expectedPriorDate, cfg = ODTE_ORB_ORDERS) {
  const valid = (ivRows || [])
    .map((r) => ({
      trade_date: String(r.trade_date).slice(0, 10),
      vix1d: Number(r.vix1d),
      vix: Number(r.vix),
    }))
    .filter((r) => r.trade_date <= expectedPriorDate && Number.isFinite(r.vix1d) && r.vix1d > 0 && Number.isFinite(r.vix) && r.vix > 0)
    .sort((a, b) => a.trade_date.localeCompare(b.trade_date));

  const need = cfg.lookbackIvDays + 1;
  const tail = valid.slice(-need);
  const latestDate = tail.length ? tail[tail.length - 1].trade_date : null;
  if (tail.length < need || latestDate !== expectedPriorDate) {
    return {
      ok: false,
      fresh: false,
      reason: 'VIX1D_MISSING',
      flag: null,
      pct: null,
      ratio: null,
      expectedPriorDate,
      latestDate,
      count: tail.length,
    };
  }

  const ratios = tail.map((r) => r.vix1d / r.vix);
  const current = ratios[ratios.length - 1];
  let strictlyLess = 0;
  for (let i = 0; i < cfg.lookbackIvDays; i++) {
    if (ratios[i] < current) strictlyLess++;
  }
  const pct = strictlyLess / cfg.lookbackIvDays;
  return {
    ok: true,
    fresh: true,
    reason: null,
    flag: pct >= cfg.topThirdQuantile,
    pct,
    ratio: current,
    expectedPriorDate,
    latestDate,
    count: tail.length,
  };
}

/**
 * Pure: compute Opening Range [09:30, 09:59] ET from completed 1-min bars.
 * Requires >= 25 bars, 09:59:00 bar present, and single contract (matching odte_orb.py:28,60).
 */
export function computeOpeningRange(orBars) {
  if (!Array.isArray(orBars) || orBars.length < 25) return null;
  const has0959 = orBars.some((b) => String(b.ts).slice(11, 16) === '09:59');
  if (!has0959) return null;
  const contracts = new Set(orBars.map((b) => b.contract).filter(Boolean));
  if (contracts.size !== 1) return null;

  let orHigh = -Infinity;
  let orLow = Infinity;
  for (const b of orBars) {
    const hi = Number(b.high);
    const lo = Number(b.low);
    if (!Number.isFinite(hi) || !Number.isFinite(lo)) return null;
    if (hi > orHigh) orHigh = hi;
    if (lo < orLow) orLow = lo;
  }
  return { orHigh, orLow, contract: [...contracts][0], barCount: orBars.length };
}

/**
 * Pure: hard-flat naive ET timestamp for tradeDate.
 * Amendment 1: early-close days flatten 5 minutes before early close (e.g., 12:55:00 when close is 13:00).
 */
export function expiresAtOf(tradeDate, cfg = ODTE_ORB_ORDERS) {
  const earlyCloseMin = getEarlyCloseMinute(tradeDate);
  const hhmmss = earlyCloseMin != null
    ? minToHhmmss(earlyCloseMin - (cfg.earlyCloseOffsetMin ?? 5))
    : cfg.flatTimeET;
  return `${tradeDate} ${hhmmss}`;
}

/** Pure: last signal-bar START time for tradeDate: min(15:30, flatten time - 25 min) (12:30 on a 13:00 early close). */
export function lastEntryTimeOf(tradeDate, cfg = ODTE_ORB_ORDERS) {
  const flat = expiresAtOf(tradeDate, cfg).slice(11, 16);
  const flatMin = Number(flat.slice(0, 2)) * 60 + Number(flat.slice(3, 5));
  return minToHhmmss(Math.min(cfg.entryEndMin, flatMin - 25));
}

/**
 * Pure: scan completed 1-min bars (ordered ts ASC) for the first close outside [orLow, orHigh].
 * Scans [10:00:00, lastEntryTime] and strictly after afterTs (for Try 2 after Try 1 stop bar).
 */
export function findNextBreakoutSignal(bars, { tradeDate, orHigh, orLow, afterTs = null, lastEntryTime = '15:30:00' }) {
  if (!Array.isArray(bars) || !Number.isFinite(orHigh) || !Number.isFinite(orLow)) return null;
  for (const b of bars) {
    const ts = String(b.ts).slice(0, 19);
    const hhmmss = ts.slice(11, 19);
    if (hhmmss < '10:00:00' || hhmmss > lastEntryTime) continue;
    if (afterTs != null && ts <= String(afterTs).slice(0, 19)) continue;
    const close = Number(b.close);
    if (!Number.isFinite(close)) continue;
    if (close > orHigh) {
      return {
        tradeDate,
        barTs: ts,
        firedAt: addOneMinuteEt(ts),
        direction: 1,
        setupType: 'ODTE_ORB_LONG',
        signalClose: close,
        stop: orLow,
      };
    }
    if (close < orLow) {
      return {
        tradeDate,
        barTs: ts,
        firedAt: addOneMinuteEt(ts),
        direction: -1,
        setupType: 'ODTE_ORB_SHORT',
        signalClose: close,
        stop: orHigh,
      };
    }
  }
  return null;
}

/**
 * Pure: broker-truth $500 daily loss cap check (MNQ $2/pt + $2 RT commission).
 * realizedRows = today's origin_status='ACTIVE' rows with a filled ENTRY.
 */
export function computeCapState(realizedRows, nextSignalClose, nextStop, cfg = ODTE_ORB_ORDERS) {
  let realizedUsd = 0;
  for (const r of realizedRows || []) {
    if (r.broker_pnl != null && Number.isFinite(Number(r.broker_pnl))) {
      realizedUsd += Number(r.broker_pnl);
      continue;
    }
    if (r.entry_avg != null && r.exit_avg != null && Number.isFinite(Number(r.entry_avg)) && Number.isFinite(Number(r.exit_avg))) {
      const dir = String(r.setup_type).endsWith('_SHORT') ? -1 : 1;
      const qty = Number(r.qty || 1);
      const pnl = ((Number(r.exit_avg) - Number(r.entry_avg)) * dir) * LIVE_INSTRUMENT.dollarsPerPoint * qty
        - LIVE_INSTRUMENT.commissionPerRoundTrip * qty;
      realizedUsd += pnl;
      continue;
    }
    // Filled ACTIVE Try 1 without reconciled P&L yet -> fail closed (wait while fresh)
    return { ok: false, pendingPnl: true, realizedUsd: null, riskUsd: null, projectedUsd: null, capExceeded: false };
  }
  realizedUsd = Math.round(realizedUsd * 100) / 100;
  const riskUsd = Math.round((Math.abs(Number(nextSignalClose) - Number(nextStop)) * LIVE_INSTRUMENT.dollarsPerPoint + LIVE_INSTRUMENT.commissionPerRoundTrip) * 100) / 100;
  const projectedUsd = Math.round((realizedUsd - riskUsd) * 100) / 100;
  return {
    ok: true,
    pendingPnl: false,
    realizedUsd,
    riskUsd,
    projectedUsd,
    capExceeded: projectedUsd < -cfg.dailyCapUsd,
  };
}

/**
 * Pure: decide whether a breakout signal becomes an ACTIVE live order or a SHADOW record (cv-125).
 * Returns { action: 'ACTIVE' | 'SHADOW' | 'WAIT', suppressionReason?: string }.
 */
export function decideEntry(signal, ctx, cfg = ODTE_ORB_ORDERS) {
  if (!signal) return { action: 'WAIT', suppressionReason: null };
  if (ctx.dayFlag === false) return { action: 'SHADOW', suppressionReason: 'NON_FLAGGED_DAY' };
  if (ctx.ageSec == null || !Number.isFinite(ctx.ageSec) || ctx.ageSec < 0 || ctx.ageSec > cfg.maxAgeSec) {
    return { action: 'SHADOW', suppressionReason: 'SKIPPED_STALE' };
  }
  if (ctx.capState?.pendingPnl) return { action: 'WAIT', suppressionReason: null };
  if (ctx.capState?.capExceeded) return { action: 'SHADOW', suppressionReason: 'SKIPPED_CAP' };
  if (!ctx.simProfile) return { action: 'SHADOW', suppressionReason: 'NON_SIM_PROFILE' };
  if (ctx.stepdownDemoted) return { action: 'SHADOW', suppressionReason: 'SIM1_STEPDOWN' };
  if (ctx.busyOpposite) return { action: 'SHADOW', suppressionReason: 'OPPOSITE_POSITION_OPEN' };
  if (ctx.eventBlackout) return { action: 'SHADOW', suppressionReason: 'SKIPPED_EVENT' };
  if (ctx.armed === false) return { action: 'SHADOW', suppressionReason: 'SKIPPED_DISARMED' };
  if (ctx.disabled) return { action: 'SHADOW', suppressionReason: 'SKIPPED_DISABLED' };
  // 2026-11-29 user go: ODTE only in va_ib EXPANSION (odteRegimeGate.js; behind ODTE_EXPANSION_ONLY_GATE, fail-open).
  // LAST check before ACTIVE (Opus review M1): the gate is credited only with trades no other gate had already removed.
  if (ctx.regimeBlocked) return { action: 'SHADOW', suppressionReason: 'GUARD_ODTE_BALANCE' };
  // 2026-12-05 Sim1 trade roster (register row 319; prereg Amendment 4): ODTE ORB is off the roster, so a signal that would have traded is written SHADOW and keeps being scored.
  // After the regime check on purpose: a BALANCE signal keeps GUARD_ODTE_BALANCE, so the regime gate's own read still has both arms.
  if (ctx.rosterLogOnly) return { action: 'SHADOW', suppressionReason: SIM1_TRADE_ROSTER.reason };
  return { action: 'ACTIVE', suppressionReason: null };
}

/**
 * Pure: decide how to resolve an ACTIVE ODTE_ORB_* row from broker order_placements or expires_at.
 * Returns null if still open, or { resolution, method, pnl, exitPx, resolvedAt }.
 * All resolution/method values fit VARCHAR(20) and never emit MARK_TO_MARKET / RECOVERY_MTM.
 */
export function decideExit(setupRow, orders, nowEt, lastBar = null) {
  const dir = String(setupRow.setup_type).endsWith('_SHORT') ? -1 : 1;
  if (orders?.stopFilled) {
    const exitPx = orders.stopAvg != null && Number.isFinite(Number(orders.stopAvg))
      ? Number(orders.stopAvg)
      : Number(setupRow.stop_level);
    const pnl = orders.entryAvg != null && Number.isFinite(Number(orders.entryAvg))
      ? Math.round((((exitPx - Number(orders.entryAvg)) * dir) * LIVE_INSTRUMENT.dollarsPerPoint - LIVE_INSTRUMENT.commissionPerRoundTrip) * 100) / 100
      : null;
    return {
      resolution: 'STOP_HIT',
      method: 'ORB_BROKER_STOP',
      pnl,
      exitPx,
      resolvedAt: orders.stopUpdatedAt || nowEt,
    };
  }
  const exp = setupRow.expires_at ? String(setupRow.expires_at).slice(0, 19) : null;
  if (exp && String(nowEt).slice(0, 19) >= exp) {
    if (!orders?.entryFilled) return { resolution: 'NOT_FILLED', method: 'ORB_NO_FILL', pnl: null, exitPx: null, resolvedAt: exp };   // J80 fix 3
    const exitPx = orders?.exitFilled && orders.exitAvg != null && Number.isFinite(Number(orders.exitAvg))
      ? Number(orders.exitAvg)
      : (lastBar?.close != null && Number.isFinite(Number(lastBar.close)) ? Number(lastBar.close) : null);
    const pnl = orders?.entryFilled && orders.entryAvg != null && Number.isFinite(Number(orders.entryAvg)) && exitPx != null
      ? Math.round((((exitPx - Number(orders.entryAvg)) * dir) * LIVE_INSTRUMENT.dollarsPerPoint - LIVE_INSTRUMENT.commissionPerRoundTrip) * 100) / 100
      : null;
    return {
      resolution: 'TIME_EXPIRED',
      method: 'TIMEOUT_EXIT',
      pnl,
      exitPx,
      resolvedAt: orders?.exitUpdatedAt || exp,
    };
  }
  return null;
}

/** Pure: build active_setups INSERT statement and parameters (matches vacuumLiveOrders.js contract). */
export function buildInsert(signal, { originStatus = 'ACTIVE', suppressionReason = null, fireTags = null } = {}, cfg = ODTE_ORB_ORDERS) {
  const dir = Number(signal.direction);
  const setupType = dir === 1 ? 'ODTE_ORB_LONG' : 'ODTE_ORB_SHORT';
  const entry = Number(signal.signalClose);
  const stop = Math.round(Number(signal.stop) * 100) / 100;
  const expiresAt = expiresAtOf(signal.tradeDate, cfg);
  const t1 = entry + dir * cfg.t1PlaceholderDist;
  const t1Label = 'NO_TARGET (OR-stop / 15:55 flat written by odteOrbOrders.js)';
  const sql = `
    INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, t1_label, price_at_detection, suppression_reason,
                               ${FIRE_TAG_COLS.join(', ')}, bet_class)
    VALUES ($1,$2,$3,$4,'ACTIVE',$5,$6,$6,$7,$8,$9,$6,$10, ${FIRE_TAG_COLS.map((_, i) => `$${11 + i}`).join(', ')}, $${11 + FIRE_TAG_COLS.length})
    ON CONFLICT DO NOTHING RETURNING id`;
  const params = [
    signal.tradeDate,
    setupType,
    signal.firedAt,
    expiresAt,
    originStatus,
    entry,
    stop,
    t1,
    t1Label,
    originStatus === 'ACTIVE' ? null : (suppressionReason || 'SHADOW'),
    ...fireTagValues(fireTags || {}),
    getBetClass(setupType),
  ];
  return { sql, params, setupType, entryAt: signal.firedAt, expiresAt, t1, stop, originStatus };
}

// ---- Stateful service shell + DB orchestration ------------------------------------------------------------------------

let _testOverrides = null;
let _vixErrorEmittedDate = null;

export function _resetOdteOrbStateForTests(overrides = null) {
  _testOverrides = overrides;
  _vixErrorEmittedDate = null;
  svc.state.selfPaused = null;
  svc.state.problem = null;
  svc.state.lastError = null;
}

function nowEtParts() {
  if (_testOverrides?.nowEt) {
    const s = String(_testOverrides.nowEt).slice(0, 19);
    return { tradeDate: s.slice(0, 10), nowEt: s, hhmmss: s.slice(11, 19) };
  }
  const d = new Date();
  const tradeDate = etToday();
  const hhmmss = d.toLocaleTimeString('en-GB', { timeZone: 'America/New_York', hour12: false });
  return { tradeDate, nowEt: `${tradeDate} ${hhmmss}`, hhmmss };
}

function emitServerError(message, detail) {
  try {
    fs.mkdirSync(path.dirname(ERRORS_FILE), { recursive: true });
    fs.appendFileSync(ERRORS_FILE, `${JSON.stringify({ ts: new Date().toISOString(), type: 'SERVER_ERROR', message, detail })}\n`);
  } catch { /* best-effort */ }
}

const svc = createStrategyService({
  logName: 'odteOrbOrders',
  cfg: ODTE_ORB_ORDERS,
  pauseKindSql: "kind LIKE 'ODTE\\_%'",
  statusExtra: () => ({ dailyCapUsd: ODTE_ORB_ORDERS.dailyCapUsd, maxTries: ODTE_ORB_ORDERS.maxTries }),
});

async function checkVix1dGate(tradeDate, hhmmss) {
  const dow = new Date(`${tradeDate}T12:00:00Z`).getUTCDay();
  const cal = getMarketStatus(tradeDate);
  if (dow === 0 || dow === 6 || cal?.type === 'HOLIDAY') return { skipDay: true, ok: false };

  const expectedPriorDate = expectedPriorTradingDate(tradeDate);
  const ivRes = await query(
    `SELECT trade_date::text AS trade_date,
            MAX(CASE WHEN symbol = 'VIX1D' THEN close::float END) AS vix1d,
            MAX(CASE WHEN symbol = 'VIX' THEN close::float END) AS vix
     FROM iv_daily_history
     WHERE symbol IN ('VIX1D', 'VIX') AND trade_date <= $1
     GROUP BY trade_date
     HAVING MAX(CASE WHEN symbol = 'VIX1D' THEN close::float END) > 0
        AND MAX(CASE WHEN symbol = 'VIX' THEN close::float END) > 0
     ORDER BY trade_date DESC
     LIMIT $2`,
    [expectedPriorDate, ODTE_ORB_ORDERS.lookbackIvDays + 1]
  );
  const dayFlag = computeDayFlag(ivRes.rows, expectedPriorDate, ODTE_ORB_ORDERS);
  if (!dayFlag.ok && hhmmss >= '09:25:00') {
    if (_vixErrorEmittedDate !== tradeDate) {
      _vixErrorEmittedDate = tradeDate;
      const msg = `[odteOrbOrders] Missing VIX1D/VIX prior close for ${expectedPriorDate} (latest=${dayFlag.latestDate}, count=${dayFlag.count}) — failing closed`;
      console.error(msg);
      emitServerError(msg, dayFlag);
      await svc.raiseAlarm('ODTE_VIX1D_MISSING', { tradeDate, expectedPriorDate, latestDate: dayFlag.latestDate, count: dayFlag.count }, true);
    }
  }
  return { skipDay: false, ...dayFlag };
}

async function isBusyOpposite(direction) {
  const wantSide = direction === 1 ? 'BUY' : 'SELL';
  const wantSuffix = direction === 1 ? '_LONG' : '_SHORT';
  const a = await query(
    `SELECT setup_type FROM active_setups
     WHERE status = 'ACTIVE' AND origin_status = 'ACTIVE'
       AND (setup_type LIKE 'VACUUM\\_EXP\\_%' OR setup_type LIKE 'AMT\\_TELL\\_%' OR setup_type LIKE 'ODTE\\_ORB\\_%')`
  );
  if (a.rows.some((r) => !r.setup_type.endsWith(wantSuffix))) return true;
  const o = await query(`SELECT side, purpose FROM order_placements WHERE position_open = TRUE AND ${symbolIsRootSql('MNQ')}`);   // MNQ only: MES and MGC positions never block it
  return o.rows.some((r) => r.purpose !== 'ENTRY' || r.side !== wantSide);
}

async function reconcile() {
  svc.state.problem = null;
  const { tradeDate } = nowEtParts();
  // Check stuck ACTIVE rows past expires_at + 3 min
  const stuck = (await query(
    `SELECT id FROM active_setups
     WHERE setup_type LIKE 'ODTE\\_ORB\\_%' AND trade_date = $1 AND status = 'ACTIVE' AND origin_status = 'ACTIVE'
       AND expires_at IS NOT NULL AND expires_at < NOW()::timestamp - interval '3 minutes'`,
    [tradeDate]
  )).rows;
  for (const r of stuck) await svc.raiseAlarm('ODTE_STUCK_ACTIVE', { setup_id: r.id }, true);

  await svc.checkGenericResolution('ODTE\\_ORB\\_%', 'ODTE_GENERIC_RESOLUTION', { activeOriginOnly: true });   // J80 fix 4
  await svc.checkUnflattened('ODTE\\_ORB\\_%', 'ODTE_UNFLATTENED');
  await svc.checkDoubleEntry('ODTE\\_ORB\\_%', 'ODTE_DOUBLE_ENTRY', { allowSameDirection: false });
  if (svc.state.selfPaused && !svc.state.problem) svc.state.problem = `self-paused: ${svc.state.selfPaused}`;
}

async function syncExits() {
  const { tradeDate, nowEt } = nowEtParts();
  const activeRows = (await query(
    `SELECT id, trade_date::text AS trade_date, setup_type, origin_status, stop_level::float AS stop_level, expires_at::text AS expires_at
     FROM active_setups
     WHERE setup_type LIKE 'ODTE\\_ORB\\_%' AND trade_date = $1 AND status = 'ACTIVE' AND origin_status = 'ACTIVE' AND resolved_at IS NULL`,
    [tradeDate]
  )).rows;
  if (!activeRows.length) return;

  const lastBar = (await query(
    `SELECT ts::text AS ts, close::float AS close FROM price_bars_primary
     WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < LEAST(($1::date + time '16:00'), date_trunc('minute', $2::timestamp))
     ORDER BY ts DESC LIMIT 1`,
    [tradeDate, nowEt]
  )).rows[0] || null;

  for (const row of activeRows) {
    const ordRows = (await query(
      `SELECT purpose, status, filled_quantity, avg_fill_price::float AS avg_fill_price, last_update_at::text AS last_update_at
       FROM order_placements WHERE setup_id = $1 AND purpose IN ('ENTRY', 'STOP', 'EXIT')`,
      [row.id]
    )).rows;
    const entryRow = ordRows.find((o) => o.purpose === 'ENTRY' && Number(o.filled_quantity) > 0);
    const stopRow = ordRows.find((o) => o.purpose === 'STOP' && o.status === 'FILLED');
    const exitRow = ordRows.find((o) => o.purpose === 'EXIT' && o.status === 'FILLED');
    const d = decideExit(row, {
      entryFilled: !!entryRow,
      entryAvg: entryRow?.avg_fill_price ?? null,
      stopFilled: !!stopRow,
      stopAvg: stopRow?.avg_fill_price ?? null,
      stopUpdatedAt: stopRow?.last_update_at ?? null,
      exitFilled: !!exitRow,
      exitAvg: exitRow?.avg_fill_price ?? null,
      exitUpdatedAt: exitRow?.last_update_at ?? null,
    }, nowEt, lastBar);
    if (!d) continue;
    const res = await query(RESOLVE_SQL, [row.id, d.resolution, d.method, d.pnl, d.exitPx, d.resolvedAt]);
    if (res.rows.length) {
      svc.state.resolved++;
      console.log(`[odteOrbOrders] resolved setup_id=${row.id} ${d.resolution}/${d.method} pnl=${d.pnl}`);
    }
  }
}

async function considerEntries() {
  const { tradeDate, nowEt, hhmmss } = nowEtParts();
  const gate = await checkVix1dGate(tradeDate, hhmmss);
  if (gate.skipDay || !gate.ok) return;

  // Opening range [09:30, 09:59] requires >= 10:00 ET and completed 09:59 bar
  if (hhmmss < '10:00:00') return;
  const orBars = (await query(
    `SELECT ts::text AS ts, contract, open::float AS open, high::float AS high, low::float AS low, close::float AS close
     FROM price_bars_primary
     WHERE symbol = 'NQ'
       AND ts >= ($1::date + time '09:30')
       AND ts < LEAST($1::date + time '10:00', date_trunc('minute', $2::timestamp))
     ORDER BY ts ASC`,
    [tradeDate, nowEt]
  )).rows;
  const or = computeOpeningRange(orBars);
  if (!or) return;

  // Rebuild today's attempt history from DB
  const todays = (await query(
    `SELECT a.id, a.setup_type, a.fired_at::text AS fired_at, a.status, a.origin_status, a.resolution,
            a.suppression_reason, a.resolved_at::text AS resolved_at, a.broker_pnl::float AS broker_pnl,
            e.filled_quantity AS entry_qty, e.avg_fill_price::float AS entry_avg,
            COALESCE(x.avg_fill_price, s.avg_fill_price)::float AS exit_avg
     FROM active_setups a
     LEFT JOIN order_placements e ON e.setup_id = a.id AND e.purpose = 'ENTRY' AND e.filled_quantity > 0
     LEFT JOIN order_placements s ON s.setup_id = a.id AND s.purpose = 'STOP' AND s.status = 'FILLED'
     LEFT JOIN order_placements x ON x.setup_id = a.id AND x.purpose = 'EXIT' AND x.status = 'FILLED'
     WHERE a.trade_date = $1 AND a.setup_type IN ('ODTE_ORB_LONG', 'ODTE_ORB_SHORT')
     ORDER BY a.fired_at ASC, a.id ASC`,
    [tradeDate]
  )).rows;

  // Any open ACTIVE row or open ODTE_ORB order_placement -> wait
  if (todays.some((r) => r.status === 'ACTIVE' && r.origin_status === 'ACTIVE')) return;
  const openOrders = (await query(
    `SELECT 1 FROM order_placements o JOIN active_setups a ON a.id = o.setup_id
     WHERE a.setup_type LIKE 'ODTE\\_ORB\\_%' AND (o.position_open = TRUE OR (o.purpose IN ('STOP','EXIT') AND o.status IN ('PENDING_SUBMIT','SUBMITTED','ORDER_SENT','PENDING_OPEN','OPEN','PARTIALLY_FILLED','PENDING_CANCEL','PENDING_CANCEL_REPLACE')))   -- J80 fix 5
     LIMIT 1`
  )).rows;
  if (openOrders.length) return;

  const attempts = todays.filter((r) =>
    r.origin_status === 'ACTIVE' ||
    ['SKIPPED_CAP', 'SIM1_STEPDOWN', 'OPPOSITE_POSITION_OPEN', 'SKIPPED_STALE', 'NON_FLAGGED_DAY', 'NON_SIM_PROFILE', 'SKIPPED_DISARMED', 'SKIPPED_DISABLED', 'SKIPPED_EVENT', 'GUARD_DLL', 'GUARD_EVENT', ODTE_REGIME_SUPPRESSION_REASON, SIM1_TRADE_ROSTER.reason].includes(r.suppression_reason)   // J80 fix 5; a regime-refused Try 1 counts (Try 2 stays live-only after a LIVE Try 1 stop)
  );
  if (attempts.length >= ODTE_ORB_ORDERS.maxTries) return;

  let afterTs = null;
  if (attempts.length === 1) {
    const t1 = attempts[0];
    // Amendment 1: Try 2 is live only after a LIVE (origin_status='ACTIVE') Try 1 was stopped
    if (gate.flag && (t1.origin_status !== 'ACTIVE' || t1.resolution !== 'STOP_HIT')) return;
    if (!gate.flag && t1.resolution !== 'STOP_HIT') return;
    afterTs = [t1.resolved_at ? floorMinuteEt(t1.resolved_at) : null, floorMinuteEt(t1.fired_at)].filter(Boolean).sort().pop();
  }

  const lastEntryTime = lastEntryTimeOf(tradeDate, ODTE_ORB_ORDERS);   // J80 fix 2: keep the 25-min pre-flatten buffer on early-close days

  const scanBars = (await query(
    `SELECT ts::text AS ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close
     FROM price_bars_primary
     WHERE symbol = 'NQ' AND contract = $3
       AND ts >= ($1::date + time '10:00')
       AND ts < LEAST($1::date + time '16:00', date_trunc('minute', $2::timestamp))
     ORDER BY ts ASC`,
    [tradeDate, nowEt, or.contract]
  )).rows;

  const sig = findNextBreakoutSignal(scanBars, { tradeDate, orHigh: or.orHigh, orLow: or.orLow, afterTs, lastEntryTime });
  if (!sig) return;

  const ageSec = etSecOf(nowEt) - etSecOf(sig.firedAt);
  const realizedRows = gate.flag
    ? todays.filter((r) => r.origin_status === 'ACTIVE' && Number(r.entry_qty) > 0).map((r) => ({
        setup_type: r.setup_type,
        broker_pnl: r.broker_pnl,
        entry_avg: r.entry_avg,
        exit_avg: r.exit_avg,
        qty: r.entry_qty || 1,
      }))
    : [];
  const capState = gate.flag ? computeCapState(realizedRows, sig.signalClose, sig.stop, ODTE_ORB_ORDERS) : { ok: true, capExceeded: false };

  const simProfile = String(process.env.DTC_AUTO_REARM_SAFE).toLowerCase() === 'true';
  const stepdownDemoted = getSim1StepdownState().demoted.has(sig.setupType);
  const off = svc.state.selfPaused || !ODTE_ORB_ORDERS.enabled;
  const evb = (off || !gate.flag) ? null : await eventBlackoutNow();
  if (evb?.wouldBlock) await recordWouldBlock(sig.setupType, evb.reason);
  const busyOpposite = gate.flag ? await isBusyOpposite(sig.direction) : false;
  const regime = (gate.flag && !off) ? await evaluateOdteRegimeGate(sig) : { blocked: false, detail: 'not evaluated' };
  // Opus review S2: a sidecar hiccup must not send the day's only signal live ungated: retry on the next polls (every
  // pollMs) while the signal is young, then fail open (logged below). Nothing is inserted while waiting.
  if (regime.failOpen && ageSec < ODTE_REGIME_RETRY_SEC) return;

  const decision = decideEntry(sig, {
    dayFlag: gate.flag,
    ageSec,
    capState,
    simProfile,
    stepdownDemoted,
    busyOpposite,
    regimeBlocked: Boolean(regime.blocked),
    rosterLogOnly: simProfile && isSim1RosterLogOnly(sig.setupType),
    eventBlackout: Boolean(evb?.blocked),
    armed: killSwitch.isArmed(),
    disabled: Boolean(off),
  }, ODTE_ORB_ORDERS);

  if (decision.action === 'WAIT') return;

  let fireTags = null;
  try { fireTags = await computeFireTags(tradeDate, 'RTH', etMinOf(sig.firedAt)); } catch { /* fire tags optional if lookup unavailable */ }
  const insSpec = buildInsert(sig, {
    originStatus: decision.action === 'ACTIVE' ? 'ACTIVE' : 'SHADOW',
    suppressionReason: decision.suppressionReason,
    fireTags,
  }, ODTE_ORB_ORDERS);

  const ins = await query(insSpec.sql, insSpec.params);
  const id = ins.rows[0]?.id;
  if (!id) return;

  if (decision.action === 'ACTIVE') {
    svc.state.linked++;
    if (regime.failOpen) {
      await query(
        `INSERT INTO gated_candidates (trade_date, setup_type, gate_name, gate_reason)
         VALUES ($1, $2, 'ODTE_REGIME_GATE_FAIL_OPEN', $3)`,
        [tradeDate, sig.setupType, `setup_id=${id} ${regime.detail}; order sent ungated after ${ODTE_REGIME_RETRY_SEC}s of retries`]
      ).catch(() => {});
    }
    console.log(`[odteOrbOrders] ${sig.setupType} setup_id=${id} entry~${sig.signalClose} stop=${sig.stop} age=${ageSec}s`);
    try {
      await dropToTimeline({
        id, trade_date: tradeDate, setup_type: sig.setupType, fired_at: sig.firedAt,
        entry_zone_low: sig.signalClose, stop_level: sig.stop, t1_level: insSpec.t1,
        t1_label: 'NO_TARGET', resolution: null, historical_win_rate: null,
      });
    } catch { /* display only */ }
  } else {
    svc.state.skipped++;
    if (decision.suppressionReason === ODTE_REGIME_SUPPRESSION_REASON) {
      console.log(`[odteOrbOrders] ${sig.setupType} setup_id=${id} SHADOW: ${regime.detail}`);
      await query(
        `INSERT INTO gated_candidates (trade_date, setup_type, gate_name, gate_reason)
         VALUES ($1, $2, 'ODTE_REGIME_GATE', $3)`,
        [tradeDate, sig.setupType, `setup_id=${id} ${regime.detail}`]
      ).catch(() => {});
    }
    if (decision.suppressionReason === 'SKIPPED_CAP') {
      await query(
        `INSERT INTO gated_candidates (trade_date, setup_type, gate_name, gate_reason)
         VALUES ($1, $2, 'ODTE_ORB_CAP_SKIP', $3)`,
        [tradeDate, sig.setupType, `setup_id=${id} realized=${capState.realizedUsd} risk=${capState.riskUsd} proj=${capState.projectedUsd}`]
      ).catch(() => {});
    }
  }
}

/**
 * Read-only morning readout for the Monitor page (2026-11-24, user go): the SAME prior-close VIX1D / VIX percentile the live
 * gate uses (computeDayFlag), labelled Calm (bottom third) / Normal / Wide-range (top third), plus counts only (no P&L, blind
 * until the forward read) of today's ODTE_ORB rows. Never places or changes anything.
 */
export async function getDayOutlook() {
  const { tradeDate } = nowEtParts();
  const expectedPriorDate = expectedPriorTradingDate(tradeDate);
  const iv = await query(
    `SELECT trade_date::text AS trade_date,
            MAX(CASE WHEN symbol = 'VIX1D' THEN close::float END) AS vix1d,
            MAX(CASE WHEN symbol = 'VIX' THEN close::float END) AS vix
     FROM iv_daily_history WHERE symbol IN ('VIX1D', 'VIX') AND trade_date <= $1
     GROUP BY trade_date
     HAVING MAX(CASE WHEN symbol = 'VIX1D' THEN close::float END) > 0 AND MAX(CASE WHEN symbol = 'VIX' THEN close::float END) > 0
     ORDER BY trade_date DESC LIMIT $2`, [expectedPriorDate, ODTE_ORB_ORDERS.lookbackIvDays + 1]);
  const f = computeDayFlag(iv.rows, expectedPriorDate, ODTE_ORB_ORDERS);
  const rows = (await query(
    `SELECT origin_status, COALESCE(suppression_reason, '') AS reason, COUNT(*)::int AS n FROM active_setups
     WHERE trade_date = $1 AND setup_type LIKE 'ODTE\\_ORB\\_%' GROUP BY 1, 2`, [tradeDate])).rows;
  const label = !f.ok ? 'UNKNOWN' : (f.pct >= ODTE_ORB_ORDERS.topThirdQuantile ? 'WIDE_RANGE' : (f.pct < 1 / 3 ? 'CALM' : 'NORMAL'));
  return {
    state: f.ok ? 'OK' : 'NO_DATA', tradeDate, basedOnClose: expectedPriorDate, latestDataDate: f.latestDate, label, pct: f.pct, ratio: f.ratio,
    odteOrbArmedToday: f.ok ? f.flag === true : false,
    odteOrbToday: { live: rows.filter((r) => r.origin_status === 'ACTIVE').reduce((a, r) => a + r.n, 0), shadow: rows.filter((r) => r.origin_status !== 'ACTIVE').reduce((a, r) => a + r.n, 0) },
    note: 'Range only, no direction (register row 163). Wide-range = prior-close VIX1D / VIX in the top third of its last 60 days.',
  };
}

export async function runOdteOrbOrdersOnce() { return svc.runOnce({ reconcile, syncExits, considerEntries }); }
export function startOdteOrbOrders() { svc.start(runOdteOrbOrdersOnce); }
export function stopOdteOrbOrders() { svc.stop(); }
export function getOdteOrbOrdersStatus() { return svc.status(); }
