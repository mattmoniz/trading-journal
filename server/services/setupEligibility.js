import { appendFileSync } from 'node:fs';
import { query } from '../db.js';
import { REAL_TRADE_FILTER } from '../../scripts/backtest_setup_status.mjs';
import { isAmtTellSimExempt, setupKind } from '../config/setupTypes.js';

// Stop/target calibration methods that carry NO per-type validated information -- a
// placeholder default, not a real computed optimum. Shared with scripts/update_optimal_stops.mjs
// (the writer) so this reader can never drift out of sync with what the writer actually stamps.
// 'stage1-bar-history-seed' added 2026-11-13 (user: 'fix these setups ... add a reasonable target'): a one-time POOLED long+short bar-history seed (2026-08-11) that was never
// calibrated per type on real trades; it froze FAILED_SWEEP_REVERSAL_LONG/SHORT at a 250-point target (reached by 3-4 percent of 184 real trades, above the best move ever seen)
// because the circuit breaker kept defending it. As a placeholder, the breaker accepts the first genuinely swept value (its documented rule), then normal guarding resumes.
export const PLACEHOLDER_STOP_METHODS = new Set(['volatility-scaled-default', 'p75mae-real-fallback', 'stage1-bar-history-seed']);
export function isPlaceholderStopMethod(method) {
  return PLACEHOLDER_STOP_METHODS.has(method);
}

// Found 2026-08-19 investigating promotion_pipeline_remaining_stuck_types: SETUP_STATUS is
// NOT one uniform trust tier (getCanonicalLiveStatus()'s own header below already warns
// about this generically -- this is where that warning gets teeth). These setup_types'
// ONLY writer is a bar-history BACKTEST SIMULATION script, never backtest_setup_status.mjs
// (the real-forward writer) -- confirmed live: WPP_FADE_SHORT_GAP_UP's latest SETUP_STATUS
// row (source=backtest_wpp_short_gap.mjs) says ACTIVE/N=30, while its real active_setups
// history is exactly 1 row, SHADOW-origin. A prior fix (conditional_variant_setup_status_
// daily_overwrite_race, 2026-08-10) taught backtest_setup_status.mjs's generic scanner to
// SKIP this signal_name entirely (skipGenericSetupStatus in CONDITIONAL_VARIANTS) -- so
// unlike an ordinary type, this is not "stale until the next real-forward run," it will
// NEVER organically get overwritten by real data; the dedicated bar-history script owns it
// permanently. Trusting its ACTIVE recommendation at face value would fire it live on zero
// real forward validation -- the exact regression minuteBarSignalDetector.js's own
// getLiveStatus() header documents being caught and reverted for MOMENTUM_60m_60m_TREND.
// MOMENTUM_60m_60m_TREND/_BALANCE_FADE are listed here too even though the TREND family
// already has its own hand-rolled real-N check in minuteBarSignalDetector.js (this list
// makes computeSuppressionSets()/getCanonicalLiveStatus() independently safe for them too,
// belt-and-suspenders -- harmless overlap, not a conflicting second mechanism, since both
// converge on the same real_n>=20 answer from the same active_setups data).
export const BACKTEST_DERIVED_SETUP_STATUS_TYPES = new Set([
  'WPP_FADE_SHORT_GAP_UP',   // scripts/backtest_wpp_short_gap.mjs
  'MOMENTUM_60m_60m_TREND',        // scripts/backtest_momentum60_daytype.mjs
  'MOMENTUM_60m_60m_BALANCE_FADE', // scripts/backtest_momentum60_daytype.mjs
]);

// Real (non-BACKFILL/UNKNOWN, non-mark-to-market) resolved N/EV for a setup_type, computed
// directly from active_setups -- NEVER from a SETUP_STATUS row, since that's exactly what's
// untrustworthy for BACKTEST_DERIVED_SETUP_STATUS_TYPES. Reuses REAL_TRADE_FILTER (the
// canonical real-trade predicate, scripts/backtest_setup_status.mjs) and the same
// resolution/actual_pnl gate minuteBarSignalDetector.js's own getLiveStatus() uses -- not
// reimplemented, matching this codebase's export-the-real-function rule.
async function getRealForwardStats(setupType) {
  const { rows } = await query(`
    SELECT COUNT(*) as n, AVG(actual_pnl)::float as ev
    FROM active_setups
    WHERE setup_type = $1 AND ${REAL_TRADE_FILTER}
      AND resolution IN ('TARGET_HIT','STOP_HIT','TIME_EXPIRED') AND actual_pnl IS NOT NULL
  `, [setupType]);
  return { n: +rows[0].n, ev: rows[0].ev != null ? +rows[0].ev : null };
}

// true = this type's SETUP_STATUS 'ACTIVE'/'PROMOTE' recommendation is trustworthy enough
// to fire live on. For an ordinary type this is always true (its SETUP_STATUS row already
// came from real-forward data by construction). For a BACKTEST_DERIVED_SETUP_STATUS_TYPES
// member, only true once real forward N>=20 with EV not below the standard -$5 floor --
// same bar backtest_setup_status.mjs applies everywhere else, just computed by hand because
// the normal writer will never run for these signal_names.
export async function hasRealForwardClearance(setupType) {
  if (!BACKTEST_DERIVED_SETUP_STATUS_TYPES.has(setupType)) return true;
  const { n, ev } = await getRealForwardStats(setupType);
  return n >= 20 && !(ev != null && ev < -5);
}

// Diagnostic only -- NOT auto-wired into any live gate. Reports whether a setup_type's
// current OPTIMAL_STOP is a placeholder (never genuinely swept) or a genuinely-swept value
// built on a severely day-clustered real sample. A first version of this file DID wire this
// generically into getCanonicalLiveStatus() below and was caught before shipping: 96 of the
// 101 currently ACTIVE/PROMOTE setup_types run on 'volatility-scaled-default' right now --
// that's this codebase's normal, accepted, real-N-still-growing state (see CLAUDE.md's own
// "CURRENT STATE... every live setup_type's STOP is sized from a population that has never
// been filtered for synthetic data" entry), not a defect. Auto-gating on it would have forced
// ~95% of the live roster to SHADOW. Separately, gating live ACTIVE/SUPPRESS on
// computeRigor()'s `clustered` bit specifically contradicts this codebase's own standing rule
// (CLAUDE.md "Rigor diagnostics are standing, not one-off": rigor diagnostics are
// informational and must NOT feed suppression decisions, with exactly one deliberate,
// separately-reviewed exception already made for SETUP_STATUS_DOW). Kept as an exported
// diagnostic because it's genuinely useful for exactly the kind of one-off, human-reviewed
// capital-exposure call CAPITAL_EXPOSURE_OVERRIDE below documents -- query it when deciding
// whether to add or remove an override entry, don't wire it to auto-decide.
export async function getStopCalibrationConfidence(signalName) {
  const { rows } = await query(`
    SELECT DISTINCT ON (signal_name) notes
    FROM performance_audit WHERE signal_type='OPTIMAL_STOP' AND signal_name=$1
    ORDER BY signal_name, run_date DESC
  `, [signalName]);
  const row = rows[0];
  if (!row || !row.notes) return { unvalidated: false, reason: null, method: null, clustered: null };
  let notes = {};
  try { notes = typeof row.notes === 'string' ? JSON.parse(row.notes) : row.notes; } catch (_) { return { unvalidated: false, reason: null, method: null, clustered: null }; }
  const method = notes.method ?? null;
  const clustered = notes.rigor?.clustered ?? null;
  if (isPlaceholderStopMethod(method)) {
    return { unvalidated: true, reason: 'STOP_NEVER_SWEPT', method, clustered };
  }
  if (clustered === true) {
    return { unvalidated: true, reason: 'STOP_DAY_CLUSTERED', method, clustered };
  }
  return { unvalidated: false, reason: null, method, clustered };
}

