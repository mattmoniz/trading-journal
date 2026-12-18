// The real order-placement sweep -- the ONE place this app's real order-placement side
// effects get wired to the existing (unchanged) simulated detection/resolution logic.
//
// WHY A CENTRALIZED SWEEP, NOT A HOOK AT EACH INSERT/RESOLUTION SITE (DeepSeek design
// review, 2026-09-29): `active_setups` has 6+ real-ACTIVE-capable INSERT sites inside
// acd.js plus 10 standalone detector service files, and `resolveSetups.js` alone has
// ~15-20 separate `UPDATE ... status='RESOLVED'/'EXPIRED'` writers across multiple files
// (resolveSetups.js, setupExpiry.js, shadowCompletion.js, breakevenStopShadow.js, the
// 5-6PM hard-close in acd.js). This codebase's own CLAUDE.md hard rule already names
// this exact failure mode ("grep every function that can independently write
// resolution/actual_pnl... a resolution-lifecycle bug can hide in a second writer nobody
// remembered existed") -- hooking each site individually for REAL orders means a single
// missed/future writer leaves a real position open with the app having "moved on," no
// close order ever sent. A sweep that asks "does a real ACTIVE row exist with no
// matching order_placements row yet" can never miss a branch, because it doesn't care
// which branch produced the row -- it only reads the OUTCOME, already true of this
// codebase's own reconcileAgainstBroker() philosophy.
//
// LATENCY: called synchronously as the LAST lifecycle pass inside runSetupDetection(),
// right after resolveSetupsByPrice()/expireStaleSetups()/structurallyInvalidateSetups()
// return -- so a fresh ACTIVE entry or a fresh resolution is acted on in the SAME poll,
// zero added delay beyond the 15s granularity every other decision in this app already
// has.

import { query, getClient } from '../../db.js';
import { isOrderEligible } from './orderEligibility.js';
import { entryFeedGate } from '../feedFreshness.js';
import { evaluateDailyLossLimit } from './dllGate.js';
import { eventBlackoutNow, recordWouldBlock } from '../eventBlackout.js';
import { sweepUnknownPnl } from './brokerPnlResolver.js';
import { repairNullFillPrices } from './fillPriceRepair.js';
import { sweepOvnProfitLock } from './ovnProfitLock.js';
import { placeEntryOrder, placeBracketEntryOrder, placeExitOrder, placeMarketEscalationEntryOrder, checkEntryGates } from './reconciliation.js';
import { contractSymbolForSetupType, quarterlyContractDateForRow } from './contractSymbol.js';
import { entryContractGate } from '../feedContractHealth.js';
import { resolveEntryQuantity } from './propCushionSizing.js';
import { resolveDirection, rootOfSetupType, isGapReversalType, GAP_REVERSAL_ENTRY_MAX_AGE_SEC, isGoldAuctionType, GOLD_AUCTION_ENTRY_MAX_AGE_SEC, isCrudeApiType, CRUDE_API_ENTRY_MAX_AGE_SEC, isPayrollsAmType, PAYROLLS_AM_ENTRY_MAX_AGE_SEC, isRetailEveType, RETAIL_EVE_ENTRY_MAX_AGE_SEC } from '../../config/setupTypes.js';
import { getCurrentPrice } from '../priceRetrieval.js';
import { guardApplies, evaluateEntryDriftGuard, fetchLastTrade, priceFreshness } from '../entryDriftGuard.js';
import { etNaiveTimestampToMs } from '../acdShared.js';
import { isEarlyCloseEntryBlocked, isEarlyCloseFlattenEnabled } from '../earlyCloseFlatten.js';
import { MNQ_TICK, toTickPrice } from './priceMultiplier.js';
import { applyStackTightStop } from '../stackOntoWinners.js';
import { isSim1RosterLogOnly } from '../setupEligibility.js';
import {
  evaluateSwitchDecision,
  isPromotableShadowRow,
  isSim1SwitchActive,
  isSim1SwitchExempt,
  loadSwitchState,
  passesSwitchHardSafetyGates,
} from './sim1SwitchGate.js';

export const ENTRY_LOOKBACK_MINUTES = 3; // don't backfill an entry for an old row a deploy/restart happens to see fresh
export const SWEEP_CADENCE_SECONDS = 15; // matches the 15s detection/sweep poll loop in acd.js
export const SHADOW_PROMOTE_LOOKBACK_SECONDS = ENTRY_LOOKBACK_MINUTES * 60; // 12 polls (180s) matching ENTRY_LOOKBACK_MINUTES
const DIRECTION_TO_SIDE = { LONG: 'BUY', SHORT: 'SELL' };
// Entry fill-timeout escalation (2026-10-12, user decision -- see
// placeMarketEscalationEntryOrder()'s own header in reconciliation.js for the full
// incident/rationale). placeEntryOrder() is still ALWAYS a LIMIT at the setup's own level
// (2026-09-28 decision, unchanged) -- but a LIMIT that never fills means a trade shown live
// never actually happened, and (more consequentially) the resolver had no way to know that,
// so it would silently resolve a phantom win/loss from pure simulated price action with zero
// capital ever at risk (OPEN_DECISION primary_phantom_resolution_no_fill_gate_20261012).
// REVISED 90s, same night (2026-10-13): the original 20s pick predated
// MAX_CHASE_DISTANCE_POINTS below -- once that guard existed as an INDEPENDENT check, the
// timeout's job changed from "bound how far price could move" (the user's original 1-2min
// concern) to purely "how patient are we before giving up on a natural fill," since the
// distance guard now catches the "price moved too far" risk on its own, regardless of how
// long we waited. Real fill-latency data (order_placements, FILLED entries) made 20s look
// too impatient in the OTHER direction: 21/23 real fills land in <1s, but the 2 slower ones
// took 24.4s and 361.1s -- both eventually filled near their own original limit price (the
// 361s one landed just 0.125pt off) -- so a 20s cutoff would have killed a real, good,
// merely-patient fill. 90s comfortably covers the 24s case with margin; the 361s/6min
// outlier is a single data point, deliberately not chased -- waiting multiple minutes on
// every stuck order works against the actual goal (real fills generating real data).
const ENTRY_FILL_TIMEOUT_SECONDS = 90;
// Max-chase distance (2026-10-12, user constraint, same decision as above): don't
// cancel-and-escalate to MARKET if price has already moved further than this many points
// away from the original LIMIT level in the direction that would make a market fill worse
// -- that's no longer "the same trade a few points late," it's giving up a meaningfully
// different, and possibly structurally confounded, price (the user's own example: price
// moving through ANOTHER clustered level on the way is a sign this isn't a normal
// few-point drift). Picked 8 as the midpoint of the user's own stated "5-10pts" range --
// flagged clearly here so it's a one-line change if that's not the right number. A
// still-too-far order is simply left resting on its original LIMIT, unescalated, for a
// later poll to re-check -- it can still fill naturally if price comes back, and
// escalateUnfilledEntriesToMarket() re-evaluates distance fresh every poll, not just once.
// Exported (2026-10-13) so check_order_lifecycle_health.mjs's STUCK_UNFILLED check can
// explain WHY an order is still resting (this guard legitimately blocking escalation, vs a
// genuine malfunction) instead of duplicating this number -- share the constant, not re-guess it.
export const MAX_CHASE_DISTANCE_POINTS = 8;
// Never escalated to MARKET (2026-12-08): BREAK_RETEST_ (break and run's long retest add-on, breakRetest.js) is a resting LIMIT one tick through the broken high for 30 minutes BY
// DESIGN; a market buy would be break and run's market trade twice, not a retest. Its unfilled order is cancelled at the 30-minute deadline (resolveSetups -> sweepExits).
export const NO_ESCALATION_PREFIXES = Object.freeze(['BREAK_RETEST_']);
const NO_ESCALATION_LIKE = 'BREAK\\_RETEST\\_%';   // the one prefix above as a SQL LIKE pattern (backslash-escaped underscores)

