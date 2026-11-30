# Setup-free direction models, RTH (D-RTH) and Globex (D-GLX): design v2 (2026-11-29 ~23:00 ET)

User 2026-11-29 ~22:00 ET: "Why don't you build an overnight version and an RTH one? How will it determine what to trade
from? Does it see peaks and valleys or VIX or price movement?" then "Start it now". Objective (11-03, market-first): a
model that reads market data and decides long / short / nothing with NO named setup.
v1 (commit 6eca5ae5) was critiqued by an Opus xhigh agent: scratch/opus_critique_direction_models.md (verdict: revise
before the prereg; as written a true +$8/trade edge passes about 4 percent of the time). Claude audited the key factual
claims (looks 97 / 176 / 576 are prior direction reads; mirror augmentation zeroes unsigned inputs in ridge,
eval_head2.py:61-66; the fire rule is the rolling P10 / P90 of the score, eval_head2.py:115-130; ES ticks are missing
2025-12-22..~2026-02-11) and adopts the changes below. Status: outcome-blind build in progress; no label read.

## 1. Decision rule (the house rule, eval_head2; critique M2)

At each CUSUM event the model scores direction: the antisymmetric part of a mirror-augmented model (ridge / LightGBM /
hybrid, inner-CV pick per month), scaled by its inner out-of-fold SD. Long when the score is at or above the rolling P90
of the prior 60 dates' CUSUM scores, short at or below P10, otherwise no trade. The trade = stop 1u, target k u, vertical
barrier H (labels.trade_label, shared fill model). "Predicted dollars > 0" (v1) is NOT used.

## 2. Cells (one primary per model; critique S2, S4)

- D-RTH: H60_k3 primary (its look-414 walk-forward comparator exists). H60_k2 reported.
- D-GLX: H120_k2 primary (overnight cost share of 1u is 0.07-0.11 vs 0.03 in RTH; cost drag falls as 1/H). H60_k3 reported.
- S1 measured in risk units (dollars / u per fire; critique M5): the explore second half had 58 percent larger u, which
  drove the old top-5-day shares. S3 REALISTIC stays in USD as the economic check.

## 3. Inputs (all causal; prefix / delete-the-future tests pass; scripts/msm/test_features_dir.py)

- C1-C6 RTH: features2 (unchanged). C1-C6 Globex: scripts/msm/features_glx.py (in-session quantities only from bars
  closed by t; prior RTH H / L / C, prior VA, prior week, ES; no absorption / pace / OR5 / IB; news minutes are CPI / NFP
  / FOMC only, so decisions end 06:25).
- C8 VIX (scripts/msm/features_dir.py): VIX1D / VIX percentile (60), VIX9D / VIX, z of 1- and 5-day VIX log changes, VXN
  and VVIX percentiles. No raw level (a calendar index for trees). Lag: RTH = prior trading day's close (ingested ~08:45,
  before 09:35); Globex = one more session back, because the prior close is NOT in iv_daily_history at 18:30 live
  (ingested_at checked 2026-11-29: next morning 08:45). Unsigned: modifiers only, plus the interactions below.
- C9 market state: va_ib_regime.compute_causal_va_ib categorical (c9_exp) + continuous shares of the last 30 / 60 closes
  above prior VAH minus below VAL (c9_fdiff, signed) and their sum (unsigned). Described as mostly C4 in continuous form.
- C10 swings: causal zigzag at 0.5u and 1.5u (legs ~15 and ~135 minutes): distance to last swing high / low (pair), age
  difference (signed) and minimum (unsigned), last leg and current-leg pullback from its running extreme (signed), swings
  confirmed in the last 120 min by confirmation time (unsigned), higher-high minus lower-low (signed) and sum (unsigned).
  Per-bar thresholds (live-identical); continuous across sessions; reset at a contract change.
- C11: variance ratio of 5- vs 1-minute returns over 120 min (unsigned); RTH first-half-hour return from 10:00 (signed).
- Pre-specified interactions (critique M3; so unsigned context can matter under the mirror): p_r30 x (c8_vix1d_vix_pct60
  - 0.5); c10_r0.5_leg x (c11_vr120 - 1); c11_first30 x last-hour flag (RTH, et >= 15:00); s_pdc x last-hour flag (RTH).
- Every column gets a mirror class (NEG / ONE_MINUS / PAIR / UNSIGNED) checked by an assert, as eval_head2.

## 4. D-GLX specifics

- Events: the RTH CUSUM multiple (no refit; same event in sigma units), decisions 18:30-06:25, 66 per night, + 10
  RANDOM. Sessions with the evening missing or after a roll dropped. 547 usable nights on explore.
- Symmetry: the primary stays antisymmetric (pure conditional direction). Overnight drift (Boyarchenko, Larsen and
  Whelan 2023) is a SEPARATE arm only if the user wants it (it is a clock x prior-return rule).
