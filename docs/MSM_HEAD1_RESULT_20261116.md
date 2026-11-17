# Market-state model Head 1 (activity), step 1 vertical slice: RESULT (2026-11-16 ~22:55 ET)

Prereg docs/MSM_HEAD1_PREREG_20261116.md, frozen at commit c31823d (sha256 b3ad10aa... in scratch/msm/head1/freeze.json) before any label was computed. Look 391 (4 counted cells), explore 2023-03-07..2025-05-16 only. Output scratch/msm/head1/output.txt, results.json, out-of-fold predictions oof_*.parquet. Claim `msm_head1_activity_slice_20261116`.

## Population
22,481 explore events on 560 dates; excluded dates: validation 1, stitch / bad-bar 23, roll 10, thin / short RTH 18; after the 22-session warm-up 15,247 CUSUM events and 5,010 random-clock events on 501 dates.

## Registered result: PREREG PASS on CUSUM events only (honest headline after Hydrogen High's review-only pass, scratch/hydrogen_msm_head1_review_20261116.md)
**Headline: the gate passed formally, but the gain is a LINEAR realized-variance input (EWMA sigma, ridge +9.1%), and the registered LightGBM FAILED the random-clock range cells (+2.8% [-3.1, +7.9], +3.3% [-3.7, +9.0]); the prereg itself warned that a CUSUM-only gain means event selection. Do not read this as 'a nonlinear state model beats persistence'.**
| cell (CUSUM events) | gain vs in-fold hard baseline | 95% CI (day-blocked) | halves | walk-forward | Holm |
|---|---|---|---|---|---|
| log range next 60 min (PRIMARY) | +8.3% MSE | [+4.6, +11.5] | +12.8 / +4.2 | +6.2 | < 0.0001 |
| TIME-OUT of the 1u box, 60 min | +2.3% log-loss | [+1.7, +2.9] | +2.5 / +2.1 | +2.0 | < 0.0001 |
| log range next 15 min | +11.8% | [+8.2, +14.8] | +15.9 / +8.0 | +10.0 | < 0.0001 |
| TIME-OUT, 15 min | +1.4% | [+1.1, +1.8] | +1.2 / +1.7 | +1.3 | < 0.0001 |
Placebos: label permutation within date -2.3% [-6.3, +1.1] (includes 0, as required); random-column null (20 draws) mean -3.8%, SD 0.4%, the real +8.3% is far above null + 2 SD. Top-5-day share of the improvement 15%.
Random-clock control (uncounted): range 60 +2.8% [-3.1, +7.9] (not shown), TIME-OUT 60 +1.6% [+0.5, +2.6], range 15 +3.3% [-3.7, +9.0], TIME-OUT 15 +1.4% [+0.9, +1.9].

## Post hoc decomposition (look 392, uncounted; scripts/msm/eval_head1_diag.py; scratch/msm/head1/diag.json)
| arm (each vs the same in-fold ridge hard baseline) | CUSUM y60 | CUSUM y15 | RANDOM y60 |
|---|---|---|---|
| A LightGBM on the baseline inputs only | -3.8% [-8.5, +0.1] | -4.0% | -5.9% [-11.8, -0.9] |
| B ridge on baseline + EWMA sigma | +9.1% [+7.6, +10.6] | +13.2% | +7.8% [+5.9, +9.7] |
| C LightGBM on everything except sigma | +3.3% [-1.3, +7.1] | +7.1% | +0.0% |
| D LightGBM on everything (registered) | +8.3% | +11.8% | +2.8% [-3.1, +7.9] |
| E ridge on everything | +10.4% [+8.9, +11.9] | +15.1% | +8.7% [+6.6, +10.7] |
**Reading.** The gain is real, and it is almost entirely ONE input: the EWMA volatility of 1-minute returns (a realized-variance estimator; the hard baseline only had the 30-minute high-low range). It holds at random times too, and it is linear. THIS LightGBM configuration (min_data_in_leaf 200, early stopping on one tail of training dates, step functions fitting a linear log-sigma relation) lost 4-6% to the ridge on the same inputs; that is a statement about the configuration, not about trees in general (Hydrogen: a ridge-plus-boosted-residual arm is the fair test). Order flow imbalance, pace, path and the CUSUM direction add about 1% beyond sigma. This is consistent with the volatility literature (realized variance from intraday returns beats range-based persistence) and with look 184 (the structure model, without a realized-variance input, could not beat the same hard baseline on the sealed year).