// Market-entry setup_types (2026-10-13, user decision -- see docs/OPEN_THREADS.md's
// 2026-10-13 "market-entry-order-type" entry for the full design critique, which this
// deliberately overrides in favor of the broader "fire at MARKET from the start" shape
// rather than DeepSeek's narrower recommended fix -- a live-reference recompute inside
// escalateUnfilledEntriesToMarket() only). These are setup_types whose entry is a
// snapshot of a CONTINUOUSLY MOVING reference (a running VWAP, a session median),
// confirmed directly from the real candidate-construction code in acd.js, not guessed:
//   - GLOBEX_VWAP_FADE_LONG/SHORT -- entry = vwap24, the running 24hr Globex VWAP,
//     recomputed every poll (acd.js's detectGlobexSetup()). See the is_rth guard below
//     for a real naming collision this type has with a DIFFERENT, fixed-entry insert path.
//   - RTH_VWAP_FADE_LONG/SHORT -- entry = earlyVwap, the developing RTH VWAP, recomputed
//     every poll (acd.js ~line 3484-3488, ~4344). Confirmed single-path (keepLevelsAll
//     only) -- no equivalent collision.
// EXCLUDED, each checked directly before leaving out, not just copied from the user's
// first draft of this list:
//   - GLOBEX_VWAP_MAGNET_LONG/SHORT -- entry = px, the current price itself at trigger
//     time, not a separately-drifting value. Already market-like by construction.
//   - WEEKLY_VWAP_FADE_*_OVERNIGHT / MONTHLY_VWAP_FADE_*_OVERNIGHT -- pull from
//     level_prices, a once-per-trade_date snapshot (scripts/compute_levels.js). Fixed,
//     like PD_VAH/CAM levels, not live-recomputed per poll.
//   - STACK_VOL_BREAK_LIVE_LONG/SHORT -- added to the user's original scope mid-build,
//     then checked directly against acd.js's computeStackVolSignal() (~line 3133):
//     entry = bar.close, the triggering bar's own fixed breakout price at detection time
//     -- the same shape as a structural breakout level (an IB boundary), NOT a
//     continuously-recomputed moving reference. Firing this at MARKET would pay pure
//     slippage with no corresponding staleness problem to fix.
//   - POC_ROTATION_JOIN_LONG/SHORT -- originally included (entry is the triggering bar's
//     own open, thesis "price will join back to the continuously-moving 24hr fair-value
//     median"), but DeepSeek's code review (2026-10-13) correctly caught that this is a
//     THESIS-level argument, not an ENTRY-STALENESS one -- `entryPx = entryBar.open`
//     (pocRotationJoinDetector.js:153) is a FIXED point-in-time bar price, the identical
//     shape to the already-excluded STACK_VOL_BREAK_LIVE, not a moving reference. Dropped
//     for consistency with that same rule, rather than keep it under a different,
//     undocumented principle. Was moot anyway (SHADOW-only, real N<20).
//
// is_rth guard (DeepSeek code review finding, CONFIRMED by direct read of both insert
// sites): GLOBEX_VWAP_FADE_LONG/SHORT is fired from TWO structurally different places
// under the identical setup_type string -- detectGlobexSetup() (Globex hours only, entry
// = vwap24, the genuinely moving reference MARKET is meant to fix) AND the RTH-hours
// `shadowCandidates` 24hr-VWAP block (acd.js ~3630-3680, `globexVwapFadeRTH`, entry =
// currentPrice -- a FIXED snapshot, the exact shape GLOBEX_VWAP_MAGNET is excluded for).
// A setup_type-keyed set can't tell these apart by name alone. `is_rth` (a real,
// persisted GENERATED column derived from fired_at's time-of-day) reliably distinguishes
// them in practice because the two insert paths are themselves time-exclusive -- the
// Globex path only ever runs during inGlobex (so its rows always land outside RTH hours,
// is_rth=false) and the RTH-hours block only ever runs when NOT inGlobex (is_rth=true).
// Skip MARKET for the RTH-hours copy explicitly -- it has no staleness problem, and
// firing it at MARKET would pay pure slippage for no reason, undermining the whole point
// of this change for that specific copy.
const MARKET_ENTRY_SETUP_TYPES = new Set([
  'GLOBEX_VWAP_FADE_LONG', 'GLOBEX_VWAP_FADE_SHORT',
  'RTH_VWAP_FADE_LONG', 'RTH_VWAP_FADE_SHORT',
]);
// EXTENDED 2026-10-18 (user: "I want to see all [non-level trades] fire and fill"). Setups whose entry is
// simply the price at detection (no fixed level to wait for) fire at MARKET so they fill. In the 21 days
// before this change those families showed many NOT_FILLED live rows -- CORRECTION 2026-10-18: most of those
// counts were rows that never got a broker order at all (the Thu/Fri outage), NOT limits that failed to fill.
// Among rows that DID get a real entry order, the limit fill rate was 60% overall (54/90) and POC rotation
// filled 6/10 -- still a real miss rate, which is why this stays, but the original 9/19, 6/24, 18/24 figures
// overstated it. This deliberately
// overrides the 2026-10-13 review's "pure slippage, no staleness problem" exclusion (see the EXCLUDED notes
// above): a limit at the current price can miss the trade entirely, which costs more than a point of
// slippage. Real LEVEL fades (PD_/CAM_/FLOOR_/OR*/IB_/WS/MS/PW/_OVERNIGHT) are NOT in this list -- the level
// is the trade, so they stay LIMIT at the level. Prefix match so new LONG/SHORT variants are covered.
// Tradeoff noted in the review above still applies: stop/target stay at their pre-computed levels, so a
// market fill can differ from the calibrated stop/target distance.
const MARKET_ENTRY_PREFIXES = [
  'POC_ROTATION_JOIN_', 'STACK_VOL_BREAK_LIVE_', 'GLOBEX_VWAP_MAGNET_', 'VWAP_MAGNET_',
  'MOMENTUM_CHASE_', 'GLOBEX_FLUSH_', 'RTH_FLUSH_',
  'MAJOR_PIVOT_DEFENDED_BREAK_', 'STALL_DEFENDED_LEVEL_', 'MINOR_DEFENDED_LEVEL_',
  'OVERNIGHT_ORDERFLOW_', 'OPEN_DRIVE_', 'OPENING_DRIVE_15MIN_', 'FAILED_SWEEP_REVERSAL_',
  'IB_LOW_PNR_', 'STOP_SWEEP_', 'VWAP_RECLAIM_',
  'A_UP_STRONG', 'A_DOWN_WEAK', 'A_UP_WEAK', 'A_DOWN_STRONG', 'C_PAIRED_', 'C_REVERSAL_', 'C_STANDALONE_', 'TRT_', 'FAILED_AUCTION_',
  'ZONE_EDGE_FADE', 'BRACKET_BREAKOUT_',
  'VACUUM_EXP_',   // 2026-11-09: the expansion rule enters at the NEXT bar's open (market), like the tell
  'AMT_TELL_',   // 2026-10-28: the tell enters at the NEXT bar's open (market), not at a level -- a resting limit would be a different trade
  'ODTE_ORB_',   // 2026-11-25: 0DTE ORB enters at the NEXT bar's open (market) on completed 1m close beyond OR
  'QUIET_WAKEUP_',   // 2026-12-04: SHADOW-only (isOrderEligible refuses it); market entry at the next bar's open, as the research ride (cv-126)
  'STRONG_OPEN_',   // 2026-12-05: the 09:59 opening rule on Sim1 (openHalfHourOrders.js): market entry in the 09:59 minute, as the tested trade (a position on before 10:00:00)
  'BREAK_RUN_',   // 2026-12-05: the cash-hours break trade on Sim1 (breakRunOrders.js): market entry at the open of the bar after the break bar, as the tested trade
  'VOL_CONTROL_CLOSE_',   // 2026-12-08: the vol-control close rule on Sim1 (volControlCloseOrders.js, row 400): market entry in the 15:50 minute, out at 15:59 close
  'OOB_ORB_',   // 2026-12-12: Out-of-Balance ORB-30m MNQ/MES risk-switch on Sim1 (oobOrbOrders.js): market entry on 1m close beyond 30m OR, out 2R / 1R / 15:55
  'GOLD_MONTH_',   // 2026-12-13: the gold month-level rule on Sim1 (goldMonthOrders.js, MGC): market entry once the touch minute has closed, out 13:29:50 ET
  'GOLD_AUCTION_',   // 2026-12-14 (registers 514 / 536): the gold auction short on Sim1 (goldAuctionOrders.js, 1 MGC): market entry at 10:25:00 London, out 10:29:55 London
  'CRUDE_API_',   // 2026-12-14 (register row 542): the crude after-the-API-report seat on Sim1 (crudeApiOrders.js, 1 MCL): market entry at 18:05:00 ET on an event Tuesday, out Wednesday 10:25:00 ET
  'EXPIRY_WEEK_AM_',   // 2026-12-13 (register row 487): the expiry-week morning long on Sim1 (expiryWeekOrders.js, MNQ + MES seats): market entry at 10:00, out 11:30 ET
  'EXPIRY_FRIDAY_',   // 2026-12-13 (register row 487): the expiry-Friday short on Sim1 (expiryWeekOrders.js, MNQ + MES seats): market entry at 10:00, out 16:00 ET
  'GAP_REVERSAL_',   // 2026-12-14 (registers 519 / 521): the overnight-gap reversal on Sim1 (gapReversalOrders.js, 1 MNQ): market entry at 09:30:00, out 10:00:00 ET
  'RETAIL_EVE_',   // 2026-12-15 (register rows 595 / 598): the retail-sales eve long on Sim1 (retailEveOrders.js, 1 MES; 1 MNQ only with RETAIL_EVE_MNQ_ORDERS=true): market entry at 09:30:00, out 15:55:00 ET
  'PAYROLLS_AM_',   // 2026-12-15 (register row 593): the payrolls-morning trial on Sim1 (payrollsAmOrders.js, 1 MNQ / MES / M2K): market entry at 08:35:00, out 09:30:00 (NQ, RTY) / 10:30:00 (ES) ET
  'NOISE_BAND_',   // 2026-12-13 (register rows 500 / 505): the noise-band trend rule on Sim1 (noiseBandOrders.js, 1 MNQ): market entry at a half-hour check, out at a rule exit or 16:00 ET
  'GRIND_UP_',   // 2026-11-30: the research entry is the close at T, a market fill (fire_sim extract_fires wants_market_entry, cv-126). 2026-12-06: also the Sim1 TRIAL's real entry (grindUpShadow.js, register row 336); the collar applies (a quiet tape, no reason to exempt it)
];
export function wantsMarketEntry(row) {
  if (!MARKET_ENTRY_SETUP_TYPES.has(row.setup_type) && !MARKET_ENTRY_PREFIXES.some(p => row.setup_type.startsWith(p))) return false;
  if (row.setup_type.startsWith('GLOBEX_VWAP_FADE_') && row.is_rth === true) return false; // the fixed-entry RTH-hours copy, not the moving-reference Globex-hours one
  return true;
}

