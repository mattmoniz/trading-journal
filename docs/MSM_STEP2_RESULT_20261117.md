# Market-state model STEP 2: RESULT (2026-11-17 ~08:10 ET)

Prereg docs/MSM_STEP2_PREREG_20261116.md frozen at commit 60281e4 (sha 4730fda4..., scratch/msm/step2/freeze.json) after a Hydrogen High design critique; harness dry-run on 40 dates (zero-test look). Counted look 395 (5 tests). Output scratch/msm/step2/output.txt, results.json, run.log.

## Registered result: Q1 NOT PASSED (by the pre-registered rule), Q2 NOT SHOWN
| cell (gain vs ridge on B + sigma) | gain | 95% CI (1-day / 5-day / 10-day blocks) | halves | walk-forward | class chosen |
|---|---|---|---|---|---|
| CUSUM y60 (PRIMARY) | +9.2% | [+7.3, +10.9] / [+7.3, +11.0] / [+7.4, +10.9] | +8.8 / +9.5 | +7.9 | hybrid x6 |
| CUSUM to60 | +1.9% | [+1.3, +2.5] | +1.9 / +1.9 | | |
| CUSUM y15 | +5.9% | [+5.0, +6.7] | +5.1 / +6.6 | | |
| CUSUM to15 | +1.5% | [+1.2, +1.9] | +1.2 / +1.8 | | |
| RANDOM y60 (sign check) | +8.0% | [+5.7, +10.4] | +8.1 / +8.0 | | |
| RANDOM to60 | +0.8% | [-0.0, +1.7] | +1.6 / +0.0 | | |
Holm (4 Q1 cells) all 0.0004. **The rule failed on the placebo**: the within-date label permutation gave +3.9% [+2.7, +5.0] (the rule required no spurious positive gain). Random-column null (10 draws): mean +2.8%, SD 0.07% (the real +9.2% is far above it).
Q2 (Hydrogen's compression x ES-divergence idea): 336 events on 175 dates, side minus opposite +$26.8 per event [-19.2, +75.9], p 0.26, halves -$29 / +$83 (STRESS +$33 [-8, +77]): NOT SHOWN; the MDE was ~$25-40, so a smaller effect is not excluded.

## Drop-group ablation (descriptive, primary cell): gain without each group (full +9.16%)
C5 scheduled news timing +6.54% (the biggest contributor, -2.6 points); C1 price state +8.73% (-0.4); C3 order flow +8.91% (-0.25); C2 volatility +9.19% (0); C6 ES +9.16% (0); C4 structure +9.41% (+0.25, i.e. slightly harmful); step-1 extras +9.27% (-0.1).
FFD ablation (Hydrogen Medium worker job, look 397, uncounted, audited: causal, per contract, d* fitted per fold 0.15-0.25, memory corr 0.997): adding fractionally differenced price changes the gain by -0.13% [-1.34, +0.93]: no value here. Its arm 1 reproduced the counted primary exactly (+9.16%).

## Why the placebo failed (post hoc, look 398, uncounted; scripts/msm/eval_step2_fair.py)
First suspicion: the candidate could use a NONLINEAR class on the baseline inputs while the baseline was held linear. With the baseline given the same class freedom: candidate vs flexible baseline +6.4% [+4.7, +8.1] at CUSUM events (halves +6.4 / +6.4), +5.3% [+3.1, +7.4] at random times (halves +4.9 / +5.6) — but the within-date permutation placebo STILL gave +3.6% [+2.2, +5.1]. So flexibility explains only part (about 2.8 points); the rest is that a within-date shuffle keeps each day's average move, and the library contains DAY-LEVEL inputs (FOMC day, news timing, overnight inventory and position, open vs value area, GARCH scale) that legitimately predict a day's average. The placebo is a null for intraday timing information only, not for day-level information. The pre-registered rule (Hydrogen's suggestion, adopted by Claude) therefore could not distinguish leakage from legitimate day-level information. No leak has been found: every day-level input is known before 09:35 (checked in the code review and the causality tests).

## Reading
By the rule: Q1 NOT PASSED; the plan's stop rule would park the model build. The evidence (post hoc, explore already used): the wider library adds about 5-6% over a flexibility-matched baseline, stable across halves and at random times, mostly from scheduled-news timing; order flow, ES divergence, structure and FFD add little or nothing for ACTIVITY. Explore cannot settle this further (it has been looked at); the clean instrument is the sealed year (one spend, frozen model, a correct placebo: permutation ACROSS dates within clock buckets, or the random-column null only) and then the forward era. That needs the user's explicit go (OPEN_DECISION msm_step2_placebo_misspecified_sealed_spend_20261117).

## Review (Hydrogen High, review-only, 2026-11-17; scratch/hydrogen_msm_step2_result_review_20261117.md)
Confirms: the placebo failure is day-level information surviving a within-date shuffle (+3.6% vs the flexible baseline) and +2.8 points of the +9.2% was hybrid nonlinearity on B + sigma (matches the random-column null, +2.76%); no code leak; NOT PASSED is the only honest headline. It supports ONE sealed spend with a frozen test: CAND vs FLEX-BASE (both choosing ridge / LightGBM / hybrid by inner CV), Head 1 only, CUSUM y60 primary (Holm over the 4 CUSUM cells, CI > 0, halves > 0, walk-forward > 0, RANDOM y60 > 0), placebos (a) permutation of y60 ACROSS dates within 30-minute RTH clock buckets (CI lower <= 0) and (b) the random-column null (real > mean + 2 SD); CAND unpruned (no dropping C4 / C6 after seeing explore), Q2 omitted. Pre-spend work: one sealed evaluation script dry-tested; features2 date cap lifted with causal coverage checks of GARCH_VOL_SCALE, developing_value_log, event_calendar for 2025-05-17..2026-06-14; Claude's addition: the sealed year has no research 500V bar files, so the pace input must be built with the shared barbuilder (scripts/amt_tell_live/barbuilder.py), and the June 2025 roll dates and the 43 ESH26-missing dates are handled by the existing exclusions / missing values.
