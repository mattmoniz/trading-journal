# Result 2026-11-17 ~22:45 ET: MSM Head 2 Stage 1a (NQ order-book direction: CKS OFI + Micro-Price Divergence, 15 s delay) = NOT PASSED

Prereg: docs/MSM_HEAD2_STAGE1A_PREREG_20261118.md, FROZEN (commit b2c25dd, sha 324162004a94; v3 + Amendment H1, harness PASS on all 87 dates, reviewed by Hydrogen High jobs 26 and 28). Ledger look **415** (EXPLORE, tests = 6, family msm_head2_stage1a_20261118). Script `scripts/msm/eval_head2_stage1a.py` (real mode: freeze SHA verified, completeness and >= 100 feature-valid points/day checked BEFORE the look, prices read after). Output: scratch/msm/head2/stage1/stage1a_real_counted.log, scratch/msm/head2/stage1/eval1a/stage1a_real_result.json. Sample: 87 clean RTH dates 2026-07-10..2026-11-16, ~395k (T = 60 s) / ~391k (T = 300 s) grid points, min 4,502 / 4,454 points per day.

## Registered cells (delay 15 s; Holm m = 6)
| Cell | rho_day [1-day 95% CI] | z | p_holm | rho_pool | partial rho_day | decile gross move (pts) | decile MDE (pts, 80%) | PASS |
|---|---|---|---|---|---|---|---|---|
| OFI_30s, T = 60 s | -0.0003 [-0.0074, +0.0067] | -0.08 | 1.00 | +0.0024 | -0.0021 | -0.03 | 0.49 | no |
| mp_mid_30s, T = 60 s | +0.0036 [-0.0048, +0.0119] | +0.85 | 1.00 | +0.0036 | +0.0061 | +0.18 | 0.46 | no |
| mp_last_30s, T = 60 s | -0.0054 [-0.0128, +0.0018] | -1.43 | 1.00 | -0.0040 | -0.0038 | -0.19 | 0.47 | no |
| OFI_30s, T = 300 s | -0.0076 [-0.0160, +0.0008] | -1.76 | 1.00 | -0.0001 | -0.0040 | -0.45 | 1.20 | no |
| mp_mid_30s, T = 300 s | +0.0025 [-0.0075, +0.0123] | +0.49 | 1.00 | +0.0048 | +0.0023 | +0.51 | 1.29 | no |
| mp_last_30s, T = 300 s | -0.0033 [-0.0123, +0.0058] | -0.71 | 1.00 | +0.0024 | -0.0017 | +0.06 | 1.10 | no |

**Stage 1a = NOT PASSED.** No cell passes any gate (G1..G5 all False); every 1-day and 5-day CI contains 0; circular-shift placebo means -0.0014..0.0000 (other-day -0.0014..+0.0006). Park record (prereg 11.2): 5-day CI of rho_day, IC MDE (2.49 x SE_boot), 1-MNQ decile gross spread (MDE): OFI_30s 60 s [-0.0078, +0.0075], 0.0089, -$0.06 ($0.97); mp_mid_30s 60 s [-0.0068, +0.0137], 0.0104, +$0.36 ($0.91); mp_last_30s 60 s [-0.0129, +0.0014], 0.0094, -$0.38 ($0.94); OFI_30s 300 s [-0.0155, +0.0000], 0.0107, -$0.90 ($2.39); mp_mid_30s 300 s [-0.0068, +0.0117], 0.0126, +$1.02 ($2.58); mp_last_30s 300 s [-0.0109, +0.0044], 0.0115, +$0.11 ($2.21). Stage 1b is NOT licensed.