// LIVE_ROSTER gate (2026-10-21, user: live should be only the demonstrated-edge families). The roster is a
// data-derived row written daily by scripts/calibrate_live_roster.mjs (performance_audit signal_type='LIVE_ROSTER',
// signal_name='CURRENT'): types passing the demonstrated-edge rule plus their opposite-direction siblings. This is a NEGATIVE
// gate on the candidate pool layered on top of SETUP_STATUS/DOW/CAPITAL_EXPOSURE_OVERRIDE (live = on roster AND not suppressed
// by any of those). FAILS CLOSED (DeepSeek design review B): missing, stale or empty roster => every type is shadowed and
// /api/setups/live-flags raises a red banner; the fallback is an explicit human flip of `enabled`, never an automatic default.
// Force-SHADOW only: rows still insert and resolve, so forward data keeps accumulating on everything held back.
// Placed beside CAPITAL_EXPOSURE_OVERRIDE inside isLiveEligible/getCanonicalLiveStatus so SUPPRESS_ALL_DISABLED cannot bypass it.
// ROSTER_MAX_AGE_DAYS: the writer is a daily cron, so a roster older than 10 days means more than a week of missed runs.
export const LIVE_ROSTER_GATE = { enabled: true, addedDate: '2026-10-21' };
// SIM1 FORWARD TEST (prereg A30 of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md, user 2026-11-12 "Lets use those"): exempt from the LIVE_ROSTER gate ONLY,
// so they can send Sim1 orders while the roster is empty. SETUP_STATUS / DOW / CAPITAL_EXPOSURE_OVERRIDE / time-window overrides still apply. Read once at 60 resolved
// live rows per stream; remove the entry (back to SHADOW) if the read fails. Sim1 is a simulator account (no money): this is not an evaluation-account setting.
export const SIM_FORWARD_TEST = new Map([
  // 2026-12-17 ~15:55 ET, user ('remove them from the test'; level fades off entirely, 'I assume there is no value in those setups'): the 7 level-fade streams left this test
  // (IB_HIGH_FADE_SHORT, FLOOR_PIVOT / FLOOR_R1 / PD_SESSION_MID _FADE_SHORT_OVERNIGHT, CAM_S1_FADE_LONG, PD_LOW_FADE_SHORT, FLOOR_R3_FADE_SHORT). They now fall under the
  // fade log-only gate below (no Sim1 order). Their end-of-test read: docs/OPEN_THREADS.md 2026-12-17. A separate switch stopping fade rows altogether follows (built 12-17 evening).
  ['STOP_SWEEP_LONG', { addedDate: '2026-11-12', prereg: 'A30', readAt: 60 }],
  ['STOP_SWEEP_SHORT', { addedDate: '2026-11-12', prereg: 'A30', readAt: 60 }],
  // GLOBEX_VWAP_FADE_SHORT (A30b) left 2026-12-06: its one read at 60 filled entries said BACK TO SHADOW (look 1011, reports/sim_forward_reads/GLOBEX_VWAP_FADE_SHORT.json; the user's go of
  // 2026-12-05 for exactly this case). It now falls under the fade log-only gate below like every other fade: rows are still written and still resolve, no order is sent.
  ['MAJOR_PIVOT_DEFENDED_BREAK_SHORT', { addedDate: '2026-11-13', prereg: 'A30c', readAt: 30 , sim1: false}],   // user go 2026-11-13 'make major pivot short live'
  ['OPEN_DRIVE_LONG', { addedDate: '2026-11-13', prereg: 'A30d', readAt: 60 }],   // user 2026-11-13 'Liven the ones with good pnl' (roster base rule passed, held back only by Holm)
  ['VALUE_AREA_RESPONSIVE_SHORT', { addedDate: '2026-11-13', prereg: 'A30d', readAt: 60 , sim1: false}],   // user 2026-11-13 'Liven the ones with good pnl' (roster base rule passed, held back only by Holm)
]);
// Roster-exempt ONLY on a simulated profile (2026-11-15, outside review): same DTC_AUTO_REARM_SAFE opt-in the tell / vacuum exemption uses (setupTypes.js isAmtTellSimExempt), so switching the
// account to an evaluator or live profile drops all 12 types back behind the roster instead of letting unvalidated setups send real-money orders.
// MARKET-MECHANICS SIM1 EXEMPTION (user 2026-11-18 ~13:10 ET: "Sure go for it" -> market-mechanics setups place Sim1 orders now, ahead of the promotion ladder;
// level fades / structure stay shadow). Roster-gate exemption ONLY (SETUP_STATUS / DOW / CAPITAL_EXPOSURE_OVERRIDE / time windows / cooldown / dedup still apply),
// simulated profile only (DTC_AUTO_REARM_SAFE). Kill switch: enabled:false. Deliberately NOT folded into isSimForwardTest (that also changes expiry handling).
export const MARKET_MECHANICS_SIM1 = { enabled: true, addedDate: '2026-11-18' };
// Narrowed 2026-11-22 (user go "Yes be prudent", after Hydrogen J10/J11 + Claude validation, decision sim1_mm_exemption_narrow_20261122):
// these prefixes lose the market-mechanics Sim1 exemption and fall back to the roster gate (empty roster -> they keep logging as SHADOW).
export const MARKET_MECHANICS_SIM1_EXCLUDED = new Map([
  ['BRACKET_BREAKOUT_', { reason: 'negative on fire_sim AND recorded P&L (claim mm_family_robustness_20261122: sim -$9.7/trade, CI80 below 0; recorded -$11.7); its open positions also block opposite-direction stop sweep / open drive entries (reconciliation.js checkEntryGates)', addedDate: '2026-11-22', revisitWhen: 'a pre-registered variant of the setup shows a positive forward shadow record' }],
]);
// FADE LOG-ONLY ON SIM1 (2026-12-05, user "Push ahead" on register row 316's combined replay; ten-year results rows 308 / 310 / 317: fading a level showed no edge in 37 of 37 cells).
// Every `_FADE` setup outside the registered Sim1 forward test stops sending Sim1 orders and keeps logging: rows still insert and resolve (cv-125 / cv-127), a native ACTIVE row is turned
// into a SHADOW row with suppression_reason GUARD_FADE_LOG_ONLY, a SHADOW row is never promoted. Order-path only and Sim1-switch only (sim1SwitchGate.isPromotableShadowRow /
// passesSwitchHardSafetyGates / evaluateSwitchDecision, orderEligibility.isOrderEligible); the B0 card follows through scripts/fire_sim/export_sim1_refusals.mjs (SIM1_REFUSED).
// SIM_FORWARD_TEST types keep their own frozen rules (the same exemption the replay used). Kill switch: enabled:false. Register: docs/TRADE_PREVENTION_REGISTER.md section B.
export const SIM1_FADE_LOG_ONLY = { enabled: true, addedDate: '2026-12-05', reason: 'GUARD_FADE_LOG_ONLY' };
export const isSim1FadeLogOnly = (t) => SIM1_FADE_LOG_ONLY.enabled === true && typeof t === 'string' && t.includes('_FADE') && !SIM_FORWARD_TEST.has(t);
// LEVEL FADE ROWS OFF (2026-12-17, user: 'turn off the level fade trades from firing in shadow. I just want to track the levels alone and use them as reference for setups when applicable').
// Every `_FADE` setup type (RTH + Globex: *_FADE_LONG/SHORT, *_OVERNIGHT, *_TRAIL, *_GAP_UP/DOWN, GLOBEX/RTH_VWAP_FADE, ZONE_EDGE_FADE; NO exemption, the SIM_FORWARD_TEST fades included)
// writes NO active_setups row at all, neither ACTIVE nor SHADOW, at every detection insert site that can carry one (acd.js: detectGlobexSetup, RTH cluster-sibling credit, suppressed audit,
// early-touch backfill, main active slot; shadowPersister.js). Logged once per process per trade_date + type to gated_candidates (gate LEVEL_FADE_ROWS_OFF). The levels themselves
// (level_prices, developing_value_log, keepLevels confluence / approach events, the Globex confluence count) are untouched. A fade that wins the RTH active slot still holds it for that
// poll (no row, no setup served), so no other type's decision changes. Kill switch: enabled:false (rows resume after a restart). Register: docs/TRADE_PREVENTION_REGISTER.md.
export const LEVEL_FADE_ROWS_OFF = { enabled: true, addedDate: '2026-12-17', reason: 'LEVEL_FADE_ROWS_OFF' };
export const isLevelFadeRowOff = (t) => LEVEL_FADE_ROWS_OFF.enabled === true && typeof t === 'string' && t.includes('_FADE');
// SIM1 TRADE ROSTER (2026-12-05, user: "lets switch sim1 away from b0 only to these sets up and review them weekly"; design + prereg docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md,
// register row 319). Sim1 trades ONLY the types in this map. Every other type is log-only there: its row is still written and still resolves (cv-125 / cv-127), no order is sent.
// The main model (B0) keeps running on paper as the yardstick. One predicate, read by every check: row creation (isSimForwardTest / isMarketMechanicsSimExempt below: an off-roster
// type falls back to the LIVE_ROSTER gate and is written SHADOW), odteOrbOrders.decideEntry, sim1SwitchGate (isPromotableShadowRow / passesSwitchHardSafetyGates /
// evaluateSwitchDecision), orderSweep.sweepEntries and orderEligibility.isOrderEligible; the paper account follows through scripts/fire_sim/export_sim1_refusals.mjs (as-of line only).
// Always the LAST block where it shares a function with another gate (a fire another gate holds keeps that gate's reason). No figures in this map (hr-019): the evidence is in the
// design doc. A type joins or leaves only by the rules in that doc's section 5; the weekly review (scripts/sim1_roster_weekly_review.mjs) reports and flags, it never edits this map.
// Kill switch: enabled:false + a flat restart puts Sim1 back on the main model. Off a simulated profile the roster does nothing (the LIVE_ROSTER gate governs there).
export const SIM1_TRADE_ROSTER = {
  enabled: true, addedDate: '2026-12-05', reason: 'GUARD_SIM1_ROSTER',
  types: new Map([
    ['STRONG_OPEN_LONG', { name: 'Strong open', since: '2026-12-05', row: 304, why: 'held on history it was not chosen on (register rows 295 to 309)', leaves: 'paper log WEAKER or NEGATIVE, or the 10:00 push count GONE' }],
    ['STRONG_OPEN_SHORT', { name: 'Strong open', since: '2026-12-05', row: 304, why: 'held on history it was not chosen on (register rows 295 to 309)', leaves: 'paper log WEAKER or NEGATIVE, or the 10:00 push count GONE' }],
    ['VOL_CONTROL_CLOSE_LONG', { name: 'Vol-control close', since: '2026-12-09', row: 400, trial: true, why: 'a Sim1 TRIAL on the user\'s word (register row 400; vol-control close rule)', leaves: 'its paper log read at sixty NQ trades (vol_control_forward.py), or the user\'s word' }],
    ['VOL_CONTROL_CLOSE_SHORT', { name: 'Vol-control close', since: '2026-12-09', row: 400, trial: true, why: 'a Sim1 TRIAL on the user\'s word (register row 400; vol-control close rule)', leaves: 'its paper log read at sixty NQ trades (vol_control_forward.py), or the user\'s word' }],
    ['VOL_CONTROL_CLOSE_MES_LONG', { name: 'Vol-control close (MES)', since: '2026-12-09', row: 400, trial: true, why: 'a Sim1 TRIAL on the user\'s word (register row 400; vol-control close rule, MES seat)', leaves: 'its paper log read at sixty NQ trades (vol_control_forward.py), or the user\'s word' }],
    ['VOL_CONTROL_CLOSE_MES_SHORT', { name: 'Vol-control close (MES)', since: '2026-12-09', row: 400, trial: true, why: 'a Sim1 TRIAL on the user\'s word (register row 400; vol-control close rule, MES seat)', leaves: 'its paper log read at sixty NQ trades (vol_control_forward.py), or the user\'s word' }],
    ['OOB_ORB_LONG', { name: 'Out-of-Balance ORB 30m', since: '2026-12-12', trial: true, why: 'a Sim1 TRIAL on the user\'s word (Out-of-Balance 30m ORB MNQ/MES risk-switch; oobOrbOrders.js)', leaves: 'the user\'s word or live forward review' }],
    ['OOB_ORB_SHORT', { name: 'Out-of-Balance ORB 30m', since: '2026-12-12', trial: true, why: 'a Sim1 TRIAL on the user\'s word (Out-of-Balance 30m ORB MNQ/MES risk-switch; oobOrbOrders.js)', leaves: 'the user\'s word or live forward review' }],
    ['OOB_ORB_MES_LONG', { name: 'Out-of-Balance ORB 30m (MES)', since: '2026-12-12', trial: true, why: 'a Sim1 TRIAL on the user\'s word (Out-of-Balance 30m ORB MNQ/MES risk-switch, MES seat; oobOrbOrders.js)', leaves: 'the user\'s word or live forward review' }],
    ['OOB_ORB_MES_SHORT', { name: 'Out-of-Balance ORB 30m (MES)', since: '2026-12-12', trial: true, why: 'a Sim1 TRIAL on the user\'s word (Out-of-Balance 30m ORB MNQ/MES risk-switch, MES seat; oobOrbOrders.js)', leaves: 'the user\'s word or live forward review' }],
    ['GOLD_MONTH_LONG', { name: 'Gold month levels (MGC)', since: '2026-12-13', row: 392, trial: true, why: "the user's go 2026-12-13 ('I wanted to see the trade fire in Sim one ... like our other live trades'); row 392 stage E rule, frozen; design docs/GOLD_MONTH_LEVEL_SIM1_DESIGN_20261213.md", leaves: 'the user\'s word or the gold health alarm' }],
    ['GOLD_MONTH_SHORT', { name: 'Gold month levels (MGC)', since: '2026-12-13', row: 392, trial: true, why: "the user's go 2026-12-13 ('I wanted to see the trade fire in Sim one ... like our other live trades'); row 392 stage E rule, frozen; design docs/GOLD_MONTH_LEVEL_SIM1_DESIGN_20261213.md", leaves: 'the user\'s word or the gold health alarm' }],
    ['EXPIRY_WEEK_AM_LONG', { name: 'Expiry week morning long (MNQ)', since: '2026-12-14', row: 487, trial: true, why: "the user's go 2026-12-13 ('wire it into sierra chart to fire'; 'fire in sim1'); row 485 K1A / K1B confirmed entries; design docs/EXPIRY_TRADES_SIM1_DESIGN_20261213.md; shipped off pending the prop-mirror decision", leaves: 'the user\'s word, row 485\'s formal read, or the prop-mirror decision' }],
    ['EXPIRY_WEEK_AM_MES_LONG', { name: 'Expiry week morning long (MES)', since: '2026-12-14', row: 487, trial: true, why: "the user's go 2026-12-13 ('wire it into sierra chart to fire'; 'fire in sim1'); row 485 K1A / K1B confirmed entries; design docs/EXPIRY_TRADES_SIM1_DESIGN_20261213.md; shipped off pending the prop-mirror decision", leaves: 'the user\'s word, row 485\'s formal read, or the prop-mirror decision' }],
    ['EXPIRY_FRIDAY_SHORT', { name: 'Expiry Friday short (MNQ)', since: '2026-12-14', row: 487, trial: true, why: "the user's go 2026-12-13 ('wire it into sierra chart to fire'; 'fire in sim1'); row 485 K1A / K1B confirmed entries; design docs/EXPIRY_TRADES_SIM1_DESIGN_20261213.md; shipped off pending the prop-mirror decision", leaves: 'the user\'s word, row 485\'s formal read, or the prop-mirror decision' }],
    ['EXPIRY_FRIDAY_MES_SHORT', { name: 'Expiry Friday short (MES)', since: '2026-12-14', row: 487, trial: true, why: "the user's go 2026-12-13 ('wire it into sierra chart to fire'; 'fire in sim1'); row 485 K1A / K1B confirmed entries; design docs/EXPIRY_TRADES_SIM1_DESIGN_20261213.md; shipped off pending the prop-mirror decision", leaves: 'the user\'s word, row 485\'s formal read, or the prop-mirror decision' }],
    ['NOISE_BAND_LONG', { name: 'Noise band trend (MNQ)', since: '2026-12-14', row: 500, trial: true, why: "the user's go 2026-12-13 (a real Sim1 order seat for the published noise-band rule); rule row 500, stop test row 505, paper log row 501; design docs/NOISE_BAND_SIM1_DESIGN_20261213.md; shipped off pending the review and the switch-on decision", leaves: "the user's word, the paper log's formal read, or the review" }],
    ['NOISE_BAND_SHORT', { name: 'Noise band trend (MNQ)', since: '2026-12-14', row: 500, trial: true, why: "the user's go 2026-12-13 (a real Sim1 order seat for the published noise-band rule); rule row 500, stop test row 505, paper log row 501; design docs/NOISE_BAND_SIM1_DESIGN_20261213.md; shipped off pending the review and the switch-on decision", leaves: "the user's word, the paper log's formal read, or the review" }],
    ['GAP_REVERSAL_LONG', { name: 'Overnight gap reversal (MNQ)', since: '2026-12-14', row: 519, trial: true, why: "the user's go 2026-12-14 ('build it', a 09:30 entry); rule row 519, entry row 521, paper log row 520; design docs/GAP_REVERSAL_SIM1_DESIGN_20261214.md; enabled, 1 MNQ", leaves: "the user's word, the paper log's formal read (row 520), or the review" }],
    ['GAP_REVERSAL_SHORT', { name: 'Overnight gap reversal (MNQ)', since: '2026-12-14', row: 519, trial: true, why: "the user's go 2026-12-14 ('build it', a 09:30 entry); rule row 519, entry row 521, paper log row 520; design docs/GAP_REVERSAL_SIM1_DESIGN_20261214.md; enabled, 1 MNQ", leaves: "the user's word, the paper log's formal read (row 520), or the review" }],
    ['GOLD_AUCTION_SHORT', { name: 'Gold auction short (MGC)', since: '2026-12-14', row: 514, trial: true, why: "the user's go 2026-12-14 ('Of course wire it in'); rule row 514, held-back look row 536, paper log row 514; design docs/GOLD_AUCTION_SIM1_DESIGN_20261214.md; enabled, 1 MGC, short at 10:25:00 London, out 10:29:55 London", leaves: "the user's word, the paper log's formal read (row 514), or the review" }],
    ['CRUDE_API_LONG', { name: 'Crude after the API report (MCL)', since: '2026-12-14', row: 542, trial: true, why: "the user's go 2026-12-14 ('Yeah, let's have a sim seat for this bad boy'); rule row 542, paper log row 542 (crude_api_forward.py); design docs/CRUDE_API_SIM1_DESIGN_20261214.md; enabled, 1 MCL, WITH the 16:30-17:00 move on an event Tuesday, market 18:05:00 ET, out Wednesday 10:25:00 ET", leaves: "the user's word, the paper log's formal read (row 542), or the review" }],
    ['CRUDE_API_SHORT', { name: 'Crude after the API report (MCL)', since: '2026-12-14', row: 542, trial: true, why: "the user's go 2026-12-14 ('Yeah, let's have a sim seat for this bad boy'); rule row 542, paper log row 542 (crude_api_forward.py); design docs/CRUDE_API_SIM1_DESIGN_20261214.md; enabled, 1 MCL, WITH the 16:30-17:00 move on an event Tuesday, market 18:05:00 ET, out Wednesday 10:25:00 ET", leaves: "the user's word, the paper log's formal read (row 542), or the review" }],
    ['PAYROLLS_AM_NQ_LONG', { name: 'Payrolls morning against the first move (MNQ)', since: '2026-12-15', row: 593, trial: true, why: "the user's go 2026-12-15 ~19:15 ET ('Anything that passed with positive expectations ... build something for everything that shows ... and apply it'); rule row 593 (release_grid_book.py, NFP cell NFP/NQ AGAINST H1); a labelled Sim1 TRIAL, results hidden, own read, six-week cap; shipped off, 1 MNQ, AGAINST the first 08:30 reaction, market 08:35:00 ET, out 09:30:00 ET", leaves: "the user's word, the paper log's formal read (row 593), the six-week cap, or the review" }],
    ['PAYROLLS_AM_NQ_SHORT', { name: 'Payrolls morning against the first move (MNQ)', since: '2026-12-15', row: 593, trial: true, why: "the user's go 2026-12-15 ~19:15 ET ('Anything that passed with positive expectations ... build something for everything that shows ... and apply it'); rule row 593 (release_grid_book.py, NFP cell NFP/NQ AGAINST H1); a labelled Sim1 TRIAL, results hidden, own read, six-week cap; shipped off, 1 MNQ, AGAINST the first 08:30 reaction, market 08:35:00 ET, out 09:30:00 ET", leaves: "the user's word, the paper log's formal read (row 593), the six-week cap, or the review" }],
    ['PAYROLLS_AM_MES_LONG', { name: 'Payrolls morning against the first move (MES)', since: '2026-12-15', row: 593, trial: true, why: "the user's go 2026-12-15 ~19:15 ET ('Anything that passed with positive expectations ... build something for everything that shows ... and apply it'); rule row 593 (release_grid_book.py, NFP cell NFP/ES AGAINST H2); a labelled Sim1 TRIAL, results hidden, own read, six-week cap; shipped off, 1 MES, AGAINST the first 08:30 reaction, market 08:35:00 ET, out 10:30:00 ET", leaves: "the user's word, the paper log's formal read (row 593), the six-week cap, or the review" }],
    ['PAYROLLS_AM_MES_SHORT', { name: 'Payrolls morning against the first move (MES)', since: '2026-12-15', row: 593, trial: true, why: "the user's go 2026-12-15 ~19:15 ET ('Anything that passed with positive expectations ... build something for everything that shows ... and apply it'); rule row 593 (release_grid_book.py, NFP cell NFP/ES AGAINST H2); a labelled Sim1 TRIAL, results hidden, own read, six-week cap; shipped off, 1 MES, AGAINST the first 08:30 reaction, market 08:35:00 ET, out 10:30:00 ET", leaves: "the user's word, the paper log's formal read (row 593), the six-week cap, or the review" }],
    ['PAYROLLS_AM_M2K_LONG', { name: 'Payrolls morning against the first move (M2K)', since: '2026-12-15', row: 593, trial: true, why: "the user's go 2026-12-15 ~19:15 ET ('Anything that passed with positive expectations ... build something for everything that shows ... and apply it'); rule row 593 (release_grid_book.py, NFP cell NFP/RTY AGAINST H1); a labelled Sim1 TRIAL, results hidden, own read, six-week cap; shipped off, 1 M2K, AGAINST the first 08:30 reaction, market 08:35:00 ET, out 09:30:00 ET", leaves: "the user's word, the paper log's formal read (row 593), the six-week cap, or the review" }],
    ['PAYROLLS_AM_M2K_SHORT', { name: 'Payrolls morning against the first move (M2K)', since: '2026-12-15', row: 593, trial: true, why: "the user's go 2026-12-15 ~19:15 ET ('Anything that passed with positive expectations ... build something for everything that shows ... and apply it'); rule row 593 (release_grid_book.py, NFP cell NFP/RTY AGAINST H1); a labelled Sim1 TRIAL, results hidden, own read, six-week cap; shipped off, 1 M2K, AGAINST the first 08:30 reaction, market 08:35:00 ET, out 09:30:00 ET", leaves: "the user's word, the paper log's formal read (row 593), the six-week cap, or the review" }],
    ['RETAIL_EVE_NQ_LONG', { name: 'Retail-sales eve long (MNQ)', since: '2026-12-15', row: 598, trial: true, why: "the user's go 2026-12-15 ~21:00 ET ('Can't you just build it all now?'; earlier the same evening: 'build something for everything that shows'); rule row 595 (release_windows.py DAY_BEFORE, RETAIL cell), held-back row 598 / look 1603; a labelled Sim1 TRIAL, results hidden, own read, six-week cap; shipped off, 1 MNQ, LONG, NOT on by default (the held-back MNQ edge is no better than being long any day, and a day-long MNQ position would block the whole MNQ roster); only with RETAIL_EVE_MNQ_ORDERS=true, 09:30:00 ET to 15:55:00 ET", leaves: "the user's word, the forward read (rows 595 / 597), the six-week cap, or the review" }],
    ['RETAIL_EVE_MES_LONG', { name: 'Retail-sales eve long (MES)', since: '2026-12-15', row: 598, trial: true, why: "the user's go 2026-12-15 ~21:00 ET ('Can't you just build it all now?'; earlier the same evening: 'build something for everything that shows'); rule row 595 (release_windows.py DAY_BEFORE, RETAIL cell), held-back row 598 / look 1603; a labelled Sim1 TRIAL, results hidden, own read, six-week cap; shipped off, 1 MES (the only leg on by default: the held-back MES edge is better than an ordinary long day, the MNQ one is no better than being long any day), LONG at 09:30:00 ET on the eve of an advance-retail-sales day, out 15:55:00 ET", leaves: "the user's word, the forward read (rows 595 / 597), the six-week cap, or the review" }],
    ['BREAK_RUN_ON_LONG', { name: 'Break and run', since: '2026-12-05', row: 328, why: 'held on history it was not chosen on (register row 325, the 2010-2016 look)', leaves: 'paper log WEAKER or NEGATIVE at a registered read, or the six-week cap' }],
    ['BREAK_RUN_ON_SHORT', { name: 'Break and run', since: '2026-12-05', row: 328, why: 'held on history it was not chosen on (register row 325, the 2010-2016 look)', leaves: 'paper log WEAKER or NEGATIVE at a registered read, or the six-week cap' }],
    ['BREAK_RUN_IB_LONG', { name: 'Break and run', since: '2026-12-05', row: 328, why: 'held on history it was not chosen on (register row 325, the 2010-2016 look)', leaves: 'paper log WEAKER or NEGATIVE at a registered read, or the six-week cap' }],
    ['BREAK_RUN_IB_SHORT', { name: 'Break and run', since: '2026-12-05', row: 328, why: 'held on history it was not chosen on (register row 325, the 2010-2016 look)', leaves: 'paper log WEAKER or NEGATIVE at a registered read, or the six-week cap' }],
    ['BREAK_RETEST_ON_LONG', { name: 'Break and run: retest add-on', since: '2026-12-08', row: 387, trial: true, why: 'the user\'s word (2026-12-08, option 1): an ADD-ON beside break and run\'s long market entry so the retest can be seen firing; on history the retest arm alone earned less than the market entry (row 386) but more than nothing on longs', leaves: 'break and run leaves the roster, the user\'s word, or row 387\'s six-week check (2027-01-19)' }],
    ['BREAK_RETEST_IB_LONG', { name: 'Break and run: retest add-on', since: '2026-12-08', row: 387, trial: true, why: 'the user\'s word (2026-12-08, option 1): an ADD-ON beside break and run\'s long market entry so the retest can be seen firing; on history the retest arm alone earned less than the market entry (row 386) but more than nothing on longs', leaves: 'break and run leaves the roster, the user\'s word, or row 387\'s six-week check (2027-01-19)' }],
    ['GRIND_UP_LONG', { name: 'Grind-up (trial)', since: '2026-12-06', row: 336, trial: true, why: 'a TRIAL on the user\'s word (2026-12-06); its orders were off 2026-12-06 evening to 2026-12-12 (log only, after an outside review), back ON on the user\'s word 2026-12-12 (GRIND_UP_SHADOW.orders, from the next flat restart); it has not passed a test (register rows 221, 225, 247)', leaves: 'its registered decision read NOT PASSED, a harm flag plus the user\'s word, or the six-week cap unless the user keeps it' }],
    // GLOBEX_VWAP_FADE_SHORT left 2026-12-06 (its read at 60 filled entries: BACK TO SHADOW by the frozen rule; roster design section 12).
  ]),
  // Types that were ON the roster and left it: type -> when it stopped ordering (New York time) and the first session it could not order in at all. Read ONLY by the weekly
  // review (an order sent before `until` was the roster's own, not a leak) and by the refusal export (the paper account's as-of line refuses the type from `fromSession`;
  // that line works by session, so the session a type left in counts as its last ordering session). No order path reads this map (user's go 2026-12-07).
  left: new Map([
    ['GLOBEX_VWAP_FADE_SHORT', { since: '2026-12-05', until: '2026-12-06 22:16:04', fromSession: '2026-12-08', why: 'its one read at 60 filled entries: BACK TO SHADOW (roster design section 12)' }],
  ]),
};
export const isSim1RosterLogOnly = (t) => SIM1_TRADE_ROSTER.enabled === true && typeof t === 'string' && t.length > 0 && !SIM1_TRADE_ROSTER.types.has(t);
const STEPDOWN_CACHE_MS = 60_000;
const SERVER_ERRORS_FILE = new URL('../../scratch/server_errors.jsonl', import.meta.url);
let _stepdownCache = { at: 0, loaded: false, demoted: new Set(), lastError: null };
let _stepdownInflight = null;
function defaultStepdownAlarm(err) {
  const msg = `SIM1_STEPDOWN cache refresh failed; keeping last good demoted list (${_stepdownCache.demoted.size} types): ${err?.message || err}`;
  console.error(`[setupEligibility] ${msg}`);
  try {
    appendFileSync(SERVER_ERRORS_FILE, JSON.stringify({
      ts: new Date().toISOString(),
      type: 'SERVER_ERROR',
      message: msg,
      detail: err?.stack?.slice(0, 300) || null,
    }) + '\n');
  } catch (_) {}
}
export async function refreshSim1StepdownCache({ force = false, queryFn = query, onAlarm = defaultStepdownAlarm } = {}) {
  const now = Date.now();
  if (!force && _stepdownCache.loaded && now - _stepdownCache.at < STEPDOWN_CACHE_MS) {
    return _stepdownCache.demoted;
  }
  if (!force && _stepdownInflight) return _stepdownInflight;
  const run = (async () => {
    try {
      const { rows } = await queryFn(`
        SELECT DISTINCT ON (signal_name) signal_name, recommendation
        FROM performance_audit
        WHERE signal_type = 'SIM1_STEPDOWN'
        ORDER BY signal_name, run_date DESC, id DESC
      `);
      const demoted = new Set((rows || []).filter((r) => r.recommendation === 'DEMOTED').map((r) => r.signal_name));
      _stepdownCache = { at: Date.now(), loaded: true, demoted, lastError: null };
      return _stepdownCache.demoted;
    } catch (err) {
      // Keep the last good demoted list intact; never auto-promote on DB read failure.
      _stepdownCache = {
        at: _stepdownCache.loaded ? Date.now() : 0,
        loaded: _stepdownCache.loaded,
        demoted: _stepdownCache.demoted,
        lastError: err?.message || String(err),
      };
      try { onAlarm(err); } catch (_) {}
      return _stepdownCache.demoted;
    } finally {
      if (_stepdownInflight === run) _stepdownInflight = null;
    }
  })();
  if (!force) _stepdownInflight = run;
  return run;
}
export async function preloadSim1Stepdown(opts = {}) {
  return refreshSim1StepdownCache({ ...opts, force: true });
}
export function getSim1StepdownState() {
  return {
    loaded: _stepdownCache.loaded,
    at: _stepdownCache.at,
    demoted: new Set(_stepdownCache.demoted),
    lastError: _stepdownCache.lastError,
  };
}
// Test hooks only (scripts/test_sim1_stepdown.mjs, scripts/test_live_roster.mjs): inject or reset stepdown state without touching the DB.
export function __setSim1StepdownForTest(demotedTypes, { loaded = true, ttlMs = 3_600_000 } = {}) {
  _stepdownCache = { at: Date.now() + ttlMs, loaded, demoted: new Set(demotedTypes || []), lastError: null };
}
export function __resetSim1StepdownForTest() {
  _stepdownCache = { at: 0, loaded: false, demoted: new Set(), lastError: null };
  _stepdownInflight = null;
}
export const isMarketMechanicsSimExempt = (t) => MARKET_MECHANICS_SIM1.enabled && setupKind(t) === 'MARKET_MECHANICS'
  && ![...MARKET_MECHANICS_SIM1_EXCLUDED.keys()].some((p) => String(t || '').startsWith(p))
  && !_stepdownCache.demoted.has(t)
  && !isSim1RosterLogOnly(t)   // 2026-12-05 Sim1 trade roster: an off-roster type is written SHADOW at the source (the stop sweep and the open drive came through this exemption)
  && String(process.env.DTC_AUTO_REARM_SAFE).toLowerCase() === 'true';