// Marketable-LIMIT collar for market entries (JOB J131, default OFF until audit + review + user go).
// J128 (N=281 post-2026-10-19 Sim1 MARKET_DIRECT): 21% of market fills slipped >8 ticks (up to 84 ticks);
// a marketable-LIMIT collar K=8 ticks (2.00 pt) through last trade filled 281/281 (100.0%) and saved
// +$1.25/trade (p=0.002) by capping fat-tail crossing spikes without losing forward-test N.
export const MARKET_ENTRY_COLLAR = true;   // ON 2026-11-27 (user go after J131 build + J133 review + fixes); env MARKET_ENTRY_COLLAR=false turns it off
export const MARKET_ENTRY_COLLAR_TICKS = 8; // J128: K = 8 ticks = 2.00 pt (100% fill rate, +$1.25/trade)
// Plumbing freshness bounds for :8906/health (.scid tailer, ~1 s poll lag): fail open to plain MARKET
// if the last trade is older than 5 s vs wall clock (frozen export/sidecar) or >2 s in the future.
export const COLLAR_PRICE_MAX_AGE_MS = 5000;
export const COLLAR_FUTURE_SKEW_MS = 2000;

// COLLAR EXEMPTION (2026-12-05, register row 319; found by the Gemini Neon review J217 and confirmed here): the strong open's tested trade is ON before 10:00:00. A collared
// entry that the price runs away from rests as a limit, is escalated only after ENTRY_FILL_TIMEOUT_SECONDS (90 s, past 10:00:00) and not at all beyond MAX_CHASE_DISTANCE_POINTS,
// so the misses would be the fastest pushes in the trade's favour. These prefixes go as plain MARKET orders; the fill is not capped (the weekly roster review reports the gap).
// BREAK_RUN_ (2026-12-05, register row 328): the same reasoning. The tested entry is the open of the bar after the break; a collared entry would miss the breaks that run at once,
// and those are the trade's winners (16% of trades reach the target and carry the result).
export const COLLAR_EXEMPT_PREFIXES = ['STRONG_OPEN_', 'BREAK_RUN_', 'VOL_CONTROL_CLOSE_', 'OOB_ORB_', 'GOLD_MONTH_', 'EXPIRY_WEEK_AM_', 'EXPIRY_FRIDAY_', 'NOISE_BAND_', 'GAP_REVERSAL_', 'GOLD_AUCTION_', 'CRUDE_API_', 'PAYROLLS_AM_', 'RETAIL_EVE_'];   // RETAIL_EVE_ (2026-12-15, register row 598): plain MARKET at the 09:30:00 open (a collared limit that rests would miss the fast opening pushes). PAYROLLS_AM_ (2026-12-15): plain MARKET, the entry is the open of the 08:35 bar (a collared limit that rests would miss the fast pushes). CRUDE_API_ (2026-12-14): plain MARKET on MCL, the collar's NQ tape does not apply. GOLD_AUCTION_ (2026-12-14): same reason as GOLD_MONTH_ (plain MARKET on MGC). GOLD_MONTH_ (2026-12-13): the collar's last-trade price comes from the NQ-side tailer and its 8 ticks are MNQ ticks; gold goes as a plain MARKET order
export const isCollarExempt = (setupType) => typeof setupType === 'string' && COLLAR_EXEMPT_PREFIXES.some((p) => setupType.startsWith(p));

export function isMarketEntryCollarEnabled() {
  if (process.env.MARKET_ENTRY_COLLAR === 'true') return true;
  if (process.env.MARKET_ENTRY_COLLAR === 'false') return false;
  return MARKET_ENTRY_COLLAR;
}

/**
 * Compute a tick-rounded marketable-LIMIT collar price from the live last trade (:8906/health).
 * Reuses entryDriftGuard.priceFreshness() for LIVE/lastPrice/lastTick >= fired_at and also bounds
 * |now - lastTick| so a frozen sidecar fails open to plain MARKET rather than submitting a stale limit.
 */
export function computeMarketEntryCollar({
  health,
  firedAt,
  side,
  nowMs = Date.now(),
  maxAgeMs = COLLAR_PRICE_MAX_AGE_MS,
  futureSkewMs = COLLAR_FUTURE_SKEW_MS,
  collarTicks = MARKET_ENTRY_COLLAR_TICKS,
}) {
  const dir = side === 'BUY' ? 1 : side === 'SELL' ? -1 : 0;
  if (!dir) return { useCollar: false, limitPrice: null, lastPrice: null, tickAgeMs: null, ticks: collarTicks, why: `invalid side "${side}"` };
  const pf = priceFreshness(health, firedAt);
  if (!pf.ok) return { useCollar: false, limitPrice: null, lastPrice: null, tickAgeMs: null, ticks: collarTicks, why: pf.why };
  const lastPrice = Number(health.lastPrice);
  if (!Number.isFinite(lastPrice) || !(lastPrice > 0)) {
    return { useCollar: false, limitPrice: null, lastPrice: null, tickAgeMs: null, ticks: collarTicks, why: 'lastPrice is not a finite positive number' };
  }
  const tickStr = String(health.lastTick);
  const baseMs = etNaiveTimestampToMs(tickStr);
  const fracMatch = tickStr.match(/\.\d+/);
  const fracMs = fracMatch ? Math.round(Number(fracMatch[0]) * 1000) : 0;
  const tickMs = baseMs + fracMs;
  if (!Number.isFinite(tickMs) || !Number.isFinite(nowMs)) {
    return { useCollar: false, limitPrice: null, lastPrice: null, tickAgeMs: null, ticks: collarTicks, why: `unparseable lastTick "${tickStr}"` };
  }
  const ageMs = nowMs - tickMs;
  if (ageMs < -futureSkewMs) {
    return { useCollar: false, limitPrice: null, lastPrice: null, tickAgeMs: ageMs, ticks: collarTicks, why: `last trade ${tickStr} is ${(-ageMs / 1000).toFixed(1)}s in the future` };
  }
  if (ageMs > maxAgeMs) {
    return { useCollar: false, limitPrice: null, lastPrice: null, tickAgeMs: ageMs, ticks: collarTicks, why: `last trade ${tickStr} is ${(ageMs / 1000).toFixed(1)}s old (limit ${(maxAgeMs / 1000).toFixed(1)}s)` };
  }
  const limitPrice = toTickPrice(lastPrice + dir * collarTicks * MNQ_TICK);
  if (!Number.isFinite(limitPrice) || !(limitPrice > 0)) {
    return { useCollar: false, limitPrice: null, lastPrice: null, tickAgeMs: ageMs, ticks: collarTicks, why: 'computed collar limit price is invalid' };
  }
  return { useCollar: true, limitPrice, lastPrice, tickAgeMs: ageMs, ticks: collarTicks, why: null };
}
// Structural-advantage confound (DeepSeek code review, 2026-10-13, Q5#2 -- already
// documented as a general risk in resolveSetups.js's own OPEN_DECISION
// primary_phantom_resolution_no_fill_gate_20261012 comment, restated here because this
// change makes it the DEFAULT path for 4 setup_types rather than a rare escalation
// fallback): stop_level/t1_level stay fixed at the pre-computed (frozen-reference-
// derived) levels while the real fill price can differ from entry_zone_low -- meaning
// the REAL stop/target distance on a MARKET-filled trade is not exactly what that
// setup_type's own calibration assumed. Bounded in practice by how fast sweepEntries()
// reaches a fresh row (ENTRY_LOOKBACK_MINUTES=3) and VWAP's typical short-window drift,
// but not zero, and worth knowing before reading this change's own live EV as directly
// comparable to the LIMIT-era backtest numbers.

/**
 * Called once per poll, from runSetupDetection(), after every other lifecycle pass has
 * already run. Never throws -- every failure is caught, logged loudly, and the sweep
 * continues to the next row (a single bad row must never block the rest of the poll, and
 * must never silently disappear either -- see the loud-logging note below).
 */
// Coalescing sweep lock, v2 (2026-11-27; v1 withdrawn after Hydrogen J129 reproduced four flaws, each fixed here):
//  - one sweep at a time; requests during a run fold into ONE follow-up pass of that run (cv-046 / cv-122 pattern);
//  - 1A: the follow-up flag lives on the RUN, and a superseded run never loops, so it cannot steal a newer run's follow-up;
//  - 1B: the stall clock restarts at every pass, so a healthy multi-pass run is not mistaken for a stall;
//  - 1C: EVERY caller's wait is bounded (SWEEP_STALL_MS): past it the caller gets { timedOut: true } and moves on, so a hung
//        pass can never wedge acd.js setupDetectionInFlight or the 15 s poll; a run older than the bound is superseded by a fresh one;
//  - 1D: the follow-up pass uses the newest DTC client any joiner passed (a reconnect replaces the client object).
// Duplicate ORDERS were and are blocked by the one-entry-per-setup / one-live-exit indexes; the lock removes interleaving.
// Plumbing bound, not a trading threshold (same exception as FEED_BLOCK_MINUTES).
export const SWEEP_STALL_MS = 60000;
let sweepClock = () => Date.now();
let sweepPassFn = null;   // test hook: replaces sweepRealOrdersOnce
let currentSweep = null;  // { promise, passStartedAt, rerun, client, superseded }
export function _setSweepTestHooks({ clock = null, passFn = null } = {}) { sweepClock = clock || (() => Date.now()); sweepPassFn = passFn; currentSweep = null; }
export function isSweepInFlight() { return currentSweep !== null; }

