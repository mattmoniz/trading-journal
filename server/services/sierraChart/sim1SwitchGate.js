// Sim1 Switch Gate (JOB J89 + J98, 2026-11-25): Engine B S2 rate-scaled day switch (W5/C5/U7, k=0.75, cap 15/20) + in-day off-for-the-day live gate.
// Replaces LIVE_ROSTER / SETUP_STATUS / DOW "stay shadow" gates on Sim1 ONLY (DTC_AUTO_REARM_SAFE=true),
// leaving all hard safety gates and all explicit exemptions untouched.
// Rules match scripts/fire_sim/unified_account.py, switch_day_replay.py (S2), onoff_shadow_journal.py, and first_two_tell.py.

import fs from 'fs';
import { fileURLToPath } from 'url';
import { query } from '../../db.js';
import { LIVE_INSTRUMENT } from '../../config/instruments.js';
import {
  getBetClass,
  isAmtTellType,
  isBreakRunType,
  isBreakRetestType,
  isCrudeApiType,
  isExpiryTradeType,
  isGapReversalType,
  isGoldAuctionType,
  isGoldMonthType,
  isGrindUpType,
  isNoiseBandType,
  isOdteOrbType,
  isOobOrbType,
  isOpenHalfHourType,
  isPayrollsAmType,
  isRetailEveType,
  rootOfSetupType,
  isVolControlCloseType,
  isVacuumExpType,
  mmFamily,
  resolveDirection,
  setupKind,
} from '../../config/setupTypes.js';
import { etDateOf, shiftDays } from '../../lib/dateMath.js';
import { etNaiveTimestampToMs, isInNewEntryDeadZone, isInRthOpenDeadZone } from '../acdShared.js';
import {
  isCrossDirectionFastFlip,
  isOppositeDirectionOpen,
  isPostWinOppositeFamilyBlocked,
  isSameSetupRefireBlocked,
  postWinFamilyOf,
} from '../acdRiskGates.js';
import { getSessionCloseInfo } from '../marketCalendar.js';
import { evaluateExpansionFadeGate } from '../expansionFadeGate.js';
import { isEarlyCloseEntryBlocked } from '../earlyCloseFlatten.js';
import { evaluateOpeningDrive } from '../openingDriveGate.js';
import {
  CAPITAL_EXPOSURE_OVERRIDE,
  MARKET_MECHANICS_SIM1_EXCLUDED,
  SIM1_FADE_LOG_ONLY,
  SIM1_TRADE_ROSTER,
  SIM_FORWARD_TEST,
  getSim1StepdownState,
  isLiveTimeWindowBlocked,
  isSim1FadeLogOnly,
  isSim1RosterLogOnly,
  refreshSim1StepdownCache,
} from '../setupEligibility.js';

export const SIM1_SWITCH_GATE = { enabled: true, addedDate: '2026-11-26' };   // live since the 2026-11-26 ~09:33 ET restart

export const DEFAULT_DECISIONS_PATH = fileURLToPath(
  new URL('../../../scratch/onoff_journal/decisions_by_direction.jsonl', import.meta.url)
);
export const DEFAULT_THRESHOLDS_PATH = fileURLToPath(
  new URL('../../../scratch/onoff_journal/sim1_switch_thresholds.json', import.meta.url)
);
export const DEFAULT_SERVER_ERRORS_PATH = fileURLToPath(
  new URL('../../../scratch/server_errors.jsonl', import.meta.url)
);

// Non-promotable SHADOW causes (risk discipline / structural guards, never bypassed by the switch).
const NON_PROMOTABLE_SHADOW_REASONS = new Set([
  'CLUSTER_LOSS',
  'CLUSTER_ALREADY_FIRED',
  'CLUSTER_SIBLING_TOUCH_CREDIT',
  'EARLY_TOUCH_BACKFILL',
  'OPPOSITE_DIRECTION_OPEN',
  'POST_WIN_OPP_FAMILY_REV',
  'SAME_TYPE_REFIRE',
  'SAME_TYPE_REFIRE_COOLDOWN',
  'OPENING_DRIVE_COUNTER_TRADE',
  'ROTATION_DIRECTION_CONFLICT',
  'LIVE_TIME_WINDOW',
  'POST_RTH_DEAD_ZONE',
  'RTH_OPEN_DEAD_ZONE',
  'ML_VETO_GATE',
  'ML_VETO_GATE_WINDOW',
  'CASCADE_BREAKER',
  'MAX_DAILY_LOSS',
  'GUARD_DLL',
  'GUARD_EVENT',
  'GUARD_SIM1_DEMOTED',
  'GUARD_SWITCH_BENCH',
  'GUARD_SWITCH_OFFDAY',
  'GUARD_SWITCH_UNAVAILABLE',
  'GUARD_EXPANSION_FADE',
  'EVENT_BLACKOUT',
  'NON_FLAGGED_DAY',
  'NON_SIM_PROFILE',
  'SKIPPED_CAP',
  'SKIPPED_DISARMED',
  'SKIPPED_DISABLED',
  'SKIPPED_STALE',
  'SKIPPED_EVENT',
  'OPPOSITE_POSITION_OPEN',
  'SIM1_STEPDOWN',
  'STOP_NEVER_SWEPT',
  'STOP_DAY_CLUSTERED',
]);

// Promotable SHADOW reasons (suppressed merely by calibration / roster / monitor-only status).
const PROMOTABLE_SHADOW_REASONS = new Set([
  'NOT_LIVE_ELIGIBLE',
  'NOT_ON_LIVE_ROSTER',
  'LIVE_ROSTER_UNAVAILABLE',
  'SUPPRESSED_FADE',
  'SUPPRESSED_OTHER',
  'PERFORMANCE_BELOW_THRESHOLD',
  'DOW_SUPPRESSED',
  'NO_ACTIVE_SLOT_PERSIST',
  'NEW_SIGNAL_UNDER_LIVE_EVALUATION',
  'UNCALIBRATED_TRAIL_VARIANT',
]);