// sim1: false (2026-11-23, user 'Remove extras from live sim1'): the stream stops sending Sim1 orders (roster gate applies -> SHADOW) but stays in the map, so its past
// results stay blind in every summary (no unblinding); its read happens at the six-week cap (docs/FORWARD_TEST_SIX_WEEK_CAP_AMENDMENT_20261123.md) with the fills it has.
// 2026-12-05 Sim1 trade roster: a forward-test type off the roster behaves as sim1:false does (no orders, still in the map so its result stays hidden, read at the cap with the
// fills it has; amendment in docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md section 2).
export const isSimForwardTest = (t) => SIM_FORWARD_TEST.has(t) && SIM_FORWARD_TEST.get(t).sim1 !== false && !isSim1RosterLogOnly(t) && String(process.env.DTC_AUTO_REARM_SAFE).toLowerCase() === 'true';
const ROSTER_MAX_AGE_DAYS = 10, ROSTER_CACHE_MS = 60_000;
let _rosterCache = { at: 0, val: null };
export async function getLiveRoster() {
  const now = Date.now();
  if (_rosterCache.val && now - _rosterCache.at < ROSTER_CACHE_MS) return _rosterCache.val;
  let val;
  try {
    const { rows } = await query(`SELECT notes, run_date::text d, (CURRENT_DATE - run_date)::int age FROM performance_audit
      WHERE signal_type='LIVE_ROSTER' AND signal_name='CURRENT' ORDER BY run_date DESC, id DESC LIMIT 1`);
    if (!rows[0]) val = { state: 'MISSING', types: new Set(), runDate: null };
    else {
      const n = typeof rows[0].notes === 'string' ? JSON.parse(rows[0].notes) : rows[0].notes;
      const types = new Set((n.roster || []).map((x) => x.type));
      val = { state: rows[0].age > ROSTER_MAX_AGE_DAYS ? 'STALE' : types.size === 0 ? 'EMPTY' : 'OK', types, runDate: rows[0].d, ageDays: rows[0].age };
    }
  } catch (_) { val = { state: 'MISSING', types: new Set(), runDate: null }; }
  _rosterCache = { at: now, val };
  return val;
}
// Test hook only (scripts/test_live_roster.mjs): inject a roster state to exercise the fail-closed paths without touching the DB.
export function __setLiveRosterForTest(val) { _rosterCache = { at: Date.now() + 3_600_000, val }; }
// Sync read of the last-loaded roster for isLiveEligible (a sync function); null before the first load => blocked (fail closed).
function rosterBlockReason(setupType) {
  if (!LIVE_ROSTER_GATE.enabled || isSimForwardTest(setupType) || isMarketMechanicsSimExempt(setupType)) return null;   // A30 Sim1 forward test: roster-exempt
  const r = _rosterCache.val;
  if (!r || r.state !== 'OK') return 'LIVE_ROSTER_UNAVAILABLE';
  return r.types.has(setupType) ? null : 'NOT_ON_LIVE_ROSTER';
}
export async function checkLiveRoster(setupType) {
  if (!LIVE_ROSTER_GATE.enabled) return { blocked: false, reason: null };
  await Promise.all([getLiveRoster(), refreshSim1StepdownCache()]);
  const reason = rosterBlockReason(setupType);
  // `state` (F22, 2026-11-10): the reason string stays the generic LIVE_ROSTER_UNAVAILABLE (stored rows and scripts/test_live_roster.mjs depend on it), but an EMPTY roster
  // (the calibration ran and chose nothing) and a MISSING/STALE one (the calibration did not run) are different problems; callers and the Monitor page can now tell them apart.
  return { blocked: !!reason, reason, state: _rosterCache.val ? _rosterCache.val.state : 'UNLOADED' };
}


