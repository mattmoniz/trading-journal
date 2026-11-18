# RUN 2026-11-18: DEV gate D NOT PASSED (look 420, docs/MSM_HEAD3_DEV_RESULT_20261118.md) -> PARKED, never frozen. (Was DRAFT v2; v2 = Amendment A1 + DEV gate D written before any DEV evaluation) 2026-11-18: MSM Head 3 meta-label (take / skip on existing RTH setups)

Drafted by Claude from Hydrogen High job 30 (scratch/hydrogen_msm_head3_design_critique_job30_20261118.md, GO WITH DESIGN (c), audited: referenced scripts, REAL_TRADE_FILTER, fills bands, U1 prereg all verified). Build: Hydrogen Medium job 31 (running). Freeze only after: build audited, unit tests + parity + synthetic harness pass (cv-111, cv-120), Hydrogen High review-only pass on this text, co-023 items.

## Claude edits to the job 30 skeleton (2026-11-18, from the outcome-blind inventory)
- DEV clean population (RTH 09:35-15:00, cluster primary, ACTIVE + SHADOW, REAL_TRADE_FILTER, geometry, target_dist < 1000): **5,641 fires on 93 days** (ACTIVE 739, SHADOW 4,902); bet_class VALUE_FADE 4,599, CONTINUATION_LEGACY 613, GLOBEX_LEVEL 284, FAILED_SWEEP_REVERSAL 117, UNCLASSIFIED 18, OPENING_DRIVE_15MIN 10. Excluded: basis / MTM 87, null geometry 80, target_dist >= 1000: 192. 5 fires expire the next day (all capped at 16:00 ET by the labeler; a 1-session embargo suffices).
- `late_backfill_min` is NOT a column of active_setups: lateness = `created_at - fired_at` (`create_lag_min`); fires created > 5 min after `fired_at` are DROPPED (job 32 MUST 4: restart / catch-up inserts a live take/skip could not have acted on; 102 of the 5,641; NULL kept).
- Entry: 4,561 fires had price_at_detection inside the entry zone (immediate touch), 1,080 NULL, 0 outside: the resting-limit branch is kept for safety but is expected to be empty.
- co-025 bar pinned: ADR20 median 595 pt over DEV -> **0.015 ADR20 = 8.9 pt = $17.9 per trade** on 1 MNQ (not ~$14).
- U1 (docs/MSM_STEP3_U1_SKIP_PREREG_20261117.md, frozen, running on ACTIVE RTH fires): Head 3 reports its gain over AND above U1 on the ACTIVE split; neither claims the other's skip credit.
- Gemini relay items (user 2026-11-18): calibration = secondary (policy dollars primary); "win AND MAE < 4 pt" label REJECTED (hr-003, changes the trade; MAE reported); Hurst omitted from the primary (optional post-freeze ablation); SHAP + drift reported, never rule-based pruning.

---


Status: DRAFT (to be frozen at commit <SHA> after outcome-blind inventory + synthetic harness pass; ZERO prospective outcomes read prior to freeze).
Ledger family: `msm_head3_20261118` | Freeze date `F_date`: `[YYYY-MM-DD >= 2026-11-18]`.

## 1. Research Question & Prior Context
Does causal market state (`C1–C6` + nested Head 1 activity outputs + direction-aligned flow/momentum) predict which fires of existing RTH setups pay positive expected dollars after realistic execution costs (`1 MNQ`, `$2` RT), over and above `Take-All` and static `(bet_class, direction, geometry)` priors (`M_static`)?
Prior art: Head 1 passed (`look 391`, `look 402`, linear EWMA `sigma`); Head 2 direction failed (`looks 412, 414, 415`); `U1` (`MSM_STEP3_U1_SKIP_PREREG_20261117.md`) is running separately on `ACTIVE` RTH fires.

## 2. Data Windows (Strictly Separated)
- **Head 1 prequential history:** `2023-03-07..F_date` via `scripts/msm/learning_policy.py` (`RANDOM` track, `C3_C2_H20_cry`, sealed-fitted `to60` recalibration).
- **Development / training window (`DEV`):** `2026-06-15..2026-11-17` (5,641 clean RTH fires on 93 days) — used ONLY to fit `M_full` / `M_static`, verify tick-label parity, calibrate placebos, and run the synthetic harness. NO `DEV` outcome metric may pass Head 3.
- **Sealed window (`2025-05-17..2026-06-14`):** Feature/Head-1 warmup & drift continuity ONLY; zero setup outcomes read.
- **Counted prospective window (`PROSPECTIVE`):** `F_date .. F_date + 60 clean trading sessions` (`[GUESS: ~3,000–3,600 clean RTH fires]`).

