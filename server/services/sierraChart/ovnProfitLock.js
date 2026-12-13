// Live Sim1 profit lock for OVERNIGHT_ORDERFLOW_* (J146) and BREAK_RUN_* (J261) trades.
//
// Prereg reference: docs/PROFIT_CAPTURE_PREREG_20261127.md + scripts/fire_sim/profit_capture.py simulate_timed_profit_lock:
//   - OVN: Shipped OFF behind OVN_PROFIT_LOCK (constant false + env override). Trigger 1.5R (risk floor 10pt), lockFrac 0.75, SHORT only.
//   - BRK: Shipped OFF behind BRK_STOP_LOCK=OFF|RUNUP_BREAKEVEN (J261). Trigger 1.0R (risk floor 1 tick), lockFrac 0 (breakeven), LONG & SHORT, requires big run-up.
//   - Stop move path:
//       * OVN_PROFIT_LOCK_USE_CANCEL_REPLACE=true  -> DTC CANCEL_REPLACE_ORDER (Type 204)
//       * default (false)                          -> strictly sequenced CANCEL-then-NEW (never submit new stop until old is terminal CANCELED; never if FILLED)
//   - Fresh live price check (fetchLastTrade, age <= 5s) before any stop move or cv-030 exit:
//       * If live price is through lock (1-tick buffer) -> cv-030 market exit via active_setups + sweepExits (cv-078).
//       * If live price disagrees sharply with latest completed bar -> hold one poll + alarm.
//   - Restart-safe durable state in ovn_profit_lock_state + append-only audit log in ovn_profit_lock_events (hr-068).
//   - Never gated on killSwitch.isArmed() (manages existing open risk even while HALTED, cv-042).

import { query } from '../../db.js';
import { LIVE_INSTRUMENT } from '../../config/instruments.js';
import { etNaiveTimestampToMs } from '../acdShared.js';
import { fetchLastTrade } from '../entryDriftGuard.js';
import { feedAgeMinutes, isPriceFeedExpectedOpen } from '../feedFreshness.js';
import { isOvnLockFrozenForEarlyClose } from '../earlyCloseFlatten.js';
import { sendAlert } from '../alertNotifier.js';
import { MNQ_TICK, getPriceMultiplier, toTickPrice } from './priceMultiplier.js';
import { killSwitch } from './orderEligibility.js';
import {
  EXIT_LIVE_STATUSES,
  getBrokerSnapshot,
  placeExitOrder,
  persistExitGate,
  scaleReportedPrice1,
} from './reconciliation.js';
import {
  STOP_WORKING_STATUSES,
  ensureProtected,
  resolveStopPrice,
} from './protection.js';

export const OVN_PROFIT_LOCK_ENABLED = false; // Shipped OFF (J146); enable via env OVN_PROFIT_LOCK=true after deploy audit
export const OVN_PROFIT_LOCK_USE_CANCEL_REPLACE = false; // Default CANCEL-then-NEW until 1-order Sim1 cancel-replace check passes
export const BRK_STOP_LOCK_MODE = 'OFF'; // Shipped OFF (J261); enable via env BRK_STOP_LOCK=RUNUP_BREAKEVEN
export const OOB_PROFIT_LOCK_ENABLED = false; // Shipped OFF in code (test_order_path_harness parity); enabled on Sim1 via env OOB_PROFIT_LOCK=true (2026-12-12)

export const OVN_LOCK_TRIGGER_R = 1.5;
export const OVN_LOCK_FRAC = 0.75;
export const OVN_LOCK_RISK_FLOOR_PTS = 10.0;
export const BRK_LOCK_TRIGGER_R = 1.0;
export const BRK_LOCK_FRAC = 0;
export const BRK_LOCK_RISK_FLOOR_PTS = MNQ_TICK;
export const OOB_LOCK_TRIGGER_R = 2.0;    // Trigger on completed 1m close >= +2.0R (locks >= +1.50R, trails 75% of peak fav toward 3.0R target)
export const OOB_LOCK_FRAC = 0.75;
export const OOB_LOCK_RISK_FLOOR_PTS = MNQ_TICK;
export const OVN_LOCK_STALE_BAR_MINUTES = 5;
export const OVN_LOCK_LIVE_PRICE_MAX_AGE_MS = 5000;
export const OVN_LOCK_LIVE_PRICE_FUTURE_SKEW_MS = 2000;
export const OVN_LOCK_BUFFER_TICKS = 1;
export const OVN_LOCK_MOVE_BACKOFF_BASE_MS = 30000;
export const OVN_LOCK_MAX_MOVE_RESENDS = 3;
export const OVN_LOCK_SNAPSHOT_CONFIRM_INTERVAL_MS = 15000;

// Durable first-FILLED transition timestamp from order_placements_updates (never last_update_at, which fillPriceRepair updates)
const ENTRY_FILL_TS_SQL = `(
  SELECT u.received_at
  FROM order_placements_updates u
  WHERE u.client_order_id = e.client_order_id
    AND (
      u.raw_message->>'OrderStatus' = '7'
      OR (
        u.raw_message->>'OrderStatus' IN ('8', '9')
        AND (u.raw_message->>'FilledQuantity') ~ '^[0-9]+(\\.[0-9]+)?$'
        AND (u.raw_message->>'FilledQuantity')::numeric > 0
        AND (u.raw_message->>'FilledQuantity')::numeric < 1e300
        AND (
          u.raw_message->>'RemainingQuantity' = '0'
          OR (
            (
              u.raw_message->>'RemainingQuantity' IS NULL
              OR ABS((CASE WHEN (u.raw_message->>'RemainingQuantity') ~ '^-?[0-9]+(\\.[0-9]+)?([eE][+-]?[0-9]+)?$' THEN (u.raw_message->>'RemainingQuantity')::double precision ELSE 1e308 END)) >= 1e300
            )
            AND (u.raw_message->>'FilledQuantity')::numeric >= COALESCE(
              CASE WHEN (u.raw_message->>'OrderQuantity') ~ '^[0-9]+(\\.[0-9]+)?$' THEN (u.raw_message->>'OrderQuantity')::numeric ELSE NULL END,
              e.quantity
            )
          )
        )
      )
    )
  ORDER BY u.id ASC
  LIMIT 1
)`;

// One-line config change (R5): OVERNIGHT_ORDERFLOW_LONG stays demoted per J119/S2; add 'LONG' here if/when re-enabled.
export const OVN_LOCK_ALLOWED_DIRECTIONS = new Set(['SHORT']);

export function isOvnProfitLockEnabled() {
  if (process.env.OVN_PROFIT_LOCK === 'true') return true;
  if (process.env.OVN_PROFIT_LOCK === 'false') return false;
  return OVN_PROFIT_LOCK_ENABLED;
}

export function getBrkStopLockMode() {
  if (process.env.BRK_STOP_LOCK === 'RUNUP_BREAKEVEN') return 'RUNUP_BREAKEVEN';
  if (process.env.BRK_STOP_LOCK === 'OFF') return 'OFF';
  return BRK_STOP_LOCK_MODE;
}

export function isBrkStopLockEnabled() {
  return getBrkStopLockMode() !== 'OFF';
}

export function isOobProfitLockEnabled() {
  if (process.env.OOB_PROFIT_LOCK === 'true') return true;
  if (process.env.OOB_PROFIT_LOCK === 'false') return false;
  return OOB_PROFIT_LOCK_ENABLED;
}