- Up / down split uses the session's OWN move (Globex 18:00-09:30; RTH 09:30-16:00), not the whole CME session.
- To build: Globex exclusions (high / low validation vs DB bars, holiday-adjacent evenings); DST-aware clocks (minutes
  since the Tokyo and European cash opens); features_2g segments; seasonal barrier unit (intraday periodicity factor,
  Andersen-Bollerslev) unit-tested for prefix invariance.

## 5. Data honesty (critique M7)

- Explore 2023-03-07..2025-05-16: RTH next-hour direction already read at least 4 times (looks 176, 412, 414, 576);
  Globex direction touched by looks 97 and 576. So Gate A is a SCREEN with no inferential weight for D-RTH, and limited
  weight for D-GLX. DSR reported at the cumulative trial count (~120 before this family).
- Sealed 2025-05-17..2026-06-14: never spent for a setup-free direction score, but 17 sealed looks / 30 tests already
  touched the window (7 direction-type), and C8 / C9 were motivated by sealed results (looks 525, 628). Spending it is
  fair for a FIXED pure direction score; a pass is only ~45-65 percent likely to be real, so a registered forward
  confirmation is required before Sim1.
- ES gap (scratch/msm/dir/es_missing_sealed.txt: 43 tick-file dates 2025-12-21..2026-03-01 without ES; explore has none):
  RULE (proposed for the prereg): sessions without ES ticks are EXCLUDED from Gate S's primary and reported separately
  with C6 = NaN (the model never saw NaN C6 in training).
- developing_value_log AUDIT DONE 2026-11-30 (scripts/msm/audit_value_area.py, same convention as computeProfile, on the
  tick-store bars): 819 of 827 sessions match to the tick (median difference 0). 8 differ by 96-276 points, all contract
  mismatches at the June rolls: 2024-06-18 (the tick store flips back to NQM4 for one day) and 2025-06-05..06-13 (the
  tick store is on NQU5 from 06-05, the DB continuous series until 06-16 on NQM5). RULE: sessions whose PRIOR-day DB value
  area mismatches the tick-store one by > 5 points are excluded (scratch/msm/dir/va_mismatch_prior_sessions.txt:
  2024-06-19, 2025-06-06, 06-09, 06-10, 06-11, 06-12, 06-13, 06-16).

## 6. Gates (critique "Revised gate list"; to be frozen in the prereg)

Build blockers (no labels): B1 causality (prefix + future-scramble + VIX / VA date joins vs live on 5 sessions);
B2 harness after the last edit (noise CIs cover 0 at the designed alpha, cv-120; planted signal recovered with its
sign); B3 Gate B feature-only drift (monthly score SD 0.8-1.3 of explore's; fire rate 0.10-0.32 in >= 75 percent of
months; score sign vs p_r120 and s_pdc as on explore).
Gate A (explore walk-forward screen, one counted look per model): u-S1 > 0; > 0 in both halves and on up and down
sessions; S3 REALISTIC > 0; RANDOM-clock sign = CUSUM sign; D-RTH: u-S1 >= the look-414 walk-forward H60_k3_sf on the
same dates (critique M1: not the look-416 in-sample model).
Gate S (the decisive single spend): the same monthly walk-forward run on through the sealed year; u-S1 > 0 with
one-sided p < 0.05 (day-level sign-flip placebo, or the 1-day block bootstrap with the placebo as calibration); Holm
across D-RTH and D-GLX; S3 > 0; > 0 in both halves and on up and down sessions; > 0 with the 5 best days removed.
Then a registered forward confirmation (harm-only at 60 sessions, decision at 120-250), hr-031's three phases, and the
user's go for Sim1. A null anywhere = "not shown at this power", parked (co-025).

## 7. Open choices for the user

1. Gate S on the sealed year alone (answer in days), or sealed + the first 120 forward sessions in one read (more
   power, answer ~mid-2027).
2. Whether to add the overnight drift arm (direction from the clock and the prior RTH return; the user distrusts
   ROC-style direction, so it is opt-in).
Defaults taken by Claude (technical): Holm across the two models; H120 Globex primary; u-normalised S1; house fire rule.

## 8. Build order from here

1. Globex rebuild on the 66-per-night events (running) + Globex exclusions, clocks, segments, seasonal u.
2. scripts/msm/eval_dir.py: the eval_head2 machinery (fit_fold, thresholds, fires, stats, walk-forward, harness) with
   the new libraries, mirror map, u-S1, session-own up / down split, the look-414 comparator; noise + planted harness.
3. developing_value_log audit; ES-gap rule; VIX / VA join checks vs live.
4. Opus xhigh code review (review-only). 5. Prereg frozen (sha) + ledger family + register row + index (co-023).
6. Gate B, then Gate A per model, then Gate S.
