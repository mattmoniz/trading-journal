# Seeing the break coming: fake-history calibration, the information limit, stillness warning signs, and an on/off switch

Family / claim `wakeup_science_20261204`, register row 285. Runner `scripts/edge_plan/wakeup_science.py`. Drafted 2026-12-04 16:08 ET;
FROZEN at the commit that adds this file, before any outcome of this family is read.

The user (2026-12-04), after row 284 (quiet wake-up: explore LEAD, sealed year CONTRADICTED, autopsy = a 2020-22 regime feature):
"If you were a rocket scientist, which hedge funds like to hire? What would a rocket scientist do to test", then "Start rocket science
stage. What should I expect from how you test this and how it's different from what just failed".

## 1. What failed, and what is different here

Row 284 tuned ONE fixed rule on 9 explore years and judged it once. Two weaknesses were built in:
1. **Late.** A 15-minute move in its top 1 percent is mostly over when it is seen; the trade then lives on continuation, which held in
   2020-22 and not after (look 843 event study).
2. **Generous uncertainty.** The day-block bootstrap treats days as independent, so a multi-month regime can carry a 9-year average and
   still look significant.

This stage:
- **A. Checks the method before trusting it** (fake histories with the same calm and busy stretches and no direction; a regime-honest
  p-value for the old lead).
- **B. Measures how early a break can be seen from price alone** (synthetic, section 2: already done, it changed the plan).
- **C. Asks "is a break coming?" as a forecast** scored at every 5-minute point (hundreds of thousands of samples, not ~70 triggers a
  year), from the stillness readings the user described plus information that is NOT the NQ price path (volume, the other market).
- **D. Asks whether a causal on/off switch tells when the old continuation edge is live** (the "dial" for an intermittent edge;
  memory: a regime pocket is edge if a causal rule detects it, rides it and stops).
- Every pass rule needs each era separately (2016-19 or 2018-19 / 2020-22 / 2023-25), decided here, not discovered after.

## 2. Design finding already made (synthetic only, no market outcome read; scratchpad prototypes, re-run as selftest S7)

GARCH(1,1) Student-t(5) minutes, with 30-minute pushes planted at known times. Detectors compared **at the same number of false alarms
per day on pure noise** (one alarm per episode, 60-minute cool-off; a per-minute rate match was wrong: a CUSUM stays above its line for
many minutes, so it forced the CUSUM line far too high). Page CUSUM on noise-standardized returns, k in {0.1, 0.25, 0.4, 0.6}, versus the
row 284 rule (|z15| >= 99th pct AND straightness >= 90th pct).

| push (sigma / min, 30 min) | 15-min rule caught / median delay | best CUSUM caught / median delay |
|---|---|---|
| constant 0.3 | 0.16 / 18 min | 0.29 / 15 (k 0.1) |
| constant 0.5 | 0.41 / 16 | 0.51 / 20 (k 0.1) |
| constant 0.8 | 0.75 / 13 | 0.85 / 17 (k 0.1) |
| constant 1.2 | 0.97 / 10 | 0.99 / 11-12 |
| accelerating to 1.5 | 0.67 / 26 | 0.58 / 26 |
| accelerating to 2.25 | 0.95 / 24 | 0.91 / 25 |

**At an equal false-alarm rate no price-only detector sees the break materially earlier than the row 284 rule**; a small k catches a few
more weak pushes, never sooner. This is the information limit (detection delay ~ log(1 / false-alarm rate) / (push^2 / 2)), not a tuning
problem. Consequence: **the planned real-data CUSUM test is dropped** (rate-matched, it would pick nearly the same moments as the old rule
and could teach almost nothing). An earlier signal can only come from (i) the state BEFORE the push (stillness warning signs) or (ii)
information outside the NQ price path. That is part C.

## 3. Data and windows

- NQ (primary) and ES (replication) 1-minute stitched bars, `DA.minutes()` (the row 284 frame, hr-022). Readings, triggers, origins and
  the ride are row 284's frozen functions in `scripts/edge_plan/quiet_wakeup.py`, imported, unchanged.
- **Explore only: 2016-09-09..2025-05-16.** The sealed year is spent for this question (look 842) and is not read. The vault
  (2010-03..2016-09-08) is not read; it is the confirmation set for a pass (section 9), only on the user's go.
- Eras: E1 2016-09-09..2019-12-31 (part C scores 2018-19 only, after its first training years), E2 2020-01-01..2022-12-31,
  E3 2023-01-01..2025-05-16.

## 4. Part A: calibration (method, not a market claim)

