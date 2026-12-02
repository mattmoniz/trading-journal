# Does the Move-Size Forecast tell which of YOUR setup fires pay? One historical test (register row 241)

Status: FROZEN 2026-12-02 04:09 EST (user go 2026-12-02 "Lets do 1 design it and get it reviewed and have hydrogen build it"; Opus xhigh critique `opus_critique_row241.md`: freeze with amendments; section 7 A-K is BINDING and supersedes sections 1-6 where they conflict; section 8 (inference: delete-a-block jackknife, after the failed 7 F calibration, look 765) is BINDING and supersedes 7 D's bootstrap and 7 F). No setup dollar has been read against the forecast. Family `setup_size_forecast_20261202`. Nothing here places an order. Append only from here.

## Why
- The user asked for this on 2026-12-02: "Lets do 1 design it and get it reviewed and have hydrogen build it".
- The Move-Size Forecast (T5 / T5A) predicts how big the next 2 hours will be. It replicated on never-read ES day-session data (look 710;
  PROVISIONAL until forward).
- It has never been tested against the user's own setups.
- The fastest honest answer comes from the setup fires that already happened, with one rule fixed now.
- Row 240 collects the same tag forward, from 2026-12-02; its read is on 2027-06-01. This row is the historical counterpart.
- Facts so far (counts only, no dollars read):
  - 10,173 B0 fires 2026-07-09..12-01 (RTH 7,881, Globex 2,292).
  - 95 % have a forecast within 120 minutes (RTH 98 %, Globex 86 %); median age 7 minutes.
  - No blind-stream fire falls after its blind start date in this universe.

## 1. Population (fixed now)
**Source:** the B0 fire universe of the account card's own engine, `scripts/fire_sim/unified_account.build('2026-12-01')` (hr-022), as T4 uses it
(row 232).
**Kept:**
- Both sessions (hr-002).
- direction LONG / SHORT.
- Fires dated 2026-07-09 .. 2026-11-30 (the last forecast is 11-30).
**Dropped:**
- `b0_reason == 'DEMOTED'`.
- Fires at 16:00-17:59 ET (cv-058 no-entry window; cv-051 post-close flood rows).
- Blind SIM_FORWARD_TEST streams after their blind start date. The code asserts the count; expected 0.
**Outcome:** the card's LIVE-band dollars per fire (column `pnl`, 1 MNQ), as T4.

## 2. The forecast at the fire (causal)
- f = the as-of T5A NQ forecast (`t5a_preds_NQ.parquet` pred_model) of the latest v3 NQ event with decision_ts <= the fire's minute floor
  (cv-010 / cv-118). The event must be within 120 minutes and on the same trade date. Otherwise the fire is "no forecast": counted and
  reported, never in the test.
- **PRIMARY ranking, hour-relative:**
  - pct_hour = the share of reference forecasts strictly below f.
  - Reference = the forecasts of all v3 NQ events in the SAME ET hour over the 60 completed sessions before the fire's session (as-of).
  - BIG = pct_hour >= 0.5; QUIET = pct_hour < 0.5.
  - Why: the raw forecast is mostly a clock (ET hour explains about half its variance, Opus look 716). Ranking within the hour asks "is
    this a bigger-than-usual moment for this time of day?", not "is this the morning?".
- **Reported:** the pooled pct60 (the row 239 / 240 definition), which mixes in the clock.

## 3. The one test
- **PRIMARY:** stratified BIG minus QUIET mean dollars per fire.
  - Strata: setup_type x direction x session.
  - Strata weighted by the harmonic mean of their two counts; strata missing an arm are dropped (T4's statistic, hr-022).
  - 5-day moving-block bootstrap over session dates; TWO-sided p.
  - PASS = p < 0.05. Its sign says which rule is usable: positive = skip QUIET fires; negative = skip BIG fires.
- **Reported, never gating:**
  - the raw split;
  - by strategy_family (MEAN_REVERSION vs CONTINUATION), with the mechanism stated in advance: bigger forecast moves should help
    continuation and hurt fades with fixed brackets;
  - by session;
  - ACTIVE vs SHADOW origin;
  - halves at the hr-061 confound boundary (<= 2026-10-10 / >= 2026-10-13);
  - terciles of pct_hour (monotonic?);
  - top-5-day share;
  - dollars per point of initial risk;
  - the pooled-pct60 version.
- **Total-dollar translation (reported):**
  - total P&L of all fires vs total P&L after the PASS rule removes the losing half;
  - the change in trade count.
- **Power (stated before the look):** about 9,600 scored fires. T4's interval on 1,194 Globex fires was about +-$15. The full set should
  give about +-$5-6, so the detectable difference is roughly $8 per fire.

## 4. Honesty notes
- The setups' own P&L over these months has been read many times. B0's roster was chosen on it. This interaction (setup P&L x size
  forecast) has never been read. Selection on the setups' LEVEL does not by itself create a BIG-vs-QUIET difference.
- T4 (row 232) found no help from v2 DIRECTION on Globex fires. This is a different question: size, both sessions.
- One look. No re-cut after seeing the result. Any rule that passes needs forward confirmation (row 240 collects it), then hr-031 and
  hr-073 and the user's go before Sim1.

## 5. Next steps
- **PASS:**
  - Freeze the rule as a forward-confirmation prereg, judged on row 240's tags at a fixed early date (a group-sequential plan written
    before any forward read).
  - Then a Sim1 proposal through hr-031 and hr-073.
- **FAIL:** park with the stated detectable size. Row 240 keeps logging. Size stays a forecast for brackets, not a filter.

## 6. Build (Hydrogen, after the freeze)
`scripts/stat_model/next_tests/setup_size_forecast.py`, reusing t4_judge's load / stratified code.
- **--dry:** coverage and counts only; no dollars.
- **--selftest SEED:** BIG / QUIET labels permuted within setup_type x direction x session x date. It must not reject at a rate above 5 %
  over 200 seeds. Outcome dollars are read only inside the permutation, never printed per arm. Logged tests = 0.
- **The look:** logs tests = 1 first, then reads dollars. Claude runs it after auditing the build.

## 7. Critique amendments (Opus xhigh, 2026-12-02 ~04:10 ET, `opus_critique_row241.md`; BINDING, they supersede sections 1-6 wherever
## they conflict; written before any setup dollar was read against the forecast)

A. Population. Also dropped: fires at 09:30:00-09:34:59 ET (cv-057). --dry prints and freezes the post-drop counts (review count: 9,775
   fires after the 16:00-17:59 drop, 9,417 with a forecast). The blind-stream count is 0 because prepare_all_fires removes blind-masked rows
   upstream; the assert stays.

B. Join. f = pred_model of the latest t5a_preds_NQ row (fold 2026) whose decision_ts <= floor(fired_at, 1 min), whose trade_date equals the
   fire's eff_session_date, at most 120 min old. Asserted: eid -> trade_date / session alignment with events_NQ (0 mismatches); at most 10
   events in 2026-07-09..11-30 outside 15:00-16:59 and 18:00-18:29 ET without a t5a_preds row. Forecast age is stored per fire.

C. Hour-relative rank. The reference hour is the matched EVENT's ET decision hour (never the fire's hour). Reference = pred_model of all
   t5a_preds_NQ rows in that ET hour whose trade dates are the 60 trade dates before the fire's eff_session_date. pct_hour = share of the
   reference strictly below f. BIG iff pct_hour >= 0.5. A reference with < 30 events = no forecast (counted, reported).

