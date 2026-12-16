// The real trade-resolution write path: walks price bars for every ACTIVE/SHADOW
// active_setups row and resolves TARGET_HIT/STOP_HIT/TIME_EXPIRED/wider-target outcomes.
// Extracted from server/routes/acd.js 2026-09-05 (DeepSeek-planned extraction, Candidate A --
// see docs/OPEN_THREADS.md's 2026-09-05 entry and OPEN_DECISION
// acdjs_deferred_cleanup_from_deepseek_audit_20260905). Pure relocation, behavior-identical --
// verified line-for-line via diff before removing the original from acd.js. Deliberately its
// own dedicated extraction pass, not bundled with the other candidates -- this is the single
// biggest function in the file (1003 lines), the real write path (resolution/pnl/
// price_at_resolution), and was the epicenter of the getCached() null-vs-undefined bug fixed
// earlier the same day. Called from acd.js's own poll loop, first among the lifecycle passes
// (resolveSetupsByPrice -> completeStepTrailShadows -> completeT1FloorRunnerShadows --
// completePitchCatchShadows was removed 2026-09-29 along with the whole mechanism).

import { query } from '../db.js';
import { LIVE_INSTRUMENT } from '../config/instruments.js';
import { resolveDirection, CONDITIONAL_VARIANTS, getBetClass, isBreakRetestType, isExpiryTradeType, isGoldMonthType, isGoldAuctionType, isCrudeApiType, isGapReversalType, isNoiseBandType, isOobOrbMesType, isPayrollsAmType, isRetailEveType, isVolControlCloseMesType } from '../config/setupTypes.js';
import { recordBrokerPnlForSetup } from './sierraChart/brokerPnlWriter.js';
import { resolveBreakRetestRow } from './breakRetest.js';
import { firedAtToMod, isPastMechanismSessionEnd } from './sessionBoundary.js';
import { computeBar6Checkpoint, computeSlowDeepEarlyExit } from './maeMfeReplay.js';
import { getDeltaConfirmationCategory, classifyDeltaConfirmation } from './deltaConfirmation.js';
import { classifyTouch } from './touchQuality.js';
import { stepBreakevenTrail } from './breakevenTrailWalker.js';
import { stepWiderTarget, MAX_BARS_TO_T1_FOR_WIDER, WIDER_TARGET_MULT } from './widerTargetWalker.js';
import { stepStepTrail } from './stepTrailWalker.js';
import { stepT1FloorRunner, t1FloorPnlFromResolution } from './t1FloorRunnerWalker.js';
import { getCurrentPrice } from './priceRetrieval.js';
import { MAX_CHASE_DISTANCE_POINTS } from './sierraChart/orderSweep.js';
import { isLockEnabledForSetup, isOvnLockArmed, resolveOvnSetupFromBrokerStopFill } from './sierraChart/ovnProfitLock.js';
import { stepBreakevenStop } from './breakevenStopWalker.js';
import { detectPostEntryExitSignals } from '../../scripts/pilot_exits_extended.mjs';
import { getCached, setCached, getGlobalCalib, DAY_CACHE_TTL, getTouchQualityCalib, getTouchQualityBaseline, dropToTimeline } from './acdShared.js';

// Kill switch for the live breakeven stop (breakevenStopWalker.js). DISABLED 2026-10-25 by explicit user decision after the realistic-fill audit
// (docs/BREAKEVEN_STOP_FILL_AUDIT_PREREG_20261026.md, RESEARCH_CLAIM breakeven_stop_realistic_fill_audit_20261026): the walker arms and checks the stop on the same bar and
// books the exit at entry (-2), so its booked +18.46/trade vs plain became -2.81 (CI -12.0..+6.3, NOT SHOWN) with the stop effective from the next bar and market fills.
// While false, every row resolves on the plain stop/target path (or its other dynamic-exit mechanism) and no breakeven_stop_live payload is written.
// Do not re-enable without a walker that arms for the NEXT bar and books the real exit price, and a fresh pre-registered test.
export const BREAKEVEN_STOP_LIVE = { enabled: false, disabledDate: '2026-10-25' };

// Kill switch for the T1-floor runner SHADOW tracking (t1_floor_runner_shadow, completeT1FloorRunnerShadows). DISABLED 2026-10-25 (Claude's call on
// runner_walkers_book_unrealistic_fills_20261026, user deferred to judgement): with realistic fills (stop effective from the bar after the T1 touch,
// market exit when the touch bar already closed below T1, gap fills at the open) the runner is -5.88/trade vs banking T1 (CI -9.5..-0.9, HURTS), versus the
// +5.19 the walker's booking implied (RESEARCH_CLAIM t1floor_runner_realistic_fill_audit_20261026). Existing rows and their display are left alone; the
// dead wiring (this block, shadowCompletion.js, the acd.js call, the summary endpoint, the quick-check tag) is queued for removal.
export const T1_FLOOR_SHADOW = { enabled: false, disabledDate: '2026-10-25' };

// User-picked (2026-10-13, asked directly: 10/15/30min) -- how long a resting LIMIT entry
// beyond MAX_CHASE_DISTANCE_POINTS gets to come back on its own before the chase-abandon
// check below gives up on it. See that check's own comment for the full mechanism.
// Exported so check_order_lifecycle_health.mjs's STUCK_UNFILLED explanation can give a real
// ETA instead of duplicating this number -- same "share the constant" convention as
// orderSweep.js's own MAX_CHASE_DISTANCE_POINTS export.
export const CHASE_ABANDON_MINUTES = 15;