## What it means for the plan
- Head 1 passes; step 2 runs as planned, with two changes written into its prereg BEFORE it runs: (1) the model class is an arm (ridge vs LightGBM, both reported; the gate uses the better one chosen on the training folds only, never on the test folds), (2) the wider library is judged by what it adds BEYOND ridge on baseline + sigma (that is the new hard baseline: beating persistence is solved).
- Practical use, not yet built: the activity forecast is a better stop / target scale (u) and a better no-trade gate than the 30-minute range; how much that is worth in dollars is a Head 3 question (the setups' own trades), not shown here.
- The sealed spend for Head 1 waits until after step 2 (one spend, the final step-2 model).

## Review (Hydrogen High, review-only, 2026-11-16 ~22:55 ET) and what was verified
No material leak into the label window (it checked the decision-minute sigma, the usable-bar rule, the decision price, the label window and the HAR inputs). Defects it found, each checked against the code and ACCEPTED (none leaks a test label; all are fixed in the shared step-2 CV module before step 2 runs; the step-1 numbers above stand as recorded, with these defects disclosed):
1. labels.py activity_label takes the reference price from the last tick at or before t, which can be a tick stamped exactly at t (the minute layer puts that tick in the NEXT minute): use the last tick strictly before t.
2. events.py seeds the first session's EWMA from that session's full variance (harmless after the 22-session warm-up): seed from the first span minutes.
3. eval_head1.py fit_linear: the inner alpha CV splits by row (same-day overlapping labels straddle the split), standardises on the whole training fold, and scores unweighted: use date-grouped inner folds, fold-local preprocessing, weighted inner loss.
4. eval_head1.py fit_lgb: early stopping on the last 20% of training dates (after the test block for middle folds; a single tail) and a refit on 1.25x the rows without rescaling the rounds; min_data_in_leaf 200 regardless of sample size: use date-grouped inner CV for the round count and a leaf size scaled to the sample.
5. eval_head1.py walk_forward reuses the median round count of the k-fold run (information from later folds): early-stop inside each expanding window.
6. Report halves and walk-forward for every arm, add a 5-10 day circular block bootstrap as a sensitivity, and run the random-column placebo for the class actually chosen.
Also accepted: a residual arm (ridge on baseline + sigma, LightGBM on its residuals) next to pure ridge and pure LightGBM, the class chosen by date-grouped inner CV on training folds only; the new hard baselines are ridge(B + sigma) for the range and logistic(B + sigma) for TIME-OUT.

## Independent re-derivation (Hydrogen Medium worker job, 2026-11-17 ~07:58 ET; look 396, uncounted; script scratch/hydrogen_msm/rederive_head1.py, output rederive_output.txt; method and numbers hidden from it, cv-020)
Its own method: 10 random RTH decision times a session, expanding-window walk-forward OLS (60-session minimum, refit every 20), 5-day moving-block bootstrap and Newey-West t. Audited by Claude: explore only (to 2025-05-16), the EWMA value at t is the one including the bar that closes at t, the target starts at t. Result: the EWMA volatility over the hard baseline +5.0% MSE (raw sigma; CI on the MSE difference +0.0033..+0.0118, NW t 3.43), +8.2% with log sigma (the form used here; mine at random times +7.8% [+5.9, +9.7]); halves +7.5% / +2.8% (weaker in the second half, as in step 1); the 7 other step-1 inputs add +3.4% over raw-sigma B (CI +0.0016..+0.0092 in MSE), larger than my +0.9% over log-sigma ridge (likely partly compensating the raw-sigma form). VERDICT: the core finding (realized variance adds about 8% over range persistence, weaker in the later half) is independently confirmed.
