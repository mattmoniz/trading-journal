# Result 2026-11-17 21:17 ET: H60_k3 scale-free rebuild, Gate A (explore walk-forward) = NOT PASSED

Prereg: docs/MSM_H60_SCALEFREE_PREREG_20261117.md (sha 40c418ecc32b4601, unchanged since commit). Ledger look 414 (EXPLORE, tests = 1, family msm_h60_scalefree_explore_20261117). Script: `scripts/msm/eval_head2.py --scalefree --no-kfold` (commit 0b4227a; Hydrogen Medium job 20b build, audited by Claude; noise + planted harness ran after the last code edit, cv-111). Output: scratch/msm/head2/gateA_scalefree_counted.log, scratch/msm/head2/stage2_results_scalefree.json, oof_stage2_scalefree_H60_k3.parquet.

## Gate A (fixed before the look)
| Criterion | Value | Verdict |
|---|---|---|
| 1. S1 > 0 and >= +4.05 USD per trade (half of Stage 2's +8.09) | M_full_sf S1 **+7.68** [-1.20, +17.17] (1-day block), p 0.046 | PASS |
| 2. S1 > 0 in BOTH chronological halves | **-1.86** (2023-10..2024-07) / +15.60 (2024-07..2025-05) | **FAIL** |
| 3. S4 (M_full_sf minus M_mom) point > 0 | +5.38 [-7.85, +20.00], halves -4.04 / +14.79 | PASS |

**Gate A = NOT PASSED** (criterion 2). Per prereg section 2: Option 5. The H60_k3 lead is downgraded; no forward prereg, no Gate B, no Sim1 orders under this plan. A descriptive forward log only.

## Reported (not gating)
- 382 walk-forward dates (2023-10-05..2025-05-16), 2,506 fires, long share 0.52.
- S1 block CIs: 5-day [-0.41, +15.58], 10-day [-1.02, +16.13]; unweighted +8.87; **top-5-day share 0.78** (5 best days carry 78 percent of the total).
- S2 +7.50; S3 REALISTIC +4.80 [-4.75, +15.15], STRESS +1.34; S5 quintile rho +0.60.
- M_mom (momentum only) S1 +3.96 [-3.00, +11.23], halves +1.57 / +6.32. M_flow_es_sf (no KDE) S1 +3.85 [-4.38, +11.93].
- Monthly fire rate 0.05-0.33 (median ~0.21); inner-CV class picks: hybrid 12, lgb 4, ridge 4 (+1 hybrid); KDE bandwidth pick varies every month across all six u-levels (no stable choice).
- DSR (daily P&L, 69 trials): 0.61, does not pass 0.95.

## Reading
- The scale-free inputs removed the drift (f_kyle*_sf explore -> 2025-08..2026-11 shift <= 0.06 SD vs +3.4 SD raw) and the point estimate held (+7.68 vs Stage 2 +8.09), but the gain sits entirely in the second half of explore and in a few days: the first ~9 months are negative. That is the pattern the halves rule exists to stop.
- Momentum alone earns about half of it (+3.96), and its own halves are both positive; the incremental part of the full model (S4) is negative in the first half.
- The month-to-month KDE bandwidth swings say the volume-profile inputs carry no stable signal at any scale.

## co-025
Not retire-grade and not an independent null: this look reuses the Stage 2 explore data (look 412), and the H60 MDE (S1 SE ~4.7 USD, 80 percent MDE ~11.7 USD at alpha 0.05, ~14 at the Holm step) sits at the 0.015 ADR20 bar, as Stage 2 already found. H60_k3 direction is PARKED, not retired.

## Next-step tree
- Default (prereg Option 5): descriptive forward log of the scale-free model on 2026-11-18+ sessions (blind counts, no promotion, no Sim1 orders), so the record keeps growing without a forking-path retest on explore.
- Do NOT tune and re-run on explore (any change now is a new hypothesis and needs fresh data).
- Revive path: a new prereg judged ONLY on prospective sessions (>= 2026-11-18), registered before any of them is read.