## 3. Population (Outcome-Blind)
- Source: `active_setups`, `is_cluster_primary IS TRUE` (`POOLED_TRADE_FILTER`), `REAL_TRADE_FILTER` (`origin_status IN ('ACTIVE','SHADOW')`, `MTM_CLAUSE_V2`, all 5 `*_basis IS NOT TRUE`).
- Session & clock: RTH `09:35–15:00 ET` (`56100 <= dec_sec <= 75600`), excluding `bad | unsafe | roll | thin` dates (`eval_head1.exclusions`), `target_dist >= 1000` (lateness: see Claude edits), null geometry/expiry, or `resolveDirection(row) IS NULL`.
- Sample weights (training only): outcome-blind `cv.uniqueness(df, 60)` from `fired_at` (never realized hold duration).

## 4. Labels & Policy
- Labels: tick-level first passage on `store.py` NQ ticks (`fills.REALISTIC` primary: `15 s` delay, `1 tick` slip, `1 tick` limit/target trade-through; `fills.STRESS` secondary: `90 s`, `3 ticks`, `2 ticks`), `1 MNQ = $2/pt - $2 RT`, up to `min(expires_at, 16:00 ET)`. Unfilled resting limits = `$0` in both arms.
- Policy rule: **TAKE** iff `E_hat[dollars_REALISTIC | X] > 0`, else **SKIP** (`$0`). No post-hoc threshold tuning.
- Target & calibration: direct regression on `dollars_REALISTIC` (primary); secondary two-part/calibrated probability arm with in-fold isotonic calibration if selected by inner CV (`<= 5` hyperparameter sets total).

## 5. Features & Allowed Setup Inputs
- **Allowed:** `C1–C6` from `features.py` + `features2.py` (replacing raw `f_kyle*` with `f_kyle*_sf`; omitting `features_h2.py` KDE and Hurst), prequential Head 1 (`pred_y60`, `pred_base_y60`, `forecast_range_pts`, `to60_cal`), `is_long`, `is_long`-signed flow/momentum/ES-divergence (`dir_*`), coarse `bet_class` (`VALUE_FADE`, `CONTINUATION_LEGACY`, `OTHER`), scale-free geometry (`target_dist/F`, `stop_dist/F`, `rr_ratio`, `max_hold_min`).
- **Forbidden:** `setup_type`, `origin_status`, `status`, `suppression_reason`, `size_multiplier`, `touch_quality_vol_z`, and any resolution/P&L column.
- **Models compared:** `M_static` (`bet_class + is_long + geometry`), `M_state` (`C1–C6 + Head 1 + dir_*`), `M_full` (`M_static + M_state`, **PRIMARY**).

## 6. Baselines, Placebos & Synthetic Harness
- Baselines: `Take-All`, `M_static` (matched-`N_skip` and zero-hurdle), and `U1` (`target_dist / F > 0.50`) on `ACTIVE` subset.
- Placebos (on `DEV` prior to freeze): (1) across-date label permutation within `(bet_class, 30-min RTH clock bucket)`; (2) 20-draw random-column placebo holding `M_static` fixed (`M_full` must beat null `+ 2 SD`).
- Synthetic harness (`--synthetic noise|planted`): must pass after final code edit (`cv-111`) before freeze.

## 7. Prospective Checkpoints & PASS / RETIRE Criteria (`F_date+`)
- **Checkpoint 1 (`N_days = 25`, harm-only):** Abort/park if `Δ_REALISTIC` 95% CI upper `< 0`, skip rate outside `[5%, 70%]`, or feature drift `> 1.5 SD`.
- **Checkpoint 2 (`N_days = 60`, primary counted look; `MDE [to be pinned from DEV label variance before freeze]` vs `co-025` bar `0.015 ADR20 = 8.9 pt = $17.9/trade`):**
  - **PASS** iff ALL hold for frozen `M_full` (`PROSPECTIVE` primary; monthly expanding refit secondary):
    1. Paired `Δ_REALISTIC` (policy minus `Take-All`) `> 0` with **1-day AND 5-day block-bootstrap 95% CIs strictly > 0**;
    2. `Δ_STRESS > 0` (point estimate);
    3. (Amendment A1) 1-day block-bootstrap 95% CI LOWER bound of `Δ_full - Δ_static` (zero-hurdle `M_static`, paired per fire) `> 0`, AND the `VALUE_FADE` `Δ_full - Δ_static > 0` (point); matched-N `M_static` reported;
    4. Out-of-sample `E_hat` quintiles monotone (`Spearman rho > 0`, `Q5 - Q1 > 0`);
    5. Both chronological halves `Δ > 0`, AND `Δ_active >= 0` on `ACTIVE`/`SIM_FORWARD_TEST` subset.
  - **DSR:** Computed via `scripts/ml_meta_labeling/deflated_sharpe.py` on daily P&L across total trial count; reported, non-gating.
  - **co-025:** If PASS fails with `MDE <= 0.015 ADR20`, record as **powered null #1** and park (do NOT retire on 1 null; retirement requires 2 independent powered nulls or user decision).