export const LOCK_FAMILIES = [
  {
    name: 'OVN',
    prefix: 'OVERNIGHT_ORDERFLOW_',
    sqlLike: 'OVERNIGHT\\_ORDERFLOW\\_%',
    isEnabled: isOvnProfitLockEnabled,
    allowedDirections: OVN_LOCK_ALLOWED_DIRECTIONS,
    triggerR: OVN_LOCK_TRIGGER_R,
    lockFrac: OVN_LOCK_FRAC,
    riskFloorPts: OVN_LOCK_RISK_FLOOR_PTS,
    requiresRunupBig: false,
  },
  {
    name: 'BRK',
    prefix: 'BREAK_RUN_',
    sqlLike: 'BREAK\\_RUN\\_%',
    isEnabled: isBrkStopLockEnabled,
    allowedDirections: new Set(['LONG', 'SHORT']),
    triggerR: BRK_LOCK_TRIGGER_R,
    lockFrac: BRK_LOCK_FRAC,
    riskFloorPts: BRK_LOCK_RISK_FLOOR_PTS,
    requiresRunupBig: true,
  },
  {
    name: 'OOB',
    prefix: 'OOB_ORB_',
    excludePrefix: 'OOB_ORB_MES_',    // MNQ only (price_bars_primary symbol='NQ'); MES stays clean 2.0R fixed
    sqlLike: 'OOB\\_ORB\\_%',
    sqlExcludeLike: 'OOB\\_ORB\\_MES\\_%',
    isEnabled: isOobProfitLockEnabled,
    allowedDirections: new Set(['LONG', 'SHORT']),
    triggerR: OOB_LOCK_TRIGGER_R,
    lockFrac: OOB_LOCK_FRAC,
    riskFloorPts: OOB_LOCK_RISK_FLOOR_PTS,
    requiresRunupBig: false,
  },
];

export function getLockFamilyForSetup(setupType) {
  if (typeof setupType !== 'string') return null;
  return LOCK_FAMILIES.find((f) => setupType.startsWith(f.prefix) && !(f.excludePrefix && setupType.startsWith(f.excludePrefix))) || null;
}

export function isLockEnabledForSetup(setupType) {
  const family = getLockFamilyForSetup(setupType);
  return Boolean(family && family.isEnabled());
}

export function isAnyLockEnabled() {
  return LOCK_FAMILIES.some((f) => f.isEnabled());
}

export function lockDirectionForSetup(setupType) {
  if (!getLockFamilyForSetup(setupType)) return null;
  if (setupType.endsWith('_LONG')) return 'LONG';
  if (setupType.endsWith('_SHORT')) return 'SHORT';
  return null;
}

export function useCancelReplaceForOvnLock() {
  if (process.env.OVN_PROFIT_LOCK_USE_CANCEL_REPLACE === 'true') return true;
  if (process.env.OVN_PROFIT_LOCK_USE_CANCEL_REPLACE === 'false') return false;
  return OVN_PROFIT_LOCK_USE_CANCEL_REPLACE;
}

export function isOvnSetupType(setupType) {
  return typeof setupType === 'string' && setupType.startsWith('OVERNIGHT_ORDERFLOW_');
}

export function ovnDirection(setupType) {
  if (!isOvnSetupType(setupType)) return null;
  if (setupType.endsWith('_LONG')) return 'LONG';
  if (setupType.endsWith('_SHORT')) return 'SHORT';
  return null;
}

export function isBarOhlcSane(bar) {
  if (!bar) return false;
  const { open, high, low, close } = bar;
  if (!Number.isFinite(high) || !Number.isFinite(low) || !Number.isFinite(close)) return false;
  if (close <= 0 || low <= 0 || high < low) return false;
  if (close < low || close > high) return false;
  if (open != null) {
    if (!Number.isFinite(open) || open < low || open > high) return false;
  }
  return true;
}

export function computeLockStep({
  direction,
  avgFillPrice,
  initialStopLevel,
  effectiveBaseStop = null,
  barClose,
  prevPeakFavPts = 0,
  prevTriggeredAt = null,
  prevLockStopPrice = null,
  barTs,
  triggerR = OVN_LOCK_TRIGGER_R,
  lockFrac = OVN_LOCK_FRAC,
  riskFloorPts = OVN_LOCK_RISK_FLOOR_PTS,
}) {
  const riskPts = Math.max(Math.abs(avgFillPrice - initialStopLevel), riskFloorPts);
  const triggerPts = triggerR * riskPts;
  const fav = direction === 'LONG' ? (barClose - avgFillPrice) : (avgFillPrice - barClose);
  const peakFavPts = Math.max(Number(prevPeakFavPts) || 0, fav);
  const triggered = peakFavPts >= triggerPts;
  const triggeredAt = prevTriggeredAt || (triggered ? barTs : null);

  let lockStopPrice = prevLockStopPrice != null && Number.isFinite(Number(prevLockStopPrice))
    ? Number(prevLockStopPrice)
    : null;

  if (triggered) {
    const rawLock = direction === 'LONG'
      ? avgFillPrice + lockFrac * peakFavPts
      : avgFillPrice - lockFrac * peakFavPts;
    const roundedLock = toTickPrice(rawLock);
    const floorBase = effectiveBaseStop != null && Number.isFinite(effectiveBaseStop) ? effectiveBaseStop : null;
    const candidate = floorBase == null
      ? roundedLock
      : (direction === 'LONG' ? Math.max(floorBase, roundedLock) : Math.min(floorBase, roundedLock));

    if (lockStopPrice == null) {
      lockStopPrice = candidate;
    } else if (direction === 'LONG') {
      lockStopPrice = Math.max(lockStopPrice, candidate);
    } else {
      lockStopPrice = Math.min(lockStopPrice, candidate);
    }
  }

  return {
    riskPts,
    triggerPts,
    fav,
    peakFavPts,
    triggered,
    triggeredAt,
    lockStopPrice,
    changed: lockStopPrice !== (prevLockStopPrice != null ? Number(prevLockStopPrice) : null),
  };
}

export function isLivePriceFresh(
  health,
  nowMs = Date.now(),
  maxAgeMs = OVN_LOCK_LIVE_PRICE_MAX_AGE_MS,
  futureSkewMs = OVN_LOCK_LIVE_PRICE_FUTURE_SKEW_MS
) {
  if (!health || health.state !== 'LIVE') return { ok: false, livePrice: null, ageMs: null, why: 'live price not LIVE' };
  const lastPrice = Number(health.lastPrice);
  if (!Number.isFinite(lastPrice) || !(lastPrice > 0)) return { ok: false, livePrice: null, ageMs: null, why: 'invalid lastPrice' };
  const tickStr = String(health.lastTick || '');
  if (!/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}/.test(tickStr)) return { ok: false, livePrice: null, ageMs: null, why: 'unparseable lastTick' };
  const baseMs = etNaiveTimestampToMs(tickStr);
  const fracMatch = tickStr.match(/\.\d+/);
  const fracMs = fracMatch ? Math.round(Number(fracMatch[0]) * 1000) : 0;
  const tickMs = baseMs + fracMs;
  if (!Number.isFinite(tickMs) || !Number.isFinite(nowMs)) return { ok: false, livePrice: null, ageMs: null, why: 'invalid timestamp' };
  const ageMs = nowMs - tickMs;
  if (ageMs < -futureSkewMs) return { ok: false, livePrice: null, ageMs, why: `lastTick ${(-ageMs / 1000).toFixed(1)}s in future` };
  if (ageMs > maxAgeMs) return { ok: false, livePrice: null, ageMs, why: `lastTick ${(ageMs / 1000).toFixed(1)}s old (> ${maxAgeMs / 1000}s)` };
  return { ok: true, livePrice: lastPrice, ageMs, why: null };
}

export function isLivePriceThroughLock({ direction, livePrice, lockStopPrice, bufferTicks = OVN_LOCK_BUFFER_TICKS }) {
  if (!Number.isFinite(livePrice) || !Number.isFinite(lockStopPrice)) return false;
  const buf = bufferTicks * MNQ_TICK;
  return direction === 'LONG' ? livePrice <= lockStopPrice + buf : livePrice >= lockStopPrice - buf;
}

export function isLiveBarDisagreement({ livePrice, barClose, riskPts, direction = null, avgFillPrice = null }) {
  if (!Number.isFinite(livePrice) || !Number.isFinite(barClose) || !Number.isFinite(riskPts) || riskPts <= 0) return false;
  const diff = Math.abs(livePrice - barClose);
  if (diff <= 0.5 * riskPts) return false;
  // A 75% profit lock naturally trails 25% of peak fav behind barClose (e.g. 0.50R at +2R, 0.75R at +3R).
  // When direction & avgFillPrice are known, a true corrupted-bar spike has livePrice <50% of the bar's excursion
  // (or >1.5x riskPts away), whereas a 25% pullback to the lock is >=75% of the bar's excursion.
  if (direction && Number.isFinite(avgFillPrice)) {
    const favBar = direction === 'LONG' ? (barClose - avgFillPrice) : (avgFillPrice - barClose);
    const favLive = direction === 'LONG' ? (livePrice - avgFillPrice) : (avgFillPrice - livePrice);
    if (favBar > 0 && favLive >= 0.5 * favBar && diff <= 1.5 * riskPts) return false;
  }
  return true;
}