**A1 fake histories.** Each 1-minute bar is mirrored with an independent fair coin: its gap from the previous close and its body are
multiplied by +1 or -1, and the wicks are swapped when -1. Every bar keeps its exact size and range and every 1-minute change keeps its
exact magnitude, so all calm and busy stretches, the clock pattern, the 2020-22 turbulence and the fat tails are the real ones; only
direction is random (no momentum, no reversal, at any lag). Contract segments restart at the real price. K = 200 fakes of NQ explore
(seeds 285_100 + i). On each: row 284's `triggers` -> `ride` -> T1 (QUIET-origin mean ride_a) per part, with the published day-block
bootstrap p (2,000 draws).
Report: (i) **false-lead rate** = share of fakes with one-sided day-block p < 0.05, per part (nominal 5 percent; binomial 95 percent band
for K = 200: 2.0-8.5 percent); (ii) where the real look-841 effects (RTH +0.086, Globex +0.128) rank among the fakes; (iii) the fakes'
spread of T1 (the honest minimum detectable effect for this design).
Rule: false-lead rate above 8.5 percent in a part = the day-block bootstrap is too generous for burst designs; from then on the house
default for burst/regime tests is A2's month-block p.

**A2 regime-honest p for the old lead** (the look-841 events, already read; no new trial). T1 per part with three bootstraps: day-block
(as published), month-block (resample calendar months, 10,000 draws), and the stationary bootstrap on the event series in time order
(`validate.stationary_boot_p`, Politis-White block). Report the three p values, the 90 percent CI widths, and T1 by era.
Rule: day-block p < 0.05 but month-block p > 0.10 -> row 284's explore LEAD is relabelled "regime-carried" in the register.

## 5. Part C: is a break coming? (the main market test, 2 tests)

- **Decision points**: every bar close with clock minute divisible by 5, both parts, explore. Kept only if: all features below exist (75
  same-group bars of history, so RTH points start at 10:45 and Globex at 19:15: row 284's noise yardstick itself needs the first 45
  minutes of a part, and the post-close hour 16:00-17:00 never has 75 bars; the prior-20-session references exist); no row 284 trigger
  in the same (trade date, part) group in the 60 minutes up to and including t (a burst in progress is not stillness); the last bar at
  or before t + 45 min is in the same group and at least t + 40 min (so RTH points end at 15:15); trade date on or after the 26th
  explore session (rolling references warm).
- **Label** y = 1 if a row 284 wake-up trigger (`quiet_wakeup.triggers`, unchanged) fires in the same group at a bar in
  [t + 15 min, t + 45 min]: **a break whose whole 15-minute window starts after t**, i.e. one that has not started yet. (Draft fix before
  any read: a label window starting at t + 1 would let a burst already under way at t, which the features partly see, count as "coming";
  that is detection, not warning.)
- **Baseline features ("what we already know": activity + clock)**: 30-minute clock-bucket indicators (per part); log q (noise vs its
  same-clock median); log(sigma_t / sigma_t-45) (noise trend); log rvol30 (30-minute volume / its same-clock median over the prior 20
  sessions, >= 10); `vr15` = log(mean r^2 over the last 15 bars / sigma_t^2) and `vr60` = the same over 60 bars (noise rising faster
  than the lagged yardstick: vol clustering is activity, so it is baseline, not a warning sign; draft fix before any read).
- **Warning signs (added on top)**, r = 1-minute close change in the group, sigma = row 284's lagged noise, all from bars <= t:
  - W1 `ac1_60`: lag-1 autocorrelation of r over the last 60 bars (critical slowing down: memory rises before a transition);
  - W2 `d_ac1`: W1 now minus W1 15 bars ago (the rising-memory trend);
  - W3 `comp60`: log((60-bar high - low) / (sigma_t x sqrt 60)) (coiling: a tight range for the current noise);
  - W4 `eff60`: |close_t - close_t-60| / sum |r| over 60 bars ("held up" vs wandering);
  - W5 `absz5`: |5-minute move| / (sigma_t x sqrt 5) (stirring);
  - W6 `vol_accel`: log((V15 / V60) / its same-clock median over the prior 20 sessions) (participation picking up before price);
  - W7 `other_stir`: |z5 of the other market| - |z5 of this market| at the same minute (ES stirring before NQ; for the ES replication,
    NQ is the other market);
  - W8 `corr60`: correlation of the two markets' 1-minute changes over the last 60 bars (decoupling before a break).
