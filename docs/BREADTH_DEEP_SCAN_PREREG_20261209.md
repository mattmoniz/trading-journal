# Breadth deep scan: search every reading on 2016-2020, confirm on 2021-2025 (prereg, 2026-12-09 07:38 ET)

Register row 407. Family `breadth_deep_scan_20261209`. Parent plan `docs/BREADTH_HISTORY_PLAN_20261208.md`; features
`scripts/edge_plan/breadth_features.py` version 3 (adds TRIN-NYSE, all-Nasdaq advance-decline slope / range position, simple combinations).
User 2026-12-09 after the row 406 null: 'try again and look deeper through the market indicator data ... there's something there'.

## 1. Why a different design, not a re-run
Row 406 asked one narrow question (do breaks with breadth behind them run further over 60-90 minutes) and could only see a 7-point effect.
It left open: other horizons (5 minutes to the rest of the day and the next day), every minute of the day rather than breaks only, the size
and one-wayness of the next move rather than its direction, and the series not yet used. A wide search finds something by luck alone, so the
window is split: the search sees ONLY 2016-10-03..2020-12-31 (DISCOVERY); whatever it selects, by the mechanical rule in section 5, is tested
ONCE on 2021-01-01..2025-05-16 (CONFIRMATION), which the search never reads. Months after 2025-05-16 stay held back.
Note: row 406 read break outcomes on the whole window (including its 2021+ half). No selection here uses those; selection is mechanical from
discovery-half statistics only.

## 2. Decision grid (causal, cv-118)
Decision times t: 09:50 (bucket OPEN); every 15 minutes 10:05..15:35 (buckets AM 10:05-11:50, MID 12:05-13:50, PM 14:05-15:35, and ALL = the
three pooled); 15:45 (bucket NEXT). Breadth row = `asof_join` at t (the minute t-1 row, known at t). Entry = open of the NQ bar stamped t
(opening contract only, cash session cut at the XNYS close). NQ's own state uses bars up to t-1 only.

## 3. Outcomes
For horizons h = 5, 15, 30, 60 minutes and 'to the close' (at least 15 minutes left): DIRECTION = (close of bar t+h-1 minus entry) / ADR20;
SIZE = log(high-low range over the horizon / ADR20); TREND (h = 30, 60, close) = |net move| / range (1 = one-way, 0 = round trip).
Bucket NEXT: the next cash session's open-to-close move / its ADR20 (DIRECTION) and log range / ADR20 (SIZE); the tradeable form for an
account that must be flat overnight.

## 4. Readings and the statistic
Readings: `SCAN_SIGNED` (31) for DIRECTION; |SCAN_SIGNED| + `SCAN_UNSIGNED` (37) for SIZE and TREND. Per bucket, readings with more than 5%
missing are left out and rows missing any kept reading are dropped. Each reading is scaled by its discovery-half SD and clipped at 5 SD.
Statistic per cell (reading x outcome x bucket x horizon): the OLS slope of the outcome on the reading AFTER removing NQ's own state
(Frisch-Waugh), with a t value from day-clustered standard errors. Controls, DIRECTION: decision-clock dummies, NQ's 15-min, 60-min and
since-open moves / ADR20 and their same-clock z. SIZE / TREND: clock dummies, log of NQ's 60-bar realised volatility, 15-min range and
since-open range (all / ADR20), |15-min move|, |since-open move|, NQ's own 30-min efficiency ratio. So a reading is credited only for what
NQ's own price did not already show. Reported next to it: the t with clock dummies only.

## 5. Selection rule (mechanical, fixed before the search runs)
A cell is a candidate when: discovery |t| >= max(3.0, the 99th percentile of |t| over the same outcome's cells in a placebo scan where each
session's breadth is swapped for another session's at the same clock, 20 permutations within 20-session blocks); AND the two discovery
sub-periods (before / from 2019-01-01) each give the same sign with |t| >= 1.0. Candidates are ranked by |t|; at most ONE cell per reading
per outcome type; quotas: 4 DIRECTION, 2 SIZE, 2 TREND (K <= 8). Fewer qualifying = fewer taken; none = the confirmation half is not read.
The list (cell, sign, reading scale) is frozen by commit before the confirmation half is read; Hydrogen High reviews the code and the frozen
list (review-only) before that read.