const _alarmedSessionKeys = new Set();
let _testOverrides = null;

export function __setSim1SwitchConfigForTest(overrides) {
  _testOverrides = overrides ? { ...overrides } : null;
}

export function __resetSim1SwitchForTest() {
  _alarmedSessionKeys.clear();
  _testOverrides = null;
}

export function isSim1Profile() {
  return String(process.env.DTC_AUTO_REARM_SAFE).toLowerCase() === 'true';
}

export function isSim1SwitchActive() {
  return SIM1_SWITCH_GATE.enabled === true && isSim1Profile();
}

export function isSim1SwitchExempt(setupType) {
  if (typeof setupType !== 'string' || !setupType) return false;
  return (
    SIM_FORWARD_TEST.has(setupType)
    || isOdteOrbType(setupType)
    || isAmtTellType(setupType)
    || isVacuumExpType(setupType)
    || isOpenHalfHourType(setupType)   // 2026-12-05: the 09:59 opening rule on Sim1 (openHalfHourOrders.js); judged by its own pre-registered reads
    || isVolControlCloseType(setupType)   // 2026-12-08: the vol-control close rule on Sim1 (volControlCloseOrders.js, row 400); judged by its paper log at 60 NQ trades
    || isOobOrbType(setupType)   // 2026-12-12: Out-of-Balance ORB-30m MNQ/MES risk-switch trial on Sim1 (oobOrbOrders.js)
    || isGoldMonthType(setupType)   // 2026-12-13: the gold month-level rule on Sim1 (goldMonthOrders.js, MGC); without this entry every gold row would turn SHADOW as UNMAPPED
    || isExpiryTradeType(setupType)   // 2026-12-13 (register row 487): the expiry-week trades on Sim1 (expiryWeekOrders.js, MNQ + MES seats); without this entry every expiry row would turn SHADOW as UNMAPPED
    || isCrudeApiType(setupType)   // 2026-12-14 (register row 542): the crude API seat on Sim1 (crudeApiOrders.js, 1 MCL); without this entry every row would turn SHADOW as UNMAPPED
    || isGoldAuctionType(setupType)   // 2026-12-14 (registers 514 / 536): the gold auction short on Sim1 (goldAuctionOrders.js, 1 MGC); without this entry every row would turn SHADOW as UNMAPPED
    || isGapReversalType(setupType)   // 2026-12-14 (registers 519 / 521): the overnight-gap reversal on Sim1 (gapReversalOrders.js, 1 MNQ); without this entry every row would turn SHADOW as UNMAPPED
    || isNoiseBandType(setupType)   // 2026-12-13 (register rows 500 / 505): the noise-band trend rule on Sim1 (noiseBandOrders.js, 1 MNQ); without this entry every NB row would turn SHADOW as UNMAPPED
    || isRetailEveType(setupType)   // 2026-12-15 (register row 598): the retail-sales eve trial on Sim1 (retailEveOrders.js, 1 MES / 1 MNQ); without this entry every row would turn SHADOW as UNMAPPED
    || isPayrollsAmType(setupType)   // 2026-12-15 (register row 593): the payrolls-morning trial on Sim1 (payrollsAmOrders.js, 1 MNQ / MES / M2K); without this entry every row would turn SHADOW as UNMAPPED
    || isBreakRetestType(setupType)   // 2026-12-08: break and run's long retest add-on on Sim1 (breakRunOrders.js / breakRetest.js); judged by row 387's paper log
    || isBreakRunType(setupType)   // 2026-12-05: the cash-hours break trade on Sim1 (breakRunOrders.js); judged by its own pre-registered reads
    || isGrindUpType(setupType)   // 2026-12-06: the grind-up TRIAL on Sim1 (grindUpShadow.js, register row 336); judged by its own registered forward reads
  );
}

/** Match scripts/fire_sim/switch_day_replay.py switching_family. */
export function switchingFamily(setupType) {
  if (typeof setupType !== 'string' || !setupType) return null;
  const kind = setupKind(setupType);
  if (kind === 'MARKET_MECHANICS') return mmFamily(setupType);
  const betClass = getBetClass(setupType);
  if (!betClass) return null;
  return `${kind}|${betClass}`;
}

export function switchDirection(setupType) {
  if (typeof setupType !== 'string' || !setupType) return 'NA';
  if (setupType.includes('_LONG')) return 'LONG';
  if (setupType.includes('_SHORT')) return 'SHORT';
  return 'NA';
}

export function switchSession(isRth) {
  return isRth ? 'RTH' : 'GLX';
}

/** Match scripts/fire_sim/unified_account.py unit_dir_of: switching_family|DIR|SESS. */
export function deriveSwitchUnit(setupType, isRth) {
  const fam = switchingFamily(setupType);
  if (!fam) return null;
  return `${fam}|${switchDirection(setupType)}|${switchSession(Boolean(isRth))}`;
}

/** Match scripts/fire_sim/first_two_tell.py dist_pool: MARKET_MECHANICS|SESS else kind|bet_class|SESS. */
export function deriveDistPool(setupType, isRth) {
  if (typeof setupType !== 'string' || !setupType) return null;
  const sess = switchSession(Boolean(isRth));
  const kind = setupKind(setupType);
  if (kind === 'MARKET_MECHANICS') return `MARKET_MECHANICS|${sess}`;
  const betClass = getBetClass(setupType);
  if (!betClass) return null;
  return `${kind}|${betClass}|${sess}`;
}

function etWallParts(now = new Date()) {
  const dateStr = etDateOf(now);
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York',
    hour: 'numeric',
    minute: 'numeric',
    hourCycle: 'h23',
  }).formatToParts(now);
  const hour = Number(parts.find((p) => p.type === 'hour')?.value ?? 0);
  const minute = Number(parts.find((p) => p.type === 'minute')?.value ?? 0);
  return { dateStr, hour, minute };
}

function isWeekendDate(dateStr) {
  const dow = new Date(`${dateStr}T12:00:00Z`).getUTCDay();
  return dow === 0 || dow === 6;
}