function boundedWait(promise, timeoutMs) {
  let timer;
  const timeout = new Promise((resolve) => {
    timer = setTimeout(() => {
      console.error(`[sierraChart.orderSweep] SWEEP_WAIT_TIMEOUT: a sweep did not finish within ${Math.round(timeoutMs / 1000)} s; the caller moves on (the sweep keeps running).`);
      resolve({ timedOut: true });
    }, timeoutMs);
    if (typeof timer?.unref === 'function') timer.unref();
  });
  return Promise.race([promise.then(() => ({ timedOut: false })), timeout]).finally(() => clearTimeout(timer));
}

export function sweepRealOrders(dtcClient, { timeoutMs = SWEEP_STALL_MS } = {}) {
  const now = sweepClock();
  const cur = currentSweep;
  if (cur && now - cur.passStartedAt <= SWEEP_STALL_MS) {
    cur.rerun = true;
    if (dtcClient) cur.client = dtcClient;                   // 1D: the follow-up uses the newest client
    return boundedWait(cur.promise, timeoutMs);
  }
  if (cur) {
    cur.superseded = true;                                   // 1A: it finishes its current pass, then stops
    console.error(`[sierraChart.orderSweep] SWEEP_STALLED: current pass running ${Math.round((now - cur.passStartedAt) / 1000)} s (> ${SWEEP_STALL_MS / 1000} s); starting a fresh sweep so exits and protection keep running.`);
  }
  const run = { promise: null, passStartedAt: now, rerun: false, client: dtcClient, superseded: false };
  run.promise = (async () => {
    try {
      do {
        run.rerun = false;
        run.passStartedAt = sweepClock();                    // 1B
        await (sweepPassFn || sweepRealOrdersOnce)(run.client);
      } while (run.rerun && !run.superseded);
    } catch (err) {
      console.error('[sierraChart.orderSweep] sweep pass threw:', err);
    } finally {
      if (currentSweep === run) currentSweep = null;         // a superseded run settling late never clears a newer lock
    }
  })();
  currentSweep = run;
  return boundedWait(run.promise, timeoutMs);               // 1C: the starter is bounded too
}

async function sweepRealOrdersOnce(dtcClient) {
  // DB-only (needs no broker connection), so it runs even when the DTC link is down.
  await sweepUnknownPnl().catch((err) => console.error('[sierraChart.orderSweep] unknown-P&L sweep failed:', err));
  if (!dtcClient || !dtcClient.isLive()) return; // not connected/logged-on/live -- nothing to do this poll
  // Before entries, so the daily-loss gate sees a repaired entry price instead of an unpriced fill.
  await repairNullFillPrices(dtcClient).catch((err) => console.error('[sierraChart.orderSweep] fill-price repair failed:', err));
  await sweepOvnProfitLock(dtcClient, { runExitSweep: false }).catch((err) => console.error('[sierraChart.orderSweep] OVN profit lock sweep failed:', err));
  await sweepEntries(dtcClient).catch((err) => console.error('[sierraChart.orderSweep] entry sweep failed:', err));
  await escalateUnfilledEntriesToMarket(dtcClient).catch((err) => console.error('[sierraChart.orderSweep] entry fill-timeout escalation failed:', err));
  await sweepExits(dtcClient).catch((err) => console.error('[sierraChart.orderSweep] exit sweep failed:', err));
}

// RTH orders stay on the RTH account; Globex orders go to a separate account so the two sessions keep
// separate P&L (2026-10-06). The stop and exit reuse the account stored on their entry row.
export function selectTradeAccount({ isRth, rthAccount, globexAccount }) {
  return isRth === false ? globexAccount : rthAccount;
}

// Durable record of every entry skip (2026-10-07, item 6). Written to gated_candidates -- the
// existing per-gate audit table -- so a skip is queryable later, not just a console line.
// De-duplicated per setup and reason over 5 minutes, since the sweep re-visits a fresh row on
// every poll inside its lookback window. gate_reason carries setup_id because gated_candidates
// has no setup_id column.
const ENTRY_SKIP_SQL = `
  INSERT INTO gated_candidates (trade_date, setup_type, gate_name, gate_reason)
  SELECT CURRENT_DATE, $1::varchar, 'SIERRA_ENTRY_SKIP', $2::text
  WHERE NOT EXISTS (
    SELECT 1 FROM gated_candidates
    WHERE gate_name = 'SIERRA_ENTRY_SKIP' AND setup_type = $1::varchar AND gate_reason = $2::text
      AND evaluated_at > NOW() - interval '5 minutes'
  )
`;

async function recordEntrySkip(row, reason) {
  // Found live 2026-10-13: this silently failed on EVERY call since the day it shipped --
  // "inconsistent types deduced for parameter $1" (detail: "text versus character varying").
  // PG's parser gets confused inferring $1's type across this INSERT...SELECT...WHERE NOT
  // EXISTS shape (no FROM clause on the outer SELECT to anchor it, then a second usage in the
  // correlated subquery) -- explicit casts settle it. Reproduced and confirmed fixed against
  // the real gated_candidates table before shipping, not assumed from reading the error alone.
  // The practical cost: every real skip reason (direction unresolvable, DLL blocked, another
  // position open, etc.) for a real order-eligible candidate was silently lost, never
  // queryable in gated_candidates -- only ever visible by grepping raw journalctl output.
  await query(ENTRY_SKIP_SQL, [row.setup_type, `setup_id=${row.id} ${reason}`]).catch((err) => console.error('[sierraChart.orderSweep] failed to persist skip:', err.message));
}

/**
 * Execution-guard skip conversion (J29, 2026-11-23): when a portfolio/macro guard (daily loss limit,
 * event blackout) blocks an order before any ENTRY row exists in order_placements, convert the
 * active_setups row to a shadow counterfactual in the same transaction (origin_status='SHADOW', keep
 * status='ACTIVE' so resolveSetupsByPrice / strategy exit syncers still resolve it with a counterfactual
 * P&L without colliding on idx_as_unique_setup) and persist the SIERRA_ENTRY_SKIP note.
 * Never converts a row that already has an ENTRY row in order_placements.
 */
export async function convertGuardSkipToShadow(row, { suppressionReason, skipReason, getClientFn = getClient } = {}) {
  const client = await getClientFn();
  try {
    await client.query('BEGIN');
    const upd = await client.query(`
      UPDATE active_setups
      SET origin_status = 'SHADOW',
          suppression_reason = $2,
          updated_at = NOW()
      WHERE id = $1
        AND origin_status = 'ACTIVE'
        AND status = 'ACTIVE'
        AND resolved_at IS NULL
        AND NOT EXISTS (
          SELECT 1 FROM order_placements o WHERE o.setup_id = active_setups.id AND o.purpose = 'ENTRY'
        )
      RETURNING id
    `, [row.id, suppressionReason]);
    const converted = upd.rows.length > 0;
    if (converted) {
      await client.query(ENTRY_SKIP_SQL, [row.setup_type, `setup_id=${row.id} ${skipReason}`]);
    }
    await client.query('COMMIT');
    return { converted };
  } catch (err) {
    await client.query('ROLLBACK').catch(() => {});
    console.error(`[sierraChart.orderSweep] failed to convert guard skip setup_id=${row.id}:`, err.message);
    return { converted: false, error: err.message };
  } finally {
    client.release();
  }
}

/** ENFORCE-mode skip of a guarded market entry: no order, the row closed as NOT_FILLED (the turn service's own no-fill convention, pnl null) so the slot is
 * freed at once; the detector's event row keeps scoring it as a shadow trade. Exported for the order-path harness. */
export async function applyDriftSkip(row, g, queryFn = query) {
  console.log(`[sierraChart.orderSweep] setup_id=${row.id} (${row.setup_type}): entry drift guard SKIP (${g.reason}, r ${g.r == null ? 'n/a' : g.r.toFixed(3)}, cut ${g.cut == null ? 'n/a' : g.cut.toFixed(3)}) -- no order sent.`);
  await recordEntrySkip(row, `entry drift guard ${g.reason} (r ${g.r == null ? 'n/a' : g.r.toFixed(3)}, cut ${g.cut == null ? 'n/a' : g.cut.toFixed(3)}) -- no order sent`);
  await queryFn(`UPDATE active_setups SET status = 'RESOLVED', resolution = 'NOT_FILLED', resolution_method = 'DRIFT_SKIP', actual_pnl = NULL, resolved_at = NOW()::timestamp, updated_at = NOW()
                 WHERE id = $1 AND status = 'ACTIVE' AND resolved_at IS NULL`, [row.id]);
}

const SWITCH_GATE_LOG_SQL = `
  INSERT INTO gated_candidates (trade_date, setup_type, gate_name, gate_reason)
  SELECT COALESCE($3::date, CURRENT_DATE), $1::varchar, 'SIM1_SWITCH_GATE', $2::text
  WHERE NOT EXISTS (
    SELECT 1 FROM gated_candidates
    WHERE gate_name = 'SIM1_SWITCH_GATE' AND setup_type = $1::varchar AND gate_reason = $2::text
      AND evaluated_at > NOW() - interval '5 minutes'
  )
`;

async function recordSwitchGateDecision(row, tag, reason, queryFn = query) {
  const msg = `setup_id=${row.id} ${tag} ${reason || ''}`.trim().slice(0, 500);
  const tradeDate = row.trade_date ? String(row.trade_date).slice(0, 10) : null;
  await queryFn(SWITCH_GATE_LOG_SQL, [row.setup_type, msg, tradeDate]).catch((err) =>
    console.error('[sierraChart.orderSweep] failed to persist switch gate log:', err.message)
  );
}

