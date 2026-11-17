# MSM Head 2 Stage 2 RESULT (counted, explore): tick-only direction primary — NOT PASSED in all three cells

Prereg: docs/MSM_HEAD2_STAGE2_PREREG_20261117.md, FROZEN (sha ee7e02c7…, commit 5ee0c43; freeze record scratch/msm/head2/stage2_freeze.json), basis = WALK-FORWARD (amendment A1 + job 15 fixes, section 11). Counted look **412** (family msm_head2_stage2_20261117, 3 tests, Holm), run 2026-11-17 17:47-18:18 ET, `scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/eval_head2.py`. Output: scratch/msm/head2/stage2_results.json, stage2_output.txt, stage2_counted_run.log, walk-forward and K-fold predictions oof_stage2_<cell>.parquet. Population: 15,247 CUSUM + 5,010 RANDOM RTH events on 501 explore dates (2023-03-07..2025-05-16); walk-forward evaluated dates: 382 (first fires ~2023-10). Units: USD per trade, 1 MNQ, after the round-trip cost. Sealed year and forward era NOT read.

## Plain-language answer
Order flow did not call the next 15-60 minutes' direction well enough to show an edge. In the main cell the full model beat a coin flip by **+$6.58 per trade, 95% range −$4.99 to +$17.12** (Holm p 0.257). The test could reliably detect an edge of about $14-17 per trade, so a smaller real edge is not ruled out at 60 minutes. At 15 minutes the test was sharp (it could see about $4) and found nothing, and costs make that horizon negative.

## Gates (M_full decides; section 7 as amended)
| cell | S1 vs coin flip | Holm p | S2 CI low > 0 | S3 realistic | S3 stress | S1 halves | S4 vs M_mom | S5 top−bottom | PASS |
|---|---|---|---|---|---|---|---|---|---|
| H60_k2 (primary) | +6.58 [−4.99, +17.12] | 0.257 | no | +3.72 [−7.78, +14.17] | −0.42 | −3.03 / +13.95 | +5.53 [−12.45, +22.00] | yes | **NO** |
| H60_k3 | +8.09 [−0.97, +17.49] | 0.118 | no | +5.73 [−3.74, +15.56] | +1.88 | +2.61 / +13.00 | +6.36 [−5.74, +19.46] | yes | **NO** |
| H15_k2 | +0.45 [−2.23, +3.03] | 0.367 | no | −3.67 [−6.42, −0.99] | −5.90 | +2.75 / −1.82 | −5.62 [−17.73, +6.66] | no | **NO** |

DSR (primary, daily P&L, 69 trials): Sharpe 0.049/day, deflated 0.018 (fails 0.95); daily P&L excess kurtosis 21.8 (heavy tails: a few days dominate).

## Which inputs carried what (H60_k2, walk-forward S1; none separable from 0)
| model | inputs | S1 | 95% CI |
|---|---|---|---|
| M_mom | price momentum + clock (8) | +2.58 | [−4.42, +9.40] |
| M_noflow | everything except order flow | +3.19 | [−4.47, +10.41] |
| M_flow_es | everything incl. flow + ES, no volume profile | +6.47 | [−4.74, +17.70] |
| M_full | + causal volume-at-price profile (h chosen in-fold) | +6.58 | [−4.99, +17.12] |

The flow models point about $3-4 above the non-flow ones, all inside noise. The volume profile added nothing beyond flow (+6.58 vs +6.47). RANDOM-clock events under the same thresholds: M_full +2.56 (H60_k2), +8.43 (H60_k3), −1.47 (H15_k2), the same signs as CUSUM.

## Power and the retire rule (co-025)
Walk-forward S1 SE: H60_k2 $5.64 (80%-power MDE $14.0 at α 0.05, $16.8 at the worst Holm step), H60_k3 $4.71 (MDE $11.7 / $14.0), H15_k2 $1.34 (MDE $3.3 / $4.0). The retire bar (MDE ≤ 0.015 ADR20 ≈ 7 pt ≈ $14 on 1 MNQ):
- **H15_k2 is a well-powered null** (MDE ~2 pt): the first of the two retire-grade nulls for **15-minute** tick-only direction.
- **H60 cells are NOT retire-grade** (MDE at or above the bar): parked, not retired.

## Leads (post hoc reading of registered outputs, NOT findings)
1. H60_k3 (the wider 1:3 box): positive in both halves (+2.61 / +13.00), on RANDOM events too (+8.43), S3 stress > 0, S4 > 0 in both halves; raw one-sided p 0.039 before Holm. A lead for the forward era (an untouched sample), not the sealed year.
2. Recency: H60 second halves (+13.95, +13.00) are well above the first halves. That could be regime drift or more training data in later walk-forward months; the forward era is where it would show.
3. Direction asymmetry: M_flow_es short fires +14.17 vs long +2.54 (H60_k2); M_full short +10.25 vs long +5.89. Descriptive.

## Method notes
- The K-fold S1 (reported only) disagreed with walk-forward on the same cells by up to 7 USD (M_flow_es H60_k2 −0.55 vs +6.47; M_mom H60_k3 −4.56 vs +3.96): the instability amendment A1 removed from the gates (claim msm_kfold_oof_ci_too_narrow_20261117).
- The pre-freeze harness on synthetic outcomes (noise covers 0, planted recovered) is in prereg section 11.

## Next (per prereg)
- Stage 2 NOT PASSED → Stage 3 (meta-label) is NOT fitted, and Head 2's sealed spend is NOT made on this primary.
- Descriptive ablations (FFD, causal HMM regime; section 8 item 4) remain optional, under their own look.
- Stage 1 (depth: OFI + the user's Micro-Price Divergence, 2026-06+ depth era) is the next information source. It is the natural next test because the tick-only flow lead is positive but underpowered. Its prereg must carry the job 14 OFI guards and the walk-forward basis from A1.
- Forward-count lead: H60_k3 M_full walk-forward direction on forward-era events (2026-06-15+), read once at a pre-set N under its own prereg, if the user wants it.
- Review-only pass: Hydrogen High job 16 on this result.