## 6. Confirmation test (ONE look)
Same regression on 2021-01-01..2025-05-16 for each frozen cell, one-sided in the discovery sign, Holm over K at 0.05. PASS also needs: the
real slope beats a 500-permutation different-session placebo (p < 0.10) and the same sign in both confirmation sub-periods (before / from
2023-03-01). Reported for passing DIRECTION cells, not gated: a plain rule on the confirmation half (trade in the slope's direction when the
frozen-scale reading is beyond 1 SD, hold h minutes, one position at a time, 1 MNQ at $2 a point, $2 round trip + 2 ticks each way), dollars
per trade, trades per day, by year. Every dollar figure carries its period.

## 7. Power and odds (stated before any outcome is read)
Confirmation half: about 1,100 sessions; pooled buckets about 25,000 rows, single buckets about 8,000, OPEN / NEXT about 1,100. With Holm's
first step (one-sided 0.00625) and 80% power the detectable partial correlation is about 0.02-0.05 for pooled cells, 0.035-0.08 for single
buckets, about 0.10 for the daily cells. For scale: at a 60-minute horizon a 0.03 correlation is about 0.005 ADR20 per SD of the reading
(about 3 NQ points at a 638-point daily range), roughly the size where costs start to be covered. Honest odds that at least one cell passes:
SIZE or TREND about 1 in 3 (breadth agitation very plausibly adds to NQ's own volatility state), DIRECTION about 1 in 6. Under 'nothing
there' the chance of any false pass is 5%.

## 8. What a result means (decided now)
- PASS -> a CONFIRMED-ON-HISTORY reading (never called an edge): next = one look at the held-back months (user's go; sealed year via
  `spendSealedLook`), a check on live data after Sierra's 2026-09-03 TICK change, then a forward log; SIZE / TREND passes are candidates for
  the move-size forecast and for telling a one-way day from a round-trip day; any gate on a live trade goes through hr-073 forward.
- Candidates that fail confirmation -> NOT SHOWN, listed with their discovery and confirmation numbers (the selection did its job).
- No candidates -> reported with the placebo ceiling and the largest discovery |t|; the confirmation half stays unread for a later question.

## 9. What could fool us
Lookahead in a reading (truncation self-test must pass for version 3 before the confirmation read); outcome misalignment (unit-checked against
raw bars); overlapping horizons (day-clustered errors); volatility clustering posing as a breadth effect (NQ's own volatility is a control);
the April 2019 Sierra change sits inside discovery (same-clock z readings absorb it; both sub-periods must agree); selection noise (clean
half + Holm); the sum of all breadth questions (rows 405-407 share one family trial count; BH q 0.10 across them).

## 10. Ledger
Register row 407; claim `breadth_deep_scan_20261209` via recordClaim; looks: discovery (tests = cells scanned), confirmation (tests = K).
Runner `scripts/edge_plan/breadth_scan.py` (`discover`, `confirm --dry` on discovery rows as the pre-spend check (cv-111), `confirm --user-go`).

## Freeze (discovery look 1110, 2026-12-09 07:46 ET; candidates.json sha256 `88c16b8afccb898df87a5e3d99a625412b7b9fb1ec1644d1607a137eac7b81b7`)
Discovery half 2016-10-03..2020-12-31, 1060 sessions, 2281 cells scanned (the prereg's rough count was low; the ledger look carries the scan's own count).
Placebo 99th percentile of |t|: DIRECTION 2.65, SIZE 3.73, TREND 2.67 (placebo max 4.16 / 6.74 / 3.79). Cells with |t| >= 3: DIRECTION 14, SIZE 129, TREND 1.
A noise-outcome run of the same scan selected 7 candidates too, so the candidates below are NOT findings; only the confirmation look counts.
Frozen candidates (K = 7; Holm over 7), selected by the section 5 rule with no hand choice:

| # | outcome | bucket | horizon | reading | sign | discovery t | sub-period t | rows |
|---|---|---|---|---|---|---|---|---|
| 1 | DIR | OPEN | 30 | `t_cum_zc` | - | -3.89 | -3.57 / -1.90 | 1045 |
| 2 | DIR | OPEN | 30 | `d_nq15_minus_tick15` | + | +3.84 | +3.46 / +1.97 | 1045 |
| 3 | DIR | OPEN | 30 | `d_nq_minus_tick` | + | +3.83 | +3.48 / +1.90 | 1045 |
| 4 | DIR | OPEN | 30 | `t_cum_slope15_zc` | - | -3.79 | -3.50 / -1.83 | 1045 |
| 5 | SIZE | ALL | 5 | `t_std_zc` | + | +11.25 | +7.17 / +9.01 | 24013 |
| 6 | SIZE | ALL | 15 | `t_ext_tot15` | + | +8.32 | +5.86 / +5.65 | 24001 |
| 7 | TREND | PM | close | `abs:t_ext_net15` | - | -3.02 | -1.48 / -2.43 | 7270 |

Reading of the candidates (for the reviewer, not a claim): the four DIRECTION cells are one pattern seen through four correlated readings: at 09:50, cumulative TICK-NQ strong relative to NQ's own move is followed by a weaker NQ over 09:50-10:20, and NQ ahead of its TICK is followed by a stronger one. Advance-decline and NYSE TICK show nothing at the same cell. The two SIZE cells say TICK agitation adds to NQ's own volatility state for the next 5-15 minutes. The TREND cell sits at the selection floor.
Before the confirmation read: features v3 truncation self-test must PASS; Hydrogen High J272 reviews code + this list (review-only); `confirm --dry` must run clean on discovery rows (cv-111).

## Amendment 1 (2026-12-09 07:51 ET, BEFORE the confirmation read; user: 'use sophisticated mathematical algorithms and ideas like the pros ... whatever you need to do')
The seven frozen cells test one reading at a time. Several weak readings can add up to a usable one, and an effect can be non-linear, so
the confirmation look also tests COMPOSITES, built on the discovery half only:
1. Per cell family (outcome x bucket x horizon): first an NQ-own boosted-tree baseline (LightGBM on NQ's own controls + clock, out-of-fold),
   so a composite is credited only for what neither the linear controls nor a non-linear model of NQ's own state explains. Then two learners
   of the readings on what is left: a ridge regression (penalty picked from 4 values) and a LightGBM (200 trees, 8 leaves, 200-row leaves).
2. Validation inside discovery: 5 chronological session blocks, training sessions within 2 sessions of the test block purged (purged
   cross-validation). The CV statistic is the day-clustered t of the outcome on the out-of-fold score after the controls + baseline.
3. Selection (mechanical): CV t >= 2.5 and the score points the right way in at least 4 of 5 folds; ranked by CV t; one learner per
   cell family; quotas 2 DIRECTION, 2 SIZE, 2 TREND. The chosen models are refitted on the whole discovery half and frozen (weights / model
   files with their sha256 in composites.json; one combined hash with candidates.json).
4. Confirmation: each frozen composite is scored on 2021-01-01..2025-05-16 and tested exactly like a cell (one-sided, day-clustered t after
   controls + the frozen baseline's prediction; 500-permutation different-session placebo through the frozen model; both sub-periods).
   Holm now runs over the 7 cells + the composites taken (K <= 13) at 0.05. Reported: the share of the remaining variance a composite
   explains, and for DIRECTION the plain 1-SD rule in dollars.
Nothing else changes. The Hydrogen J272 review covers the cell path; the composite path is checked by a noise-outcome run and by
`confirm --dry` reproducing the discovery fit.

## Freeze 2: composites (discovery look 1113, 2026-12-09 07:54 ET; combined sha256 of candidates.json + composites.json `58742bdcdb0c7c6d43bebfeb5d9a27eeea1ef2fd9b0c05ba05c840eecf00ead8`)
134 learner-cells cross-validated on the discovery half; 27 reached CV t >= 2.5 (26 of them SIZE). A noise-outcome run of the same stage chose none (max CV t 2.24).
The composites use the STRICT NQ-own set (Hydrogen J272 3b: NQ's last 1 / 5-minute range, 15-minute realised volatility, volume, trade count, signed volume) plus a boosted NQ-own baseline, so they are credited only beyond those.
Frozen composites (4; Holm now over 7 cells + 4 = 11):

| # | outcome | bucket | horizon | learner | CV t | folds right way | largest inputs |
|---|---|---|---|---|---|---|---|
| 8 | DIR | OPEN | 30 | ridge | +2.53 | 5/5 | `d_nq_minus_tick`, `t_cum_zc`, `d_nq15_minus_tick15`, `t_cum_slope15_zc` |
| 9 | SIZE | ALL | 5 | gbm | +8.16 | 5/5 | `abs:nn_rangepos_c`, `abs:t_er30_signed`, `abs:n_last`, `t_er10` |
| 10 | SIZE | ALL | 15 | gbm | +8.15 | 5/5 | `abs:nn_rangepos_c`, `abs:t_mean_zc`, `abs:t_er30_signed`, `t_ext_tot15` |
| 11 | TREND | OPEN | 60 | gbm | +3.08 | 4/5 | `abs:r_kama_slope5`, `abs:nn_rangepos_c`, `abs:t_cum_zc`, `abs:d_nq_minus_tick` |

Hydrogen High J272 (review-only, cell path, before this stage): OK TO SPEND; no lookahead; statistics exact; its own odds: DIRECTION open cell about 20% (the effect roughly halves after Sierra's April 2019 TICK change), SIZE about 90%, TREND about 3%. For the seven cells the frozen-control test stays primary; the strict-control slope is reported next to it (not gated).
`confirm --dry` reproduced the discovery t of every cell exactly after the strict-control code was added (look 1112).

## Result: the ONE confirmation look (look 1115, 2026-12-09 about 08:00 ET; 2021-01-01..2025-05-16, 1,098 sessions; Holm over 11 at 0.05)

| # | cell | discovery t | confirm t (strict NQ controls) | one-sided p | window halves (split 2023-03-01) | placebo p | Holm |
|---|---|---|---|---|---|---|---|
| 1 | DIR OPEN 30 `t_cum_zc` (-) | -3.89 | -2.05 (-2.04) | 0.020 | +0.06 / -2.39 | 0.020 | fail |
| 2 | DIR OPEN 30 `d_nq15_minus_tick15` (+) | +3.84 | +1.83 (+1.84) | 0.033 | +0.09 / +2.05 | 0.050 | fail |
| 3 | DIR OPEN 30 `d_nq_minus_tick` (+) | +3.83 | +2.05 (+2.04) | 0.020 | -0.06 / +2.39 | 0.024 | fail |
| 4 | DIR OPEN 30 `t_cum_slope15_zc` (-) | -3.79 | -1.83 (-1.84) | 0.033 | -0.09 / -2.05 | 0.026 | fail |
| 5 | SIZE ALL 5 `t_std_zc` (+) | +11.25 | +11.14 (+2.66) | 0.000 | +7.77 / +8.16 | 0.000 | PASS |
| 6 | SIZE ALL 15 `t_ext_tot15` (+) | +8.32 | +6.23 (+2.56) | 0.000 | +4.37 / +4.21 | 0.000 | PASS |
| 7 | TREND PM close `abs:t_ext_net15` (-) | -3.02 | -0.78 | 0.217 | -0.65 / +0.38 | 0.182 | fail |
| 8 | DIR OPEN 30 composite ridge | CV +2.53 | +1.95 | 0.026 | -0.85 / +2.80 | 0.028 | fail |
| 9 | SIZE ALL 5 composite gbm | CV +8.16 | +4.02 | 0.000 | +4.50 / +0.71 | 0.000 | PASS |
| 10 | SIZE ALL 15 composite gbm | CV +8.15 | +4.86 | 0.000 | +4.16 / +2.65 | 0.000 | PASS |
| 11 | TREND OPEN 60 composite gbm | CV +3.08 | -1.79 | 0.963 | -1.31 / -1.29 | 0.926 | fail |

Reading:
- SIZE: CONFIRMED on 2021-01..2025-05. Nasdaq TICK agitation predicts how big NQ's next 5-15 minutes are, never which way. Nearly all of
  it is already in NQ's own last 1-5 minutes: under the strict NQ-own controls the single-reading slopes fall about 4x (0.0278 -> 0.0067;
  0.0112 -> 0.0045) and the composites add partial R2 0.0007 (5 min) and 0.0010 (15 min) beyond NQ's own state. No trade use shown.
- DIRECTION: NOT SHOWN. All five direction candidates are one idea (09:50 -> 10:20 ET: NQ ahead of its cumulative TICK continues, TICK
  ahead of NQ fades). Right sign, one-sided p 0.020-0.033, Holm needed <= 0.007; three of five disagree between the window halves (flat
  2021-01..2023-02, present 2023-03..2025-05). A lean only.
- ONE-WAYNESS (TREND): NOT SHOWN (single cell p 0.22; the composite has the wrong sign).

Second method (cv-020; `scripts/edge_plan/breadth_scan_recheck.py`, look 1116, no new test; raw bars + the feature file, group means and
a day bootstrap instead of the regression): open cell, weak-TICK minus strong-TICK next-30-minute gap +0.065 ADR20 on the discovery half
(p 0.031) and +0.054 on the confirmation half (p 0.061). Plain 1-SD rule, 1 MNQ, $4 cost: confirmation half +$12.09 a trade on 277 trades
(the same number as the runner), median +$4.50, winners 51%; the top 5 trades are $3,774 of the $3,350 total (without them -$424); by year
2021 +13.4, 2022 -17.3, 2023 -2.3, 2024 +27.3, 2025 +97.1 (21 trades). Discovery half: +$1.72 a trade on 264 trades, median -$3.00,
without its top 5 trades -$726. So the dollars rest on a handful of days. SIZE: rank correlation with the next 5-minute range 0.27 for TICK
agitation against 0.61 for NQ's own last 5-minute range; 0.10 is left after removing only that.

Claims: `breadth_deep_scan_20261209` NOT_SHOWN (direction, one-wayness); `breadth_deep_scan_size_20261209` CONFIRMED on history (size, no
trade use). The confirmation half is SPENT for this family. Parked, not retired: the open-window lean can only move on new data (the
held-back months with the user's go and the power computed first, or a forward log).

Follow-up, who moves first (`scripts/edge_plan/breadth_who_leads.py`, look 1117, DISCOVERY half only 2016-10-03..2020-12-31, 1,070
sessions, per-session 1-minute correlations): same minute NQ return vs breadth change +0.50 (TICK average) / +0.56 (Nasdaq-100
advance-decline). The breadth change one minute EARLIER against NQ's minute: +0.005 (TICK average), +0.014 (TICK last print), +0.003
(advance-decline): under 0.02% of NQ's next minute. NQ's minute against advance-decline one minute LATER: +0.053 (t +24): the stocks
finish following NQ. (TICK's -0.33 one minute later is TICK snapping back to its average, not a lead.) Reading: at one-minute
resolution breadth is a mirror of NQ, not a forecast of it; whether it leads inside the minute is not tested.