/**
 * Atomic SHADOW -> ACTIVE promotion for the Sim1 Switch Gate (JOB J89):
 * mirror of convertGuardSkipToShadow. Marks origin_status='ACTIVE', status='ACTIVE',
 * suppression_reason='SWITCH_PROMOTED' in one transaction so promoted rows behave identically
 * to native ACTIVE rows across reconciliation, protection, resolver, and expiry, while remaining queryable.
 */
export async function convertShadowToActive(row, { skipReason, getClientFn = getClient } = {}) {
  const client = await getClientFn();
  try {
    await client.query('BEGIN');
    const upd = await client.query(`
      UPDATE active_setups
      SET origin_status = 'ACTIVE',
          status = 'ACTIVE',
          suppression_reason = 'SWITCH_PROMOTED',
          updated_at = NOW()
      WHERE id = $1
        AND origin_status = 'SHADOW'
        AND status IN ('SHADOW', 'ACTIVE')
        AND resolved_at IS NULL
        AND (is_cluster_primary IS NULL OR is_cluster_primary = true)
        AND NOT EXISTS (
          SELECT 1 FROM order_placements o WHERE o.setup_id = active_setups.id AND o.purpose = 'ENTRY'
        )
        AND NOT EXISTS (
          SELECT 1 FROM active_setups o2
          WHERE o2.id <> active_setups.id
            AND o2.trade_date = active_setups.trade_date
            AND o2.setup_type = active_setups.setup_type
            AND o2.status = 'ACTIVE'
        )
      RETURNING id
    `, [row.id]);
    const promoted = upd.rows.length > 0;
    if (promoted) {
      const logMsg = `setup_id=${row.id} PROMOTE ${skipReason || ''}`.trim().slice(0, 500);
      const tradeDate = row.trade_date ? String(row.trade_date).slice(0, 10) : null;
      await client.query(SWITCH_GATE_LOG_SQL, [row.setup_type, logMsg, tradeDate]);
    }
    await client.query('COMMIT');
    return { promoted };
  } catch (err) {
    await client.query('ROLLBACK').catch(() => {});
    if (err?.code === '23505') return { promoted: false, reason: 'slot occupied' };
    console.error(`[sierraChart.orderSweep] failed to promote shadow setup_id=${row.id}:`, err.message);
    return { promoted: false, error: err.message };
  } finally {
    client.release();
  }
}

/** Shared pre-order validation + optional pre-placement promotion + bracket/limit/market order submit. */
async function processEntryCandidate(dtcClient, row, deps) {
  const {
    isPromotedShadow,
    feed,
    isOrderEligibleFn,
    evaluateDailyLossLimitFn,
    eventBlackoutNowFn,
    recordWouldBlockFn,
    checkEntryGatesFn,
    entryContractGateFn = entryContractGate,
    stackStopFn = applyStackTightStop,
    evaluateEntryDriftGuardFn,
    fetchLastTradeFn,
    collarEnabled,
    collarTicks,
    collarNowMs,
    convertGuardSkipFn,
    convertShadowToActiveFn,
    switchDecision,
    skipDriftWait,
  } = deps;
  void skipDriftWait;

  const direction = resolveDirection(row);
  // F09 (Fable audit, 2026-11-10): no literal account fallback.
  const tradeAccount = selectTradeAccount({ isRth: row.is_rth, rthAccount: dtcClient.tradeAccount, globexAccount: process.env.DTC_GLOBEX_TRADE_ACCOUNT || null });
  if (!tradeAccount) {
    console.error(`[sierraChart.orderSweep] setup_id=${row.id} (${row.setup_type}): trade account unresolved (${row.is_rth === false ? 'DTC_GLOBEX_TRADE_ACCOUNT unset' : 'the DTC client has no logon account'}) -- no order sent.`);
    await recordEntrySkip(row, 'trade account unresolved (no order sent)');
    return;
  }
  if (!direction) {
    console.error(`[sierraChart.orderSweep] setup_id=${row.id} (${row.setup_type}): direction unresolvable (name/price disagreement or missing levels) -- skipping entry, not guessing.`);
    await recordEntrySkip(row, 'direction unresolvable');
    return;
  }
  const side = DIRECTION_TO_SIDE[direction];
  const elig = await isOrderEligibleFn(row.setup_type, row.id);
  if (!elig.eligible) {
    await recordEntrySkip(row, elig.reason);
    return;
  }
  const dll = await evaluateDailyLossLimitFn(tradeAccount, { root: rootOfSetupType(row.setup_type) });
  if (dll.blocked) {
    console.log(`[sierraChart.orderSweep] setup_id=${row.id} (${row.setup_type}): entry blocked by daily loss limit -- ${dll.reason}`);
    if (!isPromotedShadow) {
      await convertGuardSkipFn(row, { suppressionReason: 'GUARD_DLL', skipReason: `daily loss limit: ${dll.reason}` });
    } else {
      await recordEntrySkip(row, `daily loss limit blocked promotion: ${dll.reason}`);
    }
    return;
  }
  const evb = await eventBlackoutNowFn();
  if (evb.wouldBlock) await recordWouldBlockFn(row.setup_type, evb.reason);
  if (evb.blocked) {
    console.log(`[sierraChart.orderSweep] setup_id=${row.id} (${row.setup_type}): entry blocked, ${evb.reason}`);
    if (!isPromotedShadow) {
      await convertGuardSkipFn(row, { suppressionReason: 'GUARD_EVENT', skipReason: `event blackout: ${evb.reason}`.slice(0, 200) });
    } else {
      await recordEntrySkip(row, `event blackout blocked promotion: ${evb.reason}`);
    }
    return;
  }
  // GOLD_MONTH_ (2026-12-13): this gate reads NQ bar freshness only. A gold row is not judged on the NQ feed: goldMonthOrders.js already refused a stale GC feed at insert (reader age, ref age,
  // price check against the live GC close), so an NQ outage must not block gold and a fresh NQ bar proves nothing about GC.
  // 2026-12-14 (CRUDE_API_, design 9.5): an ALLOWLIST by root, not a "not gold" test: only an MNQ / MES row is judged on the NQ feed, so a new root can never be gated on, or pass as, NQ bars.
  if (feed && !feed.ok && wantsMarketEntry(row) && ['MNQ', 'MES'].includes(rootOfSetupType(row.setup_type))) {
    console.log(`[sierraChart.orderSweep] setup_id=${row.id} (${row.setup_type}): ${feed.reason}`);
    await recordEntrySkip(row, feed.reason);
    return;
  }
  // 2026-12-14: quarterly roots resolve by the session date (orders switch at the 18:00 open on roll eve); gold keeps its own prep-file month by trade_date.
  const contract = contractSymbolForSetupType(row.setup_type, ['MGC', 'MCL'].includes(rootOfSetupType(row.setup_type)) ? row.trade_date : quarterlyContractDateForRow(row));   // MCL: the crude file is keyed by the row's trade_date (the Wednesday session, design 9.9)
  // 2026-12-14 (the user's go, decision sim1_rearm_hold_keep_and_mismatch_halt_20261214 part 2): no new MNQ / MES entry while the bars are FRESH and on a different
  // contract than this order (stops and targets would be priced off the wrong contract, 255-293 points in December 2026). Stale bars are the feed gate's job, not this one.
  if (['MNQ', 'MES'].includes(rootOfSetupType(row.setup_type))) {   // allowlist (2026-12-14): the bar-contract gate reads NQ / ES bars, so only an NQ-family order is judged on it
    const cg = await entryContractGateFn(contract.orderSymbol);
    if (cg.blocked) {
      console.log(`[sierraChart.orderSweep] setup_id=${row.id} (${row.setup_type}): entry blocked -- ${cg.reason}`);
      await recordEntrySkip(row, cg.reason);
      return;
    }
  }
  const gate = await checkEntryGatesFn(side, contract.orderSymbol);
  if (gate.blocked) {
    console.log(`[sierraChart.orderSweep] setup_id=${row.id} (${row.setup_type}): entry blocked -- ${gate.reason}.`);
    await recordEntrySkip(row, gate.reason);
    return;
  }
  if (row.entry_zone_low == null) {
    console.error(`[sierraChart.orderSweep] setup_id=${row.id}: no entry_zone_low, cannot place LIMIT entry -- skipping.`);
    await recordEntrySkip(row, 'no entry_zone_low');
    return;
  }

  // Promote SHADOW -> ACTIVE only after every hard gate has passed, so a blocked shadow stays SHADOW.
  if (isPromotedShadow) {
    const prom = await convertShadowToActiveFn(row, { skipReason: switchDecision?.detail || 'ON' });
    if (!prom.promoted) return;
  }

  // STACK ONTO WINNERS (2026-12-17, register row 651, stackOntoWinners.js): an opted-in MNQ seat ADDING to open same-side positions gets its tight stop here (never looser,
  // row.stop_level updated in place so the bracket path sees it too) and its decision recorded in active_setups.stack_entry. Inert while STACK_ONTO_WINNERS.enabled is false.
  const stk = await stackStopFn(row);
  if (stk && stk.block) {   // the order-time re-check refused a stack the seat had approved (review 12-17): SHADOW twin, never the wide-stop add
    if (!isPromotedShadow) await convertGuardSkipFn(row, { suppressionReason: 'GUARD_STACK_RECHECK', skipReason: `stack onto winners re-check: ${stk.reason}` });
    else await recordEntrySkip(row, `stack onto winners re-check: ${stk.reason}`);
    return;
  }
  const sizing = await resolveEntryQuantity(row.setup_type);
  const entryQty = sizing.qty;
  const useBracket = process.env.SIERRA_USE_OCO_BRACKET === 'true' && Number.isFinite(Number(row.stop_level)) && Number.isFinite(Number(row.t1_level));
  let result;
  if (useBracket) {
    result = await placeBracketEntryOrder(dtcClient, {
      setupId: row.id,
      entryPrice: Number(row.entry_zone_low),
      stopPrice: Number(row.stop_level),
      targetPrice: Number(row.t1_level),
      symbol: contract.orderSymbol,
      exchange: '',
      side,
      quantity: entryQty,
      tradeAccount,
      environmentService: dtcClient.lastKnownService ?? null,
    });
    if (result) console.log(`[sierraChart.orderSweep] placed BRACKET ENTRY (qty=${entryQty}, ${sizing.reason}) for setup_id=${row.id} (${row.setup_type}): ${JSON.stringify(result)}`);
  } else {
    const marketEntry = wantsMarketEntry(row);
    let guardHealth;   // undefined = the guard did not run; null = it ran but could not read :8906/health
    if (marketEntry && guardApplies(row.setup_type)) {
      const g = await evaluateEntryDriftGuardFn(row, direction);
      if (g.action === 'SKIP') { await applyDriftSkip(row, g); return; }
      if (g && 'health' in g) guardHealth = g.health;
    }
    let effectiveMarketEntry = marketEntry;
    let effectiveEntryPrice = Number(row.entry_zone_low);
    let collaredMarketEntry = false;
    let freeFormText = `${row.setup_type} #${row.id} ${String(row.fired_at || '').slice(11, 19)}`;
    let collarInfo = null;
    if (marketEntry && collarEnabled && !isCollarExempt(row.setup_type)) {
      // J133: reuse the drift guard's own :8906/health read (one fetch, one tick for both; a hung health endpoint costs <=1.5 s, not 3 s).
      const health = guardHealth !== undefined ? guardHealth : await fetchLastTradeFn().catch(() => null);
      const nowMs = typeof collarNowMs === 'function' ? collarNowMs() : Number(collarNowMs);
      const collar = computeMarketEntryCollar({ health, firedAt: row.fired_at, side, nowMs, collarTicks });
      if (collar.useCollar) {
        effectiveMarketEntry = false;
        effectiveEntryPrice = collar.limitPrice;
        collaredMarketEntry = true;
        collarInfo = collar;
        freeFormText = `COLLAR ${freeFormText}`;
      } else {
        console.log(`[sierraChart.orderSweep] setup_id=${row.id} (${row.setup_type}): market-entry collar fallback to MARKET -- ${collar.why}`);
      }
    }
    result = await placeEntryOrder(dtcClient, {
      setupId: row.id,
      entryPrice: effectiveEntryPrice,
      marketEntry: effectiveMarketEntry,
      collaredMarketEntry,
      freeFormText,
      symbol: contract.orderSymbol,
      exchange: '', // exchange is embedded in the symbol string -- see contractSymbol.js's doc comment
      side,
      quantity: entryQty, // 1 by default; Sim1 prop-mirror cushion scaling (1->2 @ +$1,200, drop < +$900) via propCushionSizing.js
      tradeAccount,
      environmentService: dtcClient.lastKnownService ?? null,
    });
    if (result) {
      if (collaredMarketEntry) {
        console.log(`[sierraChart.orderSweep] placed COLLARED LIMIT ENTRY (qty=${entryQty}, ${sizing.reason}) for setup_id=${row.id} (${row.setup_type}): last=${collarInfo.lastPrice} limit=${effectiveEntryPrice} (${side} ${collarInfo.ticks}t): ${JSON.stringify(result)}`);
      } else {
        console.log(`[sierraChart.orderSweep] placed ${effectiveMarketEntry ? 'MARKET' : 'LIMIT'} ENTRY (qty=${entryQty}, ${sizing.reason}) for setup_id=${row.id} (${row.setup_type}): ${JSON.stringify(result)}`);
      }
    }
  }
}