// Deliberate, human-reviewed capital-exposure overrides -- NOT a WR/EV suppression list (that
// stays 100% owned by backtest_setup_status.mjs's automatic SETUP_STATUS pipeline per CLAUDE.md's
// "Unified suppression pipeline" hard rule) and NOT a generic auto-detected rule (see
// getStopCalibrationConfidence()'s header for why that overreaches). This is a DIFFERENT,
// narrower axis: a setup_type whose WR/EV clears the bar but whose underlying stop/target
// calibration is specifically known-thin in a way real capital shouldn't be sized against yet.
// Added 2026-08-19 (OPEN_DECISION optimal_stop_circuit_breaker_retripped_20260812), acting on
// 2 independent DeepSeek reviews recommending exposure management over trusting either number:
//   - GLOBEX_VWAP_FADE_LONG: real N=25-26, just below MIN_SWEEPABLE_N=27 -- its PRIOR stop was
//     discovered 2026-08-18 to have been silently using a self-referential censored fallback
//     that looked calibrated but wasn't (see docs/OPEN_THREADS.md); even post-fix it's on the
//     honest-but-unvalidated volatility-scaled-default placeholder, one type among ~94 others
//     in that same state -- what's specific to THIS one is the just-discovered prior
//     contamination, not the placeholder state itself.
//   - IB_BULLISH: genuinely swept (method='chronological-sweep-real'), but 97.1% day-clustered
//     -- only 7 distinct real trading days behind its entire calibration, an extreme outlier
//     even among the small number of other genuinely-swept-but-clustered types.
// REVISIT: each entry names its own real-N/clustering condition to re-check before removing --
// query getStopCalibrationConfidence(type) directly; do not remove an entry just because it
// stops showing up in a routine scan, confirm the condition that added it has actually cleared.
// This is a small, explicit, dated exception list (same shape as REFIRE_COOLDOWN_MINUTES
// elsewhere in acd.js) -- add to it only after the same deliberate-review bar these 2 cleared,
// not as a default response to any future thin-N/clustered finding.
export const CAPITAL_EXPOSURE_OVERRIDE = new Map([
  ['GLOBEX_VWAP_FADE_LONG', { reason: 'STOP_NEVER_SWEPT', addedDate: '2026-08-19', revisitWhen: 'getStopCalibrationConfidence() returns unvalidated:false -- real N clears MIN_SWEEPABLE_N (27) with a genuinely-swept, non-placeholder OPTIMAL_STOP method AND the fresh sweep is not itself day-clustered (rigor.clustered!==true) -- both conditions, not just the N/method one (flagged 2026-08-19, DeepSeek review of commit 47da9ed: the original wording named only the method condition, not the clustering check the diagnostic actually applies)' }],
  ['IB_BULLISH', { reason: 'STOP_DAY_CLUSTERED', addedDate: '2026-08-19', revisitWhen: 'computeRigor().clustered is false on a fresh sweep (i.e. real trading days spread out past the current 7-day, 97.1%-top5 concentration)' }],
  // Opus Audit 9 (2026-08-19/20), reworded 2026-08-20 per DeepSeek code review of commit ee0f6d8
  // (Q7): the ROBUST basis for this demotion is the applied geometry, not a point-in-time EV
  // figure -- stop 82pt/target 47pt implies a break-even WR of 166/(166+92)=64.3% (MNQ $2/pt,
  // $2 round-trip commission), against an achieved real WR of 64.0% at demotion time -- i.e. the
  // stop/target this type was actually trading on was never expected to clear its own costs by
  // more than noise, independent of whichever way the EV point estimate happens to be leaning on
  // a given day. It also flipped SUPPRESS->THIN_N->SUPPRESS->ACTIVE across its last 5 calibration
  // runs -- not a stable read. DO NOT lead with a dollar figure at N=5 (CLAUDE.md N>=20 floor) --
  // the -$649/5-trades number from Opus Audit 9 is corroborating color, not the justification;
  // real_ev has already moved to +$0.49 (real_n=25) as of the 2026-08-19 SETUP_STATUS row, still
  // below the break-even bar above but proof the point EV alone is not a stable signal to gate on.
  // Separate from and does not depend on the OPTIMAL_STOP circuit-breaker deadlock fix
  // (update_optimal_stops.mjs) shipped the same session -- this setup_type's own OPTIMAL_STOP row
  // is itself deadlocked (baselineN=26/currentN=24 as of 2026-08-19), so its stop/target can't
  // even self-correct right now regardless of whether the geometry is ever revisited.
  //
  // REMOVED 2026-08-31 (OPEN_DECISION pd_poc_fade_short_capital_exposure_override_revisit,
  // user-confirmed): all 3 stated revisitWhen conditions checked directly and confirmed met.
  // Current live geometry is stop=47/target=30 (break-even WR=61.0%, re-calibrated since the
  // 82/47 figure above). Last 3 CONSECUTIVE SETUP_STATUS runs (not just the required 2) all
  // clear it: real_wr 64.3% (08-27, real_n=42), 62.8% (08-28, real_n=43), 63.6% (08-30,
  // real_n=44) -- all above the required real_n>=40. getStopCalibrationConfidence() returns
  // unvalidated:false, and this setup_type is absent from test_invariants.mjs's circuit-
  // breaker-tripped failure list -- no longer deadlocked. PD_POC_FADE_SHORT now returns to
  // normal SETUP_STATUS-driven eligibility.
]);