export function isTradingSessionDate(dateStr) {
  if (!dateStr || isWeekendDate(dateStr)) return false;
  // Half-day policy (user go 2026-11-27): every CME session is its own switch day, like the replay (fire_sim session_date),
  // the DLL window (cmeSessionStartEt) and active_setups.trade_date. A CME holiday halt (Thanksgiving, MLK... Globex 18:00 -> 13:00)
  // is a session; only FULL_CLOSED dates (no Globex at all) are skipped.
  return getSessionCloseInfo(dateStr).kind !== 'FULL_CLOSED';
}

export function nextSwitchTradingDay(dateStr) {
  let d = shiftDays(dateStr, 1);
  for (let i = 0; i < 14; i++) {
    if (isTradingSessionDate(d)) return d;
    d = shiftDays(d, 1);
  }
  return d;
}

export function prevSwitchTradingDay(dateStr) {
  let d = shiftDays(dateStr, -1);
  for (let i = 0; i < 14; i++) {
    if (isTradingSessionDate(d)) return d;
    d = shiftDays(d, -1);
  }
  return d;
}

/** Expected CME session_date in decisions_by_direction.jsonl for `now` (holiday-aware via marketCalendar). */
export function expectedSwitchSessionDate(now = new Date()) {
  const { dateStr, hour } = etWallParts(now);
  if (hour >= 18) return nextSwitchTradingDay(dateStr);
  if (isTradingSessionDate(dateStr)) return dateStr;
  return nextSwitchTradingDay(dateStr);
}

export function sessionWindowStartEt(sessionDate, isRth) {
  if (isRth) return `${sessionDate} 09:30:00`;
  return `${prevSwitchTradingDay(sessionDate)} 18:00:00`;
}

/** Log at most ONE SERVER_ERROR alarm per (sessionDate, alarmKey) to scratch/server_errors.jsonl. */
export function emitSwitchAlarmOnce(
  sessionDate,
  alarmKey,
  message,
  detail = null,
  errorsPath = (_testOverrides?.serverErrorsPath || DEFAULT_SERVER_ERRORS_PATH)
) {
  const dedupKey = `${errorsPath}|${sessionDate}|${alarmKey}`;
  if (_alarmedSessionKeys.has(dedupKey)) return false;
  _alarmedSessionKeys.add(dedupKey);
  console.error(`[sim1SwitchGate] SERVER_ERROR (${sessionDate}/${alarmKey}): ${message}`);
  try {
    fs.appendFileSync(
      errorsPath,
      `${JSON.stringify({ ts: new Date().toISOString(), type: 'SERVER_ERROR', message, detail })}\n`
    );
  } catch (_) {
    // Best effort, matches setupEligibility.js / missingOrderAutoResolve.js
  }
  return true;
}

export function loadSwitchDecisions(sessionDate, decisionsPath = (_testOverrides?.decisionsPath || DEFAULT_DECISIONS_PATH)) {
  if (!fs.existsSync(decisionsPath)) {
    return { ok: false, reason: 'DECISIONS_MISSING', units: new Map(), detail: `missing ${decisionsPath}` };
  }
  let raw;
  try {
    raw = fs.readFileSync(decisionsPath, 'utf8');
  } catch (err) {
    return { ok: false, reason: 'DECISIONS_UNREADABLE', units: new Map(), detail: err.message };
  }
  const units = new Map();
  const lines = raw.split('\n');
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line) continue;
    let rec;
    try {
      rec = JSON.parse(line);
    } catch (err) {
      return {
        ok: false,
        reason: 'DECISIONS_UNPARSABLE',
        units: new Map(),
        detail: `invalid JSON at line ${i + 1}: ${err.message}`,
      };
    }
    if (!rec || typeof rec !== 'object' || typeof rec.unit !== 'string' || typeof rec.session_date !== 'string') {
      return {
        ok: false,
        reason: 'DECISIONS_MALFORMED',
        units: new Map(),
        detail: `missing unit/session_date at line ${i + 1}`,
      };
    }
    if (rec.state !== 'ON' && rec.state !== 'BENCHED') {
      return {
        ok: false,
        reason: 'DECISIONS_MALFORMED',
        units: new Map(),
        detail: `invalid state=${rec.state} at line ${i + 1}`,
      };
    }
    if (rec.session_date === sessionDate) {
      units.set(rec.unit, rec);
    }
  }
  if (units.size === 0) {
    return {
      ok: false,
      reason: 'DECISIONS_STALE_OR_MISSING_SESSION',
      units: new Map(),
      detail: `no rows for session_date=${sessionDate}`,
    };
  }
  return { ok: true, reason: null, units, detail: null };
}

export function loadSwitchThresholds(
  sessionDate,
  thresholdsPath = (_testOverrides?.thresholdsPath || DEFAULT_THRESHOLDS_PATH)
) {
  if (!fs.existsSync(thresholdsPath)) {
    return { ok: false, reason: 'THRESHOLDS_MISSING', pools: null, detail: `missing ${thresholdsPath}` };
  }
  let parsed;
  try {
    parsed = JSON.parse(fs.readFileSync(thresholdsPath, 'utf8'));
  } catch (err) {
    return { ok: false, reason: 'THRESHOLDS_UNPARSABLE', pools: null, detail: err.message };
  }
  if (!parsed || typeof parsed !== 'object' || !parsed.pools || typeof parsed.pools !== 'object') {
    return { ok: false, reason: 'THRESHOLDS_MALFORMED', pools: null, detail: 'missing pools object' };
  }
  if ((!parsed.targetSession || parsed.targetSession !== sessionDate) && !parsed.bySession?.[sessionDate]) {
    return {
      ok: false,
      reason: 'THRESHOLDS_STALE_SESSION',
      pools: null,
      detail: `targetSession=${parsed.targetSession}, expected=${sessionDate}`,
    };
  }
  const pools = parsed.bySession?.[sessionDate] || parsed.pools;
  if (!pools || typeof pools !== 'object' || Object.keys(pools).length === 0) {
    return { ok: false, reason: 'THRESHOLDS_EMPTY', pools: null, detail: `empty pools for ${sessionDate}` };
  }
  return { ok: true, reason: null, pools, detail: null };
}