// Price-based resolution: for each ACTIVE setup with defined entry/stop/T1, walk price
// bars since fired_at and resolve TARGET_HIT/STOP_HIT the moment either level is touched
// (whichever is touched first, chronologically — same logic as setupBacktestService.js
// and the historical backfill). Runs BEFORE expireStaleSetups/structurallyInvalidateSetups
// so a real T1/stop touch is never preempted by a timer or OR-break invalidation.
export async function resolveSetupsByPrice(io) {
  // fired_at is selected as ::text, not as a Date object: node-postgres serializes
  // JS Date params for "timestamp without time zone" columns using the server
  // process's LOCAL timezone, while these columns actually store raw ET wall-clock
  // values (per db.js's 'Z'-suffix parser convention). Rebinding a Date object as
  // the $1 param below silently shifted the bar-walk window by the ET/UTC offset
  // (4hrs in EDT), pulling in pre-market bars and causing false STOP_HIT resolutions.
  // Passing the raw text avoids the round-trip entirely. Found 2026-06-30.
  // runner_trail_width is the ONLY new column read as input here — it doubles as the
  // trail-eligibility flag (non-null = breakeven-then-trail mechanism applies) and the
  // trail distance itself. breakeven_armed_at/runner_peak_price/runner_trail_price are
  // NOT read here because this function already re-walks every bar from fired_at on
  // every single poll (same as the existing MAE/MFE computation below) rather than
  // resuming from a saved cursor — so the armed/peak/trail state is fully re-derived
  // from scratch each poll, deterministically, and only needs to be WRITTEN (for the
  // frontend card to display "armed, trailing" — see docs/SCALEOUT_RUNNER_SPEC.md §7),
  // never read back in as input.
  // entry_zone_low/entry_zone_high/stop_level/t1_level cast to ::float (2026-08-17,
  // DeepSeek code-review of the wider-target counterfactual endpoint): node-postgres
  // returns NUMERIC columns as JS strings, and this loop's `entry`/`stop`/`t1` locals
  // (derived from these 4 columns below) were left uncast. The widerTarget branch's
  // `entry + t1Distance * widerTargetMult` (long side) silently STRING-CONCATENATED
  // instead of adding on any LONG SHADOW row that armed the mechanism -- confirmed real
  // and live, the exact bug found and fixed in the read-only counterfactual endpoint
  // earlier the same session, except this is the actual WRITE path. Checked directly
  // against every LONG-direction wider_target_mult-tagged row's real price bars before
  // this fix: none had actually touched T1 within the 4-bar arming window yet, so this
  // was a live, armed bug with zero realized corruption -- forward-looking fix, no
  // backfill needed. Also fixes the fragile (currently-coincidentally-correct) string
  // comparisons at BOTH `t1 <= entry`/`t1 >= entry` sites below -- the needsBars filter
  // a few lines down AND the main loop's own copy further down -- which only agreed with
  // numeric order because this codebase's index levels are all uniform 5-digit numbers
  // (DeepSeek confirmation-pass, 2026-08-17: flagged the original comment as under-scoped,
  // naming only the first site).
  const active = await query(`
    SELECT id, setup_type, trade_date::text as trade_date, fired_at::text as fired_at, expires_at::text as expires_at,
           entry_zone_low::float as entry_zone_low, entry_zone_high::float as entry_zone_high,
           stop_level::float as stop_level, t1_level::float as t1_level, status, touch_quality,
           runner_trail_width::float as runner_trail_width, extend_target_level::float as extend_target_level,
           wider_target_mult::float as wider_target_mult, origin_status, suppression_reason, post_entry_exit_signals,
           breakeven_stop_eligible, is_cluster_primary
    FROM active_setups WHERE status IN ('ACTIVE', 'SHADOW')
  `);
  // Naive ET wall-clock text, same convention as fired_at/expires_at above (see the
  // comment atop this function) -- lets expiry be compared via plain string comparison,
  // avoiding the ET/UTC Date-parsing landmine already found twice in this file.
  const nowEtRow = await query(`SELECT (NOW() AT TIME ZONE 'America/New_York')::text as now_et`);
  const nowEt = nowEtRow.rows[0].now_et;

  // Was a real N+1: one "bars since fired_at" query per unresolved setup (up to ~20
  // on a normal day), each independently re-scanning price_bars_primary's full
  // partition set (its ts column is a date_trunc() expression, not the raw
  // partition key, so partition pruning doesn't trigger even though the row-level
  // filter does) — measured 2026-07-15 as the dominant cost of /api/acd/setup-detection
  // (13-24s). Every setup's needed bars are a suffix of the earliest setup's own
  // range (all queries run "from fired_at through now"), so fetching once from the
  // single earliest fired_at and filtering per-setup in JS is both correct (same
  // exact rows each setup would have gotten) and eliminates the redundant re-scans.
  // ts is fetched as ::text (not a Date object) to match fired_at's own ::text
  // convention above — avoids the exact ET/UTC Date-parsing landmine documented
  // where this function reads fired_at, since string comparison here needs to match
  // Postgres's own timestamp-text ordering, not JS's local-timezone Date parsing.
  const needsBars = active.rows.filter(row => {
    if (row.setup_type === 'ABSORPTION_LONG' || row.setup_type.startsWith('COIL_SURGE') || row.setup_type.startsWith('POC_ROTATION_JOIN') || row.setup_type.startsWith('IB_LOW_PNR') || row.setup_type.startsWith('AMT_TELL_') || row.setup_type.startsWith('VACUUM_EXP_') || row.setup_type.startsWith('ODTE_ORB_') || row.setup_type.startsWith('GRIND_UP_') || row.setup_type.startsWith('QUIET_WAKEUP_') || row.setup_type.startsWith('STRONG_OPEN_') || row.setup_type.startsWith('BREAK_RUN_') || row.setup_type.startsWith('VOL_CONTROL_CLOSE_') || row.setup_type.startsWith('OOB_ORB_')) return false;
    if (row.setup_type.startsWith('GOLD_MONTH_')) return false;   // 2026-12-13 (cv-076): gold never needs NQ bars; its own branch below, before every generic one
    if (isCrudeApiType(row.setup_type)) return false;   // 2026-12-14 (cv-076, register row 542): the crude seat trades MCL, never walked on NQ bars; the shared broker-only branch below
    if (isGoldAuctionType(row.setup_type)) return false;   // 2026-12-14 (cv-076, register rows 514 / 536): the gold auction seat is gold too: never walked on NQ bars; the shared broker-only branch below
    if (isExpiryTradeType(row.setup_type)) return false;   // 2026-12-13 (cv-076, register row 487): the expiry trades (MNQ seats too) are never walked on NQ bars (the DB's NQ bars may be the expiring contract); the shared broker-only branch below
    if (isGapReversalType(row.setup_type)) return false;   // 2026-12-14 (cv-076, register rows 519 / 521): the gap-reversal seat is never walked on NQ bars either (placeholder target; broker P&L only); the shared broker-only branch below
    if (isRetailEveType(row.setup_type)) return false;   // 2026-12-15 (cv-076, register row 598): the retail-sales eve seats (1 MES / 1 MNQ, a 09:30-15:55 hold) are never walked on NQ bars either (placeholder target; broker P&L only); the shared broker-only branch below
    if (isPayrollsAmType(row.setup_type)) return false;   // 2026-12-15 (cv-076, register row 593): the payrolls-morning seats (MNQ / MES / M2K) are never walked on NQ bars (placeholder target; broker P&L only); the shared broker-only branch below
    if (isNoiseBandType(row.setup_type)) return false;   // 2026-12-13 (cv-076, register rows 500 / 505): the noise-band seat is never walked on NQ bars either (placeholder target, bars may be the expiring contract); the shared broker-only branch below
    const entry = row.entry_zone_high ?? row.entry_zone_low;
    const { stop_level: stop, t1_level: t1 } = row;
    if (entry == null || stop == null || t1 == null) return false;
    const direction = resolveDirection(row);
    // A null direction here can only mean a name/price disagreement (missing entry/stop/t1
    // already returned false above, so resolveDirection's own null-guard never triggers this
    // far down) -- NOT dropped here, since this filter only decides whether to fetch bars /
    // widens the shared bar-fetch window, it doesn't gate the row's fate. The main loop
    // below (which iterates active.rows directly, not needsBars) is what actually decides a
    // null-direction row's outcome (continue + logged reason) regardless of this filter's
    // return value -- returning true just means bars get fetched for a row that may end up
    // skipped anyway, which is harmless. (DeepSeek code-review, 2026-08-17: corrected from an
    // earlier, inaccurate comment that claimed returning false here would silently exclude
    // the row from the main loop -- it wouldn't, since the main loop doesn't consult this
    // filter's result at all.)
    if (direction === null) return true;
    const long = direction === 'LONG';
    if (long && t1 <= entry) return false;
    if (!long && t1 >= entry) return false;
    return true;
  });
  let sharedBarsRows = [];
  if (needsBars.length) {
    const earliestFiredAt = needsBars.reduce((min, r) => (r.fired_at < min ? r.fired_at : min), needsBars[0].fired_at);
    const sharedBars = await query(`
      SELECT ts::text as ts, open::float, high::float, low::float, close::float,
             COALESCE(bid_volume,0)::int AS bid_volume, COALESCE(ask_volume,0)::int AS ask_volume,
             (EXTRACT(hour FROM ts)*60 + EXTRACT(minute FROM ts))::int AS mod
      FROM price_bars_primary WHERE symbol='NQ' AND ts >= date_trunc('minute', $1::timestamp) ORDER BY ts
    `, [earliestFiredAt]);
    sharedBarsRows = sharedBars.rows;
  }

  // Cumulative-delta-confirmation calibrated thresholds — read once per poll (cached,
  // matching the sharedBarsRows fetch-once-per-poll pattern above), never hardcoded.
  // Written weekly by scripts/calibrate_delta_confirmation.mjs (server/services/
  // deltaConfirmation.js's classifyDeltaConfirmation() is the shared classifier both
  // sides use). RESEARCH_CLAIM cumulative_delta_confirms_breakout_beyond_price_alone /
  // cumulative_delta_confirms_fades_stronger_than_breakout.
  const deltaCalibCached = getCached('_global', 'deltaConfirmationCalib', DAY_CACHE_TTL);
  const deltaCalib = deltaCalibCached ?? await (async () => {
    const r = await query(`
      SELECT DISTINCT ON (signal_name) signal_name, notes
      FROM performance_audit WHERE signal_type='DELTA_CONFIRMATION_CALIB'
      ORDER BY signal_name, run_date DESC
    `);
    const map = {};
    for (const row of r.rows) {
      try { map[row.signal_name] = JSON.parse(row.notes).threshold; } catch (_) {}
    }
    return setCached('_global', 'deltaConfirmationCalib', map, DAY_CACHE_TTL);
  })();

  // Wider-target pressure gate (2026-08-24, RESEARCH_CLAIM
  // wider_target_pressure_gate_vs_always_extend) — same read-once-per-poll-then-cache
  // convention as deltaCalib just above. Recomputed weekly by
  // scripts/calibrate_wider_target_pressure_gate.mjs; null (gate disabled, always-extend
  // behavior) if the calibration row is somehow missing, never a hardcoded fallback number.
  const widerTargetPressureThreshold = await getGlobalCalib('widerTargetPressureThreshold', async () => {
    const r = await query(`
      SELECT notes FROM performance_audit
      WHERE signal_type='WIDER_TARGET_PRESSURE_GATE' AND signal_name='THRESHOLD'
      ORDER BY run_date DESC LIMIT 1
    `);
    let val = null;
    try { val = r.rows[0] ? JSON.parse(r.rows[0].notes).threshold : null; } catch (_) {}
    return val;
  });

  // Step-trail runner extension shadow calibration (Opus Audit #12, 2026-09-04,
  // scratch/opus_audit_12_results.md) — same read-once-per-poll-then-cache convention as
  // widerTargetPressureThreshold just above. Recomputed weekly by
  // scripts/calibrate_step_trail_fraction.mjs; null (shadow logging disabled entirely,
  // fail-closed) if no calibration row exists yet or the last one didn't pass its own
  // rigor+subgroup-symmetry bar — never a hardcoded fallback fraction, per CLAUDE.md's
  // no-static-thresholds rule. Observation-only: never gates/sizes a real trade, only
  // populates active_setups.step_trail_shadow (see the widerTargetMult branch below and
  // completeStepTrailShadows()).
  const stepTrailCalib = await getGlobalCalib('stepTrailCalib', async () => {
    const r = await query(`
      SELECT notes FROM performance_audit
      WHERE signal_type='STEP_TRAIL_FRACTION' AND signal_name='FRACTION'
      ORDER BY run_date DESC LIMIT 1
    `);
    let val = null;
    try {
      if (r.rows[0]) {
        const notes = JSON.parse(r.rows[0].notes);
        if (notes.frac != null && notes.p10BaseFloor != null) val = { frac: notes.frac, p10BaseFloor: notes.p10BaseFloor };
      }
    } catch (_) {}
    return val;
  });

  // Pitch and Catch -- REMOVED 2026-09-29 (DeepSeek design-critique audit of the whole
  // shadow-tag family): after 3+ weeks live, this had a 0/213 real qualifying rate, and its
  // own weekly recalibration was structurally degenerate -- it only ever saw the rows that
  // already FAILED its filter (100% of its training population), so it was a moving exclusion
  // boundary incapable of ever finding a real positive zone, on top of already having failed
  // 6/6 independent backtests. The calibration script was unscheduled from
  // run_weekly_backtests.sh the same day; the dead downstream chain this had left in place
  // (a permanently-null filterCalib gating an unreachable stepPitchCatch() call, plus the
  // dailyAdxByDate map that existed only to feed it) was removed for good the same session,
  // per the user's explicit "remove any dead code" request. See RESEARCH_CLAIM
  // pitchcatch_degenerate_calibration_removed_20260929 for the full account.

  // Primary real-order fill gate (2026-10-12, OPEN_DECISION
  // primary_phantom_resolution_no_fill_gate_20261012): mirrors the cluster-sibling fill gate
  // below (SIBLING_UNFILLED, 2026-09-25) for the SAME root reason -- a row can resolve via
  // pure simulated price action with no real position ever having existed -- except this one
  // applies to PRIMARY rows once real Sierra Chart/DTC order placement exists. Siblings enter
  // at their own level (not the touch price), so a price-touch proxy has real discriminating
  // power for them; a primary's entry IS the touch price, so a price-touch check is trivially
  // always true and can't detect this -- the only real signal is the broker's own fill status
  // (order_placements), checked directly here instead. Found live 2026-10-12: PD_POC_FADE_SHORT
  // (id 134090) showed a live, growing "profit" on quick-check.html for 2.5+ hours while its
  // real SELL LIMIT order sat OPEN/unfilled at the broker -- entry_filled was hardcoded true
  // for every primary (acd.js, unconditional) and this resolver had no fill check for primaries
  // at all, meaning the SAME row would eventually resolve a real TARGET_HIT/STOP_HIT purely
  // from simulated price action, polluting real_n/real_ev/ML training with a trade that never
  // actually risked capital. Batched (one query for every primary row this poll, not N+1,
  // matching this file's own established fetch-once-then-filter-in-JS convention above) --
  // rows with NO real order at all (origin_status='SHADOW', or origin_status='ACTIVE' from a
  // period the kill switch was disarmed, or any pre-DTC-era row) fall through unaffected,
  // since sweepEntries() only ever submits an order for origin_status='ACTIVE' AND
  // status='ACTIVE' rows -- this check naturally no-ops for everything else without an
  // explicit origin_status condition of its own.
  const primaryIds = active.rows.filter(r => r.is_cluster_primary !== false).map(r => r.id);
  const entryOrderBySetupId = new Map();
  // price1/side/submitted_at (2026-10-13, user request) feed the chase-abandon check just
  // below -- a resting LIMIT entry beyond MAX_CHASE_DISTANCE_POINTS doesn't need to sit until
  // this setup's own session-end expires_at; see that check's own comment for why.
  let currentPriceForChaseCheck = null;
  if (primaryIds.length) {
    const entryOrdersQ = await query(`
      SELECT setup_id, status, filled_quantity, avg_fill_price::float as avg_fill_price,
             price1::float as price1, side, submitted_at::text as submitted_at
      FROM order_placements WHERE setup_id = ANY($1) AND purpose = 'ENTRY'
    `, [primaryIds]);
    for (const o of entryOrdersQ.rows) entryOrderBySetupId.set(o.setup_id, o);
    currentPriceForChaseCheck = await getCurrentPrice('NQ', 'resolveSetups.chaseAbandonCheck');
  }

  let count = 0;
  for (const row of active.rows) {
    // BREAK_RETEST_ (2026-12-08): break and run's long retest add-on resolves ONLY in its own branch (breakRetest.js): its 30-minute fill deadline, its fill-minute walk, the
    // simulated fill on SHADOW rows. It must never reach the primary fill gate below (that would wait to 16:00 and chase-abandon) or any generic price branch (pre-fill targets).
    if (isBreakRetestType(row.setup_type)) {
      try { count += await resolveBreakRetestRow(row, { nowEt, io }); } catch (err) { console.error(`[resolveSetups] BREAK_RETEST_ setup_id=${row.id} failed:`, err.message); }
      continue;
    }
    let entry = row.entry_zone_high ?? row.entry_zone_low;
    const statusMatch = row.status; // 'ACTIVE' or 'SHADOW'

    // Scoped to origin_status='ACTIVE' (2026-10-13 fix, found live): the original version
    // checked is_cluster_primary alone, which meant a primary with origin_status='SHADOW'
    // (never eligible for a real order in the first place -- sweepEntries() only submits
    // for origin_status='ACTIVE' AND status='ACTIVE') correctly fell through unaffected
    // ONLY because its entryOrderBySetupId lookup always misses. But the SAME miss also
    // silently affected a genuine origin_status='ACTIVE' primary that should have gotten a
    // real order but never did for any other reason (a missed sweepEntries() poll, the
    // 3-minute ENTRY_LOOKBACK_MINUTES window closing before the sweep caught it, a
    // transient connection drop) -- `orderInfo` is `undefined` in both cases, and the old
    // `realOrderUnfilled = orderInfo && !realOrderFilled` guard required a row to even
    // exist, so "no order was ever attempted at all" fell through to plain simulated
    // resolution, the EXACT original bug this whole fix exists to close. Found live:
    // POC_ROTATION_JOIN_SHORT id 134096, origin_status='ACTIVE', fired 19:49:00, zero
    // order_placements rows ever -- was about to resolve via pure price simulation despite
    // no real order ever having been attempted. Explicit origin_status==='ACTIVE' scoping
    // makes the intent exact: "a real order was expected here" now drives the gate, not
    // just "a real order happens to already exist."
    if (row.is_cluster_primary !== false && row.origin_status === 'ACTIVE' && !String(row.suppression_reason || '').startsWith('GUARD_')) {
      const orderInfo = entryOrderBySetupId.get(row.id);
      const realOrderFilled = orderInfo && (orderInfo.status === 'FILLED' || orderInfo.filled_quantity > 0);
      if (!realOrderFilled) {
        // Chase-abandon early resolution (2026-10-13, user request -- "once its out of the 8
        // point and time window it needs to close"): a resting LIMIT entry orderSweep.js's
        // own escalateUnfilledEntriesToMarket() has already declined to chase (price moved
        // beyond MAX_CHASE_DISTANCE_POINTS) has no realistic path to a fill short of price
        // genuinely reversing back -- waiting until this setup's own session-end expires_at
        // (often hours away) serves no purpose once that's true for a sustained stretch.
        // CHASE_ABANDON_MINUTES (15min, user-picked) gives price real room to come back on
        // its own before giving up -- re-checked fresh every poll, same as the chase guard
        // itself, so a brief overshoot doesn't trigger this. Marking EXPIRED here is what
        // actually closes the loop: sweepExits() already handles "status is RESOLVED/EXPIRED,
        // entry never filled" by canceling the real resting order via cancelUnfilledEntry()
        // (reconciliation.js) on its very next poll -- no new order-cancellation code needed,
        // this just transitions the row's own state into the path that already exists for it.
        // Scoped to status='OPEN' only (the original, non-escalated order) -- an order
        // already PENDING_CANCEL/CANCELED is already on its way out via the normal escalation
        // or this same mechanism, and an 'M'-suffixed MARKET resubmit resting this long would
        // be a different, more alarming anomaly STUCK_UNFILLED already flags separately.
        let abandonedByChase = false;
        if (orderInfo && orderInfo.status === 'OPEN' && currentPriceForChaseCheck != null && Number.isFinite(orderInfo.price1)) {
          // nowEt is a plain naive-ET text string (see this function's own header comment on
          // why), NOT a Date -- `nowEt - new Date(...)` would silently coerce the string to
          // NaN instead of diffing. Parsing BOTH sides through the identical
          // str.replace(' ','T') method keeps this a pure elapsed-time diff: any ambient-TZ
          // artifact that convention introduces is identical on both operands and cancels out
          // in the subtraction -- this is an elapsed-minutes calculation, not an absolute
          // wall-clock digit extraction, so it doesn't hit the landmine that convention
          // normally guards against elsewhere in this codebase.
          const ageMin = (new Date(nowEt.replace(' ', 'T')) - new Date(orderInfo.submitted_at.replace(' ', 'T'))) / 60000;
          const chaseDistance = orderInfo.side === 'BUY'
            ? (currentPriceForChaseCheck - orderInfo.price1)
            : (orderInfo.price1 - currentPriceForChaseCheck);
          abandonedByChase = ageMin >= CHASE_ABANDON_MINUTES && chaseDistance > MAX_CHASE_DISTANCE_POINTS;
        }
        // Covers BOTH "a real order exists but hasn't filled" AND "no real order was ever
        // attempted at all" -- no real position exists either way. Same SIBLING_UNFILLED
        // shape: NOT_FILLED/null actual_pnl at expires_at, OR now also at the chase-abandon
        // condition above (never force-resolve early otherwise -- an existing order can still
        // fill right up to expiry, and escalateUnfilledEntriesToMarket will cancel-and-
        // resubmit as MARKET well before most rows ever reach this branch; a never-attempted
        // order has no such chance, but waiting until expiry keeps this one rule simple for
        // every OTHER case rather than branching further).
        if ((row.expires_at && nowEt >= row.expires_at) || abandonedByChase) {
          await query(`UPDATE active_setups SET status='EXPIRED', resolution='NOT_FILLED', resolution_method='PRIMARY_UNFILLED',
                         actual_outcome='NOT_FILLED', actual_pnl=NULL, resolved_at=NOW(), updated_at=NOW()
                       WHERE id=$1 AND status=$2`, [row.id, statusMatch]);
          if (statusMatch === 'ACTIVE' && io) io.emit('setup-expired', { setupId: row.id, setupType: row.setup_type, resolution: 'NOT_FILLED' });
          count++;
        }
        continue; // either resolved above, or still waiting on a fill -- skip every branch below this poll either way
      }
      // Real traded price takes over from the theoretical entry level once a real fill
      // exists (2026-10-12, user decision: "we need to use the actual traded price and not
      // what our system thinks the price is"). avg_fill_price is what ACTUALLY happened at
      // the broker -- this can differ meaningfully from entry_zone_low/high once the
      // market-escalation path engages (a MARKET resubmit fills at whatever price is
      // available, not the original theoretical level; live data shows real fills deviating
      // from their own limit price by up to 24.5pts). Every branch below reads from this
      // same `entry` local for its own PNL/MFE/MAE math, so overriding it here once is
      // sufficient -- NO branch needs its own separate READ of avg_fill_price. CORRECTED
      // (DeepSeek code review, 2026-10-13) -- a stronger, inaccurate earlier version of this
      // comment claimed moving `entry` changes NOTHING but the entry reference point. It
      // changes more than that, correctly: stop_level/t1_level stay fixed, so the real
      // stop/target DISTANCE and R:R shift with the real fill (this IS the real P&L, that's
      // the point of the fix -- just state it, don't deny it). Three branches also derive a
      // live TRIGGER LEVEL from `entry`, so their resolution thresholds move with it too:
      // widerTarget = entry ± |t1-entry|*mult (widerTargetWalker.js, called below) and
      // COIL_SURGE's reverted = currentDist < |t1-entry|*0.5 -- both are the intended,
      // correct behavior ("measure everything from the real entry"), not a bug, but a
      // future reader tracing either needs to know
      // `entry` isn't just cosmetic there. stop_level/t1_level THEMSELVES are deliberately
      // left unchanged (still the theoretical, pre-computed levels) -- the real broker-side
      // stop order is already placed against stop_level directly (placeStopOrder, called
      // once the entry's own real fill confirms), so this resolver must keep checking the
      // SAME stop price that order actually rests at. One known, unmitigated consequence:
      // since stop_level is fixed but entry now varies with the real fill, the REAL stop
      // distance is variable too (live data: 0-24.5pts off the designed distance) -- a
      // fill deviating badly enough could mean more real risk than this setup was designed
      // for. Flagged, not fixed here -- OPEN_DECISION
      // primary_phantom_resolution_no_fill_gate_20261012 tracks it as a real follow-up.
      if (realOrderFilled && orderInfo.avg_fill_price != null) {
        entry = orderInfo.avg_fill_price;
      }
    }

    // server/config/instruments.js is the single source of truth for this — found
    // 2026-07-16 that a wrong $/pt constant had independently drifted into 3 separate
    // places in this codebase (a backend script, a frontend modal, and this file's own
    // TRT_LONG trade-brief text), so this is deliberately imported, not redeclared.
    const PNL_PER_POINT = LIVE_INSTRUMENT.dollarsPerPoint;
    const COMMISSION = LIVE_INSTRUMENT.commissionPerRoundTrip;

  // Custom resolution for POC_ROTATION_JOIN_LONG/SHORT — Time60_Stop20 exit (see
  // server/services/pocRotationJoinDetector.js header): 20pt stop, checked bar-by-bar
  // since fired_at, OR a 60-minute time limit with mark-to-market at the last available
  // bar's close. REVERTED 2026-10-21 (user: "change the stop on the poc join") from the
  // 2026-10-11 breakeven-hold exit (100pt stop, breakeven snap at 60min, hold to 24h) --
  // live it lost -439.5 over 20 trades, ~90% from two 100pt stop-outs, and the live
  // construction's edge was ~+0.8/trade (CI includes zero); a wider stop raised win rate,
  // not dollars. Rows opened under the 100pt design resolve against their own stored
  // stop_level/expires_at, so nothing in flight is stranded. t1_level is an unreachable
  // informational placeholder (never checked) -- a genuinely target-less exit shape,
  // deliberately NOT routed through the shared generic bar-walk further below.
    if (row.setup_type.startsWith('POC_ROTATION_JOIN')) {
      const stop = row.stop_level;
      if (entry == null || stop == null) continue;
      const long = row.setup_type.endsWith('_LONG');
      const barsSinceFired = await query(`
        SELECT ts::text as ts, high::float, low::float, close::float
        FROM price_bars_primary WHERE symbol='NQ' AND ts > $1 AND ts <= $2 ORDER BY ts ASC
      `, [row.fired_at, nowEt]);
      let resolution = null, priceAtRes = null, resolvedAt = null, method = null;
      for (const bar of barsSinceFired.rows) {
        const stopHit = long ? bar.low <= stop : bar.high >= stop;
        if (stopHit) { resolution = 'STOP_HIT'; method = 'PRICE_CLEAN'; priceAtRes = stop; resolvedAt = bar.ts; break; }
      }
      // TIMEOUT_EXIT, not MARK_TO_MARKET: the 60-minute mark-to-market IS the designed exit
      // (see the 2026-09-15 REAL_TRADE_FILTER precedent), so it must not land in that
      // filter's MARK_TO_MARKET/RECOVERY_MTM exclusion list.
      if (!resolution && row.expires_at && nowEt >= row.expires_at && barsSinceFired.rows.length > 0) {
        const lastBar = barsSinceFired.rows[barsSinceFired.rows.length - 1];
        resolution = 'TIME_EXPIRED'; method = 'TIMEOUT_EXIT'; priceAtRes = lastBar.close; resolvedAt = lastBar.ts;
      }
      if (resolution) {
        const pnl = long ? (priceAtRes - entry) * PNL_PER_POINT - COMMISSION : (entry - priceAtRes) * PNL_PER_POINT - COMMISSION;
        await query(`UPDATE active_setups SET status='RESOLVED', resolution=$2, resolution_method=$3, actual_pnl=$4, price_at_resolution=$5, resolved_at=$6, updated_at=NOW() WHERE id=$1 AND status=$7`,
          [row.id, resolution, method, Math.round(pnl * 100) / 100, priceAtRes, resolvedAt, statusMatch]);
        if (statusMatch === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution });
        count++;
      }
      continue;
    }

  // VOL_CONTROL_CLOSE_MES_ (2026-12-08, docs/VOL_CONTROL_MES_SIM1_DESIGN_20261208.md, register row 400):
  // NEVER walk on NQ bars (no live ES bar feed in price_bars_primary). Exits are the broker STOP (0.15 x ES ADR20 from entry fill)
  // and the 16:00 clock timeout flattened by sweepExits(); actual_pnl comes from broker fills ($5/pt - $2 RT) in the closing transaction.
    // GOLD_MONTH_ (2026-12-13, goldMonthOrders.js, MGC) shares this branch and sits BEFORE every generic branch (cv-076): no NQ bar walk, the broker STOP and the 13:29:50 clock flatten
    // are the exits, P&L is the broker's (MGC dollars a point from instruments.js via instrumentForSymbol). GUARD SHADOW twins resolve NOT_FILLED at expiry. Only the labels differ (NO_GC_FEED / MGC_MISSING_FILL; resolution_method is VARCHAR(20), cv-071).
    if (isVolControlCloseMesType(row.setup_type) || isOobOrbMesType(row.setup_type) || isGoldMonthType(row.setup_type) || isExpiryTradeType(row.setup_type) || isNoiseBandType(row.setup_type) || isGapReversalType(row.setup_type) || isGoldAuctionType(row.setup_type) || isCrudeApiType(row.setup_type) || isPayrollsAmType(row.setup_type) || isRetailEveType(row.setup_type)) {
      const isRet = isRetailEveType(row.setup_type);   // RETAIL_EVE_ (2026-12-15, register row 598): labels NO_RET_FEED / RETAIL_MISSING_FILL; broker P&L only
      const isPay = isPayrollsAmType(row.setup_type);   // PAYROLLS_AM_ (2026-12-15, register row 593): labels NO_PAY_FEED / PAY_MISSING_FILL; broker P&L only ($/pt from the fill's own symbol)
      const isCrude = isCrudeApiType(row.setup_type);   // CRUDE_API_ (2026-12-14, row 542): labels NO_CL_FEED / MCL_MISSING_FILL; broker P&L only ($100 a point from instruments.js)
      const isGold = isGoldMonthType(row.setup_type) || isGoldAuctionType(row.setup_type), isExpiry = isExpiryTradeType(row.setup_type), isNb = isNoiseBandType(row.setup_type), isGap = isGapReversalType(row.setup_type);   // GAP_REVERSAL_ (2026-12-14): labels NO_GAP_FEED / GAP_MISSING_FILL   // NOISE_BAND_ (2026-12-13): labels NO_NB_FEED / NB_MISSING_FILL   // EXPIRY_ (2026-12-13, row 487): all four seats, MNQ included: broker P&L only, labels NO_EXPIRY_FEED / EXPIRY_MISSING_FILL
      if (row.origin_status !== 'ACTIVE' || String(row.suppression_reason || '').startsWith('GUARD_')) {
        if (row.expires_at && nowEt >= row.expires_at) {
          await query(
            `UPDATE active_setups SET status='RESOLVED', resolution='NOT_FILLED', resolution_method='${isCrude ? 'NO_CL_FEED' : isGold ? 'NO_GC_FEED' : isExpiry ? 'NO_EXPIRY_FEED' : isNb ? 'NO_NB_FEED' : isGap ? 'NO_GAP_FEED' : isPay ? 'NO_PAY_FEED' : isRet ? 'NO_RET_FEED' : 'NO_ES_FEED'}', actual_outcome='NOT_FILLED', actual_pnl=NULL, price_at_resolution=NULL, resolved_at=$2, updated_at=NOW() WHERE id=$1 AND status=$3`,
            [row.id, row.expires_at, statusMatch]
          );
          count++;
        }
        continue;
      }
      const pnlRes = await recordBrokerPnlForSetup(row.id).catch(() => ({ written: false }));
      if (pnlRes?.written) {
        if (statusMatch === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution: 'BROKER_FILL' });
        count++;
        continue;
      }
      if (row.expires_at) {
        const gracePast = await query(`SELECT ($1::timestamp >= $2::timestamp + interval '3 minutes') AS past`, [nowEt, row.expires_at]);
        if (gracePast.rows[0]?.past) {
          const reason = `setup_id=${row.id} ${isCrude ? row.setup_type : isGold ? (isGoldMonthType(row.setup_type) ? 'GOLD_MONTH' : row.setup_type) : isExpiry || isNb || isGap || isPay || isRet ? row.setup_type : 'VOL_CONTROL_CLOSE_MES'} missing broker exit/stop fill past ${row.expires_at} + 3m; never priced off NQ`;
          const gateName = isCrude ? 'MCL_MISSING_FILL' : isGold ? 'MGC_MISSING_FILL' : isExpiry ? 'EXPIRY_MISSING_FILL' : isNb ? 'NB_MISSING_FILL' : isGap ? 'GAP_MISSING_FILL' : isPay ? 'PAY_MISSING_FILL' : isRet ? 'RETAIL_MISSING_FILL' : 'MES_MISSING_FILL';
          await query(
            `INSERT INTO gated_candidates (trade_date, setup_type, gate_name, gate_reason)
             SELECT $1::date, $2::varchar, $4::varchar, $3::text
             WHERE NOT EXISTS (SELECT 1 FROM gated_candidates WHERE gate_name = $4::varchar AND gate_reason = $3::text AND evaluated_at > NOW() - interval '1 hour')`,
            [row.trade_date, row.setup_type, reason, gateName]
          ).catch(() => {});
          await query(
            `UPDATE active_setups SET status='RESOLVED', resolution='TIME_EXPIRED', resolution_method='NO_PRICE_DATA', actual_outcome='TIME_EXPIRED', actual_pnl=NULL, price_at_resolution=NULL, resolved_at=NOW()::timestamp, updated_at=NOW() WHERE id=$1 AND status=$2`,
            [row.id, statusMatch]
          );
          if (statusMatch === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution: 'TIME_EXPIRED' });
          count++;
        }
      }
      continue;
    }

  // Custom resolution for IB_LOW_PNR_SHORT -- see server/services/ibLowPnrDetector.js
  // header. Real bar-walk stop check (150pt, same reasoning as POC_ROTATION_JOIN above --
  // a snapshot-only check could miss an intrabar stop touch), then hold-to-close
  // mark-to-market at expires_at (the session's own close, early-close-aware -- NOT a
  // fixed time limit like POC_ROTATION_JOIN's 60min, since this setup's validated exit
  // is "hold the position for the rest of the session," per the trade-simulation
  // finding that no-target/hold-to-close beat every tested fixed target). t1_level is
  // an unreachable informational placeholder, never checked.
    // AMT_TELL_LONG/SHORT (2026-10-28) share this branch: a real bar-walk stop check and a TIMEOUT_EXIT backstop at expires_at (the session's 15:57 ET flatten backstop). The tell-driven exits
    // (tell fades after the range breaks, 120-minute no-break exit, 15:55 flatten) are written by server/services/amtTellOrders.js from the detector's own V1 book, never by this resolver.
    if (row.setup_type.startsWith('IB_LOW_PNR') || row.setup_type.startsWith('AMT_TELL_') || row.setup_type.startsWith('VACUUM_EXP_') || row.setup_type.startsWith('ODTE_ORB_') || row.setup_type.startsWith('GRIND_UP_') || row.setup_type.startsWith('QUIET_WAKEUP_') || row.setup_type.startsWith('STRONG_OPEN_') || row.setup_type.startsWith('BREAK_RUN_') || row.setup_type.startsWith('VOL_CONTROL_CLOSE_') || row.setup_type.startsWith('OOB_ORB_')) {   // GRIND_UP_ (2026-11-30, SHADOW only, grindUpShadow.js): fired_at = the entry bar's start, so its bar is walked ('>=')   // VACUUM_EXP_ (2026-11-09) / ODTE_ORB_ (2026-11-25): same bar-walk stop + TIMEOUT_EXIT backstop at expires_at
      const stop = row.stop_level;
      if (entry == null || stop == null) continue;
      const long = row.setup_type.endsWith('_LONG'); // IB_LOW_PNR is SHORT only; AMT_TELL_ / VACUUM_EXP_ / ODTE_ORB_ both sides; GRIND_UP_LONG long
      const isOdte = row.setup_type.startsWith('ODTE_ORB_');
      const isOdteActive = isOdte && row.origin_status === 'ACTIVE';   // J80 fix 1: live ODTE_ORB stops are the broker's (odteOrbOrders.syncExits); a bar-walk here could false-stop on the entry bar or a gap-adjusted stop
      let brkLockArmed = false;
      if ((row.setup_type.startsWith('BREAK_RUN_') || (row.setup_type.startsWith('OOB_ORB_') && !row.setup_type.startsWith('OOB_ORB_MES_'))) && isLockEnabledForSetup(row.setup_type) && row.origin_status === 'ACTIVE' && statusMatch === 'ACTIVE') {
        const filledStopQ = await query(
          `SELECT avg_fill_price::float AS avg_fill_price FROM order_placements WHERE setup_id = $1 AND purpose = 'STOP' AND status = 'FILLED' ORDER BY id DESC LIMIT 1`,
          [row.id]
        );
        if (filledStopQ.rows.length > 0) {
          const rFill = await resolveOvnSetupFromBrokerStopFill(row.id, { stopAvgFillPrice: filledStopQ.rows[0].avg_fill_price });
          if (rFill.resolved) {
            if (io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution: rFill.row?.resolution || 'STOP_HIT' });
            count++;
            continue;
          }
          // Broker STOP already filled, but broker_pnl is still NULL (waiting on fillPriceRepair); do not overwrite with TIME_EXPIRED / TARGET_HIT.
          continue;
        }
        brkLockArmed = await isOvnLockArmed(row.id);
      }
      // STRONG_OPEN_ (2026-12-05, openHalfHourOrders.js) shares QUIET_WAKEUP_'s geometry: fired_at = the entry bar's start (09:59:00), a REAL target, bars bounded at expires_at (11:59:00).
      // VOL_CONTROL_CLOSE_ (2026-12-08, volControlCloseOrders.js) also shares this branch: fired_at = 15:50:00, stop 0.15 ADR20, far target 1.0 ADR20, bars bounded at expires_at (16:00:00).
      const isQuiet = row.setup_type.startsWith('QUIET_WAKEUP_') || row.setup_type.startsWith('STRONG_OPEN_') || row.setup_type.startsWith('BREAK_RUN_') || row.setup_type.startsWith('VOL_CONTROL_CLOSE_') || row.setup_type.startsWith('OOB_ORB_');   // 2026-12-04: fired_at = trigger close = entry bar start (like GRIND_UP_); REAL target (+0.25 ADR20), bars bounded at expires_at
      const tsCmp = (isOdte && !isOdteActive) || row.setup_type.startsWith('GRIND_UP_') || isQuiet ? '>=' : '>';   // SHADOW ODTE_ORB_: fired_at = signal close = entry bar start (odte_orb.py parity)
      // GRIND_UP_ (2026-11-30, design review): bars bounded at expires_at (minute bars are stamped at their start, so the 15:54 bar closes at the 15:55 exit), so a
      // resolve after an outage neither counts a stop hit after the exit nor takes a later bar's close as the timeout price.
      const isGrind = row.setup_type.startsWith('GRIND_UP_') || isQuiet;   // isGrind = 'bars bounded at expires_at' (both types)
      const qT1 = isQuiet && row.t1_level != null ? Number(row.t1_level) : null;
      const barsSinceFired = await query(`
        SELECT ts::text as ts, high::float, low::float, close::float
        FROM price_bars_primary WHERE symbol='NQ' AND ts ${tsCmp} $1 AND ts <= $2 ${isGrind && row.expires_at ? 'AND ts < $3' : ''} ORDER BY ts ASC
      `, isGrind && row.expires_at ? [row.fired_at, nowEt, row.expires_at] : [row.fired_at, nowEt]);
      let resolution = null, priceAtRes = null, resolvedAt = null, method = null;
      if (!isOdteActive) for (const bar of barsSinceFired.rows) {
        if (!brkLockArmed) {
          const stopHit = long ? bar.low <= stop : bar.high >= stop;
          if (stopHit) { resolution = 'STOP_HIT'; method = 'PRICE_CLEAN'; priceAtRes = stop; resolvedAt = bar.ts; break; }   // stop first when both touch one bar (conservative)
        }
        if (qT1 != null && (long ? bar.high >= qT1 : bar.low <= qT1)) { resolution = 'TARGET_HIT'; method = 'PRICE_CLEAN'; priceAtRes = qT1; resolvedAt = bar.ts; break; }   // QUIET_WAKEUP_ only
      }
      // TIMEOUT_EXIT, not MARK_TO_MARKET -- same 2026-09-15 fix as POC_ROTATION_JOIN above
      // (OPEN_DECISION real_trade_filter_mtm_exclusion_undercounts_20260914): hold-to-close
      // is this setup's validated, designed exit, not an accidental session-end force-close.
      if (!resolution && row.expires_at && nowEt >= row.expires_at && barsSinceFired.rows.length > 0) {
        const lastBar = barsSinceFired.rows[barsSinceFired.rows.length - 1];
        resolution = 'TIME_EXPIRED'; method = 'TIMEOUT_EXIT'; priceAtRes = lastBar.close; resolvedAt = lastBar.ts;
      }
      if (resolution) {
        const pnl = long ? (priceAtRes - entry) * PNL_PER_POINT - COMMISSION : (entry - priceAtRes) * PNL_PER_POINT - COMMISSION;
        await query(`UPDATE active_setups SET status='RESOLVED', resolution=$2, resolution_method=$3, actual_pnl=$4, price_at_resolution=$5, resolved_at=$6, updated_at=NOW() WHERE id=$1 AND status=$7`,
          [row.id, resolution, method, Math.round(pnl * 100) / 100, priceAtRes, resolvedAt, statusMatch]);
        if (statusMatch === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution });
        count++;
      }
      continue;
    }

  // Custom resolution for OVERNIGHT_ORDERFLOW_LONG/SHORT -- see
  // server/services/overnightOrderflowEntryDetector.js header. Same shape as IB_LOW_PNR above:
  // a real bar-walk stop check, then TIMEOUT_EXIT at expires_at (the calibration's own chosen
  // exit clock-time, self-recalibrating -- NOT a fixed bar count). t1_level is an unreachable
  // informational placeholder, never checked.
    if (row.setup_type.startsWith('OVERNIGHT_ORDERFLOW_')) {
      const stop = row.stop_level;
      if (entry == null || stop == null) continue;
      const long = row.setup_type.endsWith('_LONG');
      let lockArmed = false;
      if (isLockEnabledForSetup(row.setup_type) && row.origin_status === 'ACTIVE' && statusMatch === 'ACTIVE') {
        const filledStopQ = await query(
          `SELECT avg_fill_price::float AS avg_fill_price FROM order_placements WHERE setup_id = $1 AND purpose = 'STOP' AND status = 'FILLED' ORDER BY id DESC LIMIT 1`,
          [row.id]
        );
        if (filledStopQ.rows.length > 0) {
          const rFill = await resolveOvnSetupFromBrokerStopFill(row.id, { stopAvgFillPrice: filledStopQ.rows[0].avg_fill_price });
          if (rFill.resolved) {
            if (io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution: rFill.row?.resolution || 'STOP_HIT' });
            count++;
            continue;
          }
          // Broker STOP already filled, but broker_pnl is still NULL (waiting on fillPriceRepair); do not overwrite with TIME_EXPIRED / -400pt STOP_HIT.
          continue;
        }
        lockArmed = await isOvnLockArmed(row.id);
      }
      const barsSinceFired = await query(`
        SELECT ts::text as ts, high::float, low::float, close::float
        FROM price_bars_primary WHERE symbol='NQ' AND ts > $1 AND ts <= $2 ORDER BY ts ASC
      `, [row.fired_at, nowEt]);
      let resolution = null, priceAtRes = null, resolvedAt = null, method = null;
      if (!lockArmed) for (const bar of barsSinceFired.rows) {
        const stopHit = long ? bar.low <= stop : bar.high >= stop;
        if (stopHit) { resolution = 'STOP_HIT'; method = 'PRICE_CLEAN'; priceAtRes = stop; resolvedAt = bar.ts; break; }
      }
      if (!resolution && row.expires_at && nowEt >= row.expires_at && barsSinceFired.rows.length > 0) {
        const lastBar = barsSinceFired.rows[barsSinceFired.rows.length - 1];
        resolution = 'TIME_EXPIRED'; method = 'TIMEOUT_EXIT'; priceAtRes = lastBar.close; resolvedAt = lastBar.ts;
      }
      if (resolution) {
        const pnl = long ? (priceAtRes - entry) * PNL_PER_POINT - COMMISSION : (entry - priceAtRes) * PNL_PER_POINT - COMMISSION;
        await query(`UPDATE active_setups SET status='RESOLVED', resolution=$2, resolution_method=$3, actual_pnl=$4, price_at_resolution=$5, resolved_at=$6, updated_at=NOW() WHERE id=$1 AND status=$7`,
          [row.id, resolution, method, Math.round(pnl * 100) / 100, priceAtRes, resolvedAt, statusMatch]);
        if (statusMatch === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution });
        count++;
      }
      continue;
    }

  // Custom resolution for ABSORPTION_LONG: "did price move up meaningfully?"
    if (row.setup_type === 'ABSORPTION_LONG') {
      const stop = row.stop_level;
      const t1 = row.t1_level;
      if (entry == null || stop == null) continue;
      const px = await getCurrentPrice('NQ', 'resolveSetupsByPrice.ABSORPTION_LONG');
      if (!px) continue;
      const stopHit = px <= stop;
      const targetHit = t1 && px >= t1;
      if (stopHit) {
        const pnl = (stop - entry) * PNL_PER_POINT - COMMISSION;
        await query(`UPDATE active_setups SET status='RESOLVED', resolution='STOP_HIT', resolution_method='PRICE_CLEAN', actual_pnl=$2, resolved_at=NOW(), updated_at=NOW() WHERE id=$1 AND status=$3`, [row.id, Math.round(pnl * 100) / 100, statusMatch]);
        if (statusMatch === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution: 'STOP_HIT' });
        count++;
      } else if (targetHit) {
        const pnl = (t1 - entry) * PNL_PER_POINT - COMMISSION;
        await query(`UPDATE active_setups SET status='RESOLVED', resolution='TARGET_HIT', resolution_method='PRICE_CLEAN', actual_pnl=$2, price_at_resolution=$3, resolved_at=NOW(), updated_at=NOW() WHERE id=$1 AND status=$4`, [row.id, Math.round(pnl * 100) / 100, px, statusMatch]);
        if (statusMatch === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution: 'TARGET_HIT' });
        count++;
      }
      continue;
    }

    // Direction resolution (all remaining branches below need it; ABSORPTION_LONG above
    // doesn't and always `continue`s before reaching here). A null result means the row's
    // name and its own stop/t1 levels disagree, or a price level is missing -- exclude
    // rather than silently guess (see resolveDirection()'s own header comment). This is a
    // real anomaly, not expected noise, so it's logged loudly, not just skipped quietly --
    // a systematic inversion (a future setup type inserted with flipped levels) must stay
    // visible, not become a permanent silent gap (CLAUDE.md no-dead-ends rule).
    const direction = resolveDirection(row);
    if (direction === null) {
      console.warn(`[resolveSetupsByPrice] DIRECTION_UNRESOLVABLE id=${row.id} ${row.setup_type} stop=${row.stop_level} t1=${row.t1_level} -- name/price direction disagreement or missing price levels. Skipping this poll, will retry next poll.`);
      continue;
    }
    const long = direction === 'LONG';

    // Custom resolution for COIL_SURGE: "did price move toward VWAP?"
    if (row.setup_type.startsWith('COIL_SURGE')) {
      const stop = row.stop_level;
      const t1 = row.t1_level;
      if (entry == null || stop == null || t1 == null) continue;
      const targetDist = Math.abs(t1 - entry);
      const px = await getCurrentPrice('NQ', 'resolveSetupsByPrice.COIL_SURGE');
      if (!px) continue;
      const currentDist = Math.abs(px - t1);
      const reverted = currentDist < targetDist * 0.5;
      const stopHit = long ? px <= stop : px >= stop;
      if (stopHit) {
        const pnl = (long ? (stop - entry) : (entry - stop)) * PNL_PER_POINT - COMMISSION;
        await query(`UPDATE active_setups SET status='RESOLVED', resolution='STOP_HIT', resolution_method='PRICE_CLEAN', actual_pnl=$2, resolved_at=NOW(), updated_at=NOW() WHERE id=$1 AND status=$3`, [row.id, Math.round(pnl * 100) / 100, statusMatch]);
        if (statusMatch === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution: 'STOP_HIT' });
        count++;
      } else if (reverted) {
        const revertPts = Math.abs(px - entry);
        const pnl = revertPts * PNL_PER_POINT - COMMISSION;
        await query(`UPDATE active_setups SET status='RESOLVED', resolution='TARGET_HIT', resolution_method='VWAP_REVERT', actual_pnl=$2, price_at_resolution=$3, resolved_at=NOW(), updated_at=NOW() WHERE id=$1 AND status=$4`, [row.id, Math.round(pnl * 100) / 100, px, statusMatch]);
        if (statusMatch === 'ACTIVE' && io) io.emit('setup-resolved', { setupId: row.id, setupType: row.setup_type, resolution: 'TARGET_HIT' });
        count++;
      }
      continue;
    }

    // Level scalps and VWAP magnet resolve via standard target/stop logic below
    const stop = row.stop_level;
    const t1 = row.t1_level;
    if (entry == null || stop == null || t1 == null) continue;
    if (long && t1 <= entry) continue;
    if (!long && t1 >= entry) continue;

    // Fetch starts at the earliest fire MINUTE (not fired_at) so a sibling's fire-minute bar is
    // available to its fill gate below; every non-sibling row still starts strictly after
    // fired_at. NOTE (DeepSeek review, 2026-09-25): a Globex-origin sibling (detectGlobexSetup's
    // own non-first cluster candidates, also is_cluster_primary=false) enters at currentPrice, so
    // its fill gate below is a harmless no-op (fillIdx always 0) -- but its walk window still
    // widens to the fire minute, a minor calibration-only drift for that population, not a
    // correctness issue (confirmed no wrong entry-price application).
    const isSibling = row.is_cluster_primary === false;
    const fireMinute = `${row.fired_at.slice(0, 16)}:00`;
    const bars = { rows: sharedBarsRows.filter(b => (isSibling ? b.ts >= fireMinute : b.ts > row.fired_at)) };

    // Cluster-sibling fill gate (2026-09-25, RESEARCH_CLAIM
    // sibling_phantom_fill_inflates_shadow_ev_20260925). A sibling enters at its OWN level, which
    // sits further into the move than the touch price -- a resting limit, not a fill. The walk
    // below used to start at fired_at regardless, crediting ~12% of siblings with outcomes
    // (mostly TARGET_HIT) on an entry price that never traded. Now the walk starts at the first
    // bar that trades through the entry, INCLUDING the fire-minute bar (DeepSeek design critique
    // 2026-09-25: excluding it misclassifies ~1,000 real fire-minute fills as unfilled; the
    // cost is a documented <60s sub-minute ambiguity, since 1-min bars can't separate pre- from
    // post-fire prices inside that minute). No fill by expires_at -> NOT_FILLED,
    // actual_pnl NULL (no position ever existed). Primaries enter at the touch price and are
    // untouched by this.
    if (isSibling) {
      const fillIdx = bars.rows.findIndex(b => (long ? b.low <= entry : b.high >= entry));
      if (fillIdx < 0) {
        if (row.expires_at && nowEt >= row.expires_at) {
          await query(`UPDATE active_setups SET status='EXPIRED', resolution='NOT_FILLED', resolution_method='SIBLING_UNFILLED',
                         actual_outcome='NOT_FILLED', actual_pnl=NULL, resolved_at=NOW(), updated_at=NOW()
                       WHERE id=$1 AND status=$2`, [row.id, statusMatch]);
          // Every other resolution branch below emits on ACTIVE (DeepSeek review, 2026-09-25) --
          // without this, an ACTIVE sibling that never fills sits stale on the frontend until
          // the next poll's own fetch.
          if (statusMatch === 'ACTIVE' && io) io.emit('setup-expired', { setupId: row.id, setupType: row.setup_type, resolution: 'NOT_FILLED' });
          count++;
        }
        continue;
      }
      if (fillIdx > 0) bars.rows = bars.rows.slice(fillIdx);
    }

    // Post-entry exit-signal tracking for open GLOBEX_FLUSH_* positions (part 1 of
    // OPEN_DECISION wire_flush_post_entry_exit_signals_globex, 2026-09-02): persists the
    // HYPOTHETICAL $ if range-expansion-slope / volume-rollover had been followed instead of
    // the real target, independent per mechanism, never touching this row's real actual_pnl/
    // resolution below. Real (ACTIVE/SHADOW) origin only -- BACKFILL/UNKNOWN rows never fire
    // live so tracking them would just be noise. Reuses detectPostEntryExitSignals()
    // (scripts/pilot_exits_extended.mjs) unchanged -- the exact function this session's
    // RESEARCH_CLAIM findings were derived from, not a re-coded copy. `WHERE id=$1 AND
    // post_entry_exit_signals->'<mechanism>' IS NULL`-equivalent gate (checked in JS below via
    // `existingSignals`) means each mechanism is recorded at most once per trade.
    if (row.setup_type.startsWith('GLOBEX_FLUSH') && (row.origin_status === 'ACTIVE' || row.origin_status === 'SHADOW')) {
      const existingSignals = row.post_entry_exit_signals || {};
      if (!existingSignals.range_slope || !existingSignals.vol_rollover) {
        const mode = row.setup_type.includes('REVERSAL') ? 'REVERSAL' : 'CONTINUATION';
        const postBars = bars.rows.map(b => ({ ...b, volume: (b.bid_volume || 0) + (b.ask_volume || 0) }));
        const volBaseline = await getTouchQualityBaseline(row.trade_date);
        const fires = detectPostEntryExitSignals({ postBars, isLong: long, entryPrice: entry, mode }, volBaseline);
        const toPersist = {};
        if (fires.range_slope && !existingSignals.range_slope) toPersist.range_slope = fires.range_slope;
        if (fires.vol_rollover && !existingSignals.vol_rollover) toPersist.vol_rollover = fires.vol_rollover;
        if (Object.keys(toPersist).length) {
          await query(
            `UPDATE active_setups SET post_entry_exit_signals = COALESCE(post_entry_exit_signals, '{}'::jsonb) || $2::jsonb, updated_at=NOW() WHERE id=$1`,
            [row.id, JSON.stringify(toPersist)]
          ).catch(() => {});
        }
      }
    }

    // Breakeven-then-trail (docs/SCALEOUT_RUNNER_SPEC.md): a non-null runner_trail_width
    // marks this row as using the dynamic path-dependent exit instead of the plain
    // fixed-stop/fixed-target logic below. All 6 wired _TRAIL variants attempt to set
    // this (CONDITIONAL_VARIANTS, server/config/setupTypes.js) -- comment corrected
    // 2026-08-24, was stale since the other 5 were wired 2026-07-21.
    const trailWidth = row.runner_trail_width;
    // FIXED 2026-08-24 (user-flagged: 3 of 6 wired trail variants showing
    // runner_trail_width IS NULL on every real fire, session-start invariant alert).
    // Root cause confirmed via a fresh run of scripts/backtest_breakeven_trail.mjs:
    // 5 of 6 wired variants genuinely fail its statistical guardrails today (OOS/
    // plateau-robustness checks), not a stale-schedule or code bug -- the calibration
    // script is working correctly, the trail width just isn't validated for these yet.
    // Until (if ever) one clears that bar, a null trailWidth here silently falls
    // through to the shared plain-bank branch below and resolves identically to a
    // trade that was never trail-eligible at all -- indistinguishable in the data.
    // This flag makes that visible (see the two PRICE_CLEAN sites below) instead of
    // leaving it a silent, undetectable dead mechanism.
    const trailCalibrationMissing = trailWidth == null && CONDITIONAL_VARIANTS[row.setup_type]?.trailSignalName != null;
    // Bank-vs-extend (promote_stackvol_to_tracked_setup, 2026-07-27): a non-null
    // extend_target_level marks this row (STACK_VOL_BREAK_LIVE_LONG/SHORT only, as of
    // 2026-07-27) as using the dynamic bars-to-target exit below instead of the plain
    // fixed-stop/fixed-target logic. Mutually exclusive with trailWidth -- no setup_type
    // sets both columns.
    const extendTarget = row.extend_target_level;
    // Wider-target-on-fast-resolving-trades (docs/OPEN_THREADS.md 2026-08-17,
    // OPEN_DECISION runner_wider_target_mechanism_build_spec): a non-null wider_target_mult
    // marks this row as using the dynamic wider-target exit below instead of the plain
    // fixed-stop/fixed-target logic. WIRED TO ACTIVE 2026-08-24 (explicit user decision,
    // real 19-day SHADOW track record: 53 armed trades, net +$1,071.75 vs plain-bank-at-T1)
    // -- set at insert time regardless of origin_status now (see the INSERT sites). This IS
    // where real capital exposure begins for this mechanism -- it changes the actual
    // stop/target of a real, user-visible trade, not just a size hint. Mutually exclusive
    // with trailWidth/extendTarget -- no setup_type row sets more than one of the three.
    const widerTargetMult = row.wider_target_mult;
    // Breakeven-stop-on-order-flow-rejection (promoted live 2026-09-21, server/services/
    // breakevenStopWalker.js). Mutually exclusive with the three dynamic-exit mechanisms
    // above -- per DeepSeek's 2026-09-21 design critique (F2), the backing research only ever
    // validated BE against the ORIGINAL fixed stop/target; composing it with a widened target
    // or a trailing stop is an untested combination, so BE only engages when NONE of the other
    // three are set on this row (mirrors their own existing pairwise-exclusivity invariant).
    const breakevenStopEligible = BREAKEVEN_STOP_LIVE.enabled && row.breakeven_stop_eligible === true
      && trailWidth == null && extendTarget == null && widerTargetMult == null;

    let resolution = null, resolvedAt = null, priceAtRes = null, method = null;
    let runMfe = 0, runMae = 0, barCount = 0;
    // Bar-6 checkpoint (RESEARCH_CLAIM engagement_bar6_worst_point_passed,
    // docs/OPEN_THREADS.md 2026-07-23): among touches still undecided (not stopped or
    // targeted) 6 bars after entry, whether the worst adverse excursion already happened
    // (bars 0-2, "recovering") vs is still fresh (bars 3-6, "deteriorating") cleanly
    // separates real outcomes on every payoff dimension. Informational only, same
    // convention as touch_quality just below — never affects resolution/pnl/entry. Does
    // NOT delay or gate the original entry alert (user explicitly did not want to risk
    // missing the fast, clean winners that make up most of the touch population).
    // Trail-mechanism state — recomputed from scratch on every poll (this function
    // already re-walks the full bar range from fired_at every call, same as MAE/MFE
    // above), never resumed from a saved cursor. Written back at the end regardless of
    // whether the row terminally resolves this poll, purely so the frontend card can
    // show "armed, trailing" (docs/SCALEOUT_RUNNER_SPEC.md §7) — never read as input.
    let armedAt = null, peakPrice = null, trailStopPrice = null;
    // Bank-vs-extend state -- same re-derive-from-scratch-every-poll convention as the
    // trail state above. `extending` flips true once the original t1 is reached in a
    // "grinding" 10-25 bar window (RESEARCH_CLAIM path_quality_bars_to_target_predicts_
    // continuation); false the whole way through for a fast (<=9 bar) bank or a slow
    // (>25 bar, unvalidated-to-extend) arrival, both of which just take t1 normally.
    let extending = false;
    // Wider-target state -- same re-derive-from-scratch-every-poll convention as the trail
    // and bank-vs-extend state above. `widening` flips true once T1 is reached within
    // MAX_BARS_TO_T1_FOR_WIDER bars of fired_at (matches the bars_to_resolution<=4 backtest
    // population exactly, see server/services/widerTargetWalker.js's own header); false the
    // whole way through for a slower arrival, which just takes t1 normally.
    let widerTargetState = { widening: false };
    // Step-trail shadow state — same re-derive-from-scratch-every-poll convention as every
    // other state above. Independent of widerTargetState (its own composed inner copy, see
    // server/services/stepTrailWalker.js) so tracking it can NEVER influence the REAL
    // resolution/method/priceAtRes this loop computes — purely observational. Only ever
    // updated inside the widerTargetMult branch below.
    let stepTrailShadowState = { inner: { widening: false }, ratcheting: false, currentStop: null, highestMfe: null };
    let stepTrailShadowResolution = null;
    let stepTrailShadowArmedAt = null;
    let stepTrailShadowDisabled = false;
    // T1-floor runner shadow state (2026-09-25, PROVISIONAL -- RESEARCH_CLAIM
    // t1floor_runner_positive_slow_population_20260925). No arming phase (unlike step-trail/
    // pitch-catch, which wait for the EXISTING wider-target mechanism to arm first) -- this
    // mechanism applies to the SLOW/plain PRICE_CLEAN population those two never see at all, so
    // it's tracked in the GENERIC terminal branch below, not the widerTargetMult branch above.
    // Same independence/observational guarantees: a fully separate JSONB column, never
    // influences the REAL resolution/method/priceAtRes this loop computes.
    let t1FloorShadowResolution = null;
    let t1FloorShadowDisabled = !T1_FLOOR_SHADOW.enabled;
    // Breakeven-stop live state — same re-derive-from-scratch-every-poll convention as every
    // other mechanism above. `baseline` (volume z-score baseline) is fetched once per row,
    // lazily, only if this row is actually eligible -- a DB call inside the per-bar loop would
    // be wasteful and against this file's own "fetch once per row" convention (matches
    // touch_quality's own dateCache-style single fetch elsewhere in this file). If the fetch
    // fails, `beDisabled` is set and this row falls through to the plain fixed-stop/target
    // path below for its entire remaining life -- never mid-trade, decided once up front.
    let beState = { pendingPush: null, armed: false, armedAtTs: null, breakevenStop: null, sawRejection: false, pushEvaluated: false };
    let beBaseline = null, beDisabled = false, beCounterfactualResolution = null;
    // FIXED 2026-08-30 (user-flagged, real Overnight/Globex PD_POC_FADE_SHORT fire): computed
    // once per row (not per bar) and fed into every session-end check below. row.fired_at is
    // already ::text-cast (this file's standard convention). See
    // server/services/sessionBoundary.js's isPastMechanismSessionEnd() for the incident this
    // closes -- all three exit mechanisms below independently hand-rolled an RTH-only
    // `hour>=16` check that silently misjudged session-end for any Globex-fired trade.
    const firedMod = firedAtToMod(row.fired_at);

    if (breakevenStopEligible) {
      try {
        beBaseline = await getTouchQualityBaseline(row.trade_date);
        if (!beBaseline) beDisabled = true;
      } catch (e) {
        console.error('breakeven-stop baseline fetch error (non-critical, falling back to plain path for this row):', e.message);
        beDisabled = true;
      }
    }

    for (const bar of bars.rows) {
      barCount++;
      const favorable = long ? bar.high - entry : entry - bar.low;
      const adverse   = long ? entry - bar.low  : bar.high - entry;
      runMfe = Math.max(runMfe, favorable);
      runMae = Math.max(runMae, adverse);

      if (extendTarget != null) {
        // FIXED 2026-08-30 (see the firedMod comment above the bar loop) -- was
        // `bar.ts.slice(11,13) >= '16'`, RTH-only.
        const isSessionEnd = isPastMechanismSessionEnd(bar.mod, firedMod);
        const stopHit = long ? bar.low <= stop : bar.high >= stop;

        if (!extending) {
          const t1Hit = long ? bar.high >= t1 : bar.low <= t1;
          if (t1Hit && stopHit) {
            // Conservative: assume stop hit first (worst case), same convention as the
            // plain branch below.
            resolution = 'STOP_HIT'; method = 'SAME_BAR_STOP_FIRST';
            resolvedAt = bar.ts; priceAtRes = stop;
          } else if (stopHit) {
            resolution = 'STOP_HIT'; method = 'PRICE_CLEAN';
            resolvedAt = bar.ts; priceAtRes = stop;
          } else if (t1Hit) {
            const barsToTarget = barCount - 1; // 0 = reached on the very first bar, matches
                                                // pilot_path_quality_at_target.mjs's own convention
            if (barsToTarget <= 9) {
              // Fast arrival = climax spike -- bank now, extending destroyed value on backtest
              // (median -$135/trade on the fastest quartile).
              resolution = 'TARGET_HIT'; method = 'BANKED_FAST_ARRIVAL';
              resolvedAt = bar.ts; priceAtRes = t1;
            } else if (barsToTarget <= 25 && !isSessionEnd) {
              // Grinding arrival = real trend, rigor-clean +$34.75/trade median to extend.
              // Original stop_level is NEVER moved once extending -- the validated
              // FLAT_WIDE_150 design keeps the same stop throughout, it does not ratchet
              // to breakeven (unlike the trailWidth mechanism above, which is a different
              // exit design entirely).
              //
              // !isSessionEnd guard added 2026-08-18 (same bug class as widerTargetWalker.js's
              // B2 fix, docs/OPEN_THREADS.md 2026-08-18): without it, a t1Hit that qualifies
              // for extending AND lands on/after the 16:00 RTH-close bar would set
              // extending=true here and then ALSO get overwritten below by the
              // `if (!resolution && isSessionEnd)` MARK_TO_MARKET branch -- not a
              // contradictory return like the walker (this is a single mutable `resolution`
              // var, not a `{state, resolution}` pair), but the same underlying "arming with
              // zero session time left to benefit" mistake. Falls through to the BANKED_SLOW_
              // ARRIVAL branch below instead -- there's no time left to extend into, so bank
              // normally, same as the >25-bar case.
              extending = true;
            } else {
              // Two distinct paths land here, both banking the same way (DeepSeek code
              // review, 2026-08-18): (1) >25 bars -- only thinly positive on backtest, not
              // independently rigor-clean (see RESEARCH_CLAIM
              // path_quality_bars_to_target_predicts_continuation) -- the OPEN_DECISION this
              // mechanism implements only validated the 10-25 bar window as worth extending;
              // (2) a 10-25 bar arrival that lands on/after session end (!isSessionEnd guard
              // above) -- there's no session time left to benefit from extending, so it banks
              // here too rather than arming with nothing left to gain. BANKED_SLOW_ARRIVAL is
              // reused for both (no downstream consumer buckets by this string; the outcome
              // and actual_pnl are identical to any other bank-at-t1) rather than adding a
              // distinct method string with nothing to justify it.
              resolution = 'TARGET_HIT'; method = 'BANKED_SLOW_ARRIVAL';
              resolvedAt = bar.ts; priceAtRes = t1;
            }
          }
          if (!resolution && isSessionEnd) {
            resolution = 'TIME_EXPIRED'; method = 'MARK_TO_MARKET';
            resolvedAt = bar.ts; priceAtRes = bar.close;
          }
        } else {
          const extHit = long ? bar.high >= extendTarget : bar.low <= extendTarget;
          if (stopHit) {
            resolution = 'STOP_HIT'; method = 'EXTEND_STOP_HIT';
            resolvedAt = bar.ts; priceAtRes = stop;
          } else if (extHit) {
            resolution = 'TARGET_HIT'; method = 'EXTENDED_TARGET_HIT';
            resolvedAt = bar.ts; priceAtRes = extendTarget;
          } else if (isSessionEnd) {
            resolution = 'TIME_EXPIRED'; method = 'EXTEND_TIME_EXPIRED';
            resolvedAt = bar.ts; priceAtRes = bar.close;
          }
        }
        if (resolution) break;
        continue;
      }

      if (trailWidth != null) {
        // bar.ts is ET wall-clock TEXT (see the fired_at comment atop this function).
        // Delegates to the shared step function (server/services/breakevenTrailWalker.js,
        // extracted 2026-08-10, roadmap Phase 3 I4) instead of an inline reimplementation
        // — the exact same function is exercised by
        // scripts/test_breakeven_trail_walker_synthetic.mjs's synthetic price paths, so
        // "the trail mechanism works" is now a provable, re-runnable claim about this
        // live code path itself, not just about scripts/backtest_breakeven_trail.mjs's
        // separate simulation. Byte-behavior-identical to the prior inline version
        // (matches backtest_breakeven_trail.mjs's own simulation exactly, including the
        // same-bar-arm-and-breach scratch case — resolution_method strings kept <=20
        // chars, see the shared module's own header for the VARCHAR(20) history).
        const step = stepBreakevenTrail(
          { armedAt, peakPrice, trailStopPrice },
          bar,
          { entry, stop, t1, trailWidth, long, firedMod }
        );
        armedAt = step.state.armedAt;
        peakPrice = step.state.peakPrice;
        trailStopPrice = step.state.trailStopPrice;
        if (step.resolution) {
          resolution = step.resolution.resolution;
          method = step.resolution.method;
          resolvedAt = bar.ts;
          priceAtRes = step.resolution.priceAtRes;
        }
        if (resolution) break;
        continue;
      }

      if (widerTargetMult != null) {
        // bar.ts is ET wall-clock TEXT (see the fired_at comment atop this function).
        // Delegates to the shared step function (server/services/widerTargetWalker.js),
        // same "exercised by its own synthetic test, not a separate simulation" convention
        // as the trailWidth branch above. widerTarget is computed from THIS row's own
        // t1_level distance (not a shared per-setup_type constant) — matches
        // scratch/velocity_fast_wider_target_bounded_live_gate.mjs's backtested convention
        // exactly. 4-bar eligibility window matches bars_to_resolution<=4 (the population
        // RESEARCH_CLAIM velocity_fast_wider_target_positive_provisional was tested and
        // cross-family-validated against) — same class of backtest-derived bar-count
        // literal as the extendTarget branch's own 9/25 cutoffs above, not a fresh guess.
        const t1Distance = Math.abs(t1 - entry);
        const widerTarget = long ? entry + t1Distance * widerTargetMult : entry - t1Distance * widerTargetMult;
        // Pressure gate (2026-08-24, RESEARCH_CLAIM wider_target_pressure_gate_vs_always_extend):
        // buying/selling imbalance on THIS bar — only actually consulted by stepWiderTarget()
        // on the bar where T1 first hits, harmless to compute every bar since it's just a
        // ratio of two already-selected columns (sharedBarsRows includes bid_volume/ask_volume).
        const barTotalVol = (bar.bid_volume || 0) + (bar.ask_volume || 0);
        const pressureReading = barTotalVol > 0
          ? ((long ? bar.ask_volume : bar.bid_volume) - (long ? bar.bid_volume : bar.ask_volume)) / barTotalVol
          : null;
        const step = stepWiderTarget(
          widerTargetState,
          bar,
          {
            entry, stop, t1, widerTarget, long, barCount, maxBarsToT1: MAX_BARS_TO_T1_FOR_WIDER, firedMod,
            pressureReading, pressureThreshold: widerTargetPressureThreshold,
          }
        );
        widerTargetState = step.state;
        if (step.resolution) {
          resolution = step.resolution.resolution;
          method = step.resolution.method;
          resolvedAt = bar.ts;
          priceAtRes = step.resolution.priceAtRes;
        }

        // Step-trail shadow (Opus Audit #12, 2026-09-04) — observation-only, computed on
        // the SAME bar this real branch already fetched, using a fully independent state
        // object (never feeds back into resolution/method/priceAtRes above). Deliberately
        // NOT gated on `if (resolution) break` below — this call must still run on the
        // exact bar the real path resolves, since that's the bar the ratchet crossing (if
        // any) actually happens on. Fails closed: if no calibration exists yet, stepSize is
        // never computed and this whole block is skipped, matching stepWiderTarget()'s own
        // null-pressureThreshold no-op convention.
        // Wrapped defensively (matches the touch-quality side-effect block's own convention
        // elsewhere in this function) -- this is non-critical, observation-only, and must
        // NEVER be able to throw its way into blocking the REAL resolution logic below for
        // this row or any other row in this same poll.
        if (stepTrailCalib != null && !stepTrailShadowResolution && !stepTrailShadowDisabled) {
          try {
            const riskDist = Math.abs(widerTarget - entry);
            const effectiveBase = Math.max(riskDist, stepTrailCalib.p10BaseFloor);
            const stepSize = stepTrailCalib.frac * effectiveBase;
            const shadowStep = stepStepTrail(
              stepTrailShadowState,
              bar,
              {
                entry, stop, t1, widerTarget, long, barCount, maxBarsToT1: MAX_BARS_TO_T1_FOR_WIDER, firedMod,
                pressureReading, pressureThreshold: widerTargetPressureThreshold, stepSize,
              }
            );
            stepTrailShadowState = shadowStep.state;
            if (stepTrailShadowState.ratcheting && stepTrailShadowArmedAt == null) stepTrailShadowArmedAt = bar.ts;
            if (shadowStep.resolution) stepTrailShadowResolution = { ...shadowStep.resolution, resolvedAt: bar.ts };
          } catch (e) {
            // Leave stepTrailShadowResolution null (never written inline) and stop retrying
            // for THIS row only -- the follow-up completeStepTrailShadows() pass re-derives
            // the whole shadow from scratch independently anyway, so nothing is lost by
            // giving up here rather than risking a state-corrupted retry on the next bar.
            console.error('step-trail shadow computation error (non-critical, skipping shadow for this row):', e.message);
            stepTrailShadowDisabled = true;
          }
        }

        if (resolution) break;
        continue;
      }

      if (breakevenStopEligible && !beDisabled) {
        try {
          // barCount was already incremented (1-based) at the top of this loop, so
          // bars.rows.length - barCount is exactly the count of bars strictly after this one
          // in the currently-fetched array -- see stepBreakevenStop()'s own header for why
          // this must match the offline classifier's "i <= L-3" candidate-position bound.
          const step = stepBreakevenStop(beState, bar, { entry, stop, t1, long, baseline: beBaseline, barsRemainingAfter: bars.rows.length - barCount });
          beState = step.state;
          if (step.resolution) {
            resolution = step.resolution.resolution;
            method = step.resolution.method;
            resolvedAt = bar.ts;
            priceAtRes = step.resolution.priceAtRes;
          }
          // Plain-path counterfactual -- ALWAYS computed on the same real bars, completely
          // independent of whatever beState/armed actually did, so a later analysis can
          // always answer "what would have happened without BE" for this row, whether or not
          // BE ever actually armed. Per the user's own request (2026-09-21) that this be
          // available for comparing BE's effect against any future risk-management mechanism,
          // not just for BE's own promotion decision. Never influences the REAL
          // resolution/method/priceAtRes above.
          if (!beCounterfactualResolution) {
            const cfStopHit = long ? bar.low <= stop : bar.high >= stop;
            const cfTargetHit = long ? bar.high >= t1 : bar.low <= t1;
            if (cfStopHit) beCounterfactualResolution = { resolution: 'STOP_HIT', priceAtRes: stop, resolvedAt: bar.ts };
            else if (cfTargetHit) beCounterfactualResolution = { resolution: 'TARGET_HIT', priceAtRes: t1, resolvedAt: bar.ts };
          }
          if (resolution) break;
          continue;
        } catch (e) {
          // Per this file's own established convention (see the try/catch blocks above),
          // isolate a failure to THIS row only. Unlike the observation-only shadows, BE is the
          // REAL resolution path for this row once eligible -- freeze beDisabled and fall
          // through to the plain path below for the rest of this row's remaining bars. This DOES
          // revert the effective stop back to the original (wider) one -- confirmed safe, not
          // just "less surprising," per DeepSeek's 2026-09-21 code review: stepBreakevenStop()
          // is pure arithmetic over an already-validated baseline (guarded above), so it has no
          // realistic throw point; state is re-derived from scratch every poll (no saved cursor
          // to corrupt); and reverting to the original stop is the CONSERVATIVE direction to
          // fail in (degrades to pre-promotion behavior, never a surprise tighter stop-out).
          console.error('breakeven-stop live computation error (non-critical, falling back to plain path for the rest of this trade):', e.message);
          beDisabled = true;
        }
      }

      const t1Hit = long ? bar.high >= t1 : bar.low <= t1;
      const stopHit = long ? bar.low <= stop : bar.high >= stop;
      if (t1Hit && stopHit) {
        // Conservative: assume stop hit first (worst case for the trader)
        resolution = 'STOP_HIT';
        method = 'SAME_BAR_STOP_FIRST';
        resolvedAt = bar.ts;
        priceAtRes = stop;
        break;
      } else if (t1Hit) {
        resolution = 'TARGET_HIT';
        // TRAIL_UNCALIBRATED (2026-08-24): this row was designated a _TRAIL variant but
        // has no working runner_trail_width -- see trailCalibrationMissing above. Fits
        // resolution_method's VARCHAR(20) (19 chars) -- checked, not assumed, per this
        // codebase's own VARCHAR-overflow history.
        method = trailCalibrationMissing ? 'TRAIL_UNCALIBRATED' : 'PRICE_CLEAN';
        resolvedAt = bar.ts;
        priceAtRes = t1;

        // T1-floor runner shadow (2026-09-25, PROVISIONAL -- see t1FloorRunnerWalker.js's
        // header). Scoped to the exact population backtested (method==='PRICE_CLEAN' --
        // excludes TRAIL_UNCALIBRATED, a separate known-broken mechanism state). Tries the
        // already-fetched remaining bars in THIS poll first (barCount is 1-based, so
        // bars.rows.slice(barCount) is every bar strictly after the one that just resolved --
        // same convention documented in velocity_wider_target_t1floor_vs_origstop.mjs); whatever
        // is still unresolved (still running as of "now") is picked up by
        // completeT1FloorRunnerShadows() on a later poll, same two-part architecture as the
        // step-trail/pitch-catch shadows above. Never influences resolution/method/priceAtRes
        // set just above -- fully independent, try/catch-isolated, non-critical.
        if (method === 'PRICE_CLEAN' && !t1FloorShadowDisabled) {
          try {
            const ft = long ? entry + WIDER_TARGET_MULT * Math.abs(t1 - entry) : entry - WIDER_TARGET_MULT * Math.abs(t1 - entry);
            let floorState = {};
            for (const laterBar of bars.rows.slice(barCount)) {
              const floorStep = stepT1FloorRunner(floorState, laterBar, { t1, ft, long, firedMod });
              floorState = floorStep.state;
              if (floorStep.resolution) { t1FloorShadowResolution = { ...floorStep.resolution, resolvedAt: laterBar.ts }; break; }
            }
          } catch (e) {
            console.error('t1-floor-runner shadow computation error (non-critical, retrying next poll via completion pass):', e.message);
            t1FloorShadowDisabled = true;
          }
        }
        break;
      } else if (stopHit) {
        resolution = 'STOP_HIT';
        method = trailCalibrationMissing ? 'TRAIL_UNCALIBRATED' : 'PRICE_CLEAN';
        resolvedAt = bar.ts;
        priceAtRes = stop;
        break;
      }
    }

    // Persist the bar-6 checkpoint once bars 0-6 have actually been observed (the loop
    // above only reaches barCount>=7 for a touch that's genuinely still undecided at that
    // point — a fast STOP_HIT/TARGET_HIT breaks the loop earlier, which correctly means no
    // checkpoint is written, matching the research population exactly). Never overwritten
    // once set (WHERE bar6_checkpoint IS NULL), same convention as touch_quality below.
    //
    // Consolidated 2026-07-27 (formalize_trade_management_as_first_class_system): this used
    // to track worstAdverse6/worstAdverseBarIdx6/bar6Close inline, a second, independent
    // reimplementation of the exact same worst-bar-index-of-adverse-excursion logic already
    // in computeBar6Checkpoint() (maeMfeReplay.js, used by every backtest/verification
    // script). Both are mathematically equivalent (same argmax, same tie-break), but two
    // copies of one calculation is exactly the reimplementation-drift risk this codebase has
    // been burned by before — and in fact WAS the root cause of the persisted-vs-recomputed
    // mismatch found 2026-07-26 (bar6_checkpoint_persisted_vs_recomputed_mismatch, 3/121
    // rows, ~2.5%). `bars.rows` (the full bar array from fired_at) is already available
    // before this loop starts, so calling the shared function directly needs no restructure
    // of the main STOP_HIT/TARGET_HIT walk above — just one call after it, gated the same way
    // (barCount>=7 means the walk reached bar 7 without an early resolution breaking it).
    //
    // bar6_exit_recommended (added 2026-07-26) — RESEARCH_CLAIM
    // target_distance_predictor_real_data_validation_cleared: the frozen exit rule
    // (targetDistFraction < 0.873, computeExitRuleAtBar6 in maeMfeReplay.js) cleared its
    // N>=20 real-data validation bar (N=57, +$1,260 live-confirmed) — user asked for this to
    // become a distinct, more assertive "EXIT NOW" recommendation, not folded into the
    // existing passive RECOVERING/DETERIORATING badge. Still purely informational: this
    // system has no order/broker execution capability at all, so it can never auto-close a
    // position — only ever a stronger-worded recommendation than the existing checkpoint.
    if (barCount >= 7) {
      const bar6 = computeBar6Checkpoint(bars.rows, entry, stop, t1, long ? 'LONG' : 'SHORT', PNL_PER_POINT, COMMISSION);
      if (bar6) {
        await query(
          `UPDATE active_setups SET bar6_checkpoint=$2, bar6_exit_recommended=$3, updated_at=NOW() WHERE id=$1 AND bar6_checkpoint IS NULL`,
          [row.id, bar6.status, bar6.ruleSaysExit]
        ).catch(() => {});
      }
    }

    // Slow+deep adverse-grind early exit (RESEARCH_CLAIM slow_deep_adverse_grind_early_exit,
    // docs/SLOW_DEEP_EARLY_EXIT_SPEC.md, CONFIRMED 2026-08-30) -- same compute-once,
    // never-overwrite convention as bar6_checkpoint above, same `bars.rows` array. Unlike
    // bar6 (fixed bar-7 gate), this can trigger as early as bar 1 -- computeSlowDeepEarlyExit()
    // itself returns null until the trade genuinely crosses 75% of its own original stop
    // distance, so no extra barCount gate is needed here. Purely informational, same as
    // every other checkpoint in this loop -- this system has no order/broker execution
    // capability, so `slow_deep_exit_recommended` can never auto-close a position.
    {
      const slowDeep = computeSlowDeepEarlyExit(bars.rows, entry, stop, long ? 'LONG' : 'SHORT', getBetClass(row.setup_type));
      if (slowDeep) {
        await query(
          `UPDATE active_setups SET slow_deep_exit_speed=$2, slow_deep_exit_recommended=$3, updated_at=NOW() WHERE id=$1 AND slow_deep_exit_speed IS NULL`,
          [row.id, slowDeep.speed, slowDeep.ruleSaysExit]
        ).catch(() => {});
      }
    }

    // Cumulative-delta-confirmation badge (added 2026-07-28) — purely informational,
    // same "compute once, never overwrite" convention as bar6_checkpoint above. Scoped
    // exactly to what's been validated (RESEARCH_CLAIM cumulative_delta_confirms_
    // breakout_beyond_price_alone / cumulative_delta_confirms_fades_stronger_than_
    // breakout) — getDeltaConfirmationCategory() returns null for every setup_type NOT
    // covered (the "OTHER" session-structure family, Globex/overnight variants), so this
    // is a silent no-op for those until they have their own validated category. Does NOT
    // gate entry or adjust the target — both tested separately and failed
    // (pre_entry_cumulative_delta_no_entry_edge, target_extension_on_confirmation_not_actionable).
    {
      const deltaCategory = getDeltaConfirmationCategory(row.setup_type);
      const deltaThreshold = deltaCategory ? deltaCalib[deltaCategory] : null;
      if (deltaCategory && deltaThreshold != null) {
        const dc = classifyDeltaConfirmation(bars.rows, long ? 'LONG' : 'SHORT', entry, deltaThreshold);
        if (dc) {
          await query(
            `UPDATE active_setups SET delta_confirmation_state=$2, updated_at=NOW() WHERE id=$1 AND delta_confirmation_state IS NULL`,
            [row.id, dc.state]
          ).catch(() => {});
        }
      }
    }

    // Mark-to-market TIME_EXPIRED for the plain (non-trail) case: the trail branch
    // above already handles its own timeout via isSessionEnd, but this general branch
    // had no equivalent -- a setup that never hit stop/target just fell through to
    // expireStaleSetups() (a separate, later call in the same poll cycle), which force-
    // closes it with resolution='TIME_EXPIRED' and NEVER sets actual_pnl, leaving a
    // permanent null. Found 2026-07-20 while recovering 341 historical rows with this
    // exact shape (TRT_LONG/SHORT and 16 other setup_types) -- confirmed still live via
    // 42 more null rows, some fired as recently as 2026-07-17, proving this wasn't a
    // one-off from a deleted script but an ongoing structural gap. Fixed at the source:
    // once expires_at has passed and at least one real bar was seen, mark-to-market at
    // the last available bar's close instead of leaving the row for expireStaleSetups()
    // to null out. Genuinely bar-data-less rows (fired but price_bars_primary never got
    // a bar after) are left for expireStaleSetups() -- there's no price to mark against.
    if (!resolution && trailWidth == null && bars.rows.length > 0 && row.expires_at && nowEt >= row.expires_at) {
      const lastBar = bars.rows[bars.rows.length - 1];
      resolution = 'TIME_EXPIRED';
      // Same TRAIL_UNCALIBRATED tagging as the plain t1Hit/stopHit sites above -- this
      // row never got a working trail either, it just happened to time out instead of
      // hitting a level first.
      method = trailCalibrationMissing ? 'TRAIL_UNCALIBRATED' : 'MARK_TO_MARKET';
      resolvedAt = lastBar.ts;
      priceAtRes = lastBar.close;
    }

    // Touch-quality (order-flow) — informational only, side-effect UPDATE, never
    // influences resolution/pnl above or below. Fires once per setup, once its
    // calibrated reaction window has elapsed (or the setup resolves first,
    // whichever comes first). See server/services/touchQuality.js and
    // docs/OPEN_THREADS.md "Touch-quality" thread. Wrapped defensively — this is
    // non-critical, must never block real setup resolution if it throws.
    if (!row.touch_quality) {
      try {
        const calib = (await getTouchQualityCalib())[row.setup_type];
        const availableBars = resolution ? barCount : bars.rows.length;
        // Classify once the full calibrated window has elapsed, OR once the setup
        // resolves early (using whatever bars it actually got) — matches
        // scripts/calibrate_touch_quality.mjs's own windowing exactly. Previously
        // required availableBars >= calib.windowBars even when resolution had
        // already happened, so any trade resolving faster than its own type's
        // calibrated window (~25% of trades by construction, since the window is
        // that type's own p25 bars-to-resolution) got skipped this cycle, then
        // flipped to status='RESOLVED' and dropped out of the `active` query
        // forever — touch_quality stayed permanently NULL. Found in code review
        // 2026-07-15.
        if (calib && (resolution || availableBars >= calib.windowBars)) {
          const win = bars.rows.slice(0, Math.min(calib.windowBars, availableBars));
          let mae = 0, maeAtBar1 = null, maeAtWindowEnd = 0;
          win.forEach((bar, i) => {
            const adverse = long ? entry - bar.low : bar.high - entry;
            mae = Math.max(mae, adverse);
            if (i === 0) maeAtBar1 = mae;
            maeAtWindowEnd = mae;
          });
          const gaveFurtherGround = maeAtWindowEnd > (maeAtBar1 ?? 0) + 0.01;
          const baseline = await getTouchQualityBaseline(row.trade_date);
          const tq = classifyTouch({
            windowBars: win, direction: long ? 'LONG' : 'SHORT', baseline,
            highVolZCutoff: calib.highVolZCutoff, gaveFurtherGround,
          });
          if (tq) {
            await query(
              `UPDATE active_setups SET touch_quality=$2, touch_quality_vol_z=$3, updated_at=NOW() WHERE id=$1 AND touch_quality IS NULL`,
              [row.id, tq.bucket, Math.round(tq.maxVolZ * 100) / 100]
            );
          }
        }
      } catch (e) {
        console.error('touch-quality classification error (non-critical):', e.message);
      }
    }

    if (!resolution) {
      // Trail-eligible and armed but not yet resolved this poll: persist the in-progress
      // state purely for display (docs/SCALEOUT_RUNNER_SPEC.md §7 — the card should show
      // "armed, trailing Npt" once armedAt is set). Never read back as input — see the
      // comment on the `active` SELECT above.
      if (trailWidth != null && armedAt != null) {
        const newPeak = Math.round(peakPrice * 100) / 100;
        const newTrail = Math.round(trailStopPrice * 100) / 100;
        // Found 2026-07-27 (answering "how do I tell if a setup was modified"): this used
        // to fire unconditionally every ~15s poll while a trail is armed, regardless of
        // whether peak/trail actually moved -- if updated_at were added blindly here (as
        // it should be, to make updated_at a real "has this row changed" signal) it would
        // just track "last polled," not "actually ratcheted." Guarded so it's a no-op
        // (and updated_at stays put) when nothing has genuinely moved.
        await query(
          `UPDATE active_setups SET breakeven_armed_at=$2, runner_peak_price=$3, runner_trail_price=$4, updated_at=NOW()
           WHERE id=$1 AND (runner_peak_price IS DISTINCT FROM $3 OR runner_trail_price IS DISTINCT FROM $4 OR breakeven_armed_at IS DISTINCT FROM $2)`,
          [row.id, armedAt, newPeak, newTrail]
        ).catch(() => {});
      }
      // Bank-vs-extend eligible and now extending but not yet resolved this poll: persist
      // purely for display (so a future card can show "extending toward the wider target"),
      // same never-read-back-as-input convention as the trail state just above.
      if (extendTarget != null && extending) {
        await query(
          `UPDATE active_setups SET extend_decision='EXTENDING', updated_at=NOW() WHERE id=$1 AND extend_decision IS DISTINCT FROM 'EXTENDING'`,
          [row.id]
        ).catch(() => {});
      }
      continue;
    }

    // priceAtRes already holds the correct exit price for every resolution type above
    // (t1 for TARGET_HIT, stop for STOP_HIT, the ratcheted trail/breakeven price for
    // TRAIL_EXIT, the session-close price for TIME_EXPIRED) — one formula covers all of
    // them; this is not a behavior change for the pre-existing TARGET_HIT/STOP_HIT cases,
    // just a generalization to also cover the new trail-mechanism outcomes.
    const pnl = (long ? (priceAtRes - entry) : (entry - priceAtRes)) * PNL_PER_POINT - COMMISSION;

    // Step-trail shadow payload — only ever set when the real wider-target mechanism
    // actually armed (widerTargetState.widening===true at some point) AND the shadow ALSO
    // resolved within the same bars this poll already fetched. The far more common case
    // (armed but shadow still open when the real trade resolves) is deliberately left NULL
    // here and picked up by completeStepTrailShadows()'s follow-up pass on a later poll —
    // this row is about to leave the `active` WHERE status IN ('ACTIVE','SHADOW') query the
    // moment status flips to RESOLVED below, so there is no other chance to keep walking it
    // inline. Never touches resolution/method/actual_pnl/stop_level — observation-only.
    let stepTrailShadowPayload = null;
    try {
    if (widerTargetState.widening === true && stepTrailShadowResolution) {
      const shadowPts = long ? stepTrailShadowResolution.priceAtRes - entry : entry - stepTrailShadowResolution.priceAtRes;
      const shadowPnl = shadowPts * PNL_PER_POINT - COMMISSION;
      stepTrailShadowPayload = JSON.stringify({
        frac: stepTrailCalib.frac, armed_at: stepTrailShadowArmedAt,
        hypothetical_resolution: stepTrailShadowResolution.resolution, hypothetical_method: stepTrailShadowResolution.method,
        hypothetical_exit_price: stepTrailShadowResolution.priceAtRes, hypothetical_pnl: Math.round(shadowPnl * 100) / 100,
        real_pnl: Math.round(pnl * 100) / 100, delta: Math.round((shadowPnl - pnl) * 100) / 100,
        resolved_at: stepTrailShadowResolution.resolvedAt, completed_inline: true,
      });
    }
    } catch (e) {
      console.error('step-trail shadow payload error (non-critical, writing without it):', e.message);
      stepTrailShadowPayload = null;
    }

    // Breakeven-stop live payload -- written for every live-eligible row regardless of
    // whether BE actually armed, per DeepSeek's F4/F8 findings and the user's explicit
    // 2026-09-21 request: persist BOTH the real outcome and a plain-path counterfactual
    // (computed above, independent of beState) so a later analysis can always reconstruct
    // "what would have happened without BE" -- not just when this mechanism helped. `delta`
    // is oriented the same way the retrospective shadow always was (positive = BE-favorable),
    // so this stays directly comparable to any future mechanism's own delta on the same rows.
    // `live_active` distinguishes a row where BE actually changed the real outcome (armed AND
    // the counterfactual differs from the real path) from one where it was merely eligible.
    let breakevenStopLivePayload = null;
    try {
      if (breakevenStopEligible) {
        const cf = beCounterfactualResolution;
        let counterfactualPnl = null;
        if (cf) {
          const cfPts = long ? cf.priceAtRes - entry : entry - cf.priceAtRes;
          counterfactualPnl = Math.round((cfPts * PNL_PER_POINT - COMMISSION) * 100) / 100;
        }
        const realPnlRounded = Math.round(pnl * 100) / 100;
        breakevenStopLivePayload = JSON.stringify({
          eligible: true,
          disabled: beDisabled,
          classification: beDisabled ? null : (beState.armed ? 'REWARDED' : (beState.sawRejection ? 'REJECTED' : 'NO_PUSH')),
          armed_at: beState.armedAtTs,
          live_active: beState.armed && cf != null && cf.priceAtRes !== priceAtRes,
          real_resolution_method: method,
          real_pnl: realPnlRounded,
          counterfactual_resolution: cf?.resolution ?? null,
          counterfactual_pnl: counterfactualPnl,
          delta: counterfactualPnl != null ? Math.round((realPnlRounded - counterfactualPnl) * 100) / 100 : null,
        });
      }
    } catch (e) {
      console.error('breakeven-stop live payload error (non-critical, writing without it):', e.message);
      breakevenStopLivePayload = null;
    }

    // T1-floor runner shadow payload (2026-09-25, PROVISIONAL) -- unlike step-trail/pitch-catch,
    // NOT gated on widerTargetState.widening (this mechanism applies to the PLAIN PRICE_CLEAN
    // path those two never see -- see t1FloorRunnerWalker.js's header). Only set when the
    // already-fetched remaining bars in THIS poll were enough to resolve it; the far more common
    // case (still running as of "now") is left NULL here and picked up by
    // completeT1FloorRunnerShadows()'s follow-up pass, same architecture as the other two shadows.
    let t1FloorShadowPayload = null;
    try {
      if (t1FloorShadowResolution) {
        const hypotheticalPnl = t1FloorPnlFromResolution(t1FloorShadowResolution, { entry, t1, long, dollarsPerPoint: PNL_PER_POINT, commission: COMMISSION });
        t1FloorShadowPayload = JSON.stringify({
          target_mult: WIDER_TARGET_MULT,
          hypothetical_resolution: t1FloorShadowResolution.resolution, hypothetical_method: t1FloorShadowResolution.method,
          hypothetical_exit_price: t1FloorShadowResolution.priceAtRes, hypothetical_pnl: Math.round(hypotheticalPnl * 100) / 100,
          real_pnl: Math.round(pnl * 100) / 100, delta: Math.round((hypotheticalPnl - pnl) * 100) / 100,
          resolved_at: t1FloorShadowResolution.resolvedAt, completed_inline: true,
        });
      }
    } catch (e) {
      console.error('t1-floor-runner shadow payload error (non-critical, writing without it):', e.message);
      t1FloorShadowPayload = null;
    }

    const updated = await query(`
      UPDATE active_setups
      SET status='RESOLVED', resolution=$2, resolution_method=$3, actual_outcome=$2,
          actual_pnl=$4, price_at_resolution=$5, resolved_at=$6, updated_at=NOW(),
          mae_points=$8, mfe_points=$9, bars_to_resolution=$10,
          resolution_bar_time=$6, replay_resolution=$2,
          breakeven_armed_at=COALESCE($11, breakeven_armed_at),
          runner_peak_price=COALESCE($12, runner_peak_price),
          runner_trail_price=COALESCE($13, runner_trail_price),
          step_trail_shadow=COALESCE($14::jsonb, step_trail_shadow),
          breakeven_stop_live=COALESCE($15::jsonb, breakeven_stop_live),
          t1_floor_runner_shadow=COALESCE($16::jsonb, t1_floor_runner_shadow)
      WHERE id=$1 AND status=$7
      RETURNING *
    `, [row.id, resolution, method, Math.round(pnl * 100) / 100, priceAtRes, resolvedAt, statusMatch,
        Math.round(runMae * 100) / 100, Math.round(runMfe * 100) / 100, barCount,
        armedAt, peakPrice != null ? Math.round(peakPrice * 100) / 100 : null,
        trailStopPrice != null ? Math.round(trailStopPrice * 100) / 100 : null,
        stepTrailShadowPayload, breakevenStopLivePayload, t1FloorShadowPayload]);

    if (updated.rows.length) {
      try { await dropToTimeline(updated.rows[0]); } catch (_) {}
      if (io) io.emit('setup-resolved', {
        setupId: row.id, setupType: row.setup_type, tradeDate: row.trade_date,
        resolution, resolutionMethod: method, actualPnl: updated.rows[0].actual_pnl,
      });
      count++;
    }
  }
  return count;
}