## Descriptive (uncounted)
- **Delay decay curve (T = 60 s, rho_day, naive SE ~0.002-0.005):** at delay 0 / 1 / 5 / 15 / 60 s: OFI_30s -0.006 / -0.005 / -0.003 / -0.000 / -0.002; mp_mid_30s +0.007 / +0.006 / +0.006 / +0.004 / +0.000; mp_last_30s -0.005 / -0.005 / -0.006 / -0.006 / -0.001; mp_mid_inst +0.006 (z ~3.6) / +0.002 / +0.001 / +0.002 / +0.001; mp_last_inst +0.003 / +0.002 / +0.001 / -0.000 / -0.002. All three registered 30 s features are null at 0-5 s (|z| <= 1.55); the only reading > 2 SE is the instantaneous queue imbalance (mp_mid_inst) at ZERO delay (IC +0.006), gone by 1 s. Dollars were not evaluated at 0 s, but an IC of +0.006 that is already gone at 1 s gives no execution-latency target worth engineering for (for scale: registered mp_mid_30s at IC +0.0036 moved +0.18 pt = +$0.36 on 1 MNQ against a 2.43-tick spread and $2.00 commission).
- T = 900 s: rho_day -0.007 / +0.001 / -0.004 (all CIs contain 0).
- Variants (OFI_5s, OFI_60s, mp_mid_inst, mp_mid_5s, mp_last_inst, mp_last_5s, d_mp_mid_30s) at T = 60 / 300: all |rho_day| <= 0.0095 (max 0.0094, OFI_60s T = 300), all CIs contain 0.
- Outcome-stall sensitivity: unchanged (|rho_day| <= 0.0075), dropping 240 (T = 60) / 305 (T = 300) endpoint-stalled points; separately, 374 grid points were dropped by the primary 30 s feature stall mask on the T = 60 grid.
- Collinearity (partial R^2 on momentum + trade flow): OFI_30s 0.53, mp_mid_30s 0.16, mp_last_30s 0.04: OFI largely restates the trailing 30 s mid return (rank corr 0.70) and trade-side flow (0.50).
- CUSUM / RANDOM event times (2,545-2,546 / 866 events): every daily-mean rho within 1.6 SE of 0 (11 of 12 within 1 SE; CUSUM OFI T = 60 +0.018 +- 0.020; max |z| 1.58, RANDOM mp_mid_30s T = 300 +0.055 +- 0.035). **Correction:** the first printed event check used the wrong clock (dec_sec counts from the 18:00 ET session open; RTH open = 55800, the code used 34200) and placed events at the wrong times; fixed in the evaluator and recomputed for this descriptive item only, same look 415 (scratch/msm/head2/stage1/rerun_event_check_look415.py). The registered cells never used it.
- Median NQ RTH spread 2.43 ticks.

## co-025
**Powered null #1** for OFI_30s, mp_mid_30s and mp_last_30s at delay 15 s, T in {60 s, 300 s}: the decile gross-move MDE is 0.46-1.29 points, far below the 0.015 ADR20 bar (~7 pt). Retirement of the touch-book OFI / micro-price divergence family needs a SECOND pre-registered powered null (e.g. on prospective 2026-11-18+ depth sessions); until then PARKED. Look 52's instantaneous best-level imbalance null is consistent with this.

## Next-step tree (prereg section 11.2)
- Delay 0 / 1 / 5 s null for all three registered 30 s features (only mp_mid_inst at 0 s is > 2 SE, IC +0.006, gone by 1 s) -> the branch "parked; a second powered null retires the family" applies (not the execution-latency branch).
- Stage 1b (learned walk-forward model with MNQ cost floor) is not licensed and not built.
- The depth-era window 2026-06-15..2026-11-17 is now spent for Head 2 direction exploration.
- Depth recording continues; any revival is a NEW prereg judged on 2026-11-18+ sessions only (user revives only after a second null).

## Review
Hydrogen High job 29 review-only pass (scratch/hydrogen_msm_stage1a_result_review_job29_20261117.md): RESULT HOLDS WITH CORRECTIONS. Freeze SHAs verified (prereg unchanged since b2c25dd; the only post-freeze evaluator change is the descriptive event clock, which cannot reach a registered statistic), Holm and all 30 gate checks recomputed; corrections applied by Claude after re-deriving each number from the JSON (3 rounding fixes, the 11.2 park record, decay / variant / stall / collinearity / event wording).
