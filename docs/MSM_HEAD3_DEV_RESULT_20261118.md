# Result 2026-11-18 ~07:20 ET: MSM Head 3 (meta-label take / skip on existing RTH setups), DEV gate D = NOT PASSED -> PARKED

Prereg: docs/MSM_HEAD3_PREREG_20261118.md (DRAFT v2 + Amendment A1 + gate D + job 32 fixes, commit 313b3c9; gate D written before any DEV statistic). Ledger look **420** (EXPLORE, tests 1, family msm_head3_dev_eval_20261118). Script `scripts/msm/eval_head3.py --mode dev --confirm-dev --run-placebos --nb 10000`; output scratch/msm/head3/dev_gate_counted.log. Harness on the same code PASSED first (scratch/msm/head3/harness_job32.log: false full passes 1 / 2 / 2 of 50 for noise0 / noise_neg / static_only; SD(z_full_minus_static) = 1.19 / 1.17 / 1.13 and SD(z_1d) = 1.14 / 1.03 / 1.33, reported per §D; planted and planted-at-MDE PASS). Design: Hydrogen High job 30; builds: Hydrogen Medium jobs 31 / 31b (audited); pre-freeze review: Hydrogen High job 32 (all MUSTs and SHOULDs 1–4 applied).

DEV population: 5,493 clean RTH fires on 90 days (2026-07-09..2026-11-17; REAL_TRADE_FILTER, geometry, target < 1000, created <= 5 min after fired_at, eval_head1 exclusions); walk-forward out-of-sample 3,811 fires on 50 days (first OOS block starting 2026-09-04; all 5 refits selected `lgb_d2`/`lgb_d3`). Labels: tick first passage, REALISTIC / STRESS (DEV rebuild look **419**; 94.9% resolution parity, r = 0.902, verified on pre-lateness-drop look 418 at 5,589 fires).

## Gate D (pre-registered)
| | Value | Needed | |
|---|---|---|---|
| D1: `Δ_full - Δ_static` vs random-column placebo | **-$0.12 / fire** | > null mean + 2 SD = -0.24 + 2 x 0.71 = **+$1.17** (z vs null 0.17) | FAIL |
| D2: vs label-permutation placebo | -$0.12 | > -$0.73 | pass |

**Gate D = NOT PASSED. Head 3 is PARKED with these numbers; no prospective spend, no freeze, no nightly wiring.** Not a co-025 null (DEV is not a pre-registered powered test of a frozen model).

## Reported (not gated)
- M_full vs take-all: Δ_REALISTIC **-$0.32 / fire** [1-day -2.09, +1.47; 5-day -2.48, +1.49]; Δ_STRESS +2.28 (reflects Take-All paying extra STRESS slippage on the 59.6% skipped fires rather than state signal; M_state alone is +2.33); skip rate 0.596.
- `Δ_full - Δ_static`: -0.12 [1-day -1.82, +1.48; 5-day -1.76, +1.37]; VALUE_FADE -0.33; M_static zero-hurdle vs take-all -0.20 (matched-N -0.37, `Δ_full - Δ_matched` +0.05); M_state alone -0.16.
- Quintiles of predicted dollars: +2.6 / +0.5 / -0.8 / +4.5 / -0.3 (Spearman -0.20, not monotone); halves -2.03 / +1.11.
- By class: VALUE_FADE n 3,282 Δ +0.09; CONTINUATION_LEGACY 319 -0.63; OTHER 210 -6.39.
- ACTIVE (live) fires: Δ -2.63 (n 483). U1 overlap on ACTIVE: U1 skips 122, M_full 349, both 88; U1's own Δ +0.43, M_full beyond U1 -4.59.
- Power: projected to 60 sessions from DEV variance at the 0.596 skip rate, the 80%-power MDE would have been $2.32 / fire = **$3.90 / skip** (gate 3: $2.15 / fire = $3.61 / skip); on the 50 DEV OOS days actually run, the realized 80%-power MDE (2.80 × SE_1d) is $2.54 / fire = $4.27 / skip (gate 3: $2.36 / fire = $3.96 / skip; 5-day block SD gives $2.85 / fire = $4.78 / skip vs take-all) — all ~4x below the co-025 bar of $17.9 / trade. The DEV estimate is near zero with tight precision (95% CI upper +$1.48 / fire for `Δ_full - Δ_static`), not merely underpowered.

## Reading
With the features and models that passed every synthetic check (pooled ridge / depth-2–3 LightGBM direct `dollars_REALISTIC` regression with the `E_hat > 0` hurdle; two-part calibrated arm not built), causal market state (`C1–C6` with `f_kyle*_sf`, prequential Head 1, and direction-aligned momentum/flow/ES) shows no detectable out-of-sample gain over setup family, direction, and target / stop geometry on these 50 OOS RTH days (`3,811` fires, 86.1% `VALUE_FADE`, 87.3% `SHADOW`; `Δ_full - Δ_static` = -$0.12 / fire, 95% CI [-$1.82, +$1.48]). On DEV OOS, the static model itself also does not beat taking every fire (-$0.20 / fire zero-hurdle; -$0.37 / fire matched-N). This aligns with Head 2's direction failures (powered nulls in `H15_k2` look 412 and 15 s depth-book Stage 1a look 415; parked underpowered `H60` looks 412 / 414): for pooled RTH take / skip at practically meaningful size (`> ~$2.5 / fire` or `~$4 / skip`), this tick / minute market-state library carries activity information (Head 1) without detectable trade-outcome edge (leaving Globex, depth features, per-family models, and heat / exit conditioning untested).

## Next-step tree
- Parked. Revival only via a NEW prereg (e.g. a different label such as heat / MAE-conditioned exits, Globex fires with Stage 2G features, or per-family models) judged on fresh data; do not re-tune on this DEV window.
- U1 (the frozen activity-based skip rule) continues unchanged on its own forward test.
- The 12 Sim1 forward tests continue unchanged.

## Review
Hydrogen High job 33 review-only pass (scratch/hydrogen_msm_head3_dev_result_review_job33_20261118.md): RESULT HOLDS WITH CORRECTIONS (code unchanged 313b3c9 -> look 420, D1 / D2 recomputed from the log, verdict PARKED not a co-025 null). Corrections applied by Claude after spot-checking the new numbers (matched-N -0.373, M_state STRESS +2.329, realized 50-day MDE $2.54 / fire = $4.27 / skip): harness SD(z) reported, label look 419 vs parity look 418, STRESS baseline note, projected vs realized MDE, and the reading scoped to pooled RTH take / skip at practically meaningful size.