function formatEtNaiveNow(nowMs = Date.now()) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/New_York',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date(nowMs)).reduce((a, p) => { a[p.type] = p.value; return a; }, {});
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}`;
}

// Deduped in-memory episode alarms and per-setup runtime state (reset via _resetOvnLockAlarmsForTests)
const episodeLogOnce = new Set();
const skippedDisagreeBars = new Map(); // setupId -> Set<barTs>
const stopMoveBackoff = new Map();     // setupId -> { workingStopId, targetPrice, attempts, lastAttemptAtMs }
const pendingConfirmAt = new Map();    // stopOrderId -> epoch ms

export function _resetOvnLockAlarmsForTests() {
  episodeLogOnce.clear();
  skippedDisagreeBars.clear();
  stopMoveBackoff.clear();
  pendingConfirmAt.clear();
}

async function logEpisodeOnce(key, setupId, eventType, payload, queryFn = query) {
  if (episodeLogOnce.has(key)) return false;
  episodeLogOnce.add(key);
  await appendOvnLockEvent({ setupId, eventType, ...payload }, queryFn);
  await persistExitGate(setupId, `OVN_LOCK_${eventType}`, payload.reason || eventType);
  console.error(`[ovnProfitLock] ${eventType} setup_id=${setupId}: ${payload.reason || ''}`);
  return true;
}

export async function appendOvnLockEvent({
  setupId,
  eventType,
  peakFavPts = null,
  lockStopPrice = null,
  prevStopPrice = null,
  barTs = null,
  livePrice = null,
  reason = null,
}, queryFn = query) {
  try {
    await queryFn(`
      INSERT INTO ovn_profit_lock_events
        (setup_id, event_type, peak_fav_pts, lock_stop_price, prev_stop_price, bar_ts, live_price, reason)
      VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
    `, [setupId, eventType, peakFavPts, lockStopPrice, prevStopPrice, barTs, livePrice, reason]);
  } catch (err) {
    if (err?.code !== '42P01') {
      console.error(`[ovnProfitLock] failed to append event ${eventType} for setup_id=${setupId}:`, err.message);
    }
  }
}

export async function getOvnLockState(setupId, queryFn = query) {
  try {
    const r = await queryFn(`
      SELECT setup_id, peak_fav_pts::float AS peak_fav_pts,
             triggered_at::text AS triggered_at,
             lock_stop_price::float AS lock_stop_price,
             last_bar_ts::text AS last_bar_ts,
             updated_at::text AS updated_at
      FROM ovn_profit_lock_state
      WHERE setup_id = $1
    `, [setupId]);
    return r.rows[0] || null;
  } catch (err) {
    if (err?.code === '42P01') return null;
    throw err;
  }
}

export async function isOvnLockArmed(setupId, queryFn = query) {
  const st = await getOvnLockState(setupId, queryFn);
  return Boolean(st && (st.triggered_at != null || st.lock_stop_price != null));
}

async function upsertOvnLockState({ setupId, direction, peakFavPts, triggeredAt, lockStopPrice, lastBarTs }, queryFn = query) {
  await queryFn(`
    INSERT INTO ovn_profit_lock_state (setup_id, peak_fav_pts, triggered_at, lock_stop_price, last_bar_ts, updated_at)
    VALUES ($1, $2, $3::timestamp, $4, $5::timestamp, NOW())
    ON CONFLICT (setup_id) DO UPDATE SET
      peak_fav_pts = GREATEST(ovn_profit_lock_state.peak_fav_pts, EXCLUDED.peak_fav_pts),
      triggered_at = COALESCE(ovn_profit_lock_state.triggered_at, EXCLUDED.triggered_at),
      lock_stop_price = CASE
        WHEN ovn_profit_lock_state.lock_stop_price IS NULL THEN EXCLUDED.lock_stop_price
        WHEN EXCLUDED.lock_stop_price IS NULL THEN ovn_profit_lock_state.lock_stop_price
        WHEN $6 = 'LONG' THEN GREATEST(ovn_profit_lock_state.lock_stop_price, EXCLUDED.lock_stop_price)
        ELSE LEAST(ovn_profit_lock_state.lock_stop_price, EXCLUDED.lock_stop_price)
      END,
      last_bar_ts = CASE
        WHEN ovn_profit_lock_state.last_bar_ts IS NULL THEN EXCLUDED.last_bar_ts
        WHEN EXCLUDED.last_bar_ts IS NULL THEN ovn_profit_lock_state.last_bar_ts
        ELSE GREATEST(ovn_profit_lock_state.last_bar_ts, EXCLUDED.last_bar_ts)
      END,
      updated_at = NOW()
  `, [setupId, peakFavPts, triggeredAt, lockStopPrice, lastBarTs, direction]);
}

/**
 * R2: Resolve an ACTIVE OVERNIGHT_ORDERFLOW_* active_setups row immediately when its broker STOP fills
 * (and OVN_PROFIT_LOCK is enabled). Compatible with REAL_TRADE_FILTER (resolution IN ('STOP_HIT','TARGET_HIT'),
 * resolution_method='PROFIT_LOCK' when lock was armed else 'PRICE_CLEAN', <=20 chars cv-071, actual_pnl=broker_pnl cv-069).
 */
export async function resolveOvnSetupFromBrokerStopFill(setupId, { stopAvgFillPrice = null, fillTimeEt = null, queryFn = query } = {}) {
  if (!isAnyLockEnabled()) return { resolved: false, reason: 'disabled' };
  const sQ = await queryFn(`
    SELECT id, setup_type, origin_status, status, broker_pnl::float AS broker_pnl
    FROM active_setups WHERE id = $1
  `, [setupId]);
  const s = sQ.rows[0];
  if (!s || !isLockEnabledForSetup(s.setup_type) || s.origin_status !== 'ACTIVE' || s.status !== 'ACTIVE') {
    return { resolved: false, reason: 'not eligible active lock row' };
  }
  const lockState = await getOvnLockState(setupId, queryFn);
  const lockArmed = Boolean(lockState && (lockState.triggered_at != null || lockState.lock_stop_price != null));
  const brokerPnl = s.broker_pnl != null && Number.isFinite(s.broker_pnl) ? Math.round(s.broker_pnl * 100) / 100 : null;
  // J151 Note (cv-069): if broker_pnl is still NULL (e.g. multiplier timed out at stop fill), leave the row ACTIVE
  // for fillPriceRepair / brokerPnlResolver rather than resolving with actual_pnl = NULL and wrong resolution.
  if (brokerPnl == null) {
    return { resolved: false, reason: 'broker_pnl null -- deferred to repair path' };
  }
  const resolution = lockArmed && brokerPnl > 0 ? 'TARGET_HIT' : 'STOP_HIT';
  const method = lockArmed ? 'PROFIT_LOCK' : 'PRICE_CLEAN';
  const resolvedAt = fillTimeEt || formatEtNaiveNow();

  const upd = await queryFn(`
    UPDATE active_setups
    SET status = 'RESOLVED',
        resolution = $2,
        resolution_method = $3,
        actual_pnl = $4,
        price_at_resolution = COALESCE($5, price_at_resolution),
        resolved_at = $6::timestamp,
        updated_at = NOW()
    WHERE id = $1 AND status = 'ACTIVE' AND resolved_at IS NULL
    RETURNING id, resolution, resolution_method, actual_pnl::float AS actual_pnl
  `, [setupId, resolution, method, brokerPnl, stopAvgFillPrice, resolvedAt]);

  if (upd.rows.length > 0 && lockArmed) {
    await appendOvnLockEvent({
      setupId,
      eventType: 'STOP_FILLED',
      peakFavPts: lockState.peak_fav_pts,
      lockStopPrice: lockState.lock_stop_price,
      livePrice: stopAvgFillPrice,
      reason: `broker STOP filled (${resolution}/${method}, broker_pnl=${brokerPnl})`,
    }, queryFn);
  }
  return { resolved: upd.rows.length > 0, row: upd.rows[0] || null };
}

/**
 * R2/R4: Trigger a cv-030 market exit via active_setups + sweepExits (cv-078) when live price is already
 * at/through the ratcheted lock stop (1-tick buffer).
 */
export async function triggerCv030Exit({
  setupId,
  direction,
  avgFillPrice,
  livePrice,
  lockStopPrice,
  peakFavPts,
  barTs = null,
  nowMs = Date.now(),
  reason = null,
  queryFn = query,
}) {
  const estPnl = Math.round(
    ((direction === 'LONG' ? (livePrice - avgFillPrice) : (avgFillPrice - livePrice))
      * LIVE_INSTRUMENT.dollarsPerPoint - LIVE_INSTRUMENT.commissionPerRoundTrip) * 100
  ) / 100;
  const resolution = estPnl > 0 ? 'TARGET_HIT' : 'STOP_HIT';
  const resolvedAt = formatEtNaiveNow(nowMs);
  const upd = await queryFn(`
    UPDATE active_setups
    SET status = 'RESOLVED',
        resolution = $2,
        resolution_method = 'PROFIT_LOCK',
        actual_pnl = $3,
        price_at_resolution = $4,
        resolved_at = $5::timestamp,
        updated_at = NOW()
    WHERE id = $1 AND status = 'ACTIVE' AND resolved_at IS NULL
    RETURNING id
  `, [setupId, resolution, estPnl, livePrice, resolvedAt]);
  if (upd.rows.length === 0) return { triggered: false };

  await appendOvnLockEvent({
    setupId,
    eventType: 'CV030_EXIT',
    peakFavPts,
    lockStopPrice,
    barTs,
    livePrice,
    reason: reason || `live price ${livePrice} at/through lock ${lockStopPrice} (1-tick buffer) -> cv-030 exit`,
  }, queryFn);
  return { triggered: true, resolution, estPnl };
}

async function loadOvnOrderBundle(setupId, queryFn = query) {
  const [eQ, stQ, exQ, tgQ, suQ] = await Promise.all([
    queryFn(`
      SELECT e.id, e.setup_id, e.side, e.status, e.filled_quantity, e.position_open,
             e.avg_fill_price::float AS avg_fill_price,
             e.symbol, e.exchange, e.trade_account, e.environment_service,
             COALESCE(${ENTRY_FILL_TS_SQL}, e.submitted_at)::text AS entry_ts
      FROM order_placements e WHERE e.setup_id = $1 AND e.purpose = 'ENTRY' ORDER BY e.id DESC LIMIT 1
    `, [setupId]),
    queryFn(`
      SELECT id, client_order_id, server_order_id, status, price1::float AS price1, quantity, trade_account
      FROM order_placements WHERE setup_id = $1 AND purpose = 'STOP' ORDER BY id
    `, [setupId]),
    queryFn(`SELECT id, status, client_order_id FROM order_placements WHERE setup_id = $1 AND purpose = 'EXIT' ORDER BY id`, [setupId]),
    queryFn(`SELECT id, status FROM order_placements WHERE setup_id = $1 AND purpose = 'TARGET' ORDER BY id`, [setupId]),
    queryFn(`
      SELECT id, setup_type, origin_status, status, stop_level::float AS stop_level,
             entry_zone_low::float AS entry_zone_low, fired_at::text AS fired_at, expires_at::text AS expires_at
      FROM active_setups WHERE id = $1
    `, [setupId]),
  ]);
  return {
    entry: eQ.rows[0] || null,
    stops: stQ.rows,
    exits: exQ.rows,
    targets: tgQ.rows,
    setup: suQ.rows[0] || null,
  };
}

/**
 * R1/R4: Called from reconciliation.js handleOrderUpdate when a STOP reaches terminal CANCELED during
 * CANCEL-then-NEW fallback. Never submits a new stop if the old stop FILLED, if entry is no longer open,
 * or if live price already crossed lock_stop_price (triggers cv-030 exit instead).
 */
export async function completePendingOvnStopMove(dtcClient, setupId, opts = {}) {
  if (!isAnyLockEnabled()) return { action: 'NOOP:DISABLED' };
  const {
    queryFn = query,
    fetchLastTradeFn = fetchLastTrade,
    nowMs = Date.now(),
    allowedDirections,
    sendAlertFn = sendAlert,
  } = opts;

  const lockState = await getOvnLockState(setupId, queryFn);
  if (!lockState || lockState.lock_stop_price == null) return { action: 'NOOP:NO_LOCK_STATE' };

  const bundle = await loadOvnOrderBundle(setupId, queryFn);
  const { entry, stops, exits, targets, setup } = bundle;
  const family = setup ? getLockFamilyForSetup(setup.setup_type) : null;
  if (!setup || !family || !family.isEnabled() || setup.origin_status !== 'ACTIVE' || setup.status !== 'ACTIVE') {
    return { action: 'NOOP:SETUP_NOT_ACTIVE' };
  }
  const direction = lockDirectionForSetup(setup.setup_type);
  if (!direction) return { action: 'NOOP:INVALID_DIRECTION' };
  if (!entry || entry.status !== 'FILLED' || !(entry.filled_quantity > 0) || !entry.position_open) {
    return { action: 'NOOP:ENTRY_NOT_OPEN' };
  }
  if (!Number.isFinite(entry.avg_fill_price) || entry.avg_fill_price <= 0) {
    return { action: 'NOOP:NULL_FILL_PRICE' };
  }
  if (stops.some((s) => s.status === 'FILLED') || targets.some((t) => t.status === 'FILLED')) {
    return { action: 'NOOP:ALREADY_CLOSED' };
  }
  if (exits.some((x) => EXIT_LIVE_STATUSES.includes(x.status))) {
    return { action: 'NOOP:EXIT_IN_FLIGHT' };
  }
  if (stops.some((s) => STOP_WORKING_STATUSES.includes(s.status) || s.status === 'PENDING_CANCEL')) {
    return { action: 'NOOP:WORKING_STOP_EXISTS' };
  }

  // Re-check live price on ORDER_CANCELED before submitting S<id>R<n> (J145 gap race: cv-030)
  const health = await fetchLastTradeFn().catch(() => null);
  const live = isLivePriceFresh(health, nowMs);
  if (live.ok && isLivePriceThroughLock({ direction, livePrice: live.livePrice, lockStopPrice: lockState.lock_stop_price })) {
    const cv = await triggerCv030Exit({
      setupId,
      direction,
      avgFillPrice: entry.avg_fill_price,
      livePrice: live.livePrice,
      lockStopPrice: lockState.lock_stop_price,
      peakFavPts: lockState.peak_fav_pts,
      nowMs,
      reason: `live price ${live.livePrice} crossed lock ${lockState.lock_stop_price} during CANCEL-then-NEW -> cv-030 exit`,
      queryFn,
    });
    if (cv.triggered && dtcClient?.isLive?.()) {
      await placeExitOrder(dtcClient, {
        setupId,
        symbol: entry.symbol,
        exchange: entry.exchange,
        tradeAccount: entry.trade_account,
        environmentService: entry.environment_service,
      });
    }
    return { action: 'CV030_EXIT', ...cv };
  }

  const res = await ensureProtected(dtcClient, setupId, {
    killSwitch,
    sendAlert: sendAlertFn,
    reason: 'ovn-profit-lock',
    skipBrokerCheck: true,
    ignoreDeadline: true,
  });
  if (res.action === 'STOP_PLACED') {
    await appendOvnLockEvent({
      setupId,
      eventType: 'STOP_MOVED',
      peakFavPts: lockState.peak_fav_pts,
      lockStopPrice: res.stopPrice,
      reason: `CANCEL-then-NEW placed replacement ${res.clientOrderId} at ${res.stopPrice}`,
    }, queryFn);
  }
  return res;
}

async function moveWorkingStop(dtcClient, { setupId, workingStop, lockStopPrice, peakFavPts, useCancelReplace, queryFn }) {
  if (!workingStop.server_order_id) {
    return { action: 'DEFER_NO_SERVER_ID' };
  }
  const prevStopPrice = workingStop.price1;

  if (useCancelReplace) {
    const upd = await queryFn(`
      UPDATE order_placements
      SET status = 'PENDING_CANCEL_REPLACE', last_update_at = NOW()
      WHERE id = $1 AND status IN ('OPEN', 'PARTIALLY_FILLED')
      RETURNING id
    `, [workingStop.id]);
    if (upd.rows.length === 0) return { action: 'NOOP:STATUS_CHANGED' };

    try {
      dtcClient.cancelReplaceOrder({
        serverOrderId: workingStop.server_order_id,
        clientOrderId: workingStop.client_order_id,
        price1: lockStopPrice,
        quantity: 0,
        tradeAccount: workingStop.trade_account,
      });
    } catch (err) {
      await queryFn(`UPDATE order_placements SET status = $2, last_update_at = NOW() WHERE id = $1 AND status = 'PENDING_CANCEL_REPLACE'`, [workingStop.id, workingStop.status]);
      await appendOvnLockEvent({
        setupId,
        eventType: 'STOP_MOVE_FAILED',
        peakFavPts,
        lockStopPrice,
        prevStopPrice,
        reason: `cancelReplaceOrder threw: ${err.message}`,
      }, queryFn);
      return { action: 'MOVE_THROW', error: err.message };
    }

    await appendOvnLockEvent({
      setupId,
      eventType: 'STOP_MOVE_PENDING',
      peakFavPts,
      lockStopPrice,
      prevStopPrice,
      reason: `CANCEL_REPLACE sent on ${workingStop.client_order_id}: ${prevStopPrice} -> ${lockStopPrice}`,
    }, queryFn);
    return { action: 'CANCEL_REPLACE_SENT', clientOrderId: workingStop.client_order_id, price1: lockStopPrice };
  }

  // Strictly sequenced CANCEL-then-NEW fallback (default):
  // Never submit the new stop until handleOrderUpdate confirms terminal CANCELED.
  const upd = await queryFn(`
    UPDATE order_placements
    SET status = 'PENDING_CANCEL', last_update_at = NOW()
    WHERE id = $1 AND status IN ('OPEN', 'PARTIALLY_FILLED')
    RETURNING id
  `, [workingStop.id]);
  if (upd.rows.length === 0) return { action: 'NOOP:STATUS_CHANGED' };

  try {
    dtcClient.cancelOrder({
      serverOrderId: workingStop.server_order_id,
      clientOrderId: workingStop.client_order_id,
    });
  } catch (err) {
    await queryFn(`UPDATE order_placements SET status = $2, last_update_at = NOW() WHERE id = $1 AND status = 'PENDING_CANCEL'`, [workingStop.id, workingStop.status]);
    await appendOvnLockEvent({
      setupId,
      eventType: 'STOP_MOVE_FAILED',
      peakFavPts,
      lockStopPrice,
      prevStopPrice,
      reason: `cancelOrder threw: ${err.message}`,
    }, queryFn);
    return { action: 'MOVE_THROW', error: err.message };
  }

  await appendOvnLockEvent({
    setupId,
    eventType: 'STOP_MOVE_PENDING',
    peakFavPts,
    lockStopPrice,
    prevStopPrice,
    reason: `CANCEL sent on ${workingStop.client_order_id} (${prevStopPrice} -> ${lockStopPrice}); awaiting terminal CANCELED`,
  }, queryFn);
  return { action: 'CANCEL_SENT', clientOrderId: workingStop.client_order_id, price1: lockStopPrice };
}

async function confirmPendingCancelReplace(dtcClient, row, pendingStop, queryFn, nowMs, confirmIntervalMs, forceSnapshotConfirm = false) {
  if (!pendingStop || pendingStop.status !== 'PENDING_CANCEL_REPLACE') return pendingStop;
  const rawLast = pendingStop.raw_last_order_update && typeof pendingStop.raw_last_order_update === 'object'
    ? pendingStop.raw_last_order_update
    : null;
  const tryApplyRawPrice = async (rawPx, sourceLabel) => {
    if (!Number.isFinite(rawPx) || !(rawPx > 0)) return false;
    const mult = await getPriceMultiplier(dtcClient, row.symbol).catch(() => null);
    const scaled = scaleReportedPrice1(rawPx, pendingStop.price1, mult);
    if (!scaled.ok) return false;
    const upd = await queryFn(`
      UPDATE order_placements
      SET status = 'OPEN', price1 = $2, reject_reason = NULL, last_update_at = NOW()
      WHERE id = $1 AND status = 'PENDING_CANCEL_REPLACE'
      RETURNING price1::float AS price1
    `, [pendingStop.id, scaled.price1]);
    if (upd.rows.length > 0) {
      const prevPx = pendingStop.price1;
      pendingStop.status = 'OPEN';
      pendingStop.price1 = upd.rows[0].price1;
      const lk = await getOvnLockState(row.setup_id, queryFn).catch(() => null);
      if (lk) {
        await appendOvnLockEvent({
          setupId: row.setup_id,
          eventType: 'STOP_MOVED',
          peakFavPts: lk.peak_fav_pts,
          lockStopPrice: pendingStop.price1,
          prevStopPrice: prevPx,
          reason: `CANCEL_REPLACE confirmed via ${sourceLabel} (${pendingStop.client_order_id}): ${prevPx} -> ${pendingStop.price1}`,
        }, queryFn);
      }
      return true;
    }
    return false;
  };

  if (rawLast && (rawLast.OrderUpdateReason === 7 || (rawLast.OrderUpdateReason === 1 && rawLast.OrderStatus === 4))) {
    const rawPx = Number(rawLast.Price1);
    if (await tryApplyRawPrice(rawPx, `cached-reason-${rawLast.OrderUpdateReason}`)) return pendingStop;
  }

  const lastConfirm = pendingConfirmAt.get(pendingStop.id) ?? 0;
  if (dtcClient?.isLoggedOn && (forceSnapshotConfirm || nowMs - lastConfirm >= confirmIntervalMs)) {
    const snap = await getBrokerSnapshot(dtcClient, { collectWindowMs: 1500, tradeAccount: pendingStop.trade_account || undefined }).catch(() => ({ failed: true, openOrders: [] }));
    if (!snap.failed) {
      const match = snap.openOrders.find(
        (o) => o.ClientOrderID === pendingStop.client_order_id || (pendingStop.server_order_id && o.ServerOrderID === pendingStop.server_order_id)
      );
      if (match) {
        const applied = await tryApplyRawPrice(Number(match.Price1), 'broker-snapshot');
        if (applied) pendingConfirmAt.delete(pendingStop.id);
        else {
          const mult = await getPriceMultiplier(dtcClient, row.symbol).catch(() => null);
          if (mult != null) pendingConfirmAt.set(pendingStop.id, nowMs);
        }
      } else {
        pendingConfirmAt.set(pendingStop.id, nowMs);
        const recheck = await queryFn(`SELECT status FROM order_placements WHERE id = $1`, [pendingStop.id]);
        if (recheck.rows[0]?.status === 'PENDING_CANCEL_REPLACE') {
          await queryFn(
            `UPDATE order_placements SET status = 'CANCELED', reject_reason = 'cancel-replace not at broker on confirm', last_update_at = NOW()
             WHERE id = $1 AND status = 'PENDING_CANCEL_REPLACE'`,
            [pendingStop.id]
          );
          pendingStop.status = 'CANCELED';
        }
      }
    }
  }
  return pendingStop;
}

async function hasBrkBigRunup(setupId, queryFn = query) {
  try {
    const r = await queryFn(
      `SELECT runup_big FROM break_run_events WHERE setup_id = $1 ORDER BY id DESC LIMIT 1`,
      [setupId]
    );
    return r.rows[0]?.runup_big === true;
  } catch (err) {
    if (err?.code === '42703' || err?.code === '42P01') return false;
    throw err;
  }
}

const heldDisagreeBars = new Map(); // setupId -> Set<barTs>

/**
 * Periodic evaluation pass called from sweepRealOrdersOnce() (15s poll, no new timer).
 * Gated ONLY on dtcClient.isLive(), isAnyLockEnabled(), and a filled open position in an enabled family
 * (never gated on killSwitch.isArmed(), R6 / cv-042).
 */
export async function sweepOvnProfitLock(dtcClient, opts = {}) {
  if (!isAnyLockEnabled()) return { skipped: 'disabled' };
  if (!dtcClient || !dtcClient.isLive || !dtcClient.isLive()) return { skipped: 'not live' };

  const {
    queryFn = query,
    fetchLastTradeFn = fetchLastTrade,
    nowMs = Date.now(),
    allowedDirections,
    useCancelReplace = useCancelReplaceForOvnLock(),
    staleBarMinutes = OVN_LOCK_STALE_BAR_MINUTES,
    sendAlertFn = sendAlert,
    moveBackoffBaseMs = OVN_LOCK_MOVE_BACKOFF_BASE_MS,
    maxMoveResends = OVN_LOCK_MAX_MOVE_RESENDS,
    snapshotConfirmIntervalMs = OVN_LOCK_SNAPSHOT_CONFIRM_INTERVAL_MS,
    forceSnapshotConfirm = false,
  } = opts;

  if (isOvnLockFrozenForEarlyClose(new Date(nowMs))) {
    return { skipped: 'early_close_freeze', checked: 0, results: [] };
  }

  const enabledFamilies = LOCK_FAMILIES.filter((f) => f.isEnabled());
  const prefixClauses = enabledFamilies
    .map((f) => (f.sqlExcludeLike ? `(a.setup_type LIKE '${f.sqlLike}' AND a.setup_type NOT LIKE '${f.sqlExcludeLike}')` : `a.setup_type LIKE '${f.sqlLike}'`))
    .join(' OR ');

  const candidatesQ = await queryFn(`
    SELECT a.id AS setup_id, a.setup_type, a.trade_date::text AS trade_date,
           a.fired_at::text AS fired_at, a.expires_at::text AS expires_at,
           a.stop_level::float AS stop_level, a.entry_zone_low::float AS entry_zone_low,
           e.id AS entry_order_id, e.side AS entry_side, e.status AS entry_status,
           e.filled_quantity, e.position_open, e.avg_fill_price::float AS avg_fill_price,
           e.symbol, e.exchange, e.trade_account, e.environment_service,
           COALESCE(${ENTRY_FILL_TS_SQL}, e.submitted_at, a.fired_at)::text AS entry_ts
    FROM active_setups a
    JOIN order_placements e ON e.setup_id = a.id AND e.purpose = 'ENTRY'
    WHERE (${prefixClauses})
      AND a.origin_status = 'ACTIVE'
      AND a.status = 'ACTIVE'
      AND a.resolved_at IS NULL
    ORDER BY a.id ASC
  `);

  if (candidatesQ.rows.length === 0) return { checked: 0, results: [] };

  const results = [];
  const schedule = isPriceFeedExpectedOpen(nowMs);
  let cachedHealth = undefined;
  const getLiveHealth = async () => {
    if (cachedHealth === undefined) cachedHealth = await fetchLastTradeFn().catch(() => null);
    return cachedHealth;
  };

  for (const row of candidatesQ.rows) {
    const setupId = row.setup_id;
    try {
      const family = getLockFamilyForSetup(row.setup_type);
      if (!family || !family.isEnabled()) {
        results.push({ setupId, action: 'SKIP_FAMILY_DISABLED' });
        continue;
      }
      const direction = lockDirectionForSetup(row.setup_type);
      const dirs = allowedDirections ?? family.allowedDirections;
      if (!direction || !dirs.has(direction)) {
        results.push({ setupId, action: 'SKIP_DIRECTION_DISABLED' });
        continue;
      }
      if (family.requiresRunupBig) {
        const isBig = await hasBrkBigRunup(setupId, queryFn);
        if (!isBig) {
          results.push({ setupId, action: 'SKIP_NO_BIG_RUNUP' });
          continue;
        }
      }
      // Fail-closed entry prerequisites (R4 + R6 J131 E<id>C resting guard)
      if (row.entry_status !== 'FILLED' || !(Number(row.filled_quantity) > 0) || row.position_open !== true) {
        results.push({ setupId, action: 'SKIP_NOT_FILLED_OPEN' });
        continue;
      }
      if (!Number.isFinite(row.avg_fill_price) || !(row.avg_fill_price > 0)) {
        await logEpisodeOnce(`null_fill|${setupId}`, setupId, 'NULL_FILL_PRICE', {
          reason: `avg_fill_price=${row.avg_fill_price} is null/invalid; skipping lock evaluation`,
        }, queryFn);
        results.push({ setupId, action: 'SKIP_NULL_FILL_PRICE' });
        continue;
      }
      if (!Number.isFinite(row.stop_level) || !(row.stop_level > 0)) {
        await logEpisodeOnce(`bad_stop|${setupId}`, setupId, 'INVALID_INITIAL_STOP', {
          reason: `initial stop_level=${row.stop_level} invalid; skipping lock evaluation`,
        }, queryFn);
        results.push({ setupId, action: 'SKIP_INVALID_INITIAL_STOP' });
        continue;
      }

      const [stopsQ, exitsQ, targetsQ] = await Promise.all([
        queryFn(`SELECT id, client_order_id, server_order_id, status, price1::float AS price1, trade_account, raw_last_order_update FROM order_placements WHERE setup_id = $1 AND purpose = 'STOP' ORDER BY id`, [setupId]),
        queryFn(`SELECT id, status FROM order_placements WHERE setup_id = $1 AND purpose = 'EXIT' ORDER BY id`, [setupId]),
        queryFn(`SELECT id, status FROM order_placements WHERE setup_id = $1 AND purpose = 'TARGET' ORDER BY id`, [setupId]),
      ]);
      const stops = stopsQ.rows;
      if (stops.some((s) => s.status === 'FILLED') || targetsQ.rows.some((t) => t.status === 'FILLED')) {
        results.push({ setupId, action: 'SKIP_ALREADY_CLOSED' });
        continue;
      }
      if (exitsQ.rows.some((x) => EXIT_LIVE_STATUSES.includes(x.status))) {
        results.push({ setupId, action: 'SKIP_EXIT_IN_FLIGHT' });
        continue;
      }

      // F1: one stop move in flight -- confirm PENDING_CANCEL_REPLACE via cached reason=7 / broker snapshot when ready
      for (const s of stops) {
        if (s.status === 'PENDING_CANCEL_REPLACE') {
          await confirmPendingCancelReplace(dtcClient, row, s, queryFn, nowMs, snapshotConfirmIntervalMs, forceSnapshotConfirm);
        }
      }
      const pendingMoveStop = [...stops].reverse().find((s) => s.status === 'PENDING_CANCEL' || s.status === 'PENDING_CANCEL_REPLACE') || null;
      if (pendingMoveStop) {
        results.push({ setupId, action: `DEFER_${pendingMoveStop.status}` });
        continue;
      }
      const workingStop = [...stops].reverse().find((s) => STOP_WORKING_STATUSES.includes(s.status)) || null;

      const lockState = await getOvnLockState(setupId, queryFn);
      const entryMinuteTs = `${String(row.entry_ts || row.fired_at).slice(0, 16)}:00`;
      const barsQ = await queryFn(`
        SELECT ts::text AS ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close
        FROM price_bars_primary
        WHERE symbol = 'NQ'
          AND ts >= GREATEST($1::timestamp, date_trunc('minute', NOW() AT TIME ZONE 'America/New_York') - interval '48 hours')
          AND ($2::timestamp IS NULL OR ts > $2::timestamp)
          AND ts < date_trunc('minute', NOW() AT TIME ZONE 'America/New_York')
          AND ($3::timestamp IS NULL OR ts <= $3::timestamp)
        ORDER BY ts ASC
      `, [entryMinuteTs, lockState?.last_bar_ts ?? null, row.expires_at ?? null]);

      const bars = [...(barsQ.rows || [])].sort((a, b) => (a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : 0));

      // Check latest bar freshness (hr-014 / cv-011 / R4): query latest feed bar if current batch was empty
      let latestFeedBar = bars.length > 0 ? bars[bars.length - 1] : null;
      if (!latestFeedBar) {
        const latestQ = await queryFn(`
          SELECT ts::text AS ts, open::float AS open, high::float AS high, low::float AS low, close::float AS close
          FROM price_bars_primary
          WHERE symbol = 'NQ'
            AND ts >= CURRENT_DATE - 5
            AND ts < date_trunc('minute', NOW() AT TIME ZONE 'America/New_York')
          ORDER BY ts DESC LIMIT 1
        `);
        const lrows = [...(latestQ.rows || [])].sort((a, b) => (a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : 0));
        latestFeedBar = lrows.length > 0 ? lrows[lrows.length - 1] : null;
      }

      const latestAgeMin = latestFeedBar ? feedAgeMinutes(latestFeedBar.ts, nowMs) : null;
      const isFeedStale = schedule.open && (!latestFeedBar || !Number.isFinite(latestAgeMin) || latestAgeMin > staleBarMinutes || latestAgeMin < -2);
      if (isFeedStale) {
        await logEpisodeOnce(`stale|${setupId}|${latestFeedBar?.ts || 'none'}`, setupId, 'STALE_FEED', {
          barTs: latestFeedBar?.ts || null,
          reason: `latest completed NQ bar stale (ts=${latestFeedBar?.ts || 'none'}, ageMin=${latestAgeMin == null ? 'null' : latestAgeMin.toFixed(1)}, limit=${staleBarMinutes}) while feed open`,
        }, queryFn);
        results.push({ setupId, action: 'NOOP_STALE_FEED' });
        continue;
      }

      // Compute effective baseline stop (respecting gap adjustment if initial fill was past stopLevel)
      const baseResolved = resolveStopPrice({
        entrySide: row.entry_side,
        stopLevel: row.stop_level,
        entryLevel: row.entry_zone_low,
        fillPx: row.avg_fill_price,
      });
      const effectiveBaseStop = baseResolved.stopPrice;

      let peakFavPts = lockState?.peak_fav_pts ?? 0;
      let triggeredAt = lockState?.triggered_at ?? null;
      let lockStopPrice = lockState?.lock_stop_price ?? null;
      let lastBarTs = lockState?.last_bar_ts ?? null;
      const riskPts = Math.max(Math.abs(row.avg_fill_price - row.stop_level), family.riskFloorPts);
      let newlyTriggeredAt = null;
      let lastSaneBar = latestFeedBar;

      // J258 should-fix: if lock is already armed and fresh live price is already through the lock, take cv-030 exit immediately (never stall on bar walk/disagree)
      if ((family.name === 'BRK' || family.name === 'OOB') && lockStopPrice != null) {   // BRK & OOB: OVN (live) keeps its pre-J261 path byte-for-byte
        const preHealth = await getLiveHealth();
        const preLive = isLivePriceFresh(preHealth, nowMs);
        if (preLive.ok && isLivePriceThroughLock({ direction, livePrice: preLive.livePrice, lockStopPrice })) {
          const cv = await triggerCv030Exit({
            setupId,
            direction,
            avgFillPrice: row.avg_fill_price,
            livePrice: preLive.livePrice,
            lockStopPrice,
            peakFavPts,
            barTs: lastSaneBar?.ts || null,
            nowMs,
            queryFn,
          });
          if (cv.triggered && opts.runExitSweep === true) {
            await placeExitOrder(dtcClient, {
              setupId,
              symbol: row.symbol,
              exchange: row.exchange,
              tradeAccount: row.trade_account,
              environmentService: row.environment_service,
            });
          }
          results.push({ setupId, action: 'CV030_EXIT', ...cv });
          continue;
        }
      }

      // Walk newly completed bars (check EVERY bar for live/neighbour disagreement, F2)
      const saneBars = [];
      for (const b of bars) {
        if (!isBarOhlcSane(b)) {
          await appendOvnLockEvent({
            setupId,
            eventType: 'BAD_BAR',
            barTs: b.ts,
            reason: `failed OHLC sanity: o=${b.open} h=${b.high} l=${b.low} c=${b.close}`,
          }, queryFn);
          continue;
        }
        saneBars.push(b);
      }

      if (saneBars.length > 0) {
        const health = await getLiveHealth();
        const live = isLivePriceFresh(health, nowMs);
        if (!skippedDisagreeBars.has(setupId)) skippedDisagreeBars.set(setupId, new Set());
        if (!heldDisagreeBars.has(setupId)) heldDisagreeBars.set(setupId, new Set());
        const skippedSet = skippedDisagreeBars.get(setupId);
        const heldSet = heldDisagreeBars.get(setupId);

        let walkedCount = 0;
        let heldNewest = false;
        for (let i = 0; i < saneBars.length; i++) {
          const b = saneBars[i];
          if (skippedSet.has(b.ts)) continue;

          const disagreesWithLive = live.ok && isLiveBarDisagreement({
            livePrice: live.livePrice,
            barClose: b.close,
            riskPts,
            direction,
            avgFillPrice: row.avg_fill_price,
          });
          const prevBar = i > 0 ? saneBars[i - 1] : null;
          const nextBar = i < saneBars.length - 1 ? saneBars[i + 1] : null;
          const isIsolatedNeighbourSpike = Boolean(
            prevBar && nextBar
            && Math.abs(b.close - prevBar.close) > 0.5 * riskPts
            && Math.abs(b.close - nextBar.close) > 0.5 * riskPts
            && Math.abs(nextBar.close - prevBar.close) <= 0.5 * riskPts
          );
          const wasHeldAndContradicted = Boolean(
            !live.ok && heldSet.has(b.ts) && nextBar && Math.abs(b.close - nextBar.close) > 0.5 * riskPts
          );

          if ((disagreesWithLive && i < saneBars.length - 1) || isIsolatedNeighbourSpike || wasHeldAndContradicted) {
            skippedSet.add(b.ts);
            heldSet.delete(b.ts);
            await logEpisodeOnce(`disagree_skip|${setupId}|${b.ts}`, setupId, 'LIVE_BAR_DISAGREE', {
              barTs: b.ts,
              livePrice: live.ok ? live.livePrice : null,
              reason: `bar ${b.ts} close=${b.close} disagreed with ${disagreesWithLive ? `live=${live.livePrice}` : 'neighbours'} -- skipped permanently`,
            }, queryFn);
            continue;
          }

          if (disagreesWithLive && i === saneBars.length - 1) {
            heldSet.add(b.ts);
            await logEpisodeOnce(`disagree|${setupId}|${b.ts}`, setupId, 'LIVE_BAR_DISAGREE', {
              barTs: b.ts,
              livePrice: live.livePrice,
              reason: `live price ${live.livePrice} disagrees sharply with latest bar close ${b.close} (diff=${Math.abs(live.livePrice - b.close).toFixed(2)}, risk=${riskPts.toFixed(2)}) -- holding 1 poll`,
            }, queryFn);
            heldNewest = true;
            break;
          }

          heldSet.delete(b.ts);
          const step = computeLockStep({
            direction,
            avgFillPrice: row.avg_fill_price,
            initialStopLevel: row.stop_level,
            effectiveBaseStop,
            barClose: b.close,
            prevPeakFavPts: peakFavPts,
            prevTriggeredAt: triggeredAt,
            prevLockStopPrice: lockStopPrice,
            barTs: b.ts,
            triggerR: family.triggerR,
            lockFrac: family.lockFrac,
            riskFloorPts: family.riskFloorPts,
          });
          if (!triggeredAt && step.triggeredAt) newlyTriggeredAt = step.triggeredAt;
          peakFavPts = step.peakFavPts;
          triggeredAt = step.triggeredAt;
          lockStopPrice = step.lockStopPrice;
          lastBarTs = b.ts;
          lastSaneBar = b;
          walkedCount++;
        }

        if (walkedCount > 0) {
          await upsertOvnLockState({
            setupId,
            direction,
            peakFavPts,
            triggeredAt,
            lockStopPrice,
            lastBarTs,
          }, queryFn);

          if (newlyTriggeredAt) {
            await appendOvnLockEvent({
              setupId,
              eventType: 'TRIGGERED',
              peakFavPts,
              lockStopPrice,
              barTs: newlyTriggeredAt,
              reason: `profit lock triggered: peak=${peakFavPts.toFixed(2)}pt >= ${family.triggerR}*${riskPts.toFixed(2)}pt, lock=${lockStopPrice}`,
            }, queryFn);
          }
        }

        if (heldNewest) {
          results.push({ setupId, action: 'HOLD_LIVE_BAR_DISAGREE' });
          continue;
        }
      }

      if (lockStopPrice == null) {
        results.push({ setupId, action: 'NOOP_NOT_TRIGGERED', peakFavPts });
        continue;
      }

      // Determine whether a stop move (or missing-stop placement) is required
      const currentStopPx = workingStop?.price1;
      const stopAlreadyTighterOrEqual = workingStop && Number.isFinite(currentStopPx) && (
        direction === 'LONG' ? currentStopPx >= lockStopPrice : currentStopPx <= lockStopPrice
      );

      if (stopAlreadyTighterOrEqual) {
        stopMoveBackoff.delete(setupId);
        results.push({ setupId, action: 'NOOP_AT_LOCK', lockStopPrice, peakFavPts });
        continue;
      }

      // Before any stop move (or placing replacement), read fresh live price (R4). BRK (J258 should-fix): never move a stop on the stale-bar fallback, and check cv-030
      // before the live / bar disagreement hold. OVN keeps its pre-J261 order byte-for-byte (it is live; changing it is a separate decision).
      const health = await getLiveHealth();
      const live = isLivePriceFresh(health, nowMs);
      let refPrice = null;
      if (family.name !== 'BRK') {
        if (live.ok) {
          if (lastSaneBar && isLiveBarDisagreement({ livePrice: live.livePrice, barClose: lastSaneBar.close, riskPts, direction, avgFillPrice: row.avg_fill_price })) {
            await logEpisodeOnce(`disagree_move|${setupId}|${lastSaneBar.ts}`, setupId, 'LIVE_BAR_DISAGREE', {
              barTs: lastSaneBar.ts,
              livePrice: live.livePrice,
              lockStopPrice,
              reason: `live price ${live.livePrice} disagrees sharply with bar ${lastSaneBar.close} before stop move -- holding 1 poll`,
            }, queryFn);
            results.push({ setupId, action: 'HOLD_LIVE_BAR_DISAGREE' });
            continue;
          }
          refPrice = live.livePrice;
        } else if (lastSaneBar && Number.isFinite(feedAgeMinutes(lastSaneBar.ts, nowMs)) && feedAgeMinutes(lastSaneBar.ts, nowMs) <= 2) {
          refPrice = lastSaneBar.close;
        } else {
          await logEpisodeOnce(`no_live_ref|${setupId}|${lastSaneBar?.ts || 'none'}`, setupId, 'STALE_LIVE_FOR_MOVE', {
            barTs: lastSaneBar?.ts || null,
            lockStopPrice,
            reason: `no fresh live price (${live.why}) and no bar <= 2 min old; deferring stop move`,
          }, queryFn);
          results.push({ setupId, action: 'DEFER_NO_FRESH_PRICE' });
          continue;
        }
      } else if (!live.ok) {
        await logEpisodeOnce(`no_live_ref|${setupId}|${lastSaneBar?.ts || 'none'}`, setupId, 'STALE_LIVE_FOR_MOVE', {
          barTs: lastSaneBar?.ts || null,
          lockStopPrice,
          reason: `no fresh live price (${live.why}); deferring stop move`,
        }, queryFn);
        results.push({ setupId, action: 'DEFER_NO_FRESH_PRICE' });
        continue;
      } else {
        refPrice = live.livePrice;
      }

      if (isLivePriceThroughLock({ direction, livePrice: refPrice, lockStopPrice })) {
        const cv = await triggerCv030Exit({
          setupId,
          direction,
          avgFillPrice: row.avg_fill_price,
          livePrice: refPrice,
          lockStopPrice,
          peakFavPts,
          barTs: lastSaneBar?.ts || null,
          nowMs,
          queryFn,
        });
        if (cv.triggered && opts.runExitSweep === true) {
          await placeExitOrder(dtcClient, {
            setupId,
            symbol: row.symbol,
            exchange: row.exchange,
            tradeAccount: row.trade_account,
            environmentService: row.environment_service,
          });
        }
        results.push({ setupId, action: 'CV030_EXIT', ...cv });
        continue;
      }

      if (family.name === 'BRK' && lastSaneBar && isLiveBarDisagreement({ livePrice: live.livePrice, barClose: lastSaneBar.close, riskPts, direction, avgFillPrice: row.avg_fill_price })) {
        await logEpisodeOnce(`disagree_move|${setupId}|${lastSaneBar.ts}`, setupId, 'LIVE_BAR_DISAGREE', {
          barTs: lastSaneBar.ts,
          livePrice: live.livePrice,
          lockStopPrice,
          reason: `live price ${live.livePrice} disagrees sharply with bar ${lastSaneBar.close} before stop move -- holding 1 poll`,
        }, queryFn);
        results.push({ setupId, action: 'HOLD_LIVE_BAR_DISAGREE' });
        continue;
      }

      if (!workingStop) {
        // No working stop (e.g. previous CANCELED or REJECTED) -> repair via protection.js at ratcheted lockStopPrice
        const rep = await ensureProtected(dtcClient, setupId, {
          killSwitch,
          sendAlert: sendAlertFn,
          reason: 'ovn-profit-lock',
          skipBrokerCheck: true,
          ignoreDeadline: true,
        });
        results.push({ setupId, ...rep });
        continue;
      }

      // F1: Bound re-sends with exponential back-off on repeated unconfirmed/rejected moves for the same workingStop
      let prevAttempts = 0;
      const prevMove = stopMoveBackoff.get(setupId);
      if (prevMove && prevMove.workingStopId === workingStop.id) {
        const prevSucceeded = prevMove.targetPrice !== lockStopPrice
          && Number.isFinite(currentStopPx)
          && (direction === 'LONG' ? currentStopPx >= prevMove.targetPrice : currentStopPx <= prevMove.targetPrice);
        if (prevSucceeded) {
          stopMoveBackoff.delete(setupId);
        } else {
          prevAttempts = prevMove.attempts;
          if (prevAttempts >= maxMoveResends) {
            await logEpisodeOnce(`move_max_retries|${setupId}|${workingStop.id}`, setupId, 'STOP_MOVE_MAX_RETRIES', {
              lockStopPrice,
              prevStopPrice: currentStopPx,
              reason: `stop move on ${workingStop.client_order_id} reached max resends (${maxMoveResends}) without confirmed price1 update; stopping re-sends`,
            }, queryFn);
            results.push({ setupId, action: 'NOOP_MOVE_MAX_RETRIES', attempts: prevAttempts, lockStopPrice });
            continue;
          }
          const delayMs = moveBackoffBaseMs * Math.pow(2, prevAttempts - 1);
          if (nowMs - prevMove.lastAttemptAtMs < delayMs) {
            results.push({ setupId, action: 'DEFER_MOVE_BACKOFF', attempts: prevAttempts, lockStopPrice });
            continue;
          }
        }
      }

      const mv = await moveWorkingStop(dtcClient, {
        setupId,
        workingStop,
        lockStopPrice,
        peakFavPts,
        useCancelReplace,
        queryFn,
      });
      if (mv.action === 'CANCEL_REPLACE_SENT' || mv.action === 'CANCEL_SENT' || mv.action === 'MOVE_THROW') {
        stopMoveBackoff.set(setupId, {
          workingStopId: workingStop.id,
          targetPrice: lockStopPrice,
          attempts: prevAttempts + 1,
          lastAttemptAtMs: nowMs,
        });
      }
      results.push({ setupId, ...mv });
    } catch (err) {
      console.error(`[ovnProfitLock] setup_id=${setupId} failed:`, err.message);
      results.push({ setupId, action: 'ERROR', error: err.message });
    }
  }

  return { checked: candidatesQ.rows.length, results };
}
