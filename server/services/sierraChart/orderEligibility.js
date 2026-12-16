// The real-order gate -- the ONE choke point every real-order insert path must call
// before submitting anything to Sierra Chart's DTC server. NOT part of the portable
// seam (dtcClient.js/killSwitch.js) -- this file is trading-journal-specific by design,
// since "is this setup_type allowed to trade" only makes sense in terms of this app's
// own performance_audit/SETUP_STATUS data.
//
// Built on computeSuppressionSets() DIRECTLY, never getCanonicalLiveStatus()/
// isLiveEligible() -- those two honor SUPPRESS_ALL_DISABLED (a temporary, explicitly
// scoped-as-simulation-only research override to make the app's own internal
// SHADOW/ACTIVE tracking show "everything," see CLAUDE.md's SUPPRESS_ALL_DISABLED
// "Where to look" entry) and would silently let a confirmed-dead setup_type place a
// REAL order the instant that flag is ever turned back on for research purposes. This
// file must never be able to inherit that override -- computeSuppressionSets() itself
// has no knowledge of it either, by design, which is exactly why it's the right
// building block here (see CLAUDE.md's "getCanonicalLiveStatus()/isLiveEligible() are
// not safe for a 'should this be recommended' report" convention).
//
// Real-money-adjacent decision, made explicitly with the user 2026-09-28 (not a default
// picked silently): the FULL PROMOTE_ALL_MODE roster (241 setup_types, SUPPRESS/THIN_N
// excluded) is eligible for a real order in this first build, not a narrower
// pre-PROMOTE_ALL_MODE "Live" list. This is a materially larger real-order surface than
// this codebase has ever used for anything before real capital was on the line via this
// path -- if PROMOTE_ALL_MODE is ever narrowed/reverted for its OWN (unrelated) reason,
// re-confirm this file's exposure hasn't silently widened or narrowed as a side effect.
//
// Single in-process source of truth for the kill switch: this file and
// server/routes/sierraChart.js both import the SAME `killSwitch` instance below (module
// singleton, one state file) rather than each constructing their own KillSwitch -- so
// the dashboard and the real order-eligibility check can never observe different states
// at the same instant.

import path from 'path';
import { query } from '../../db.js';
import {
  CAPITAL_EXPOSURE_OVERRIDE,
  MARKET_MECHANICS_SIM1_EXCLUDED,
  SIM1_FADE_LOG_ONLY,
  SIM1_TRADE_ROSTER,
  computeSuppressionSets,
  isSim1FadeLogOnly,
  isSim1RosterLogOnly,
  getSim1StepdownState,
  refreshSim1StepdownCache,
} from '../setupEligibility.js';
import { isAmtTellSimExempt, isBreakRetestType, isBreakRunType, isCrudeApiType, isExpiryTradeType, isGapReversalType, isGoldAuctionType, isGoldMonthType, isGrindUpType, isNoiseBandType, isOobOrbType, isOpenHalfHourType, isPayrollsAmType, isQuietWakeupType, isRetailEveType, isVolControlCloseType } from '../../config/setupTypes.js';
import { KillSwitch } from './killSwitch.js';
import { isSim1Profile, isSim1SwitchActive, isSim1SwitchExempt } from './sim1SwitchGate.js';

export const KILL_SWITCH_STATE_PATH = path.join(process.cwd(), 'scratch', 'sierra_chart_kill_switch.json');
export const killSwitch = new KillSwitch({ stateFilePath: KILL_SWITCH_STATE_PATH });

function todayEtDowInt() {
  return new Date(new Date().toLocaleString('en-US', { timeZone: 'America/New_York' })).getDay();
}

/**
 * ENTRY-ONLY. This gate must NEVER be used to decide whether an EXIT/flatten order can
 * go out (flagged by DeepSeek review, 2026-09-29) -- arming/halting the kill switch
 * controls whether the app opens NEW risk, not whether it can close existing risk.
 * Wiring an exit through this function would mean halting the kill switch mid-trade
 * blocks flattening, which is backwards (flattening is de-risking, exactly what you'd
 * still want to happen while halted). Exit placement (placeExitOrder in
 * reconciliation.js) intentionally does not call this function at all.
 *
 * The single real-order eligibility check for ENTRIES. Returns { eligible: boolean, reason: string }.
 * Checks, in order (cheapest/most-likely-to-block first):
 *   1. Kill switch armed? (a global halt always wins, regardless of setup quality)
 *   2. SETUP_STATUS says SUPPRESS/THIN_N for this setup_type?
 *   3. SETUP_STATUS_DOW says SUPPRESS for this setup_type today?
 *   4. Does this active_setups row already have a real order placed for it? (idempotency
 *      -- the DB's own partial unique index on order_placements(setup_id) WHERE
 *      purpose='ENTRY' is the actual hard guarantee; this is a cheap pre-check so a
 *      caller doesn't waste a DTC round-trip on something the DB would reject anyway)
 */
