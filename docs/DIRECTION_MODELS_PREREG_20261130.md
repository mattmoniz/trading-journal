# Pre-registration DRAFT (NOT FROZEN): setup-free direction models D-RTH and D-GLX (2026-11-30)

Status: DRAFT. Frozen only after (a) the Opus xhigh code review of the build, (b) the synthetic harness passes at the
designed alpha (cv-120), (c) the user's two choices in section 9. Freezing = sha256 written to
scratch/msm/dir/prereg_freeze.json; eval_dir.py refuses its counted mode until then. No outcome label of either model
has been read by anyone (labels_h2_rth / labels_glx were built by scripts that print counts only).
Design: docs/DIRECTION_MODELS_RTH_GLX_PLAN_20261130.md v2; critique scratch/opus_critique_direction_models.md.

## 1. Question

Does a model that sees only market data (no named setup) call the direction of the next 60 (RTH) / 120 (Globex) minutes
well enough to trade after costs?

## 2. Populations (all outcome-blind, built and committed)

- D-RTH: msm RTH CUSUM events 09:35-15:00 (events.py, m 3.4469 fitted on explore half 1) + 10 RANDOM / session;
  explore 2023-03-07..2025-05-16 after E1.exclusions and the VA-mismatch rule: 15,247 CUSUM / 501 sessions.
- D-GLX: Globex CUSUM events 18:30-06:25 at the same m (events_glx.py) + 10 RANDOM / night; sessions with the evening
  missing, a roll, or a flag in scratch/msm/dir/globex_exclusions.csv (H / L or contract mismatch vs the DB bars,
  holiday-adjacent) or the VA-mismatch rule are excluded.
- Labels: labels.trade_label, both sides, stop 1u, target k u, REALISTIC / STRESS bands; D-RTH u = sigma x sqrt(60) x
  close; D-GLX u = sigma x sqrt(H) x close x the seasonal factor (seasonal_u.py).

## 3. Inputs (frozen lists: eval_dir.py at the freeze commit)

D-RTH 106 columns = eval_head2 FLOW_ES_SF + C8 VIX (lag 1) + C9 + C10 + C11 + 4 interactions; D-GLX 74 columns =
features_glx C1-C6 + C8 (lag 2) + C9 + C10 + C11 vr + C12 clocks + 2 interactions. Every column has a mirror class
(asserted). Causality: prefix tests (scripts/msm/test_features_dir.py) pass for C8-C11 RTH and Globex C1-C6.

## 4. Procedure (eval_dir.py; the eval_head2 machinery)

Monthly expanding walk-forward (test months from 2023-09, >= 60 training dates), inner-CV class pick (ridge / LightGBM /
hybrid), mirror augmentation, antisymmetric score / inner-OOF scale; fire long at >= the rolling P90 of the prior 60
dates' CUSUM scores, short at <= P10. Models: M_full (the library) and M_mom (momentum + clock) alongside.

## 5a. Synthetic harness record (2026-11-30, no label read; scratch/msm/dir/harness_noise_seeds_20261130.log)

Noise (11 draws per model: default + seeds 1-10): the 95 percent CI of u-S1 excluded 0 in 1 of 11 for each of RTH
M_full, RTH M_mom, GLX M_full, GLX M_mom (design bar: >= 9 of 10 cover 0; PASS). One-sided p < 0.05 on noise: M_full
3 of 22 (RTH default p 0.004 and seed 7 p 0.033; GLX seed 10 p 0.010): binomial P(>= 3 | 22, 0.05) ~ 0.10, so within
chance but possibly slightly anti-conservative -> Gate S significance uses the day-level sign-flip placebo (section 8),
with the bootstrap p reported. Planted signal: recovered with its sign by M_full in both models (final configuration
re-run: scratch/msm/dir/harness_planted_final_20261130.log); in RTH the planted input (c10_r0.5_leg) is collinear with
momentum, so M_mom recovers it too (the planted check does not separate new inputs from momentum in RTH; it does in
Globex: M_full +0.20 vs M_mom +0.07).

## 5. Statistics

S1 = mean of side x D / 2 over fires, D = (dL - dS) / (2u) (risk units), uniqueness-weighted, 1-day block bootstrap
(valid under the walk-forward martingale-difference argument, eval_head2 A1). S3 = USD P&L per fire, REALISTIC (STRESS
reported). Up / down sessions by the session's own move (RTH 09:30-16:00; Globex 18:00-09:30).

## 6. Gate A (explore walk-forward screen; one EXPLORE look per model)

Primary cell D-RTH H60_k3, D-GLX H120_k2. PASS iff all: A1 S1 > 0; A2 S1 > 0 in both chronological halves AND on up and
down sessions; A3 S3 REALISTIC > 0; A4 RANDOM-clock S1 under the model's own thresholds has the same sign as CUSUM;
A5 (D-RTH) S1 >= the look-414 walk-forward H60_k3_sf predictions (oof_stage2_scalefree_H60_k3.parquet, wf_M_full_sf)
re-scored in risk units on the same evaluated dates. D-RTH Gate A carries no inferential weight (explore read >= 4
times for RTH next-hour direction: looks 176, 412, 414, 576); D-GLX Gate A carries limited weight (looks 97, 576).
Reported: 5 / 10-day block CIs, S1 without the 5 best days, top-5 share, M_mom, monthly fire rate and score SD, DSR at
the cumulative trial count (~120 + this family), per-segment results (Globex).

## 7. Gate B (feature-only, no labels; before any sealed spend)

Score the sealed-year and forward features with the explore-fitted procedure: median monthly normalised-score SD within
0.8-1.3 of explore's; fire rate 0.10-0.32 in >= 75 percent of months; score Spearman signs vs p_r120 and s_pdc as on
explore.

## 8. Gate S (the decisive single spend; only for a model that passed A and B)

Window per section 9 choice 1. The same monthly walk-forward continued through the window (training on earlier months
of the window is part of the same single look). Sessions without ES ticks (scratch/msm/dir/es_missing_sealed.txt) are
excluded from the primary and reported separately. PASS iff: S1 > 0 with one-sided p < 0.05 from a day-level sign-flip placebo of D (Rademacher, >= 500 draws
on the frozen walk-forward predictions; Holm across D-RTH and D-GLX if both spend; bootstrap p reported); S3 REALISTIC > 0; S1 > 0 in both halves and on up and down sessions; S1 > 0 without the 5 best
days. Then a registered forward confirmation (harm-only at 60 sessions, decision at 120-250), hr-031, the user's go.

## 9. Open choices (user)

1. Gate S window: the sealed year 2025-05-17..2026-06-14 alone, OR the sealed year + the first 120 forward sessions
   (from 2026-11-18) in one registered read.
2. Overnight drift arm (clock x sign of the prior RTH return, no mirror; judged on S2 vs the causal long share): yes / no.

## 10. Ledger, claims, register (co-023; filled at the freeze)

Families direction_rth_20261130 / direction_glx_20261130 (EXPLORE, tests 1 each); sealed families
direction_rth_sealed_20261130 / direction_glx_sealed_20261130 (spendSealedLook); claims recorded at every read;
register row; index rebuild. A null at any step is "not shown at this power", parked (co-025), with the power stated.

## 11. Next-step tree

- Gate A fail -> park the model; report what was / was not shown; no tuning on explore (any change = a new prereg judged
  on prospective sessions only).
- Gate A pass, Gate B fail -> fix the drifting input class (scale-free form), re-run Gate B only (no label).
- Gate S pass -> forward confirmation; Gate S fail -> parked; null #1 under co-025 if the MDE meets the bar.