export function loadSwitchState({
  now = new Date(),
  sessionDate = expectedSwitchSessionDate(now),
  decisionsPath = (_testOverrides?.decisionsPath || DEFAULT_DECISIONS_PATH),
  thresholdsPath = (_testOverrides?.thresholdsPath || DEFAULT_THRESHOLDS_PATH),
  serverErrorsPath = (_testOverrides?.serverErrorsPath || DEFAULT_SERVER_ERRORS_PATH),
} = {}) {
  const dec = loadSwitchDecisions(sessionDate, decisionsPath);
  if (!dec.ok) {
    emitSwitchAlarmOnce(
      sessionDate,
      dec.reason,
      `SIM1 switch gate fail-closed (${dec.reason} for ${sessionDate}): ${dec.detail}`,
      null,
      serverErrorsPath
    );
    return { ok: false, reason: dec.reason, detail: dec.detail, sessionDate, units: new Map(), pools: null };
  }
  const thr = loadSwitchThresholds(sessionDate, thresholdsPath);
  if (!thr.ok) {
    emitSwitchAlarmOnce(
      sessionDate,
      thr.reason,
      `SIM1 switch gate fail-closed (${thr.reason} for ${sessionDate}): ${thr.detail}`,
      null,
      serverErrorsPath
    );
    return { ok: false, reason: thr.reason, detail: thr.detail, sessionDate, units: dec.units, pools: null };
  }
  return { ok: true, reason: null, detail: null, sessionDate, units: dec.units, pools: thr.pools };
}

function computeRiskPoints(trade) {
  const dir = switchDirection(trade.setup_type);
  const side = dir === 'SHORT' ? -1 : dir === 'LONG' ? 1 : resolveDirection(trade) === 'SHORT' ? -1 : 1;
  const pad = trade.price_at_detection != null ? Number(trade.price_at_detection) : NaN;
  const sl = trade.stop_level != null ? Number(trade.stop_level) : NaN;
  const ezl = trade.entry_zone_low != null ? Number(trade.entry_zone_low) : NaN;
  const ezh = trade.entry_zone_high != null ? Number(trade.entry_zone_high) : ezl;
  const usePad = Number.isFinite(pad) && Number.isFinite(sl) && side * (pad - sl) > 0;
  const entryRef = usePad ? pad : 0.5 * (ezl + ezh);
  const rPts = side * (entryRef - sl);
  return Number.isFinite(rPts) && rPts > 0 ? { rPts, side, entryRef } : { rPts: null, side, entryRef };
}

function resolveDtSeconds(trade) {
  if (trade.dt_sec != null && Number.isFinite(Number(trade.dt_sec))) return Number(trade.dt_sec);
  const entryTs = trade.entry_submitted_at || trade.entry_created_at || trade.fired_at;
  const exitTs = trade.resolved_at || trade.resolution_bar_time;
  if (!entryTs || !exitTs) return null;
  const t0 = etNaiveTimestampToMs(String(entryTs));
  const t1 = etNaiveTimestampToMs(String(exitTs));
  if (!Number.isFinite(t0) || !Number.isFinite(t1)) return null;
  return Math.max(0, (t1 - t0) / 1000);
}

/**
 * Classify a closed taken live trade using scripts/fire_sim/first_two_tell.py definitions:
 *   base_class in ('NEUTRAL', 'WORKED', 'LOSS')
 *   sig_class  in ('NEUTRAL', 'WORKED', 'FAIR-FIGHT', 'RUN_OVER')
 * Big-loss rule: loss $ (-pnl > poolThreshold.big_loss_usd) promotes loss to 'RUN_OVER'.
 */
export function classifyClosedTrade(trade, poolThresholds = null) {
  const resolution = String(trade.resolution || '');
  if (resolution === 'NOT_FILLED') {
    return { baseClass: 'NEUTRAL', sigClass: 'NEUTRAL', bigLoss: false, runOver2d: false };
  }
  const { rPts } = computeRiskPoints(trade);
  const pnl = trade.pnl != null ? Number(trade.pnl) : null;
  const mfePts = trade.mfe_points != null ? Number(trade.mfe_points) : null;
  const mfeR = trade.mfe_R != null && Number.isFinite(Number(trade.mfe_R))
    ? Number(trade.mfe_R)
    : (mfePts != null && rPts != null ? mfePts / rPts : null);

  let pnlR = trade.pnl_R != null && Number.isFinite(Number(trade.pnl_R)) ? Number(trade.pnl_R) : null;
  if (pnlR == null && pnl != null && rPts != null) {
    // Convert net $ back to price points (1 MNQ, $2/pt, $2 RT commission), matching first_two_tell pnl_R scale.
    pnlR = ((pnl + LIVE_INSTRUMENT.commissionPerRoundTrip) / LIVE_INSTRUMENT.dollarsPerPoint) / rPts;
  }

  let baseClass = 'NEUTRAL';
  if (pnl == null) {
    if (resolution === 'TARGET_HIT') baseClass = 'WORKED';
    else if (resolution === 'STOP_HIT') baseClass = 'LOSS';
  } else if (rPts != null && pnlR != null) {
    const isNeutralTime = resolution === 'TIME_EXPIRED' && Math.abs(pnlR) < 0.25 && (mfeR == null || mfeR < 1.0);
    const isWorked = !isNeutralTime && (
      resolution === 'TARGET_HIT'
      || (mfeR != null && mfeR >= 1.0)
      || (resolution === 'TIME_EXPIRED' && pnlR >= 0.25)
    );
    const isLoss = !isWorked && !isNeutralTime && (
      resolution === 'STOP_HIT'
      || (resolution === 'TIME_EXPIRED' && pnlR <= -0.25)
      || pnl < 0
    );
    if (isWorked) baseClass = 'WORKED';
    else if (isLoss) baseClass = 'LOSS';
  } else {
    if (resolution === 'TARGET_HIT' || pnl > 0) baseClass = 'WORKED';
    else if (resolution === 'STOP_HIT' || pnl < 0) baseClass = 'LOSS';
  }

  if (baseClass !== 'LOSS') {
    return { baseClass, sigClass: baseClass, bigLoss: false, runOver2d: false };
  }

  const dtSec = resolveDtSeconds(trade);
  const thr = poolThresholds || {};
  const roMfe = thr.ro_p50_mfe_r != null ? Number(thr.ro_p50_mfe_r) : null;
  const roDt = thr.ro_p33_dt_sec != null ? Number(thr.ro_p33_dt_sec) : null;
  const runOver2d = Boolean(
    mfeR != null && Number.isFinite(mfeR) && roMfe != null && mfeR < roMfe
    && dtSec != null && Number.isFinite(dtSec) && roDt != null && dtSec <= roDt
  );

  const bigThr = thr.big_loss_usd != null ? Number(thr.big_loss_usd) : null;
  const lossDollars = pnl != null && Number.isFinite(pnl) ? -pnl : null;
  const bigLoss = Boolean(bigThr != null && lossDollars != null && lossDollars > bigThr);

  return {
    baseClass: 'LOSS',
    sigClass: (runOver2d || bigLoss) ? 'RUN_OVER' : 'FAIR-FIGHT',
    bigLoss,
    runOver2d,
  };
}

