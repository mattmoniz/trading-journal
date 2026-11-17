# Pre-registration: market-state model Head 1 (ACTIVITY), vertical slice (plan step 1). FROZEN 2026-11-16 ~22:50 ET (from `date`) after Phase A and before any label was computed or joined; sha256 in scratch/msm/head1/freeze.json

Plan: docs/MARKET_STATE_MODEL_PLAN_20261116.md v2 (register row 129); methods: docs/MSM_METHODS_REFERENCE_20261116.md. Scope: RTH, NQ, explore era only (2023-03-07..2025-05-16). The sealed year and the forward era are not read by anything in this document.

## 1. Question
Does a model that sees the market's recent state (volatility, pace, flow, price path, clock) forecast how much NQ will move in the next H minutes better than the HARD persistence baseline (the same specification as the structure model's `base2_ln`: HAR-X + clock + the last-30-minute range + the range so far), refit inside every training fold? A YES gives every live stream a tested no-trade / size gate and a barrier scale; a NO says the state carries no activity information beyond persistence, and the model build stops before Heads 2-3 (plan section 10).

## 2. Population (frozen at Phase A; parameters from scratch/msm/events/params.json)
- Events: symmetric CUSUM decisions inside 09:35-15:00 ET (EWMA span 30 minutes (QLIKE minimum over 5-120), multiple m = 3.4469, both fitted outcome-blind on 2023-03-07..2024-04-10, target 30 events a session; 16,881 CUSUM and 5,600 random-clock events on the explore sessions before exclusions, 21,568 with all inputs after the 22-session warm-up). Control population: 10 random-clock decisions a session in the same window.
- Sessions: explore trade dates whose tick day PASSED validation (scratch/msm/validation/NQ_ticks_vs_db.csv status OK), excluding the stitch / bad-bar dates of `scripts/lib/data/nq_roll_stitches.json` (unsafe_dates with one day either side) and any date whose contract differs from the previous session's (roll day), and short / thin sessions (fewer than 380 RTH minutes with trades: early closes). Exclusion counts printed by the evaluation and frozen in scratch/msm/head1/freeze.json at the freeze.

## 3. Labels (scripts/msm/labels.py activity_label; hand-traced tests scripts/msm/test_labels.py)
For H in {60 (PRIMARY), 15}: (a) y = log(realized range over (t, t + H] in points / price at t), ticks; (b) TIME-OUT = neither side of the symmetric box +/- u around the decision price touched within H, u = sigma_t x sqrt(H) x price.

## 4. Inputs (all known at the decision time; one implementation, scripts/msm/features.py, prefix-invariance tested)
Baseline inputs B (the hard baseline, and also given to the model): log prior-session RTH range / price, log mean RTH range of the prior 5 and 22 sessions / price (HAR), log range of the last 30 minutes / price, log RTH range so far / price, minutes since 09:30 and its square.
Extra inputs X (the slice's minimal state set): log sigma_t (EWMA); log (last-5-minute range / last-30-minute range); last-30-minute return in sigma units and its absolute value; log volume of the last 30 minutes relative to the mean of the same clock window over the prior 20 sessions; aggressor imbalance of the last 30 minutes ((buy - sell) / volume); day of week. CUSUM direction for CUSUM events.

## 5. Models, CV, statistics
- Baseline: ridge regression on B for y; logistic regression on B for TIME-OUT; refit inside every training fold (alpha chosen by inner time-ordered 3-fold CV on the training fold only).
- Model: LightGBM, ONE fixed configuration (num_leaves 15, learning_rate 0.03, min_data_in_leaf 200, feature_fraction 0.8, bagging_fraction 0.8 with bagging_freq 1, lambda_l2 10, up to 2,000 rounds with early stopping on the last 20% of the training fold's dates), on B + X, sample weights = average uniqueness (methods section 4). Trial count = 1 configuration x 4 label cells.
- CV: purged 6-fold by contiguous date blocks; labels end inside their session, so purging = removing the test dates from training; embargo = 1 session after each test block. Second view: an expanding monthly walk-forward from 2023-09 (signs must agree).
- Statistics per cell: out-of-fold gain = 1 - MSE(model) / MSE(baseline) for y; 1 - logloss(model) / logloss(baseline) for TIME-OUT; 95% CI by a day-blocked bootstrap of the out-of-fold predictions (10,000 resamples, blocks = trade dates); one-sided p = share of resamples with gain <= 0.
- Counted tests: 4 (H 60 / 15 x y / TIME-OUT), Holm at 0.05. PRIMARY = H 60, y.

## 6. PASS (step 1 gate) and the stop rule
PASS for Head 1 = the PRIMARY cell's Holm-adjusted p < 0.05 AND its 95% CI excludes 0 AND the gain is positive in both halves of explore AND in the walk-forward view AND (placebos) the label-permutation within-date gain CI includes 0 and the X group beats a missingness-matched random-column group by >= 2 SD in a 20-draw null. Also reported, not gating: the same on the random-clock control population (a gain only on CUSUM events would mean event selection, not state); the top-5-day share; descriptive LightGBM gain importance from one full-sample fit (the slice has only two groups, B and X, so the X-group contribution IS the gain over the baseline; clustered MDA over the wider groups comes in step 2).
STOP RULE: if the primary cell fails, step 2 (the wider library) still runs ONCE as pre-registered in the plan (the minimal set may be too thin), and if Head 1 also fails there the model build stops (plan section 10); the engine stays.

## 7. What this cannot show
A forecast of activity is not a forecast of direction or of dollars; Head 1 alone makes no trade. A gain on explore is not a live result; the sealed spend (plan section 8) and the forward read follow only after a PASS.

## 8. Phase A facts at the freeze (no outcome read)
Tick store: 1,138 calendar-day files (943 trade dates + 195 Sunday / holiday evenings), 1.8 GB, built through the canonical scid reader. Validation vs price_bars_primary (scratch/msm/validation/NQ_ticks_vs_db.csv): on OK days the median share of RTH minutes with a high / low difference above one tick is 0.0000 (max 0.0051), volume ratio 1.000, buyer-aggressor volume vs DB ask volume 1.000; explore 559 of 564 trade dates OK (5 failed: 3 files refused by the reader 2024-08-14 / 08-20 / 08-28, 2024-06-18 wrong contract file, 2025-01-09 market closed). 500-volume bars rebuilt from the store match the research files bar for bar on 643 of 646 dates (3 differ only because the evening part is dropped across a contract roll). Known issue for later eras (not step 1): the June 2025 roll dates (2025-06-05..06-13) map to a contract whose file is thin; fix the contract choice before any sealed use.
