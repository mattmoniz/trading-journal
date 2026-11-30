# Pre-registration DRAFT (NOT FROZEN): setup-free direction models D-RTH and D-GLX (2026-11-30)

Status: DRAFT. Code review done (scratch/opus_review_direction_build.md: inputs causal by 2,420 scramble checks, mirror
classes exact by 2,574 reflection checks; MF-1 / MF-2 and SF-1..SF-7 applied in eval_dir v2, commit b2e15961). Frozen only
after (a) the v2 harness passes (section 5a), (b) the user's two choices (section 9). Freezing = `eval_dir.py --freeze`
writes scratch/msm/dir/prereg_freeze.json with the sha256 of this prereg, the git commit, every code file the run uses
and every explore input file; sealed inputs are added by `--freeze-add sealed` after the frozen code builds them. The
counted mode verifies all of them and a clean scripts/msm before it logs the look, and refuses otherwise. No outcome label of either model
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

D-RTH = eval_head2 FLOW_ES_SF + C8 VIX (lag 1) + C9 + C10 + C11 + 4 interactions (the RTH last-hour flag is dec_sec >=
14:45 ET); D-GLX = features_glx C1-C6 (GARCH row lagged one session: the dated row is written live at 20:20) + C8 (lag 2)
+ C9 + C10 + C11 vr + C12 clocks + 2 interactions. The exact lists are eval_dir.py at the freeze commit (the run prints
the counts). VIX rows are taken only from dates where all five symbols exist; live, a late 08:45 VIX load gives NaN (no
fallback). Every column has a mirror class (asserted). Causality: prefix tests (scripts/msm/test_features_dir.py: C8-C11
RTH, Globex C1-C6) plus the reviewer's future-scramble tests (C8-C12 both sessions, Globex C1-C6, the seasonal factor:
0 of 2,420 values changed).

## 4. Procedure (eval_dir.py; the eval_head2 machinery)

Monthly expanding walk-forward (test months from 2023-09, >= 60 training dates), inner-CV class pick (ridge / LightGBM /
hybrid), mirror augmentation, antisymmetric score / inner-OOF scale; fire long at >= the rolling P90 of the prior 60
dates' CUSUM scores, short at <= P10. Models: M_full (the library) and M_mom (momentum + clock) alongside.

## 5a. Synthetic harness record (no label read)

v1 (2026-11-30 early, scratch/msm/dir/harness_noise_seeds_20261130.log; seeds at 2,000 bootstrap draws, defaults at 4,000):
iid noise, 95 percent CI of u-S1 excluded 0 in 1 of 11 draws for RTH M_full / M_mom and 1 of 10 current-build draws for
GLX (the GLX default draw ran on an older build). One-sided p < 0.05: M_full 3 of 22, M_mom 2 of 22. The reviewer
recomputed the exact null on all 42 draws: bootstrap SE = 0.975 x the exact SE, nominal 0.05 runs at ~0.054 (not
anti-conservative). Planted (0.3 x a new input, ~10x any plausible edge): recovered by M_full in both models.
v2 (after eval_dir v2; scratch/msm/dir/harness_v2_20261130.log): DRY run of the counted path on synthetic labels with the
real schema; PATH NULL (a per-session minute random walk with the real sigma path, D at the real event times, so the
real window overlap is kept), 10 seeds per model, requirement >= 9 of 10 CIs cover 0 (cv-120); WEAK planted (0.06 x the
input, near the MDE), 5 seeds per model, reported as the power of Gate A; planted and iid noise re-run on the final build.
v2 RESULT (2026-11-30 05:15-06:46): DRY counted path joined 20,257 / 20,257 RTH and 37,771 / 37,771 GLX rows (29 GLX
sessions excluded by the data rules), every gate field computed. PATH NULL: M_full CI excluded 0 in 0 of 10 (RTH) and
1 of 10 (GLX) -> PASS (>= 9 of 10); M_mom (reference arm) 2 of 10 / 1 of 10. WEAK planted (u-S1 ~0.03-0.05): M_full
detected 4 of 5 (RTH) and 5 of 5 (GLX), i.e. power ~0.8-1.0 at that size on explore (in RTH M_mom also detects it: the
planted input is collinear with momentum). Sign-flip p tracks the bootstrap p in every draw. Planted / iid noise on
the final build: recovered / covered. HARNESS PASSED; the remaining freeze blockers are the user's two choices.

## 5. Statistics