- **Model**: logistic regression (sklearn `LogisticRegression`, C = 1.0, lbfgs, max_iter 1000) on features standardized with the
  training fold's mean and sd; one fit per market and part. Baseline model = baseline features; full model = baseline + W1-W8. Both on
  the SAME decision points (hr-041).
- **Walk-forward**: test years 2018 .. 2025 (to 05-16), each trained on all decision points before 1 January of that year (expanding);
  training points on the last session before the test year are dropped (label overlap).
- **Statistic**: per decision point log loss; per trading day d = mean(LL_base - LL_full). One-sided p = the larger of the Newey-West
  test on the daily series (`validate.hac_mean_test`) and the stationary bootstrap (`validate.stationary_boot_p`, Politis-White block,
  2,000 draws).
- **Tests**: C_RTH, C_GLX (NQ). Holm over the two.
- **PASS (per part)** = Holm p < 0.10 AND pooled out-of-sample AUC(full) - AUC(base) >= 0.010 AND mean d > 0 in each of 2018-19, E2,
  E3 AND the ES replication (same part) has mean d > 0.
- Descriptive (no p): base and full AUC per era; each warning sign added alone to the baseline (AUC gain, NQ); last-fold standardized
  coefficients; the base rate of y.
- What it is NOT: a direction call. A pass says "a break is coming" (when), from the stillness; direction is a separate test (section 8).

## 6. Part D: an on/off switch for the intermittent continuation edge (2 tests)

- Events: row 284's frozen NQ explore triggers, QUIET origin (the T1 population), with their look-841 rides (`ride_a`, `usd`).
- **Switch (causal, Bayes, fire-rate scaled per hr-072)**: event i is TAKEN if, among QUIET-origin events of the same part that fired in
  the 90 calendar days before i AND whose 120-minute ride window ended before i's entry, there are >= 5 AND rides > fails (Beta(1, 1)
  prior on the ride share: posterior P(share > 1/2) > 1/2). Otherwise OFF (no evidence = off, probation).
- **Statistic**: total $ of the taken events. **Placebo**: the switch's ON/OFF sequence circularly shifted against the event sequence
  (2,000 shifts, `validate.circular_shift_placebo` convention; keeps its ON share and its persistence, breaks only its timing);
  p = share of shifts with total >= actual.
- **Tests**: D_RTH, D_GLX. Holm over the two.
- **PASS (per part)** = Holm p < 0.10 AND taken $ total > all-events $ total AND in E3 taken $ >= all-events $ (it must save money in
  the dead era) AND taken mean $ > 0.
- Honest caveat: this switch is designed after the autopsy showed a regime, so a pass is a LEAD only; confirmation is forward (tournament
  slot B8, already live from 2026-12-07) or the vault (section 9).

## 7. Multiple testing and the look

One EXPLORE look (`research_looks`, family `wakeup_science_20261204`) logged by the `run` stage before any outcome is read: tests = 4
(C_RTH, C_GLX, D_RTH, D_GLX). A1 logs its own look with tests = 0 (fake outcomes only; method calibration). A2 re-reads look 841's
events and adds no test. Claims via `recordClaim` at registration and at the result (hr-024).

## 8. What each result means (next-step tree, co-022)

- **C PASS** (a break is foreseeable from the stillness): (1) add the C probability as a live column in `quiet_wakeup_events` and a
  5-minute "break likely" reading (forward, SHADOW); (2) direction pairing prereg: at high-probability moments, which side, from sources
  that already carry a lean (the daily lean row 238/279, the side of value, ES leading); (3) confirmation on the vault (one look, user's
  go).
- **C NOT PASSED**: the stillness, volume and other-market readings add nothing to activity + clock at 30 minutes; next = the order-book
  version (depth thinning before the break) on the ~100 sessions of `.depth` files, judged forward. Retire rule (co-025): a second
  pre-registered null with AUC-gain 90 percent CI upper bound < 0.010 retires minute-bar warning signs (the book version stays open).
- **D PASS**: the switch rule replaces B0's S2 day switch in a new tournament slot (B8 keeps running as is); confirmation forward.
- **D NOT PASSED**: the continuation edge is not switchable from its own recent outcomes; B8 keeps its forward judgement; no new slot.
- **A1 false-lead rate above band**: every open burst/regime lead is re-read with the month-block p (list in the register).

## 9. Confirmation

Neither part can be confirmed on the sealed year (spent on this question). A pass is confirmed either forward or on the vault
2010-03..2016-09-08 (NQ/ES minutes exist from the row 279 prep), one look, only on the user's written go, with this exact code (cv-111
hash-gated check stage first).