/**
 * Replay-exact BASE_PLUS_RO1 check matching scripts/fire_sim/first_two_tell.py simulate_unit_session_arms:
 * Closed non-NEUTRAL taken trades ordered by resolved_at ASC, id ASC.
 * Off for the day iff >= 2 total losses OR any RUN_OVER (or big loss) in the first 2 resolved non-NEUTRAL signals.
 */
export function evaluateOffForDay(closedTrades, poolsMap, { firstTwoOnly = true } = {}) {
  const ordered = [...(closedTrades || [])].sort((a, b) => {
    const ta = String(a.resolved_at || '');
    const tb = String(b.resolved_at || '');
    if (ta !== tb) return ta < tb ? -1 : 1;
    return Number(a.id || 0) - Number(b.id || 0);
  });

  const nonNeutral = [];
  let losses = 0;
  let bigLosses = 0;
  let runOversAll = 0;
  for (const t of ordered) {
    const pool = deriveDistPool(t.setup_type, t.is_rth);
    const poolThr = (poolsMap && pool) ? poolsMap[pool] : null;
    const c = t._preClassified || classifyClosedTrade(t, poolThr);
    if (c.sigClass === 'NEUTRAL') continue;
    nonNeutral.push(c);
    if (c.sigClass === 'FAIR-FIGHT' || c.sigClass === 'RUN_OVER') losses += 1;
    if (c.bigLoss) bigLosses += 1;
    if (c.sigClass === 'RUN_OVER') runOversAll += 1;
  }

  const roWindow = firstTwoOnly ? nonNeutral.slice(0, 2) : nonNeutral;
  const hasRunOver = roWindow.some((c) => c.sigClass === 'RUN_OVER');
  const blocked = losses >= 2 || hasRunOver;
  return {
    blocked,
    reason: !blocked ? null : hasRunOver ? (bigLosses > 0 ? 'BIG_LOSS' : 'RUN_OVER') : 'TWO_LOSSES',
    losses,
    runOvers: runOversAll,
    bigLosses,
    resolvedCount: nonNeutral.length,
  };
}

/** Causal fallback MFE computation from price_bars_primary when mfe_points is NULL on custom branches. */
async function fillMissingMfeFromBars(trades, queryFn) {
  for (const t of trades) {
    if (t.mfe_points != null || !t.fired_at || !t.resolved_at || rootOfSetupType(t.setup_type) !== 'MNQ' || isExpiryTradeType(t.setup_type) || isNoiseBandType(t.setup_type) || isGapReversalType(t.setup_type) || isPayrollsAmType(t.setup_type) || isRetailEveType(t.setup_type)) continue;   // NOISE_BAND_ (2026-12-13): MNQ order contract, never walked on the DB's NQ bars   // MES/MGC: no NQ bars to walk; EXPIRY_ (2026-12-13): the DB's NQ bars may be the expiring contract
    const { entryRef, side } = computeRiskPoints(t);
    if (!Number.isFinite(entryRef)) continue;
    try {
      const r = await queryFn(
        `SELECT MAX(high)::float AS max_h, MIN(low)::float AS min_l
         FROM price_bars_primary
         WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts <= $2::timestamp`,
        [t.fired_at, t.resolved_at]
      );
      const b = r.rows[0];
      if (!b || (b.max_h == null && b.min_l == null)) continue;
      const fav = side === 1 ? Number(b.max_h) - entryRef : entryRef - Number(b.min_l);
      if (Number.isFinite(fav)) t.mfe_points = Math.max(0, fav);
    } catch (_) {
      // e.g. harness schema has no price_bars_primary; graceful fallback -> mfe_points remains null (FAIR-FIGHT).
    }
  }
}