// Canonical "is this setup_type currently allowed to fire ACTIVE" source. Every live insert
// path must call this instead of reimplementing its own N/EV threshold check -- see
// docs/PROMOTION_PIPELINE_STRUCTURAL_FIX_SPEC.md. Mirrors the exact SQL already used to
// build server/routes/acd.js's liveStats._suppressedSetups/_dowSuppressToday (extracted from
// there, not reinvented) -- SUPPRESS/THIN_N both cause SHADOW-only, ACTIVE/PROMOTE allow ACTIVE.
// `.catch(() => ({ rows: [] }))` on the DOW query matches the original inline call site's
// fail-open-on-DB-error posture for the REST of the request (a transient DB blip here must not
// 500 the whole setup-detection response) -- but note this pairs with isLiveEligible()'s own
// fail-CLOSED default below: an empty knownTypes Set from a caught error means every setup_type
// reads as "unknown" and therefore ineligible, not eligible. Availability is preserved; the
// suppression decision itself still fails safe.
//
// `setupStatusRows` (optional): pass the caller's own already-fetched SETUP_STATUS rows
// (signal_name, recommendation -- extra columns are fine, ignored) to skip this function's own
// SETUP_STATUS query entirely. FIXED 2026-08-16 (DeepSeek 2nd-pass QA): acd.js's caller also
// needs the fuller SETUP_STATUS row shape (sample_size/win_rate/ev_per_trade) for its own
// _setupStats map and was fetching that separately -- this function used to always re-query
// SETUP_STATUS on top of that, meaning _setupStats and _suppressedSetups/knownTypes could in
// principle come from two different query instants (a race window of milliseconds, since both
// read the same latest-row-per-signal_name shape) instead of provably the same rows, undermining
// this whole fix's "one source of truth" premise. Pass the rows through instead when the caller
// already has them.
export async function computeSuppressionSets(todayDowInt, setupStatusRows = null) {
  const [setupStatusQ, dowStatusQ] = await Promise.all([
    setupStatusRows ? Promise.resolve({ rows: setupStatusRows }) : query(`
      SELECT DISTINCT ON (signal_name) signal_name, recommendation
      FROM performance_audit WHERE signal_type = 'SETUP_STATUS'
      ORDER BY signal_name, run_date DESC
    `).catch(() => ({ rows: [] })),
    query(`
      SELECT DISTINCT ON (signal_name) signal_name, recommendation
      FROM performance_audit WHERE signal_type = 'SETUP_STATUS_DOW' AND signal_name LIKE $1
      ORDER BY signal_name, run_date DESC
    `, [`%_DOW_${todayDowInt}`]).catch(() => ({ rows: [] })),
  ]);
  const suppressedSetups = new Set();
  const knownTypes = new Set();
  for (const r of setupStatusQ.rows) {
    knownTypes.add(r.signal_name);
    if (r.recommendation === 'SUPPRESS' || r.recommendation === 'THIN_N') suppressedSetups.add(r.signal_name);
  }
  // Found 2026-08-19 (promotion_pipeline_remaining_stuck_types): an ACTIVE/PROMOTE
  // recommendation from a BACKTEST_DERIVED_SETUP_STATUS_TYPES member is NOT the same
  // guarantee it is for every other type -- its SETUP_STATUS row can never be organically
  // replaced by real-forward data (the writer is a bar-history simulation script, not
  // backtest_setup_status.mjs), so trusting it here would let the type fire ACTIVE with
  // zero real validation, forever. Only check the small handful in the list -- one query
  // per candidate, not a blanket per-poll cost.
  for (const t of BACKTEST_DERIVED_SETUP_STATUS_TYPES) {
    if (knownTypes.has(t) && !suppressedSetups.has(t) && !(await hasRealForwardClearance(t))) {
      suppressedSetups.add(t);
    }
  }
  const dowSuppressToday = new Set();
  for (const r of dowStatusQ.rows) {
    const t = r.signal_name.replace(/_DOW_\d+$/, '');
    if (r.recommendation === 'SUPPRESS') dowSuppressToday.add(t);
  }
  // LIVE_ROSTER (see LIVE_ROSTER_GATE): every known type off the roster is added to suppressedSetups ONLY (never knownTypes,
  // never acd.js's separate _trueSuppressedSetups, which distinguishes SUPPRESS from THIN_N for the backfill loop).
  const rosterBlocked = new Set();
  if (LIVE_ROSTER_GATE.enabled) {
    const [roster] = await Promise.all([getLiveRoster(), refreshSim1StepdownCache()]);
    for (const t of knownTypes) if (!isSimForwardTest(t) && !isMarketMechanicsSimExempt(t) && (roster.state !== 'OK' || !roster.types.has(t))) { suppressedSetups.add(t); rosterBlocked.add(t); }   // A30 exemption: roster only
  }
  // AMT_TELL_ sim-only exemption (setupTypes.js isAmtTellSimExempt): removed from every blocking set so it can neither be roster-blocked nor swept up by a weekly SETUP_STATUS row it will acquire.
  // ... EXCEPT a type the Sim1 automatic step-down has DEMOTED (2026-11-22, Claude after Hydrogen J16 Q1): the demotion must win, otherwise a demoted
  // AMT_TELL_* / VACUUM_EXP_* type would be re-allowed here and keep trading (it stays in rosterBlocked -> SHADOW).
  for (const set of [suppressedSetups, dowSuppressToday, rosterBlocked]) for (const t of [...set]) if (isAmtTellSimExempt(t) && !_stepdownCache.demoted.has(t)) set.delete(t);
  // Hydrogen J24 QA finding 1 (2026-11-22): a DEMOTED type is roster-blocked even when it has no SETUP_STATUS row (knownTypes would miss it).
  for (const t of _stepdownCache.demoted) rosterBlocked.add(t);
  return { suppressedSetups, dowSuppressToday, knownTypes, rosterBlocked };
}