## 10. Selftests (before any real read; cv-120)

S1 fake history keeps every |1-min change|, every bar range and OHLC order; its signs have lag-1 autocorrelation ~ 0. S2 no feature at t
moves when bars after t change. S3 label: a planted trigger at minute m labels exactly the decision points with m in [t + 15, t + 45]. S4 on
synthetic nulls (random walk with GARCH noise, no warning structure) the C test's false-pass count over 20 nulls stays within the
binomial bound for alpha 0.05 (<= 3); a planted warning (an hour of HELD tape before planted bursts: lag-1 memory -0.4 at constant variance, the "held up before breaking"
pattern) is found. (Selftest design note, before any read: a first plant of RISING positive memory fired the 15-min rule inside the
ramp itself, so warning and break were the same event; rising positive memory in price changes IS the start of a move. The physics
analogue of the user's "held up" is negative memory (a defended range) that then gives way.) S5 the switch at event i
does not change when later outcomes are flipped. S6 the circular-shift placebo p is ~ uniform on random outcomes and small on a planted
regime. S7 re-runs section 2's information-limit table.

## 11. RESULT (look 844, 2026-12-04; A1 fakes look 845 appended 17:02 ET)

**C (break coming): NOT PASSED, both parts, both markets, every era.** Out of sample (2018..2025-05, walk-forward by year) the warning
signs make the forecast WORSE than activity + clock:

| | points / days | base rate | AUC base -> full | daily log-loss gain d | p | eras (2018-19 / E2 / E3) | ES d |
|---|---|---|---|---|---|---|---|
| NQ RTH | 85,218 / 1,901 | 5.3% | 0.619 -> 0.609 (-0.0095) | -0.00162 | 1.00 | - / - / - | -0.00008 |
| NQ Globex | 283,081 / 1,904 | 0.82% | 0.718 -> 0.716 (-0.0025) | -0.00028 | 0.99 | - / - / - | -0.00035 |

Each warning sign added ALONE: AUC gain between -0.004 and +0.00002 (RTH) and -0.0018 and -0.0002 (Globex): none adds anything. The
baseline itself forecasts breaks (AUC 0.62 RTH / 0.72 Globex), driven by quietness (q: the quieter vs the same clock, the LESS likely a
break in the next 15-45 min, coefficient -0.34). Not yet a powered null by the co-025 rule (the AUC-gain CI was not computed); first null
on minute-bar warning signs; next = the order-book version (section 8).

**D (on/off switch): NOT PASSED, both parts.** The Bayes switch took LESS money than taking every event (RTH $2,223 vs $5,032; Globex
$489 vs $3,477), placebo p 0.79 / 0.95, and in 2023-25 it lost MORE than all events in both parts (RTH -$1,103 vs -$720; Globex -$176 vs
+$1,174). It switched off in good stretches and back on into bad ones: the continuation edge is not switchable from its own recent rides.

**A2 (regime-honest p): the old lead was NOT a day-block artifact.** Month-block p = day-block p (RTH 0.0006 / 0.0006; Globex 0.0003 /
0.0005; CI widths within 2%; stationary-bootstrap block length ~1). By era: RTH +0.069 / +0.188 / 0.000 (E3 -$3.87/trade); **Globex
+0.122 / +0.145 / +0.122, steady in every era**, $/trade +$6 / +$22 / +$16. Row 284's explore lead is relabelled NOTHING: it was real on
explore. The sealed-year Globex read (25 wake-ups at 0.000) is thin against a 9-year steady +0.12-0.15 (sealed MDE ~0.4): the Globex
QUIET ride is the one piece still standing, judged forward (tournament slot B8).

**A1 (fake histories, look 845, tests 0): the method does not manufacture leads.** 200 fake histories (each bar mirrored by a fair coin;
sizes kept, direction random), same events, same T1 rule: false-lead rate RTH 7.5 percent, Globex 3.0 percent, both inside the 2.0-8.5
percent band a 5 percent test should give at K = 200. Fake effects average +0.001 / +0.002 (sd 0.025 / 0.034; 95th percentile 0.043 /
0.058); the real look-841 effects (RTH +0.086, Globex +0.128) beat all 200 fakes in both parts (rank p 0.005). Fake $/trade -$1.71 /
-$2.12 (costs only). So row 284's explore lead was not produced by the event rule or the bootstrap; no open burst lead needs re-reading
for this reason. MDE of the T1 design from the fake spread: 0.063 RTH, 0.085 Globex.