## Amendment A1 (2026-11-18, before the freeze and before any prospective outcome; Claude)
Found by the synthetic harness of Hydrogen Medium job 31b (scratch/hydrogen_msm_head3_build_job31b_20261118.md): with signal ONLY in the static inputs (`static_only` null, 50 seeds) the full 60-session pass rule passed **19 / 50** times, because gate 3 compared `Δ_full - Δ_static` by its point estimate (a coin flip once the static signal clears gates 1, 2, 4, 5). Also, the class-n-weighted "pooled within-bet_class Δ" equals the overall Δ by construction (the harness printed 7.829 for both) and tested nothing. Gate 3 now requires the 1-day block-bootstrap CI lower bound of the paired `Δ_full - Δ_static` to be > 0 and the `VALUE_FADE` (about 82 percent of fires) full-minus-static gain to be > 0. Harness re-run on the amended rule: see scratch/msm/head3/harness_A1.log. No other gate, sample, label or model changed.

## D. DEV gate (written 2026-11-18 BEFORE any DEV policy statistic is computed; Claude)
One EXPLORE look (family `msm_head3_dev_eval_20261118`, tests 1) runs `eval_head3.py --mode dev --confirm-dev --run-placebos` on the 5,589 DEV fires (expanding walk-forward as specified in section 6). **PROCEED to the freeze and the prospective test only if BOTH hold:** (D1) the walk-forward `Δ_full - Δ_static` exceeds the random-column placebo null mean + 2 SD (20 draws); (D2) it exceeds the label-permutation placebo's `Δ_full` minus the real `Δ_static`. Otherwise Head 3 is PARKED with its DEV numbers (no prospective spend; not a co-025 null because DEV is not a pre-registered powered test of the frozen model). All other DEV numbers (Δ vs take-all, quintiles, halves, by class, U1 overlap) are reported, not gated; none can PASS Head 3. The 60-session 80%-power MDE (for a two-sided 95% CI lower bound > 0: one-sided alpha 0.025, 1.960 + 0.842 = **2.80** SE; job 32 MUST 3) is pinned from the DEV walk-forward's 1-day bootstrap SD of `Δ_REALISTIC` scaled by sqrt(DEV OOS days / 60) x 2.80, written into section 7 before the freeze in $/fire AND $/skip (= $/fire / skip rate; the $/skip figure is the one compared with the co-025 bar of $17.9 per trade), alongside gate 3's `Δ_full - Δ_static` MDE.
Known harness property (Amendment A1 run, scratch/msm/head3/harness_A1.log): under a static-only null, SD(z) of the paired `Δ_full - Δ_static` is 1.44 (the frozen-model comparison is conditional on the fitted models, so its 1-day CI is narrower than the unconditional spread); the false full-pass rate was 3 / 50, inside the <= 5 / 50 criterion. Reported next to the result.

## Job 32 fixes (2026-11-18, Hydrogen High review-only pass scratch/hydrogen_msm_head3_prefreeze_review_job32_20261118.md, RUN AFTER FIXES; all applied by Claude before the DEV look)
- DEV gate D now computes BOTH D1 and D2 and reports the U1 overlap on ACTIVE fires (U1 skip = `g_target_over_F > 0.50`; Head 3's gain beyond U1 on ACTIVE).
- The secondary two-part / calibrated-probability arm of section 4 is NOT implemented: the frozen pipeline is a direct `dollars_REALISTIC` regression only.
- DEV population after `eval_head1.exclusions`: active_setups clean RTH history starts 2026-07-09; counts after the lateness drop are printed by the extractor and the DEV run.
- **Forward start `F_date`** = the first session whose 09:35 ET decision window begins after the `--freeze` timestamp (2026-11-18 if frozen before 09:35 ET today, else 2026-11-19); stored as `prospective_from` in frozen_config.json and enforced by `--score-day` and `--read`.
- Gate 3 stays on the 1-day block CI; the 5-day block CI of `Δ_full - Δ_static` is reported. The prereg file is SHA-locked at the freeze. Nightly blind counts never write NaN. Matched-N static skips exactly n_skip fires.