export async function fetchSessionClosedTakenTrades(sessionDate, isRth, { queryFn = query } = {}) {
  const sessStart = sessionWindowStartEt(sessionDate, Boolean(isRth));
  const res = await queryFn(
    `SELECT a.id, a.setup_type, a.is_rth, a.fired_at::text AS fired_at,
            COALESCE(a.resolved_at, x.last_update_at)::text AS resolved_at,
            a.resolution_bar_time::text AS resolution_bar_time,
            a.status,
            COALESCE(a.resolution,
              CASE WHEN x.purpose = 'STOP' THEN 'STOP_HIT'
                   WHEN x.purpose = 'TARGET' THEN 'TARGET_HIT'
                   ELSE 'TIME_EXPIRED' END) AS resolution,
            a.resolution_method,
            a.entry_zone_low::float AS entry_zone_low, a.entry_zone_high::float AS entry_zone_high,
            a.stop_level::float AS stop_level, a.price_at_detection::float AS price_at_detection,
            a.mfe_points::float AS mfe_points,
            COALESCE(a.broker_pnl, a.actual_pnl)::float AS pnl,
            e.submitted_at::text AS entry_submitted_at,
            e.created_at::text AS entry_created_at
     FROM active_setups a
     JOIN order_placements e ON e.setup_id = a.id AND e.purpose = 'ENTRY' AND e.status = 'FILLED'
     LEFT JOIN LATERAL (
       SELECT xl.id, xl.purpose, xl.last_update_at
       FROM order_placements xl
       WHERE xl.setup_id = a.id
         AND xl.purpose IN ('STOP', 'EXIT', 'TARGET')
         AND xl.status = 'FILLED'
       ORDER BY xl.id DESC LIMIT 1
     ) x ON TRUE
     WHERE a.origin_status = 'ACTIVE'
       AND (
         (a.status IN ('RESOLVED', 'EXPIRED') AND a.resolved_at IS NOT NULL)
         OR (e.position_open = FALSE AND x.id IS NOT NULL)
       )
       AND COALESCE(a.resolved_at, x.last_update_at) IS NOT NULL
       AND COALESCE(a.resolution, '') <> 'NOT_FILLED'
       AND a.fired_at >= $1::timestamp
       AND COALESCE(a.is_rth, false) = $2
     ORDER BY COALESCE(a.resolved_at, x.last_update_at) ASC, a.id ASC`,
    [sessStart, Boolean(isRth)]
  );
  const rows = res.rows || [];
  await fillMissingMfeFromBars(rows, queryFn);
  return rows;
}

/** Check whether a SHADOW row's recorded cause is purely eligibility/roster/slot suppression (safe to promote). */
export function isPromotableShadowRow(row) {
  if (!row) return false;
  if (row.is_cluster_primary === false) return false;
  if (row.resolution === 'BACKFILL' || row.resolution_method === 'BACKFILL') return false;
  if (isSim1FadeLogOnly(row.setup_type)) return false;   // 2026-12-05: level fades are log-only on Sim1 (silent: no per-poll gate log for the many fade SHADOW rows)
  if (isSim1RosterLogOnly(row.setup_type)) return false;   // 2026-12-05 Sim1 trade roster (register row 319): a SHADOW row of an off-roster type is never promoted (silent, as the fades)
  const sr = row.suppression_reason ? String(row.suppression_reason).trim() : null;
  if (sr) {
    if (sr.startsWith('GUARD_') || sr.startsWith('CROSS_DIRECTION_FAST_FLIP')) return false;
    if (NON_PROMOTABLE_SHADOW_REASONS.has(sr)) return false;
    if (!PROMOTABLE_SHADOW_REASONS.has(sr)) return false;
  }
  const scRaw = row.shadow_cause ? String(row.shadow_cause).trim().replace(/^setup_id=\d+\s+/, '') : null;
  const sc = scRaw ? scRaw.split(/\s+/)[0] : null;
  if (sc) {
    if (sc.startsWith('GUARD_') || sc.startsWith('CROSS_DIRECTION_FAST_FLIP')) return false;
    if (NON_PROMOTABLE_SHADOW_REASONS.has(sc)) return false;
    if (!PROMOTABLE_SHADOW_REASONS.has(sc)) return false;
  }
  return Boolean(sr || sc);
}