export async function sweepEntries(dtcClient, opts = {}) {
  const {
    isOrderEligibleFn = isOrderEligible,
    evaluateDailyLossLimitFn = evaluateDailyLossLimit,
    eventBlackoutNowFn = eventBlackoutNow,
    recordWouldBlockFn = recordWouldBlock,
    entryFeedGateFn = () => entryFeedGate(),
    checkEntryGatesFn = checkEntryGates,
    entryContractGateFn = entryContractGate,
    stackStopFn = applyStackTightStop,
    evaluateEntryDriftGuardFn = evaluateEntryDriftGuard,
    fetchLastTradeFn = fetchLastTrade,
    collarEnabled = isMarketEntryCollarEnabled(),
    collarTicks = MARKET_ENTRY_COLLAR_TICKS,
    collarNowMs = () => Date.now(),
    convertGuardSkipFn = convertGuardSkipToShadow,
    convertShadowToActiveFn = convertShadowToActive,
    evaluateSwitchFn = evaluateSwitchDecision,
    loadSwitchStateFn = loadSwitchState,
    passesSwitchHardGatesFn = passesSwitchHardSafetyGates,
    now = new Date(),
  } = opts;
  const rows = await query(`
    SELECT id, setup_type, entry_zone_low, entry_zone_high, stop_level, t1_level, trade_date, is_rth,
           origin_status, status, suppression_reason, is_cluster_primary, resolution, resolution_method,
           price_at_detection, resolved_at, fired_at::text as fired_at, expires_at::text as expires_at,
           EXTRACT(EPOCH FROM (($2::timestamptz AT TIME ZONE 'America/New_York') - fired_at))::float AS entry_age_sec   -- age against the sweep's own clock (injected in tests)
    FROM active_setups
    WHERE origin_status = 'ACTIVE' AND status = 'ACTIVE'
      AND fired_at > NOW() - make_interval(mins => $1)
      AND NOT EXISTS (SELECT 1 FROM order_placements WHERE setup_id = active_setups.id AND purpose = 'ENTRY')
  `, [ENTRY_LOOKBACK_MINUTES, now.toISOString()]);
  const switchActive = isSim1SwitchActive();
  const shadowRows = switchActive ? await query(`
    SELECT a.id, a.setup_type, a.entry_zone_low, a.entry_zone_high, a.stop_level, a.t1_level,
           a.trade_date, a.is_rth, a.fired_at::text AS fired_at, a.expires_at::text AS expires_at,
           a.origin_status, a.status, a.suppression_reason, a.is_cluster_primary,
           a.resolution, a.resolution_method, a.price_at_detection, a.resolved_at,
           (SELECT gc.gate_reason FROM gated_candidates gc
            WHERE gc.gate_name = 'SHADOW_CAUSE'
              AND gc.setup_type = a.setup_type
              AND gc.gate_reason LIKE 'setup_id=' || a.id || ' %'
            ORDER BY gc.evaluated_at DESC, gc.id DESC LIMIT 1) AS shadow_cause
    FROM active_setups a
    WHERE a.origin_status = 'SHADOW'
      AND a.resolved_at IS NULL
      AND (a.expires_at IS NULL OR a.expires_at > (NOW() AT TIME ZONE 'America/New_York'))
      AND COALESCE(a.is_cluster_primary, true) = true
      AND COALESCE(a.resolution_method, '') <> 'BACKFILL'
      AND a.fired_at > NOW() - make_interval(secs => $1)
      AND (a.suppression_reason IS NULL OR a.suppression_reason NOT LIKE 'GUARD\\_%')
      AND NOT EXISTS (SELECT 1 FROM order_placements o WHERE o.setup_id = a.id AND o.purpose = 'ENTRY')
    ORDER BY a.fired_at ASC, a.id ASC
  `, [SHADOW_PROMOTE_LOOKBACK_SECONDS]) : { rows: [] };
  // Visibility for a live row that is simply too OLD to enter (2026-10-18)
  const tooOld = await query(`
    SELECT id, setup_type, ROUND(EXTRACT(EPOCH FROM (created_at - fired_at)) / 60)::int AS inserted_late_min
    FROM active_setups
    WHERE origin_status = 'ACTIVE'
      AND fired_at <= NOW() - make_interval(mins => $1) AND fired_at > NOW() - interval '60 minutes'
      AND NOT EXISTS (SELECT 1 FROM order_placements WHERE setup_id = active_setups.id AND purpose = 'ENTRY')
  `, [ENTRY_LOOKBACK_MINUTES]);
  for (const r of tooOld.rows) {
    const has = await query(`SELECT 1 FROM gated_candidates WHERE gate_name = 'SIERRA_ENTRY_SKIP' AND setup_type = $1 AND gate_reason LIKE $2 LIMIT 1`,
      [r.setup_type, `setup_id=${r.id} %`]);
    if (has.rows.length) continue;
    await recordEntrySkip(r, `signal older than the ${ENTRY_LOOKBACK_MINUTES}-minute entry window (row was written ${r.inserted_late_min} min after its signal time, e.g. a restart or a bar delay) -- not entered`);
  }
  const allCandidates = [...rows.rows, ...shadowRows.rows];
  // G0 entry freshness gate (2026-11-02, DeepSeek-reviewed): read once per sweep across both ACTIVE and promotable SHADOW rows.
  const feed = allCandidates.some((r) => wantsMarketEntry(r)) ? await entryFeedGateFn() : null;

  let switchState = null;
  const closedTradesByUnitSession = new Map();
  const hasNonExempt = switchActive && allCandidates.some((r) => !isSim1SwitchExempt(r.setup_type));
  if (hasNonExempt) {
    switchState = loadSwitchStateFn({ now });
  }

  const earlyBlock = isEarlyCloseEntryBlocked(now);
  if (earlyBlock.blocked) {
    for (const row of rows.rows) {
      await recordEntrySkip(row, earlyBlock.reason);
    }
    return;
  }

  for (const row of rows.rows) {
    try {
      // Gap seat (2026-12-14 review): its edge sits in the first minutes after 09:30, so no retry past GAP_REVERSAL_ENTRY_MAX_AGE_SEC (the generic window is ENTRY_LOOKBACK_MINUTES).
      // The row stays ACTIVE with no entry and the 10:00 clock exit closes it, the same as any other refused entry; the skip is recorded once (ENTRY_SKIP_SQL dedupes).
      if (isGapReversalType(row.setup_type) && row.entry_age_sec != null && Number(row.entry_age_sec) > GAP_REVERSAL_ENTRY_MAX_AGE_SEC) {
        await recordEntrySkip(row, `gap-seat entry older than ${GAP_REVERSAL_ENTRY_MAX_AGE_SEC} s (${Math.round(Number(row.entry_age_sec))} s after its 09:30 signal) -- not entered late`);
        continue;
      }
      // Gold auction seat (2026-12-14, design section 4): the edge IS the five minutes 10:25-10:30 London, so a late fill is not taken: no retry past GOLD_AUCTION_ENTRY_MAX_AGE_SEC.
      if (isGoldAuctionType(row.setup_type) && row.entry_age_sec != null && Number(row.entry_age_sec) > GOLD_AUCTION_ENTRY_MAX_AGE_SEC) {
        await recordEntrySkip(row, `gold-auction entry older than ${GOLD_AUCTION_ENTRY_MAX_AGE_SEC} s (${Math.round(Number(row.entry_age_sec))} s after its 10:25 London signal) -- not entered late`);
        continue;
      }
      // Crude API seat (2026-12-14, design 9.5): the generic lookback is not used; an entry more than CRUDE_API_ENTRY_MAX_AGE_SEC (300 s) after its 18:05:00 signal is not taken (the hold is 16 hours, so minutes do not matter, hours do).
      if (isCrudeApiType(row.setup_type) && row.entry_age_sec != null && Number(row.entry_age_sec) > CRUDE_API_ENTRY_MAX_AGE_SEC) {
        await recordEntrySkip(row, `crude-api entry older than ${CRUDE_API_ENTRY_MAX_AGE_SEC} s (${Math.round(Number(row.entry_age_sec))} s after its 18:05 signal) -- not entered late`);
        continue;
      }
      // Payrolls-morning seat (2026-12-15, register row 593): the tested entry is the open of the 08:35 bar, so no retry past PAYROLLS_AM_ENTRY_MAX_AGE_SEC after its 08:35:00 signal.
      if (isPayrollsAmType(row.setup_type) && row.entry_age_sec != null && Number(row.entry_age_sec) > PAYROLLS_AM_ENTRY_MAX_AGE_SEC) {
        await recordEntrySkip(row, `payrolls-am entry older than ${PAYROLLS_AM_ENTRY_MAX_AGE_SEC} s (${Math.round(Number(row.entry_age_sec))} s after its 08:35 signal) -- not entered late`);
        continue;
      }
      // Retail-sales eve seat (2026-12-15, register row 598): the tested entry is the open of the 09:30 bar, so no retry past RETAIL_EVE_ENTRY_MAX_AGE_SEC after its 09:30:00 signal.
      if (isRetailEveType(row.setup_type) && row.entry_age_sec != null && Number(row.entry_age_sec) > RETAIL_EVE_ENTRY_MAX_AGE_SEC) {
        await recordEntrySkip(row, `retail-eve entry older than ${RETAIL_EVE_ENTRY_MAX_AGE_SEC} s (${Math.round(Number(row.entry_age_sec))} s after its 09:30 signal) -- not entered late`);
        continue;
      }
      let switchDecision = null;
      // 2026-12-05 Sim1 trade roster: a switch-exempt type OFF the roster goes through the decision too (it returns the roster refusal at once), so its live row becomes a SHADOW row.
      if (switchActive && (!isSim1SwitchExempt(row.setup_type) || isSim1RosterLogOnly(row.setup_type))) {
        switchDecision = await evaluateSwitchFn(row, { switchState, closedTradesByUnitSession, now });
        if (!switchDecision.allow) {
          await recordSwitchGateDecision(row, `CLOSE_${switchDecision.suppressionReason}`, `${switchDecision.decision}: ${switchDecision.detail}`);
          await convertGuardSkipFn(row, {
            suppressionReason: switchDecision.suppressionReason,
            skipReason: switchDecision.detail,
          });
          continue;
        }
        await recordSwitchGateDecision(row, 'ALLOW_ACTIVE', switchDecision.detail);
      }
      await processEntryCandidate(dtcClient, row, {
        isPromotedShadow: false,
        feed,
        isOrderEligibleFn,
        evaluateDailyLossLimitFn,
        eventBlackoutNowFn,
        recordWouldBlockFn,
        checkEntryGatesFn,
        entryContractGateFn,
        stackStopFn,
        evaluateEntryDriftGuardFn,
        fetchLastTradeFn,
        collarEnabled,
        collarTicks,
        collarNowMs,
        convertGuardSkipFn,
        convertShadowToActiveFn,
        switchDecision,
      });
    } catch (err) {
      console.error(`[sierraChart.orderSweep] entry placement threw for setup_id=${row.id} (${row.setup_type}):`, err);
    }
  }

  for (const row of shadowRows.rows) {
    try {
      if (isSim1SwitchExempt(row.setup_type)) continue;
      if (!isPromotableShadowRow(row)) continue;
      const hard = await passesSwitchHardGatesFn(row, { now, checkLiveRiskGates: true });
      if (!hard.passed) {
        await recordSwitchGateDecision(row, 'SKIP_HARD_GATE', hard.reason);
        continue;
      }
      const switchDecision = await evaluateSwitchFn(row, { switchState, closedTradesByUnitSession, now });
      if (!switchDecision.allow) {
        await recordSwitchGateDecision(row, `BLOCK_SHADOW_${switchDecision.suppressionReason}`, `${switchDecision.decision}: ${switchDecision.detail}`);
        continue;
      }
      await processEntryCandidate(dtcClient, row, {
        isPromotedShadow: true,
        feed,
        isOrderEligibleFn,
        evaluateDailyLossLimitFn,
        eventBlackoutNowFn,
        recordWouldBlockFn,
        checkEntryGatesFn,
        entryContractGateFn,
        stackStopFn,
        evaluateEntryDriftGuardFn,
        fetchLastTradeFn,
        collarEnabled,
        collarTicks,
        collarNowMs,
        convertGuardSkipFn,
        convertShadowToActiveFn,
        switchDecision,
      });
    } catch (err) {
      console.error(`[sierraChart.orderSweep] shadow promotion/entry threw for setup_id=${row.id} (${row.setup_type}):`, err);
    }
  }
}