// FIXED 2026-08-16 (DeepSeek QA of the promotion-pipeline structural fix, same session): this
// originally inferred eligibility purely from set-membership in suppressedSetups/dowSuppressToday
// -- meaning a setup_type with NO SETUP_STATUS row at all (never calibrated, or a transient query
// failure) was "not suppressed" and therefore treated as live-eligible, the exact fail-open
// "fundamental" bug class this whole fix exists to close, just relocated into the new gate
// itself. Now requires the setup_type to have a KNOWN row before it can be eligible -- absent
// from SETUP_STATUS entirely defaults to ineligible (SHADOW), matching getCanonicalLiveStatus's
// own fail-closed "no row -> SHADOW" behavior below, so the two halves of this fix agree on the
// "no data" case instead of disagreeing.
// FIXED 2026-08-19 (DeepSeek code review of commit 47da9ed, same-day): this used to check
// only the WR/EV-driven suppression sets, missing CAPITAL_EXPOSURE_OVERRIDE entirely --
// shadowCandidates' promotion INSERT (acd.js ~8881, the RTH-hours 24hr-VWAP-fade touch of
// GLOBEX_VWAP_FADE_LONG/SHORT, a THIRD insert path for these exact setup_type names beyond
// the 2 the override commit actually covered) calls isLiveEligible() directly, so a type on
// the override list could still reach origin_status='ACTIVE' through this path even though
// getCanonicalLiveStatus() (the Globex-hours path) correctly blocked it. Confirmed live:
// GLOBEX_VWAP_FADE_LONG has SETUP_STATUS recommendation=ACTIVE, so pre-this-fix
// isLiveEligible() returned true here regardless of the override. Checking the override in
// THIS canonical function (rather than patching the one known call site) means any future
// caller gets it for free, per this function's own "every live insert path must call this
// instead of reimplementing" contract.
// Time-of-day companion to CAPITAL_EXPOSURE_OVERRIDE (2026-09-25, user-approved): a setup_type
// that stays live-eligible except inside an RTH clock window where its own real trades were
// tested to lose. Force-SHADOW only (rows still insert and resolve, so the recheck keeps
// accumulating data). Same deliberate-review bar as the map above -- each entry cites its
// evidence and is re-derived weekly by scripts/recheck_live_time_window_overrides.mjs (which
// also reports the post-change prospective sample). Remove an entry if that recheck's
// pre-registered look (>=20 distinct prospective days) fails to confirm it.
//   - PD_VAL_FADE_LONG, 13:00-16:00 ET: skip-after-1pm was the only per-setup change robust in
//     BOTH the 8wk and 11wk windows (+$5.02 / +$5.55 per trade vs its own re-simulated current
//     geometry, day-blocked CI > 0 both, both chronological halves positive) --
//     RESEARCH_CLAIM per_setup_improvement_variants_20260925, OPEN_DECISION
//     setup_improvement_candidates_20260925.
// ALL_LEVELS_LIVE (2026-09-25, explicit user directive: "I want all levels to fire" / "I want the
// declustered level trades to trade, I don't want them grouped"; re-confirmed same day after the
// first ship+revert, with the crucial correction "I want every VALID trade firing live or
// suppressed" -- see the CORRECTED block below).
//
// v1 (shipped, then REVERTED ~09:45 ET the same morning): isLevelForcedLive() made
// isLiveEligible()/getCanonicalLiveStatus()/the two suppressed-set builders above all BYPASS
// SETUP_STATUS suppression entirely for every level-fade setup_type -- not just "let siblings
// fire," but "ignore whether this type has a proven-negative track record." This is what actually
// cost ~$73 in real trading before being caught: a SUPPRESSed type could fire ACTIVE with zero
// eligibility check. Reverted the same morning, for a different reason at the time (the sibling
// entry-price question was unresolved) -- the suppression-bypass bug wasn't the stated reason for
// the revert, but it was real and would have recurred on re-enable if left as-is.
//
// v2, CORRECTED (2026-09-25, same day): the suppression-bypass branches were removed from
// isLiveEligible()/getCanonicalLiveStatus()/isLiveTimeWindowBlocked()/the two set-builders above --
// they now always respect real SETUP_STATUS suppression, DOW suppression, and LIVE_TIME_WINDOW_
// OVERRIDE, unconditionally, regardless of this flag. isLevelForcedLive() is now ONLY a SCOPE gate
// (is this feature on, is this a level-fade type, is it not on the uncalibrated-stop override
// list) used at exactly one call site (acd.js's cluster-sibling-touch-credit insert): it decides
// whether a non-winning cluster candidate is even considered for ACTIVE status at all, instead of
// being unconditionally forced SHADOW just for losing the EV-ranked pick. That site now explicitly
// calls the real (unbypassed) isLiveEligible()/isLiveTimeWindowBlocked() before a sibling can ever
// go ACTIVE -- a SUPPRESSed or THIN_N sibling still fires (gets a real row, accumulates real N) but
// as SHADOW, exactly matching "every VALID trade firing live or suppressed." Every level in a
// confluence cluster still fires its own real row regardless of this flag (CLUSTER_SIBLING_
// TOUCH_CREDIT, acd.js) -- that part was never gated on ALL_LEVELS_LIVE to begin with. Risk-
// discipline gates are NOT bypassed either way: CAPITAL_EXPOSURE_OVERRIDE (uncalibrated stop),
// opposite-direction conflict, same-type refire, opening-drive counter-trade, 4-6PM dead zone.
//
// Sibling rows enter at their OWN level (a resting limit); resolveSetupsByPrice() requires that
// price to actually trade before the trade counts (sibling fill gate, shipped the same day) --
// without it the declustered view credits ~12% unfillable wins (RESEARCH_CLAIM
// sibling_phantom_fill_inflates_shadow_ev_20260925). Re-verified live against today's real data
// after re-enabling (all flagged "phantom" rows were a false alarm from an ad hoc check that
// compared bars against fired_at's exact second rather than its floor-to-the-minute -- the fix
// itself holds up).
// setting enabled:false restores the pre-2026-09-25 one-winner-per-touch behavior with no other
// change (the suppression-bypass removal above is permanent either way, not tied to this flag).
export const ALL_LEVELS_LIVE = { enabled: true, addedDate: '2026-09-25', correctedDate: '2026-09-25' };
export function isLevelFadeType(setupType) {
  return /_FADE_(LONG|SHORT)/.test(setupType || '');
}
export function isLevelForcedLive(setupType) {
  return ALL_LEVELS_LIVE.enabled && isLevelFadeType(setupType) && !CAPITAL_EXPOSURE_OVERRIDE.has(setupType);
}

