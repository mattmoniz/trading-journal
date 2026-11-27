// Resolver phase of the detection pass (Fable audit F32 step 7, first part, 2026-11-12): the resolution / expiry / shadow-completion / real-order passes that
// runDetectionCycle() in server/routes/acd.js ran at its top on every poll, moved here VERBATIM and called by the cycle at the same point, in the same order
// (golden replay identical, cv-117). Still on the detection timer: giving them their own timers would change the order of work within a poll, which is a
// behaviour change and a separate step. Every pass keeps its own .catch exactly as before.
import { resolveSetupsByPrice, T1_FLOOR_SHADOW } from './resolveSetups.js';
import { completeStepTrailShadows, completeT1FloorRunnerShadows } from './shadowCompletion.js';
import { completeBreakevenStopShadows } from './breakevenStopShadow.js';
import { completeBreakevenStopCounterfactuals } from './breakevenStopWalker.js';
import { expireStaleSetups, structurallyInvalidateSetups } from './setupExpiry.js';
import { sweepRealOrders } from './sierraChart/orderSweep.js';
import { autoResolveMissingOrders, autoResolveDeadCanceledEntries } from './missingOrderAutoResolve.js';
import { closeOnRotationFlip } from './rotationFlipClose.js';
import { preFlattenForEarlyClose } from './earlyCloseFlatten.js';
import { getClient as getSierraChartClient } from './sierraChart/connectionManager.js';

/** Runs every resolver / shadow-completion / order pass of one detection poll, in the original order. io = the socket.io server (or the replay stub). */
export async function runResolverPhase(io) {
  // Resolve/expire existing setups on every poll regardless of window
  await resolveSetupsByPrice(io).catch(() => {});
  // Step-trail shadow follow-up (Opus Audit #12, 2026-09-04) -- picks up rows whose real
  // wider-target resolution already happened but whose shadow walk didn't get enough bars
  // to finish in that same poll. Observation-only, never touches a real trade's own fields.
  await completeStepTrailShadows().catch(() => {});
  // Pitch and Catch shadow follow-up REMOVED 2026-09-29 -- see shadowCompletion.js's
  // own comment where completePitchCatchShadows() used to be defined.
  // T1-floor runner shadow follow-up (2026-09-25, PROVISIONAL -- RESEARCH_CLAIM
  // t1floor_runner_positive_slow_population_20260925) -- picks up rows whose real PLAIN
  // (PRICE_CLEAN) resolution already happened but whose floor-runner walk didn't get enough
  // bars to finish in that same poll. Same observation-only guarantee as the two shadows
  // above; scoped to the PLAIN path those two never see (no wider_target_mult required).
  if (T1_FLOOR_SHADOW.enabled) await completeT1FloorRunnerShadows().catch(() => {}); // disabled 2026-10-25, see T1_FLOOR_SHADOW in resolveSetups.js
  // Breakeven-stop-on-order-flow-rejection shadow follow-up (2026-09-16, RESEARCH_CLAIM
  // orderflow_rewarded_breakeven_stop_positive_20260916) -- runs ONCE per real trade,
  // right after it resolves (see breakevenStopShadow.js's header for why this needs no
  // inline tracking or multi-poll retry, unlike the two shadows just above). Same
  // observation-only guarantee -- never touches a real trade's own fields.
  await completeBreakevenStopShadows().catch(() => {});
  // Breakeven-stop LIVE counterfactual follow-up (found 2026-09-21 via DeepSeek code
  // review, before this mechanism ever fired live for real): the inline computation in
  // resolveSetupsByPrice() can leave the plain-path counterfactual null for BE_STOP_HIT
  // rows specifically -- see breakevenStopWalker.js's own header for the full reasoning.
  // Never touches the real trade's own fields, only the counterfactual side of its own
  // already-written breakeven_stop_live JSONB.
  await completeBreakevenStopCounterfactuals().catch(() => {});
  await expireStaleSetups(io).catch(() => {});
  await structurallyInvalidateSetups(io).catch(() => {});
  // Rotation-flip real position close (2026-10-11) -- see rotationFlipClose.js's own
  // header for the full design/backtest/review account. Deliberately slotted here: after
  // the normal resolution/expiry/invalidation passes, before sweepRealOrders() -- a row
  // this closes gets picked up by the real order sweep in the SAME poll, matching
  // orderSweep.js's own documented "deliberately last" latency guarantee.
  await closeOnRotationFlip(io).catch((err) => console.error('[acd.js] closeOnRotationFlip threw unexpectedly:', err));
  // Missing-order auto-resolve (2026-10-13, user request: "We're too slow" / "needs to be
  // seconds nor minutes") -- was a 5-min cron-only check with a deliberate extra 5-10min
  // visibility buffer (see missingOrderAutoResolve.js's own header for the full incident
  // and why that buffer never had a real correctness reason behind it, only an unverified
  // assumption that a human would be watching in that window). Now also runs every ~15s
  // here, right before the real order sweep, so a setup that's aged past sweepEntries()'s
  // own 3-minute entry window gets marked NOT_FILLED within one poll cycle instead of
  // sitting on the dashboard showing a misleading "pending fill" for minutes. The 5-min
  // cron keeps calling the same shared function too, as a redundant backstop only.
  await autoResolveMissingOrders().catch((err) => console.error('[acd.js] autoResolveMissingOrders threw unexpectedly:', err));
  // Dead-canceled-entry auto-resolve (2026-10-14, user report: "lots of unfilled trades
  // even with some trades firing at market") -- a DIFFERENT dead-end shape than the
  // missing-order check above: a real order that WAS submitted, then got CANCELED with
  // zero fill by something outside this app (confirmed live: setup_id=134741, canceled
  // only ~93s after submission, no app-side action at that moment), fast enough that it
  // never satisfies resolveSetups.js's own chase-abandon condition (which requires the
  // order to still be `status='OPEN'` after 15 minutes). See
  // missingOrderAutoResolve.js's own header on autoResolveDeadCanceledEntries() for the
  // full incident -- that setup sat stuck ~11.5 hours before being found and manually
  // resolved; this makes it automatic going forward.
  await autoResolveDeadCanceledEntries().catch((err) => console.error('[acd.js] autoResolveDeadCanceledEntries threw unexpectedly:', err));
  // Central wall-clock pre-flatten on early-close / CME-halt days (JOB J157, behind EARLY_CLOSE_FLATTEN=true).
  // Runs right before sweepRealOrders() so sweepExits() flattens filled rows and cancels resting entries in the same poll.
  await preFlattenForEarlyClose(io).catch((err) => console.error('[earlyCloseFlatten] preFlattenForEarlyClose threw:', err));
  // Real Sierra Chart order placement (2026-09-29) -- the ONE call site wiring this
  // app's real DTC order-placement side effects to the simulated detection/resolution
  // logic above. Deliberately last, deliberately a single centralized sweep rather
  // than a hook at any individual insert/resolution site -- see orderSweep.js's own
  // header comment for why (a DeepSeek design review's core recommendation). Never
  // throws on its own (internally try/catches per-row with loud logging), but wrapped
  // here too as a last-resort backstop matching every other pass in this loop -- a
  // real-order failure logs loudly (console.error inside the sweep), it is never
  // silently swallowed the way this bare .catch(() => {}) treats every OTHER pass.
  await sweepRealOrders(getSierraChartClient()).catch((err) => console.error('[sierraChart] sweepRealOrders threw unexpectedly:', err));
}
