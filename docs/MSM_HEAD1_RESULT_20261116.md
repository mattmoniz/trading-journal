# Market-state model Head 1 (activity), step 1 vertical slice: RESULT (2026-11-16 ~22:55 ET)

Prereg docs/MSM_HEAD1_PREREG_20261116.md, frozen at commit c31823d (sha256 b3ad10aa... in scratch/msm/head1/freeze.json) before any label was computed. Look 391 (4 counted cells), explore 2023-03-07..2025-05-16 only. Output scratch/msm/head1/output.txt, results.json, out-of-fold predictions oof_*.parquet. Claim `msm_head1_activity_slice_20261116`.

## Population
22,481 explore events on 560 dates; excluded dates: validation 1, stitch / bad-bar 23, roll 10, thin / short RTH 18; after the 22-session warm-up 15,247 CUSUM events and 5,010 random-clock events on 501 dates.

## Registered result: STEP 1 GATE PASSED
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
**Reading.** The gain is real, and it is almost entirely ONE input: the EWMA volatility of 1-minute returns (a realized-variance estimator; the hard baseline only had the 30-minute high-low range). It holds at random times too, and it is linear. The boosted trees are the wrong model class here: on the same inputs they lose 4-6% to the ridge, which is why the registered model looked weak at random times. Order flow imbalance, pace, path and the CUSUM direction add about 1% beyond sigma. This is consistent with the volatility literature (realized variance from intraday returns beats range-based persistence) and with look 184 (the structure model, without a realized-variance input, could not beat the same hard baseline on the sealed year).

## What it means for the plan
- Head 1 passes; step 2 runs as planned, with two changes written into its prereg BEFORE it runs: (1) the model class is an arm (ridge vs LightGBM, both reported; the gate uses the better one chosen on the training folds only, never on the test folds), (2) the wider library is judged by what it adds BEYOND ridge on baseline + sigma (that is the new hard baseline: beating persistence is solved).
- Practical use, not yet built: the activity forecast is a better stop / target scale (u) and a better no-trade gate than the 30-minute range; how much that is worth in dollars is a Head 3 question (the setups' own trades), not shown here.
- The sealed spend for Head 1 waits until after step 2 (one spend, the final step-2 model).
