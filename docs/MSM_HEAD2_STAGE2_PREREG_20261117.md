# Pre-registration DRAFT: MSM Head 2 STAGE 2 — tick-only direction primary on explore (RTH). NOT FROZEN (draft 2026-11-17 ~13:20 ET, for Hydrogen High design critique)

Blueprint and staged plan: docs/MSM_NEXT_PHASE_DIRECTION_BLUEPRINT_20261117.md (critique round 1 adopted). Engine: docs/MARKET_STATE_MODEL_PLAN_20261116.md v2, methods docs/MSM_METHODS_REFERENCE_20261116.md. Explore era only (2023-03-07..2025-05-16); the sealed year (Head 2's one spend) and the forward era are not read. Stage 2 does not depend on the depth data (Stage 0/1 run in parallel on 2026-06+ only).

## 0. What has already touched these labels (disclosure)
- Direction labels on explore events were computed once before (scratch/msm/step2/labels.parquet: H 60, 1:2, REALISTIC/STRESS, both sides) and READ only for step 2 Q2 (look 395): 336 CUSUM events on 175 dates (about 2% of events), side-minus-opposite on the NQ-ES divergence side, NOT SHOWN. No other script summarized them (grep of scripts/msm and scratch/hydrogen_msm, 2026-11-17).
- The explore years were mined many times for order-flow direction with other data and populations (7 flow claims, 3 depth claims, plan section 0). Stage 2's tick-exact two-sided labels at CUSUM events, the learned composite and the KDE inputs have not been evaluated before.
- Labels for this stage: scripts/msm/labels_h2.py (same label code as every msm head; H 60 1:2 columns reproduce step 2's stored values exactly).

## 1. Question
At NQ RTH CUSUM events, does a learned, mirror-symmetric direction score built from price state, order flow (incl. aggressor-split Hawkes), ES divergence and a causal volume-at-price KDE pick the better side of an asymmetric box well enough to pay after REALISTIC costs, beyond (a) a random side, (b) a random side with the same long/short mix, and (c) a momentum + volatility model?
A NO parks the tick-only primary with its numbers (co-025: a powered null is one of the two retire nulls). Stage 3 (meta-label) is fitted ONLY if Stage 2 passes.

## 2. Population, labels, cells
Events: scratch/msm/events/events_rth.parquet, explore, CUSUM (primary) and RANDOM (consistency, not gated), same exclusions and warm-up as step 2 (dates with >= 22 prior sessions; roll weeks and bad dates excluded upstream). RTH only (09:35-15:00 decisions).
Per event and side: labels.trade_label, entry = first print >= decision + 15 s (REALISTIC; STRESS 90 s), stop 1u, target k u, vertical barrier H min, u = sigma_t x sqrt(H) x price, stop-first ties, USD 2 per point, USD 2 round trip.
Target of the model: D = USD(long) - USD(short) for the cell. Cells (Holm family of 3): **H60 k2 (PRIMARY)**, H60 k3, H15 k2. k1 boxes are diagnostic only (reported, never counted).
Sample weights: average uniqueness at the cell's H (cv.uniqueness).

## 3. Inputs (no outcome; prefix-invariance tested)
Library = Head 1 step 2 inputs (features.py B + X, features2 C1-C6) + scripts/msm/features_h2.py (tests: scripts/msm/test_features_h2.py: brute-force KDE, Hawkes hand loop, prefix invariance through the live path, mirror):
- signed Hawkes h_lr / hv_lr at 10 / 60 / 300 s (count and size weighted);
- causal KDE of exact tick volume at price over the prior N in {1, 5, 20} same-contract sessions + today so far: density k_d and slope k_g in sigma-60 units at bandwidth h; ONE h per fit chosen by inner CV among {0.5, 1.25, 2.5, 5.0} points (all three N at that h enter together); k_nprior.
Mirror map (price reflected about the decision price; used for augmentation, section 4): NEGATED: p_r5/30/120, x_ret30, x_imb30, x_cusum_dir, f_imb1/5/30, e_r5/30, e_div5/30/30s, e_imb30, h_lr*, hv_lr*, k_g*, s_pdc, s_ppoc, s_vwap, s_on_pos, s_on_imb, s_open_vs_va; p_pos1/5/20 -> 1 - p; SWAPPED AND NEGATED pairs (a level above at +d becomes a level below at -d): (s_pdh, s_pdl), (s_pvah, s_pval), (s_onh, s_onl), (s_or5h, s_or5l), (s_ibh, s_ibl), (s_pwh, s_pwl); UNCHANGED (unsigned state): all B, x_sigma, x_accel, x_absret30, x_vol30rel, x_dow, p_eff*, C2, f_vpin, f_kyle*, f_absorb30, f_hawkes*, s_touched, C5, k_d*, k_nprior. A unit test checks mirror(mirror(x)) = x and that every library column is classified.

## 4. Model (scripts/msm/cv.py, unchanged)
Each outer training fold is MIRROR-AUGMENTED: every training event appears twice, (x, D) and (mirror(x), -D), same date and weight. Consequences: an unconditional long drift cannot be learned (the augmented mean of D is exactly 0), and a ridge fit is exactly antisymmetric (unsigned inputs get zero weight except through trees' interactions). Deviation from the critique's two-row side stacking, documented: the policy only needs Delta = E[USD|long] - E[USD|short], so D is modelled directly; the two forms carry the same information and the mirror enforces the parity the critique asked for, including for trees.
Class (ridge / LightGBM / hybrid on the momentum base) and settings by inner date-grouped CV inside the training fold (cv.FittedModel), outer K = 6 contiguous date blocks, 1-session embargo. Predictions are made on the ORIGINAL (unmirrored) test events only. Score Delta_hat(x).
Models fitted (the trial count for the Deflated Sharpe = cells x models x bandwidths, recorded):
- M_mom (baseline c): p_r5/30/120, x_ret30, x_sigma, b_clock, b_clock2, v_sigfast_ratio.
- M_noflow (descriptive): B + X + C1 + C2 + C4 + C5.
- M_flow_es (descriptive): all of the library except the KDE inputs.
- **M_full (CANDIDATE)**: the whole library incl. KDE (h by inner CV).
Every model's base_cols (the hybrid's linear base and the cv reporting baseline) = M_mom's inputs.

## 5. Policy (the blueprint's primary trigger with rolling thresholds, hr-003)
For each event date d, the thresholds are the 90th and 10th percentiles of Delta_hat over all CUSUM events of the previous 60 explore sessions (their own out-of-fold predictions); dates without 60 prior sessions are not traded (about the first 60 of ~500 dates). FIRE long if Delta_hat >= P90, short if Delta_hat <= P10, else no trade. One position per event (overlapping fires are all counted, weighted by uniqueness in the CI; the unweighted figure is reported too).
Per fired event: P&L = USD on the chosen side at REALISTIC (STRESS reported).

## 6. Statistics (day-blocked bootstrap over trade dates, 10,000 draws; 5- and 10-day blocks as sensitivity)
S1 vs RANDOM DIRECTION (50/50): mean over fires of side x D / 2 (= P&L minus the exact expectation of a coin-flip side at the same events). Counted test: one-sided p (H1 > 0), Holm over the 3 cells.
S2 vs BIAS-MATCHED random side: P&L minus [q USD(long) + (1 - q) USD(short)] with q = the candidate's long share among its fires in that cell (removes any long/short tilt from the comparison).
S3 ABSOLUTE: mean P&L per fire at REALISTIC (and USD per day); STRESS mean.
S4 vs M_mom: per-day difference of summed P&L (candidate fires minus M_mom fires under the same rule), all dates and each half.
S5 MONOTONE: on ALL CUSUM events, quintiles of |Delta_hat|: mean of sign(Delta_hat) x D / 2 per quintile; Spearman over the 5 quintiles and top minus bottom.
S6 WALK-FORWARD: cv.walk_forward-style expanding monthly fits (from 2023-09, >= 60 training dates), same policy; S1 on its fires.
S7 RANDOM-clock events: the same per-fold models scored on RANDOM events, S1 reported (consistency; not gated: CUSUM events are where the live sampler fires, so a CUSUM-only effect is still tradable).
Also: top-5-day share of S1 (cv.075), long and short fires separately, fire count per day, k1 diagnostic box.

## 7. PASS (per cell; the primary cell decides the stage)
ALL of: S1 Holm p < 0.05 and its CI excludes 0; S2 > 0 (point); S3 REALISTIC CI lower > 0 and STRESS point > 0; S4 > 0 overall and in both halves (point); S1 > 0 in both explore halves and in S6; S5 Spearman > 0 and top quintile > bottom.
PASS on H60 k2 -> Stage 3 (meta-label, own prereg) and the Stage 4 sealed spend freeze. A secondary cell passing alone is reported as a lead with its own next step, not a stage pass.
NOT PASSED -> parked with the numbers; the descriptive ablations say which inputs (if any) carried direction. Two pre-registered nulls with MDE <= 0.015 ADR20 retire the idea (co-025); this test's MDE (GUESS, Hydrogen: about 0.12-0.15 u, USD 8-14 per trade) is stated in the result, so a null here is not a retire null on its own unless that MDE meets the bar.

## 8. Ledger, harness check, order of work
1. Harness check BEFORE any label is read: the full evaluation on SYNTHETIC labels (D = noise of the real scale, plus a planted signal on one signed input in a second run): the noise run must show S1 CI covering 0 for all models, the planted run must recover the signal and its sign, mirror-augmented ridge must be exactly antisymmetric. No label read, no look.
   DONE 2026-11-17 13:12-13:18 ET (scratch/msm/head2/harness_{noise,planted}.log; rows 21,159 = CUSUM 15,698 + RANDOM 5,461 on 501 dates; primary cell, no walk-forward, 2,000 draws): ridge antisymmetry max error 5e-14 / 4e-14. NOISE: every model's S1 CI covers 0 (M_full -1.10 [-4.88, +2.41], p 0.72; M_mom -0.44; M_noflow -3.17 [-6.76, +0.35]; M_flow_es +0.61); S3 sits near the cost drift as expected. PLANTED (60 x standardized h_lr60): M_full +40.8 [36.6, 45.3], quintile rho +1.00; M_flow_es +41.8; M_mom +25.6 and M_noflow +25.8 recover part of it because h_lr60 is correlated with price momentum (Spearman 0.76 with p_r5; momentum inputs explain R2 0.565 of it), not a harness leak. Design note from the same check (features only): h_lr60 has Spearman 0.94 with f_imb1 and 0.82 with f_imb5, so the signed Hawkes inputs largely restate trade-side imbalance (the critique's 're-run' warning); they stay in M_full as registered, and M_flow_es vs M_noflow is where any flow contribution shows.
2. Freeze: this file's sha, commit, scratch/msm/head2/stage2_freeze.json.
3. ONE counted look (scripts/msm/log_look.mjs, family msm_head2_stage2, tests = 3) logged before the label join; result doc + recordClaim; Hydrogen High review-only pass on the result before any next stage.
4. Uncounted descriptive ablations AFTER the counted run (separate script, own look): FFD (the blueprint item, one slot) and a causal 2-state HMM regime probability (forward-filtered only, parameters fitted on the prior 60 sessions; the blueprint's "HMM regime"), each added to M_full.

## 9. Not in this stage (stated)
Globex: needs its own event sampler and session-aware features (features2 is RTH-shaped: open, IB, RTH VWAP); registered as Stage 2G with its own prereg after this read (hr-002: a planned gap, not an untested one). Depth OFI: Stage 1 (forward-era depth only). Execution and the 400 ms maker loop: Stage 5. Head 1's forecast as an input: its inputs (B, sigma, C2) are in the library; the nested Head 1 forecast is not added (it would need Head 1 refit inside each fold for no new information).