S1 = sum_d a_d / sum_d b_d over fire days d, a_d = sum over the day's fires of w x side x D / 2, b_d = sum of w;
D = (dL - dS) / (2u) (risk units), w = cv.uniqueness. CI: 1-day block bootstrap (valid under the walk-forward
martingale-difference argument, eval_head2 A1); 5-day block CI reported. S3 = USD P&L per fire, REALISTIC (STRESS
reported). Up / down sessions by the session's own move (RTH 09:30-16:00; Globex 18:00-09:30).

## 6. Gate A (explore walk-forward screen; one EXPLORE look per model)

Primary cell D-RTH H60_k3, D-GLX H120_k2. PASS iff all: A1 S1 > 0; A2 S1 > 0 in both chronological halves AND on up and
down sessions; A3 S3 REALISTIC > 0; A4 RANDOM-clock S1 under the model's own thresholds has the same sign as CUSUM;
A5 (D-RTH) S1 >= the look-414 walk-forward H60_k3_sf predictions (oof_stage2_scalefree_H60_k3.parquet, wf_M_full_sf)
re-scored in risk units on the same evaluated dates. D-RTH Gate A carries no inferential weight (explore read >= 4
times for RTH next-hour direction: looks 176, 412, 414, 576); D-GLX Gate A carries limited weight (looks 97, 576).
Reported: 5 / 10-day block CIs, S1 without the 5 best days, top-5 share, M_mom, monthly fire rate and score SD, DSR at
the cumulative trial count (~120 + this family), per-segment results (Globex).

## 7. Gate B (feature-only on the sealed year; before any sealed spend; `eval_dir.py --gate-b`)

M_full of the primary cell refit on ALL explore CUSUM events (one fit_fold, the same inner-CV class pick; an EXPLORE look
with tests 0, family direction_*_gateb_fit) scores the sealed-year CUSUM features; no sealed label is opened. PASS iff:
median monthly score SD / the Gate A walk-forward M_full median monthly score SD is within 0.8-1.3; the fire rate under
the rolling P10 / P90 rule is within 0.10-0.32 in >= 75 percent of months; the signs of the score's Spearman with p_r120
and with s_pdc equal those of the Gate A walk-forward scores on explore.

## 8. Gate S (the decisive single spend; only for a model that passed A and B)

Window per section 9 choice 1. The same monthly walk-forward continued through the window (training on earlier months
of the window is part of the same single look). Sessions whose ES ticks are missing (RTH: the session's own ES file;
Globex: also the evening file) are excluded from training AND evaluation (C6 would be NaN, never seen in training;
eval_dir.es_missing_sessions; explore has none; the sealed tick-file list is scratch/msm/dir/es_missing_sealed.txt). PASS iff: S1 > 0 with one-sided p < 0.05 from the day-level sign-flip placebo (each fire day's a_d multiplied by an
independent Rademacher sign, 10,000 draws, seed 642, p = (1 + #{S1* >= S1}) / 10,001, on the walk-forward predictions;
Holm across D-RTH and D-GLX if both spend, `eval_dir.py --holm`; bootstrap p and 5-day block CI reported); S3 REALISTIC > 0; S1 > 0 in both halves and on up and down sessions; S1 > 0 without the 5 best
days. Then a registered forward confirmation (harm-only at 60 sessions, decision at 120-250), hr-031, the user's go.

## 9. Open choices (user)

1. Gate S window: the sealed year 2025-05-17..2026-06-14 alone, OR the sealed year + the first 120 forward sessions
   (from 2026-11-18) in one registered read.
2. Overnight drift arm (clock x sign of the prior RTH return, no mirror; judged on S2 vs the causal long share): yes / no.
   (The critique's A6 is this arm. It is opt-in because it takes direction from a prior return, which the user has said
   they distrust for direction; it is not built unless the user says yes.)

## 10. Ledger, claims, register (co-023; filled at the freeze)

Families direction_rth_20261130 / direction_glx_20261130 (EXPLORE, tests 1 each); sealed families
direction_rth_sealed_20261130 / direction_glx_sealed_20261130 (spendSealedLook); claims recorded at every read;
register row; index rebuild. A null at any step is "not shown at this power", parked (co-025), with the power stated.

## 11. Next-step tree

- Gate A fail -> park the model; report what was / was not shown; no tuning on explore (any change = a new prereg judged
  on prospective sessions only).
- Gate A pass, Gate B fail -> fix the drifting input class (scale-free form), re-run Gate B only (no label).
- Gate S pass -> forward confirmation; Gate S fail -> parked; null #1 under co-025 if the MDE meets the bar.