D. PRIMARY statistic. As section 3, but with strata = setup_type x direction x session x calendar month of eff_session_date. The stratum
   set is fixed from counts in --dry; in each bootstrap replicate, strata missing an arm are dropped (as T4); no minimum stratum size.
   Two-sided p = (#{|b - obs| >= |obs|} + 1) / (B + 1), B = 5,000, seed 1201, moving blocks of sessions of the length chosen in F.
   PASS (= SEPARATES) iff p < 0.05. The draft's no-month version is reported.

E. Arm means are per fire (sum / N, hr-062), month-stratified where stated, never day-weighted.

F. Calibration selftest (replaces section 6's within-date permutation selftest, which changes only ~11 % of labels and would preview the
   result). It uses the real fires, labels, strata and dates, and SYNTHETIC outcomes only; no real dollar is read; logged tests = 0.
   y_i = a_d(i) + e_i:
   - a_d is a per-session AR(1) process, independent of the labels, with phi in {0, 0.5, 0.8};
   - between-day share of var(y) in {0.02, 0.05, 0.10};
   - e_i iid Student-t(4).
   9 cells x 200 seeds. A block length L in {5, 10, 20} sessions is accepted iff, in every cell, the two-sided rejection count at 0.05 is
   <= 17 of 200 (binomial 99 % bound, cv-120). L = the smallest accepted. If none is accepted, the look runs with L = 20 and cannot PASS
   (reported as "calibration failed").
   Also reported (never gating): power with a planted shift of delta x sd(y) on BIG fires, for delta in {0.05, 0.10, 0.15}, in the
   0.05-share, phi 0.5 cell.

G. Usable rule. Three classes:
   - NOT SHOWN: p >= 0.05.
   - SEPARATES: p < 0.05.
   - ACTIONABLE: SEPARATES, AND the arm the sign says to skip (QUIET if the difference > 0, BIG if < 0) has a per-fire mean < 0 in the
     month-stratified PRIMARY population, AND the combined B0 replay improves the B0 total. The combined B0 replay = UA.build's verified
     live-like engine with every live gate, with the rule added as one more stand-down (hr-073). It is reported with its 5-day-block CI,
     max drawdown and worst day, with and without the rule.
   Only ACTIONABLE leads to section 5's forward-confirmation prereg. SEPARATES alone = "the forecast separates, no usable rule yet". The
   "total P&L of all fires" translation of section 3 is replaced by this B0 replay plus the B0-taken subset (TAKEN + EXEMPT_FROZEN).

H. Reported, never gating, in addition to section 3:
   (1) the same statistic with pred_base (the strong OLS baseline) ranked the same way, same pass (hr-041);
   (2) a day-level placebo: f' = the previous trade date's latest event at or before the same ET minute, ranked against the same
       reference. If the placebo difference has the same sign and >= 2/3 of the primary's size, the result is reported as a day-level
       volatility effect (row 167 territory), not T5A timing. Also the primary within strata that add the prior session's majority label;
   (3) ORACLE (non-causal, labeled): BIG / QUIET from the matched event's realized y, ranked the same way. It is the ceiling;
   (4) age terciles and the age <= 30 min subset;
   (5) fill rate per arm and the filled-only stratified difference;
   (6) without GUARD_EXPANSION_FADE fires; within the shared causal va_ib regime state at the fire;
   (7) the B0-taken subset;
   (8) by month, the monthly setup mix, and the BIG share by month x session;
   (9) a points version: exp(pred_model) x the event date's ADR20, ranked the same way;
   (10) the look's MDE = 2.8 x the bootstrap SE, in $ and in ADR20 units (median ADR20 of the window, $2 / point).

I. Power and honesty (supersede section 3's power line and section 4's first bullet).
   The label is about 55 % day-level, with daily-share autocorrelation of 0.36 at lag 10. The iid MDE is about $9.5 per fire; under day
   clustering, the expected MDE is about $12-20. A FAIL counts as a co-025 powered null only if the look's own MDE is <= 0.015 x median
   ADR20 x $2; otherwise it is "not shown at MDE X" and parks.
   Prior reads on this window with correlated variables: row 167 (VIX1D routing of fade vs follow, NOT SHOWN), row 212 (balance /
   expansion router, post hoc), row 209 Arm A, the live L1 gate, rows 170 / 171, row 141. The day-level part of any result is not fresh
   evidence; the mechanism in section 3 is partly spent.

J. Forward parity. Any forward confirmation uses this section's definition exactly:
   - event-hour pct_hour over 60 trade dates;
   - the same strata, including month;
   - read from the shared as-of forecast log (row 240 R2), never re-predicted.
   The family scope of a rule is written before any forward read (the historical family split is a lead only, cv-006).

K. Ledger. F logs tests = 0 and reads no real dollars. The look logs tests = 1 (family setup_size_forecast_20261202, this prereg) BEFORE
   any dollar is read. One look; no re-cut.


## 8. Inference amendment (Opus xhigh, 2026-12-02, `opus_row241_calibration_fix.md`; BINDING; supersedes 7 D's bootstrap and all of 7 F
## wherever they conflict; written after the synthetic calibration (look 765, tests = 0) and BEFORE any real setup dollar was read)

Why: the 7 F calibration (look 765) failed for every block length: 14-33 rejections of 200 at nominal 0.05, rising with L. Claude
reproduced it exactly (18 / 200 in the phi 0 / share 0.02 / L 5 cell), so it is not a code bug. Cause: with day-level labels, a stratum's
BIG and QUIET arms sit on few sessions (month strata: median 2 sessions per arm; 61 % of the weight in strata with an arm on <= 3
sessions). Resampling or clustering by session cannot see the fire-level noise inside such an arm, so the variance is understated. A
session-clustered sandwich fails the same way. Dropping month does not fix it (the no-month MBB rejects ~10 %).

A. Point estimate unchanged: the 7 D statistic (setup_type x direction x session x calendar month strata, harmonic weights, strata missing
   an arm dropped).

B. Variance and p (replace 7 D's moving-block bootstrap):
   - delete-a-block jackknife. Sort the sessions (eff_session_date) of the scored, non-blind fires; split them with numpy.array_split into
     G = 20 contiguous blocks.
   - For each g, T_-g = the 7 D statistic recomputed on the fires outside block g (weights recomputed, strata missing an arm dropped).
   - V = (G - 1) / G x sum_g (T_-g - mean(T_-g))^2; SE = sqrt(V); t = T / SE; two-sided p = 2 x P(t_19 > |t|).
   - 95 % CI = T +- t_0.975,19 x SE.
   - PASS (SEPARATES, 7 G) iff p < 0.05.
   - If any T_-g is undefined, or SE = 0: NOT SHOWN (fail closed).
   - MDE (7 H 10, 7 I) = (t_0.975,19 + t_0.80,19) x SE = 2.954 x SE, in $ and in ADR20 units.

C. Every stratified figure in sections 3 and 7 H uses B, with G = min(20, floor(sessions / 5)). If that G < 8 (e.g. one month), report the
   point estimate and SE only, labelled "uncalibrated, no p". The 7 G combined B0 replay is a daily P&L series without strata; its 5-day
   moving-block bootstrap stays.
   Reported beside the PRIMARY, never gating:
   - the frozen 5-day MBB p, labelled "miscalibrated, look 765";
   - the jackknife with G = 25 and with the boundary-shifted G = 20 partition (first block = 8 sessions);
   - max |T_-g - T| / SE (the influence of one block).

D. Calibration (replaces 7 F's acceptance rule and its fallback):
   - --calibrate runs the 7 F synthetic DGP (9 cells: phi in {0, 0.5, 0.8} x share in {0.02, 0.05, 0.10}, t(4) noise) plus 3 stress
     cells:
     - heteroskedastic strata: noise x exp(0.7 z_s) per stratum, phi 0.5, share 0.05;
     - a stratum x session effect with 0.10 of var(y), on top of phi 0.5, share 0.05;
     - the day effect sign-flipped for CONTINUATION fires, phi 0.8, share 0.10.
   - 1,000 FRESH seeds per cell: grid cell seed = 3,000,000 + J171's seed formula (phi x 100 x 10,000 + share x 1,000 x 1,000 + s);
     stress cell k in {1, 2, 3} seed = 4,000,000 + 10,000 x k + s; s = 0..999. These are not the seeds of look 765 or of Claude's
     validation. They run on the real labels, strata and sessions; no real dollar is read; logged tests = 0.
   - ACCEPT iff every one of the 12 cells rejects <= 66 of 1,000 at two-sided 0.05 (binomial 99 % bound, cv-120).
   - Reported only: cells below 30 / 1,000 (conservative), and power at delta in {0.05, 0.10, 0.15} x sd(y) in the phi 0.5, share 0.05 cell.
   - Before --calibrate, --test must reproduce Claude's reference values (T, SE_JK, p for sim_y(0.5, 0.05, seeds 550000-550002) on the
     9,276-fire / 101-session / 886-stratum population) to 1e-8. If the population differs, stop and report.
   - If D does not ACCEPT: no look. The row parks as "inference not calibrated" with the synthetic table. No further method is tried on
     this window.

E. 7 F's "the look runs with L = 20 and cannot PASS" is withdrawn. The block-length choice is void.

F. Power restated (supersedes 7 I's range). At a true size of ~4.5 %, synthetic power is 0.16 / 0.47 / 0.81 at 0.05 / 0.10 / 0.15 sd of
   per-fire dollars. With the T4 anchor (~$135 per-fire SD), the MDE at 80 % is about $20 per fire. A FAIL is a co-025 powered null only
   under 7 I's rule (it will not be: ~$20 > ~$14).

G. Record: no real setup dollar has been read in family setup_size_forecast_20261202. Looks 765 and the D calibration are tests = 0 on
   synthetic outcomes. The look stays ONE look, tests = 1, logged before any dollar.

Reference values for 8 D (Opus, on J171's scored population: 9,276 fires, 101 sessions, 886 month strata; J171 sim_y(phi 0.5, share 0.05, seed);
np.array_split blocks of 101 sessions into 20 = [6, 5 x 19]):
| seed | T | SE_JK | p |
| 550000 | 0.0815129064 | 0.0852870194 | 0.3512029048 |
| 550001 | 0.0502146587 | 0.0809210497 | 0.5422756059 |
| 550002 | 0.0028292069 | 0.0657773819 | 0.9661408947 |