export async function isOrderEligible(setupType, setupId) {
  // GRIND_UP_ (2026-12-06, register row 336): a Sim1-only TRIAL (grindUpShadow.js). Refused first and explicitly off a simulated profile (cv-076 item 5).
  if (isGrindUpType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is a Sim1-only trial (grindUpShadow.js); refused off a simulated profile` };
  }
  // QUIET_WAKEUP_ (2026-12-04): SHADOW-only forward log (server/services/quietWakeupShadow.js); refused explicitly and first (cv-131).
  if (isQuietWakeupType(setupType)) {
    return { eligible: false, reason: `${setupType} is SHADOW-only forward log (quietWakeupShadow.js); never an order` };
  }

  // SIM1 TRADE ROSTER (2026-12-05, register row 319): on a simulated profile only the roster's types may send an order; refused first, before the kill switch (cv-131).
  if (isSim1Profile() && isSim1RosterLogOnly(setupType)) {
    return { eligible: false, reason: `${SIM1_TRADE_ROSTER.reason}: ${setupType} is not on the Sim1 trade roster (log-only since ${SIM1_TRADE_ROSTER.addedDate}, register row 319)` };
  }

  // STRONG_OPEN_ (2026-12-05): a Sim1-only forward test (server/services/openHalfHourOrders.js). Refused explicitly off a simulated profile: a type with no SETUP_STATUS row is
  // not in the roster's blocked set, so without this line it would pass the gates below by accident (cv-076 item 5).
  if (isOpenHalfHourType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is a Sim1-only forward test (openHalfHourOrders.js); refused off a simulated profile` };
  }
  // BREAK_RUN_ (2026-12-05): the same rule for the cash-hours break trade (server/services/breakRunOrders.js).
  // BREAK_RETEST_ (2026-12-08): break and run's long retest add-on rides the same refusal
  if ((isBreakRunType(setupType) || isBreakRetestType(setupType)) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is a Sim1-only forward test (breakRunOrders.js); refused off a simulated profile` };
  }
  // VOL_CONTROL_CLOSE_ (2026-12-08): a Sim1-only forward trial (server/services/volControlCloseOrders.js). Refused explicitly off a simulated profile.
  if (isVolControlCloseType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is a Sim1-only forward test (volControlCloseOrders.js); refused off a simulated profile` };
  }
  // OOB_ORB_ (2026-12-12): a Sim1-only forward trial (server/services/oobOrbOrders.js). Refused explicitly off a simulated profile.
  if (isOobOrbType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is a Sim1-only forward trial (oobOrbOrders.js); refused off a simulated profile` };
  }

  if (!killSwitch.isArmed()) {
    return { eligible: false, reason: 'kill switch not armed' };
  }

  // GOLD_MONTH_ (2026-12-13): the gold month-level rule on Sim1 (server/services/goldMonthOrders.js, MGC). Refused explicitly (right after the kill switch, so the older refusals' pinned invariant spans stay unchanged) off a simulated profile (cv-076 item 5).
  if (isGoldMonthType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is Sim1-only (goldMonthOrders.js); refused off a simulated profile` };
  }

  // EXPIRY_WEEK_AM_ / EXPIRY_FRIDAY_ (2026-12-13, register row 487): the expiry-week trades on Sim1 (server/services/expiryWeekOrders.js, MNQ + MES seats). Refused explicitly off a simulated profile, placed after the kill switch like gold's (cv-076 item 5).
  if (isExpiryTradeType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is Sim1-only (expiryWeekOrders.js); refused off a simulated profile` };
  }

  // NOISE_BAND_ (2026-12-13, register rows 500 / 505): the noise-band trend rule on Sim1 (server/services/noiseBandOrders.js, 1 MNQ). Refused explicitly off a simulated profile, after the kill switch like gold's and expiry's (cv-076 item 5).
  if (isNoiseBandType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is Sim1-only (noiseBandOrders.js); refused off a simulated profile` };
  }

  // GAP_REVERSAL_ (2026-12-14, register rows 519 / 521): the overnight-gap reversal on Sim1 (server/services/gapReversalOrders.js, 1 MNQ). Refused explicitly off a simulated profile, after the kill switch (cv-076 item 5).
  if (isGapReversalType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is Sim1-only (gapReversalOrders.js); refused off a simulated profile` };
  }

  // GOLD_AUCTION_ (2026-12-14, register rows 514 / 536): the gold auction short on Sim1 (server/services/goldAuctionOrders.js, 1 MGC). Refused explicitly off a simulated profile, after the kill switch (cv-076 item 5).
  if (isGoldAuctionType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is Sim1-only (goldAuctionOrders.js); refused off a simulated profile` };
  }

  // CRUDE_API_ (2026-12-14, register row 542): the crude seat on Sim1 (server/services/crudeApiOrders.js, 1 MCL). Refused explicitly off a simulated profile, after the kill switch (cv-076 item 5).
  if (isCrudeApiType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is Sim1-only (crudeApiOrders.js); refused off a simulated profile` };
  }

  // PAYROLLS_AM_ (2026-12-15, register row 593): the payrolls-morning trial on Sim1 (server/services/payrollsAmOrders.js, 1 MNQ / MES / M2K). Refused explicitly off a simulated profile, after the kill switch (cv-076 item 5).
  if (isPayrollsAmType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is Sim1-only (payrollsAmOrders.js); refused off a simulated profile` };
  }
  // RETAIL_EVE_ (2026-12-15, register row 598): the retail-sales eve trial on Sim1 (server/services/retailEveOrders.js, 1 MES / 1 MNQ). Refused explicitly off a simulated profile, after the kill switch (cv-076 item 5).
  if (isRetailEveType(setupType) && !isAmtTellSimExempt(setupType)) {
    return { eligible: false, reason: `${setupType} is Sim1-only (retailEveOrders.js); refused off a simulated profile` };
  }

  if (isSim1SwitchActive() && !isSim1SwitchExempt(setupType)) {
    if (isSim1FadeLogOnly(setupType)) {
      return { eligible: false, reason: `${SIM1_FADE_LOG_ONLY.reason}: ${setupType} is log-only on Sim1 (level fades, register rows 310 / 316 / 317)` };
    }
    if ([...MARKET_MECHANICS_SIM1_EXCLUDED.keys()].some((p) => String(setupType || '').startsWith(p))) {
      return { eligible: false, reason: `${setupType} is in MARKET_MECHANICS_SIM1_EXCLUDED` };
    }
    if (CAPITAL_EXPOSURE_OVERRIDE.has(setupType)) {
      return { eligible: false, reason: `${setupType} blocked by CAPITAL_EXPOSURE_OVERRIDE (${CAPITAL_EXPOSURE_OVERRIDE.get(setupType).reason})` };
    }
    await refreshSim1StepdownCache();
    if (getSim1StepdownState().demoted.has(setupType)) {
      return { eligible: false, reason: `SIM1_STEPDOWN demoted ${setupType}` };
    }
  } else {
    const { suppressedSetups, dowSuppressToday, rosterBlocked } = await computeSuppressionSets(todayEtDowInt());
    if (rosterBlocked?.has(setupType)) {
      return { eligible: false, reason: `${setupType} is not on the LIVE_ROSTER (or the roster is unavailable)` };
    }
    if (suppressedSetups.has(setupType)) {
      return { eligible: false, reason: `SETUP_STATUS suppresses ${setupType} (SUPPRESS or THIN_N)` };
    }
    if (dowSuppressToday.has(setupType)) {
      return { eligible: false, reason: `SETUP_STATUS_DOW suppresses ${setupType} today` };
    }
  }

  if (setupId != null) {
    const existing = await query(
      `SELECT 1 FROM order_placements WHERE setup_id = $1 AND purpose = 'ENTRY' LIMIT 1`,
      [setupId]
    );
    if (existing.rows.length > 0) {
      return { eligible: false, reason: `order_placements already has an ENTRY order for setup_id=${setupId}` };
    }
  }

  return { eligible: true, reason: null };
}