/**
 * Cancel-then-resubmit-MARKET escalation for an ENTRY LIMIT order that's been resting
 * OPEN past ENTRY_FILL_TIMEOUT_SECONDS. See that constant's own header comment and
 * placeMarketEscalationEntryOrder()'s header (reconciliation.js) for the full incident
 * and design rationale. Two independent, idempotent steps -- never assumes a cancel
 * succeeded just because it was requested; only a real ORDER_UPDATE (handleOrderUpdate(),
 * whose terminal-state lattice already protects FILLED as absorbing even if a fill races
 * a cancel request) ever sets status='CANCELED', and only then does step 2 resubmit.
 */
export async function escalateUnfilledEntriesToMarket(dtcClient, opts = {}) {
  if (isEarlyCloseEntryBlocked(opts.now || new Date()).blocked) return;
  // Step 1: cancel the ORIGINAL LIMIT entry (client_order_id has no trailing 'M' -- an
  // already-escalated resubmit's id always ends in 'M', entryClientOrderId()'s never does
  // since setupId is always numeric, so this LIKE pattern cleanly separates the two without
  // an extra join/flag column) once it's been resting OPEN longer than the timeout. Scoped
  // to setups still status='ACTIVE' -- if the setup already resolved/invalidated via some
  // other path first, this escalation leaves its entry alone; that's a different cleanup
  // this function doesn't own.
  const staleQ = await query(`
    SELECT e.id, e.setup_id, e.server_order_id, e.client_order_id, e.side, e.price1::float as price1
    FROM order_placements e
    JOIN active_setups a ON a.id = e.setup_id
    WHERE e.purpose = 'ENTRY' AND e.status = 'OPEN'
      AND e.client_order_id NOT LIKE '%M'
      AND e.submitted_at < NOW() - make_interval(secs => $1)
      AND a.status = 'ACTIVE'
      AND a.setup_type NOT LIKE '${NO_ESCALATION_LIKE}'
  `, [ENTRY_FILL_TIMEOUT_SECONDS]);
  // Fetched once per poll (not once per stale row) -- every candidate this poll is judged
  // against the same current price, matching every other "one fetch, filter in JS" pattern
  // already used elsewhere in this codebase's poll loops.
  const currentPrice = staleQ.rows.length ? await getCurrentPrice('NQ', 'orderSweep.escalateUnfilledEntriesToMarket') : null;
  for (const row of staleQ.rows) {
    if (!row.server_order_id) continue; // no ORDER_UPDATE has assigned one yet -- cancelOrder() can't target it by ClientOrderID alone; retried next poll once one arrives
    // FAILS CLOSED (DeepSeek review finding, 2026-10-13): a missing/stale price feed must
    // skip escalation, never proceed without a real distance measurement -- the original
    // version here fired on `currentPrice != null` (fail OPEN), meaning a data gap would
    // have escalated blindly, exactly the "blind market-chase" the distance guard exists to
    // prevent. No price to check against is treated the same as "too far to chase."
    if (currentPrice == null || !Number.isFinite(row.price1)) {
      console.log(`[sierraChart.orderSweep] escalation: setup_id=${row.setup_id} skipped -- no current price available to check the chase-distance guard against (failing closed, not escalating blind).`);
      continue;
    }
    // BUY limit stuck unfilled means price moved UP away from it (a fill would have
    // already happened on the way down through price1); SELL limit stuck unfilled means
    // price moved DOWN away from it. Either way, chaseDistance is "how much worse a price
    // a market fill would get right now compared to the original limit" -- always computed
    // as a positive number when price has moved the unfavorable-to-chase direction, never
    // signed/negative (a limit that's favorably placed relative to current price would
    // already have filled, so that case shouldn't persist here).
    const chaseDistance = row.side === 'BUY' ? (currentPrice - row.price1) : (row.price1 - currentPrice);
    if (chaseDistance > MAX_CHASE_DISTANCE_POINTS) {
      console.log(`[sierraChart.orderSweep] escalation: setup_id=${row.setup_id} price has moved ${chaseDistance.toFixed(2)}pts away from the original LIMIT (${row.price1}, current ${currentPrice}) -- too far to chase (cap ${MAX_CHASE_DISTANCE_POINTS}pts), leaving it resting.`);
      continue;
    }
    try {
      dtcClient.cancelOrder({ serverOrderId: row.server_order_id, clientOrderId: row.client_order_id });
      // Optimistic local mark, matching the real DTC PENDING_CANCEL status code (6) rather
      // than an invented value, so the next poll doesn't re-request the same cancel. The
      // REAL confirmation still only ever comes from handleOrderUpdate()'s own terminal-
      // state lattice -- this write can never itself mark something CANCELED.
      await query(`UPDATE order_placements SET status='PENDING_CANCEL', last_update_at=NOW() WHERE id=$1 AND status='OPEN'`, [row.id]);
      console.log(`[sierraChart.orderSweep] escalation: canceling unfilled LIMIT entry for setup_id=${row.setup_id} after ${ENTRY_FILL_TIMEOUT_SECONDS}s -- will resubmit MARKET once confirmed.`);
    } catch (err) {
      console.error(`[sierraChart.orderSweep] escalation cancel failed for setup_id=${row.setup_id}:`, err.message);
    }
  }

  // Step 2: once the cancel is REAL-CONFIRMED (status='CANCELED', set only by
  // handleOrderUpdate() from an actual broker ORDER_UPDATE), resubmit as MARKET.
  // placeMarketEscalationEntryOrder() REUSES this exact row in place (UPDATE, not INSERT --
  // see that function's own header, DeepSeek CRITICAL finding) rather than creating a
  // second ENTRY row, so idempotency here is naturally just "status still says CANCELED" --
  // the instant a resubmit succeeds the row's own status moves on (PENDING_SUBMIT/
  // SUBMITTED/...), and it stops matching this WHERE clause on the next poll. No separate
  // "does an escalated row already exist" check is needed (or possible) now that there's
  // only ever one row per setup_id. Reuses the row's own recorded symbol/exchange/side/
  // quantity/trade_account/environment_service directly (not re-derived from active_setups
  // a second time) -- these were already correctly decided once, at the original
  // submission.
  const readyQ = await query(`
    SELECT e.id, e.setup_id, e.symbol, e.exchange, e.side, e.quantity, e.trade_account, e.environment_service
    FROM order_placements e
    JOIN active_setups a ON a.id = e.setup_id
    WHERE e.purpose = 'ENTRY' AND e.status = 'CANCELED' AND e.client_order_id NOT LIKE '%M'
      AND a.status = 'ACTIVE'
      AND a.setup_type NOT LIKE '${NO_ESCALATION_LIKE}'
  `);
  for (const row of readyQ.rows) {
    try {
      const result = await placeMarketEscalationEntryOrder(dtcClient, {
        orderId: row.id,
        setupId: row.setup_id,
        symbol: row.symbol,
        exchange: row.exchange,
        side: row.side,
        quantity: row.quantity,
        tradeAccount: row.trade_account,
        environmentService: row.environment_service,
      });
      if (result) console.log(`[sierraChart.orderSweep] escalation: placed MARKET entry for setup_id=${row.setup_id}: ${JSON.stringify(result)}`);
    } catch (err) {
      console.error(`[sierraChart.orderSweep] escalation market resubmit failed for setup_id=${row.setup_id}:`, err.message);
    }
  }
}