/** Check static safety & geometry gates that the switch gate must NEVER bypass. */
export async function passesSwitchHardSafetyGates(row, { now = new Date(), refreshStepdown = true, checkLiveRiskGates = false } = {}) {
  if (!row) return { passed: false, reason: 'missing row' };
  if (row.is_cluster_primary === false) return { passed: false, reason: 'cluster non-primary' };
  if (row.origin_status && row.origin_status !== 'ACTIVE' && row.origin_status !== 'SHADOW') {
    return { passed: false, reason: `invalid origin_status=${row.origin_status}` };
  }
  if (row.resolution === 'BACKFILL' || row.resolution_method === 'BACKFILL') return { passed: false, reason: 'backfill row' };
  if (row.resolved_at != null || (row.status && row.status !== 'ACTIVE' && row.status !== 'SHADOW')) {
    return { passed: false, reason: `row already ${row.status || 'resolved'}` };
  }
  if (row.expires_at != null) {
    const expMs = etNaiveTimestampToMs(String(row.expires_at));
    if (Number.isFinite(expMs) && expMs <= now.getTime()) {
      return { passed: false, reason: 'row expired' };
    }
  }
  if (row.entry_zone_low == null || !Number.isFinite(Number(row.entry_zone_low))) {
    return { passed: false, reason: 'missing entry_zone_low' };
  }
  if (row.stop_level == null || !Number.isFinite(Number(row.stop_level))) {
    return { passed: false, reason: 'missing stop_level' };
  }
  const direction = resolveDirection(row);
  if (!direction) return { passed: false, reason: 'direction unresolvable' };
  const ezl = Number(row.entry_zone_low);
  const sl = Number(row.stop_level);
  if ((direction === 'LONG' && sl >= ezl) || (direction === 'SHORT' && sl <= ezl)) {
    return { passed: false, reason: 'invalid stop/entry geometry' };
  }

  if (isSim1FadeLogOnly(row.setup_type)) {
    return { passed: false, reason: SIM1_FADE_LOG_ONLY.reason };
  }
  if (isSim1RosterLogOnly(row.setup_type)) {
    return { passed: false, reason: SIM1_TRADE_ROSTER.reason };
  }
  if ([...MARKET_MECHANICS_SIM1_EXCLUDED.keys()].some((p) => row.setup_type.startsWith(p))) {
    return { passed: false, reason: `${row.setup_type} is in MARKET_MECHANICS_SIM1_EXCLUDED` };
  }
  if (CAPITAL_EXPOSURE_OVERRIDE.has(row.setup_type)) {
    return { passed: false, reason: CAPITAL_EXPOSURE_OVERRIDE.get(row.setup_type).reason };
  }
  if (refreshStepdown) await refreshSim1StepdownCache();
  if (getSim1StepdownState().demoted.has(row.setup_type)) {
    return { passed: false, reason: 'SIM1_STEPDOWN' };
  }
  const { hour, minute } = etWallParts(now);
  const nowEtMin = hour * 60 + minute;
  const earlyCloseGate = isEarlyCloseEntryBlocked(now);
  if (earlyCloseGate.blocked) return { passed: false, reason: earlyCloseGate.reason };
  let firedEtMin = null;
  if (row.fired_at) {
    const m = String(row.fired_at).match(/(\d{2}):(\d{2})/);
    if (m) {
      firedEtMin = Number(m[1]) * 60 + Number(m[2]);
      if (isInNewEntryDeadZone(firedEtMin)) return { passed: false, reason: 'POST_RTH_DEAD_ZONE' };
      if (isInRthOpenDeadZone(firedEtMin)) return { passed: false, reason: 'RTH_OPEN_DEAD_ZONE' };
    }
  }
  if (isLiveTimeWindowBlocked(row.setup_type, firedEtMin ?? nowEtMin) || isLiveTimeWindowBlocked(row.setup_type, nowEtMin)) {
    return { passed: false, reason: 'LIVE_TIME_WINDOW' };
  }

  // Enforce upstream risk-discipline gates on SHADOW -> ACTIVE promotion (empty LIVE_ROSTER
  // causes shadowPersister / detectGlobexSetup / detectors to mask or skip these at insert time).
  if (checkLiveRiskGates) {
    const tradeDateStr = row.trade_date ? String(row.trade_date).slice(0, 10) : etDateOf(now);
    const levelBase = row.setup_type.replace(/_(LONG|SHORT)$/, '');
    const flipMin = await isCrossDirectionFastFlip(tradeDateStr, levelBase, direction);
    if (flipMin) return { passed: false, reason: `CROSS_DIRECTION_FAST_FLIP_${flipMin}min` };
    if (await isPostWinOppositeFamilyBlocked(tradeDateStr, postWinFamilyOf(row.setup_type), direction)) {
      return { passed: false, reason: 'POST_WIN_OPP_FAMILY_REV' };
    }
    if (await isOppositeDirectionOpen(direction)) {
      return { passed: false, reason: 'OPPOSITE_DIRECTION_OPEN' };
    }
    const sess = row.is_rth === false ? 'GLOBEX' : 'RTH';
    if (await isSameSetupRefireBlocked(tradeDateStr, row.setup_type, sess)) {
      return { passed: false, reason: 'SAME_TYPE_REFIRE' };
    }
    if (row.is_rth !== false && firedEtMin != null) {
      const od = await evaluateOpeningDrive(direction, tradeDateStr, firedEtMin);
      if (od.blocked) return { passed: false, reason: 'OPENING_DRIVE_COUNTER' };
    }
  }
  return { passed: true, reason: null };
}

/**
 * Evaluate the Sim1 Switch Gate decision for a single candidate fire row.
 * Returns { allow, unit, distPool, decision, suppressionReason, detail } where
 *   decision in ('EXEMPT','ON','BENCHED','OFF_DAY','UNAVAILABLE','EXPANSION_FADE','FADE_LOG_ONLY','ROSTER_LOG_ONLY')
 */