export const LIVE_TIME_WINDOW_OVERRIDE = new Map([
  ['PD_VAL_FADE_LONG', { fromEtMin: 780, toEtMin: 960, reason: 'LIVE_TIME_WINDOW', addedDate: '2026-09-25' }],
]);

// Temporary, explicit-user-requested override (2026-09-25, via AskUserQuestion, informed of the
// real-money risk): "so much confusion with live and suppressed trades that I want to move
// everything to live for the time being." Confirmed both ways with the user: this DOES include
// the 63 real SUPPRESS setup_types (proven negative EV from real trade history, including
// IB_BULLISH/IB_BEARISH which were explicitly "dumped" after testing -- see CLAUDE.md's "Where to
// look" entry) and the 180 THIN_N types, and WILL lose real money on setups already shown to lose
// money, on purpose, temporarily. Scoped narrowly to: does a setup_type's real historical track
// record (SETUP_STATUS/DOW/time-window) get to gate whether it can be ACTIVE. Does NOT bypass
// CAPITAL_EXPOSURE_OVERRIDE (a data-integrity gate on uncalibrated stops, not a performance
// judgment) or any risk-discipline gate (DLL, profit-lock, cooldown, opposite-direction conflict,
// same-type refire, cross-direction fast-flip, post-win-opposite-family, opening-drive
// counter-trade, the 9:30-9:35/4-6pm dead zones, the sibling fill gate) -- none of those are
// touched by this flag.
//
// Deliberately does NOT touch computeSuppressionSets() -- that function keeps computing the
// real, accurate suppressedSetups/dowSuppressToday sets exactly as before this flag existed.
// The override lives entirely in the 3 consuming functions below (isLiveEligible,
// getCanonicalLiveStatus, isLiveTimeWindowBlocked), so: (a) setting enabled:false instantly and
// exactly restores today's real behavior with zero drift/recompute, and (b) anything reading
// suppressedSetups/dowSuppressToday directly for DISPLAY (not gating) keeps showing the true,
// real suppression status even while it's not being enforced live.
//
// This includes MANUAL_SUPPRESS_OVERRIDE-flagged types (currently IB_BULLISH/IB_BEARISH,
// scripts/backtest_setup_status.mjs) -- this flag does not distinguish manual-override
// suppression from statistically-derived suppression; both fire live while it's enabled.
//
// TURNED OFF 2026-09-28 (explicit user request, after following Claude's own recommendation):
// the original 2026-09-25 reason (confusion distinguishing live vs suppressed trades) is
// resolved -- that confusion turned out to be caused by 5 real bugs in how this flag's
// promotion reached different insert paths (docs/OPEN_THREADS.md's 2026-09-28 entry, bugs
// #1/#4/#5/#6), all found and fixed the same night. With the actual bugs fixed, the flag's
// remaining effect was just "let real SUPPRESS/THIN_N types fire live," which cost real
// money today (-$244 on the newly-promoted trades vs. a positive background/SHADOW pool --
// see that same day's Live-vs-All P&L investigation). No auto-expiry existed, so this had to
// be flipped by hand -- exactly the situation that comment used to warn about.
// User's explicit follow-up: keep ALL_LEVELS_LIVE on (a separate, narrower flag below) so
// declustered confluence-cluster siblings still fire live -- this flag's own promotion never
// touched that mechanism, so no change was needed there.
export const SUPPRESS_ALL_DISABLED = {
  enabled: false, addedDate: '2026-09-25', disabledDate: '2026-09-28',
  reason: 'explicit user request via AskUserQuestion, informed of the real-money risk -- ' +
    'too much confusion distinguishing live vs suppressed trades, wants everything trading ' +
    'live temporarily while the system is untangled. Does NOT bypass CAPITAL_EXPOSURE_OVERRIDE, ' +
    'DLL, cooldowns, or any risk-discipline gate -- only SETUP_STATUS/DOW/time-window suppression.',
};