export async function sweepExits(dtcClient) {
  // Reuse the entry's own recorded symbol/exchange/trade_account/environment_service
  // (FIXED 2026-10-13, DeepSeek code review of the same-day stacking build, Q2): this
  // used to hardcode `tradeAccount: dtcClient.tradeAccount` (the RTH account) and re-derive
  // `symbol` from `row.trade_date` instead, regardless of which account/symbol the entry
  // actually filled on -- selectTradeAccount() routes RTH vs Globex entries to two
  // different accounts specifically so the two sessions keep separate P&L, so a Globex-
  // originated setup's exit was being submitted to the WRONG account entirely. This
  // predates today's stacking build (it was always wrong, just rarely consequential under
  // the old 0-or-1-position-ever singleton, where a Globex-only open position was the
  // uncommon case) -- stacking makes RTH+Globex coexistence routine, turning a latent bug
  // into a live one. Matches placeMarketEscalationEntryOrder()'s own existing precedent
  // (its own header comment: "these were already correctly decided once, at the original
  // submission" -- reuse, don't re-derive).
  const rows = await query(`
    SELECT a.id, a.setup_type, a.resolution_method, e.symbol, e.exchange, e.trade_account, e.environment_service
    FROM active_setups a
    JOIN order_placements e ON e.setup_id = a.id AND e.purpose = 'ENTRY'
    WHERE a.origin_status = 'ACTIVE'
      AND (
        a.status IN ('RESOLVED','EXPIRED')
        OR (a.status = 'ACTIVE' AND (a.setup_type LIKE 'VOL\\_CONTROL\\_CLOSE\\_MES\\_%' OR a.setup_type LIKE 'OOB\\_ORB\\_MES\\_%' OR a.setup_type LIKE 'GOLD\\_MONTH\\_%' OR a.setup_type LIKE 'GOLD\\_AUCTION\\_%' OR a.setup_type LIKE 'CRUDE\\_API\\_%' OR a.setup_type LIKE 'EXPIRY\\_WEEK\\_AM\\_%' OR a.setup_type LIKE 'EXPIRY\\_FRIDAY\\_%' OR a.setup_type LIKE 'NOISE\\_BAND\\_%' OR a.setup_type LIKE 'GAP\\_REVERSAL\\_%' OR a.setup_type LIKE 'PAYROLLS\\_AM\\_%' OR a.setup_type LIKE 'RETAIL\\_EVE\\_%') AND a.expires_at IS NOT NULL AND a.expires_at <= (NOW() AT TIME ZONE 'America/New_York'))
      )
      -- A FILLED entry whose position slot is already released (position_open=FALSE) has nothing left to
      -- exit: it was closed, retired, or cleared by a baseline reset. Without this, setup 135660 was
      -- re-checked against the broker every 15s forever (a flat broker sends no position message, so the
      -- guard could never conclude) -- 2026-10-18.
      AND NOT (e.status = 'FILLED' AND e.position_open = FALSE)
      -- Same for an entry that was canceled/rejected with zero fill: no position ever existed (32 old rows
      -- were logging "nothing left to cancel" every poll).
      AND NOT (e.status IN ('CANCELED','REJECTED') AND COALESCE(e.filled_quantity, 0) = 0)
      AND NOT EXISTS (
        SELECT 1 FROM order_placements x
        WHERE x.setup_id = a.id AND x.purpose = 'EXIT'
          AND (x.status IN ('PENDING_SUBMIT','SUBMITTED','ORDER_SENT','PENDING_OPEN','OPEN','PARTIALLY_FILLED','PENDING_CANCEL','PENDING_CANCEL_REPLACE','FILLED')
               OR x.client_order_id LIKE 'RETIRED-%')
      )
  `);
  for (const row of rows.rows) {
    try {
      const ignorePendingStopMove = isEarlyCloseFlattenEnabled()
        && (row.resolution_method === 'EARLY_CLOSE_FLAT' || row.resolution_method === 'EARLY_CLOSE_UNFILLED');
      const result = await placeExitOrder(dtcClient, {
        setupId: row.id,
        symbol: row.symbol,
        exchange: row.exchange,
        tradeAccount: row.trade_account,
        environmentService: row.environment_service,
        ignorePendingStopMove,
      });
      // FLATTENED/CANCELED_UNFILLED_ENTRY/ALREADY_EXITING/NOTHING_TO_DO are all
      // legitimate outcomes -- only a thrown error is worth logging loudly here.
      console.log(`[sierraChart.orderSweep] exit resolution for setup_id=${row.id} (${row.setup_type}): ${JSON.stringify(result)}`);
    } catch (err) {
      console.error(`[sierraChart.orderSweep] exit placement threw for setup_id=${row.id} (${row.setup_type}) -- position may be REAL and UNMANAGED, investigate directly in Sierra Chart:`, err);
    }
  }
}
