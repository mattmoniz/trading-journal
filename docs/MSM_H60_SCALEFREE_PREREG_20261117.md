# Pre-registration (gates written BEFORE the look) 2026-11-17 20:18 ET: scale-free rebuild of the Head 2 H60_k3 lead, explore walk-forward gate + feature-only warmup gate. RESULT 21:17 ET: Gate A NOT PASSED (look 414; first half -1.86, docs/MSM_H60_SCALEFREE_GATEA_RESULT_20261117.md); Gate B not run

Status: RUN 2026-11-17 21:17 ET, Gate A NOT PASSED (Option 5). Basis: Hydrogen High job 22 (scratch/hydrogen_msm_h60_forward_drift_job22_20261117.md), audited by Claude (kyle raw points per 100 contracts at scripts/msm/features2.py:49-54 confirmed; f_kyle120 is the frozen look-413 model's top input by gain 17.6 percent, f_kyle30 5.3 percent; ES tick gap 2025-12-22..2026-02-11 confirmed). Job 21's design MUSTs stay in force (scratch/hydrogen_msm_h60_forward_design_job21_20261117.md).

## 0. Prior looks and hygiene
- Stage 2 counted look 412 (NOT PASSED; H60_k3 M_full +8.09 [-0.97, +17.49] walk-forward, 382 dates). Look 413 = the frozen raw-scale model, SUPERSEDED (out of distribution on 2026 inputs: monthly fire rate 0.05-0.51, score SD 1.7-3.1).
- f_kyle120 drifted +3.4 SD WITHIN explore (2023-04..2024-04 vs 2024-05..2025-05) and was the top input: part of Stage 2's lead may be the model reading that drift. This rebuild tests whether the lead survives scale-free inputs.
- Labels read ONLY for explore 2023-03-07..2025-05-16. Sealed 2025-05-17..2026-06-14 and depth era 2026-06-15..2026-11-17: features / scores only. Forward >= 2026-11-18: untouched until the registered forward prereg exists.

## 1. Changes (versioned; the Stage 2 artifacts stay reproducible)
- f_kyle30_sf, f_kyle120_sf = kyle / U x (dv20 / 390) / 100, U = price x sigma x sqrt(60) at the event, dv20 = strictly prior 20-session mean RTH volume (the same causal inputs features2 already uses).
- KDE bandwidths as fractions of U: HS_U = (0.01, 0.025, 0.05, 0.10, 0.20, 0.40), h = h_u x U; k_d / k_g otherwise unchanged; mirror map and prefix invariance tests must still pass.
- Nothing else changes: same events, exclusions, models (M_mom, M_full_sf; M_flow_es_sf descriptive), inner-CV class and bandwidth choice, mirror augmentation, antisym score, inner_oof_scale, rolling 60-date P10 / P90 fire rule, S1 definition and 1-day block bootstrap, as in docs/MSM_HEAD2_STAGE2_PREREG_20261117.md (amendment A1, walk-forward basis).

## 2. Gate A: explore walk-forward (ONE EXPLORE look, tests = 1, family msm_h60_scalefree_explore_20261117), H60_k3 only
PASS only if ALL hold for M_full_sf (walk-forward, same evaluated months as Stage 2):
1. S1 point estimate > 0 AND S1 is at least half of Stage 2's (>= +4.05 USD per trade);
2. S1 > 0 in both chronological halves;
3. S4 (M_full_sf minus M_mom) point estimate > 0.
Report (not gating): the 1-day and 5-day block CIs, S2, S3 REALISTIC / STRESS, S5, top-5-day share, class picks per month, monthly fire rate and score SD.
FAIL -> the lead does not survive scale-free inputs: Option 5 (descriptive forward log only), the H60_k3 lead is downgraded in the record, no forward prereg.

## 3. Gate B: feature-only warmup stability (no label read), run only if Gate A passes
Freeze M_full_sf and M_mom on ALL explore (EXPLORE look, tests = 0), score 2025-05-17..2026-11-17 (CUSUM, exclusions applied). PASS only if ALL hold over 2025-08..2026-11 (months with thresholds):
1. median monthly normalized-score SD within 0.8-1.3;
2. monthly fire rate within 0.10-0.32 in at least 12 of the 16 months;
3. the sign of the Spearman correlation of the score with p_r120 and with s_pdc is the same as on explore.
FAIL -> Option 5 (descriptive only).

## 4. If both pass
Write docs/MSM_HEAD2_H60_FORWARD_PREREG_20261118.md for H60_k3_sf (job 21 skeleton: checkpoints 60 harm-only / 120 interim / 250 primary, blind nightly counts, all-event both-side labels, M_mom alongside, co-023 items) and wire it into nightly.sh. Secondary uncounted shadow: a monthly expanding refit on explore + forward from 2027-01.

## 5. Not decided here
Sim1 orders (hr-031 three phases; job 21: not worth it at this power). The ES gap (2025-12-22..2026-02-11, no ESH6 file on disk) is logged as missing ES inputs (NaN), not repaired.