// Whether SUPPRESS_ALL_DISABLED alone is sufficient to promote a candidate that landed in an
// audit/non-winner insert branch for a NON-SETUP_STATUS reason (a risk-discipline or structural
// gate -- e.g. CLUSTER_ALREADY_FIRED, SAME_TYPE_REFIRE_COOLDOWN -- not a performance judgment).
// Extracted 2026-09-28 from acd.js's "suppressed near-level audit" insert branch (user request,
// "Extract from acd") -- that branch previously hardcoded status/origin_status='SHADOW'
// unconditionally, never checking this flag at all, a 3rd instance of the same shape as the
// GLOBEX_PAUSED gap found earlier the same night (a global override silently not reaching every
// insert site). Deliberately NOT the same thing as calling isLiveEligible() directly: that
// function's own SUPPRESS_ALL_DISABLED short-circuit only means "SETUP_STATUS/DOW suppression is
// bypassed" -- it says nothing about clusterAlreadyFired/sameTypeRecentlyFired/S2_DOUBLE_COUNTER/
// TREND_COUNTER_FADE style reasons, which aren't SETUP_STATUS-based at all. Calling
// isLiveEligible() unconditionally from a branch like this would incorrectly promote those
// risk-discipline/structural candidates even when the flag is OFF, since isLiveEligible() has no
// way to know about them. This helper is deliberately narrower: "does the flag alone override,"
// nothing else -- callers remain responsible for deciding WHICH of their own failure reasons are
// even eligible to ask this question (see acd.js's own auditCanPromote comment for the current
// call site's reasoning on that point).
export function suppressAllDisabledOverrides(setupType) {
  // DeepSeek code review 2026-10-21: the roster must also survive this override (acd.js's near-level-audit and early-touch-backfill promote through here, not isLiveEligible).
  return SUPPRESS_ALL_DISABLED.enabled && !CAPITAL_EXPOSURE_OVERRIDE.has(setupType) && !rosterBlockReason(setupType);
}

export function isLiveTimeWindowBlocked(setupType, etMin) {
  if (SUPPRESS_ALL_DISABLED.enabled) return false;
  const o = LIVE_TIME_WINDOW_OVERRIDE.get(setupType);
  return !!o && Number.isFinite(etMin) && etMin >= o.fromEtMin && etMin < o.toEtMin;
}

export function isLiveEligible(setupType, { suppressedSetups, dowSuppressToday, knownTypes }) {
  // LIVE_ROSTER first, ahead of the SUPPRESS_ALL_DISABLED short-circuit, so no broad override can bypass it.
  if (rosterBlockReason(setupType)) return false;
  // Placed ahead of the knownTypes check so a setup_type with NO SETUP_STATUS row at all
  // (never calibrated) also becomes eligible under this flag, consistent with "trade
  // everything" -- the normal fail-closed-on-unknown behavior only applies when this is off.
  if (SUPPRESS_ALL_DISABLED.enabled) return !CAPITAL_EXPOSURE_OVERRIDE.has(setupType);
  return knownTypes.has(setupType) && !suppressedSetups.has(setupType) && !dowSuppressToday.has(setupType)
    && !CAPITAL_EXPOSURE_OVERRIDE.has(setupType);
}

// Canonical resolved-trade eligibility check for standalone pollers -- currently used by acd.js's
// getOvernightLevelLiveStatus/getStackVolBreakLiveStatus (see
// docs/PROMOTION_PIPELINE_STRUCTURAL_FIX_SPEC.md Layer 3). Reads the real SETUP_STATUS row
// instead of recomputing N/EV from active_setups by hand, so TIME_EXPIRED handling, real_n
// scoping, and every other SETUP_STATUS refinement apply here automatically. signalName must be
// the EXACT performance_audit.signal_name this family is calibrated under (both current callers
// use the exact fired setup_type -- their existing convention, unchanged).
//
// IMPORTANT, found by DeepSeek QA 2026-08-16: SETUP_STATUS is NOT one uniform trust tier. Some
// rows come from backtest_setup_status.mjs (real forward active_setups trades); others (e.g.
// backtest_momentum60_daytype.mjs, backtest_wpp_short_gap.mjs) come from a bar-history BACKTEST
// SIMULATION, never from real trades. Before pointing any new caller at this function, confirm
// which script actually WRITES the target signal_name's row -- a backtest-derived row would let
// a detector fire ACTIVE on its first-ever real touch with zero forward validation, exactly the
// regression this check caught in an earlier version of the minuteBarSignalDetector.js migration
// (reverted same session -- see that file's getLiveStatus() for the full writeup).
export async function getCanonicalLiveStatus(signalName) {
  const rosterCheck = await checkLiveRoster(signalName);
  if (rosterCheck.blocked) return { status: 'SHADOW', reason: rosterCheck.reason, liveN: null, liveEv: null, realN: null };
  const { rows } = await query(`
    SELECT recommendation, sample_size, ev_per_trade::float as ev, notes
    FROM performance_audit WHERE signal_type='SETUP_STATUS' AND signal_name=$1
    ORDER BY run_date DESC LIMIT 1
  `, [signalName]);
  const row = rows[0];
  // realN: the origin_status-filtered (ACTIVE/SHADOW, not BACKFILL) real count from the row's
  // own notes JSON -- added 2026-09-14 so callers displaying "count" to a user show the real
  // figure, not sample_size (blended, can be ~80% synthetic BACKFILL per CLAUDE.md's hard
  // rule on active_setups). null when the row predates this field or notes is unparseable.
  const parseRealN = (r) => {
    if (!r?.notes) return null;
    try {
      const n = typeof r.notes === 'string' ? JSON.parse(r.notes) : r.notes;
      return n?.all_time_real_n ?? null;
    } catch { return null; }
  };
  const realN = parseRealN(row);
  if (SUPPRESS_ALL_DISABLED.enabled && !CAPITAL_EXPOSURE_OVERRIDE.has(signalName)) {
    return { status: 'ACTIVE', reason: 'SUPPRESS_ALL_DISABLED', liveN: row?.sample_size ?? 0, liveEv: row?.ev ?? null, realN };
  }
  if (!row) return { status: 'SHADOW', reason: 'NEW_SIGNAL_UNDER_LIVE_EVALUATION', liveN: 0, liveEv: null, realN: null };
  const isLive = row.recommendation === 'ACTIVE' || row.recommendation === 'PROMOTE';
  if (!isLive) {
    return {
      status: 'SHADOW',
      reason: row.recommendation === 'THIN_N' ? 'NEW_SIGNAL_UNDER_LIVE_EVALUATION' : 'PERFORMANCE_BELOW_THRESHOLD',
      liveN: row.sample_size, liveEv: row.ev, realN,
    };
  }
  // WR/EV cleared -- still check whether this row itself is trustworthy (see
  // BACKTEST_DERIVED_SETUP_STATUS_TYPES's header: some SETUP_STATUS rows can never be
  // organically replaced by real-forward data). No current caller of this function is on
  // that list, but the whole point of a canonical function is that a FUTURE caller gets
  // this protection automatically without having to know to ask for it.
  if (!(await hasRealForwardClearance(signalName))) {
    const real = await getRealForwardStats(signalName);
    return { status: 'SHADOW', reason: 'NEW_SIGNAL_UNDER_LIVE_EVALUATION', liveN: real.n, liveEv: real.ev, realN: real.n };
  }
  // WR/EV cleared -- still check the deliberate, human-reviewed capital-exposure override list
  // above (NOT a generic calibration-confidence auto-check -- see CAPITAL_EXPOSURE_OVERRIDE's
  // own header for why an automatic version of this was tried and reverted).
  const override = CAPITAL_EXPOSURE_OVERRIDE.get(signalName);
  if (override) {
    return { status: 'SHADOW', reason: override.reason, liveN: row.sample_size, liveEv: row.ev, realN };
  }
  return { status: 'ACTIVE', reason: null, liveN: row.sample_size, liveEv: row.ev, realN };
}