export async function evaluateSwitchDecision(
  row,
  {
    switchState = null,
    closedTradesByUnitSession = null,
    now = new Date(),
    queryFn = query,
    expansionFadeGateFn = evaluateExpansionFadeGate,
  } = {}
) {
  if (!isSim1SwitchActive()) {
    return { allow: true, unit: null, distPool: null, decision: 'DISABLED', suppressionReason: null, detail: null };
  }
  const rosterRefusal = (unit, distPool) => ({
    allow: false,
    unit,
    distPool,
    decision: 'ROSTER_LOG_ONLY',
    suppressionReason: SIM1_TRADE_ROSTER.reason,
    detail: `${row.setup_type} is not on the Sim1 trade roster: log-only since ${SIM1_TRADE_ROSTER.addedDate} (register row 319)`,
  });
  if (isSim1SwitchExempt(row.setup_type)) {
    // 2026-12-05 Sim1 trade roster: a switch-exempt type off the roster (the other forward tests, ODTE ORB, the tell, the liquidity pull) would trade here, so it gets the roster's reason.
    if (isSim1RosterLogOnly(row.setup_type)) return rosterRefusal(null, null);
    return { allow: true, unit: null, distPool: null, decision: 'EXEMPT', suppressionReason: null, detail: 'exempt setup' };
  }

  const state = switchState || loadSwitchState({ now });
  const sessionDate = state.sessionDate || expectedSwitchSessionDate(now);
  const errorsPath = _testOverrides?.serverErrorsPath || DEFAULT_SERVER_ERRORS_PATH;
  const unit = deriveSwitchUnit(row.setup_type, row.is_rth);
  const distPool = deriveDistPool(row.setup_type, row.is_rth);

  if (!unit || !distPool) {
    emitSwitchAlarmOnce(
      sessionDate,
      `UNMAPPED_${row.setup_type}`,
      `SIM1 switch gate fail-closed: unmapped unit for setup_type=${row.setup_type} is_rth=${row.is_rth}`,
      null,
      errorsPath
    );
    return {
      allow: false,
      unit,
      distPool,
      decision: 'UNAVAILABLE',
      suppressionReason: 'GUARD_SWITCH_UNAVAILABLE',
      detail: `unit unmapped for ${row.setup_type}`,
    };
  }

  if (!state.ok) {
    return {
      allow: false,
      unit,
      distPool,
      decision: 'UNAVAILABLE',
      suppressionReason: 'GUARD_SWITCH_UNAVAILABLE',
      detail: `${state.reason}: ${state.detail || ''}`.trim(),
    };
  }

  const unitRow = state.units.get(unit);
  if (!unitRow) {
    emitSwitchAlarmOnce(
      sessionDate,
      `MISSING_UNIT_${unit}`,
      `SIM1 switch gate fail-closed: unit ${unit} absent from decisions_by_direction.jsonl for ${sessionDate}`,
      null,
      errorsPath
    );
    return {
      allow: false,
      unit,
      distPool,
      decision: 'UNAVAILABLE',
      suppressionReason: 'GUARD_SWITCH_UNAVAILABLE',
      detail: `unit ${unit} missing in decisions for ${sessionDate}`,
    };
  }

  if (unitRow.state !== 'ON') {
    return {
      allow: false,
      unit,
      distPool,
      decision: 'BENCHED',
      suppressionReason: 'GUARD_SWITCH_BENCH',
      detail: `unit ${unit} BENCHED for ${sessionDate} (${unitRow.rule || 'S2 rate-scaled W5/C5/U7 k0.75 cap 15/20'})`,
    };
  }

  // Day switch ON -> evaluate in-day off-for-the-day rule on closed taken trades in this unit & session.
  const cacheKey = `${sessionDate}|${Boolean(row.is_rth)}`;
  let sessionClosed;
  if (closedTradesByUnitSession && closedTradesByUnitSession.has(cacheKey)) {
    sessionClosed = closedTradesByUnitSession.get(cacheKey);
  } else {
    sessionClosed = await fetchSessionClosedTakenTrades(sessionDate, Boolean(row.is_rth), { queryFn });
    if (closedTradesByUnitSession) closedTradesByUnitSession.set(cacheKey, sessionClosed);
  }

  const unitClosed = sessionClosed.filter((t) => {
    const tUnit = deriveSwitchUnit(t.setup_type, t.is_rth);
    if (tUnit !== unit) return false;
    if (row.fired_at && t.resolved_at && String(t.resolved_at) >= String(row.fired_at)) return false;
    return true;
  });

  const offRes = evaluateOffForDay(unitClosed, state.pools);
  if (offRes.blocked) {
    return {
      allow: false,
      unit,
      distPool,
      decision: 'OFF_DAY',
      suppressionReason: 'GUARD_SWITCH_OFFDAY',
      detail: `unit ${unit} off for day (${offRes.reason}: ${offRes.losses} losses, ${offRes.runOvers} RO)`,
    };
  }

  // L1 (2026-11-27, user go): no level fades while price holds outside value (va_ib EXPANSION). Behind
  // SIM1_EXPANSION_FADE_GATE (default off); fail-open; see server/services/expansionFadeGate.js.
  const l1 = await expansionFadeGateFn(row);
  if (l1.blocked) {
    return {
      allow: false,
      unit,
      distPool,
      decision: 'EXPANSION_FADE',
      suppressionReason: l1.reason,
      detail: `unit ${unit} ON but L1 expansion-fade gate: ${l1.detail}`,
    };
  }

  // 2026-12-05 fade log-only (setupEligibility.SIM1_FADE_LOG_ONLY; register row 316). LOWEST precedence, as in the combined replay: a fade another gate already holds
  // (bench, off-for-the-day, L1) keeps that gate's reason; only a fade that would otherwise trade gets this one, so its count is the number of trades the change removes.
  if (isSim1FadeLogOnly(row.setup_type)) {
    return {
      allow: false,
      unit,
      distPool,
      decision: 'FADE_LOG_ONLY',
      suppressionReason: SIM1_FADE_LOG_ONLY.reason,
      detail: `unit ${unit} ON but level fades are log-only on Sim1 since ${SIM1_FADE_LOG_ONLY.addedDate} (register rows 310 / 316 / 317)`,
    };
  }

  // 2026-12-05 Sim1 trade roster (setupEligibility.SIM1_TRADE_ROSTER; register row 319). LAST, after every other gate: only a fire that would otherwise trade gets this reason,
  // so its count is the number of trades the roster removes.
  if (isSim1RosterLogOnly(row.setup_type)) return rosterRefusal(unit, distPool);

  return {
    allow: true,
    unit,
    distPool,
    decision: 'ON',
    suppressionReason: null,
    detail: `unit ${unit} ON (${offRes.losses} prior losses today)${(l1.regime || String(l1.detail || '').startsWith('fail-open')) ? `; L1 ${l1.detail}` : ''}`,   // Opus review M1: fail-opens visible in gated_candidates
  };
}

/** Counts-only live status summary for Monitor card / unifiedAccountBox (never returns P&L). */
export async function getSim1SwitchTodaySummary({ queryFn = query, now = new Date() } = {}) {
  const sessionDate = expectedSwitchSessionDate(now);
  const startRth = sessionWindowStartEt(sessionDate, true);
  const startGlx = sessionWindowStartEt(sessionDate, false);
  const active = isSim1SwitchActive();
  try {
    const { rows } = await queryFn(
      `SELECT
         COUNT(*) FILTER (WHERE suppression_reason = 'SWITCH_PROMOTED')::int AS promoted,
         COUNT(*) FILTER (WHERE suppression_reason IN ('GUARD_SWITCH_BENCH','GUARD_SWITCH_OFFDAY','GUARD_SWITCH_UNAVAILABLE'))::int AS benched
       FROM active_setups
       WHERE fired_at >= LEAST($1::timestamp, $2::timestamp)`,   // 2026-11-26: whole session from its Globex open (a holiday-morning RTH fire was missed)
      [startRth, startGlx]
    );
    return {
      enabled: SIM1_SWITCH_GATE.enabled,
      active,
      since: SIM1_SWITCH_GATE.addedDate,
      sessionDate,
      promoted: rows[0]?.promoted ?? 0,
      benched: rows[0]?.benched ?? 0,
    };
  } catch (err) {
    return {
      enabled: SIM1_SWITCH_GATE.enabled,
      active,
      since: SIM1_SWITCH_GATE.addedDate,
      sessionDate,
      promoted: 0,
      benched: 0,
      error: err.message,
    };
  }
}
