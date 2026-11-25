# 'First or second time' tell: does how a family's first 1-2 signals of the day end predict the rest of its day? (DRAFT prereg, 2026-11-25)

Status: FROZEN 2026-11-25 07:05 ET after Hydrogen High critique J84 (scratch/hydrogen_queue_reports/J84.md), audited by Claude; the FROZEN SPEC below supersedes the draft sections above. No outcome read before freezing.
User (2026-11-25): "Whether it works the first or second time. If the setup fails or gets run over... it failed." Claude's proposed operationalisation, which the user called "tight": split failure into a FAIR-FIGHT loss vs being RUN OVER.

## Classification of each of a family's first two resolved signals per session (fire_sim LIVE band; family / unit = J82 units, session RTH / Globex)
- WORKED: target hit, or MFE >= 1.0 x the signal's own risk (|entry - stop|) before exit.
- FAILED (fair fight): stopped out after MFE >= a 'reaction' threshold (proposal: the unit's trailing-60-session median MFE of stopped signals) but < 1R.
- RUN OVER: stopped out with MFE < that reaction threshold AND time-to-stop <= the unit's trailing-60-session P25 of time-to-stop (fast, no reaction).
- NEUTRAL: unfilled or a timed exit with |P&L| < 0.25R; does not count.
All thresholds from each unit's own trailing distribution (hr-003), causal (only signals resolved before the classified signal's exit).

## Switch rule tested (causal: a classification is only known once that signal resolved; later signals that day are judged)
- ON-TODAY: first or second resolved signal WORKED -> stay on.
- BENCH-TODAY: first or second resolved signal RUN OVER -> remaining signals that session are skipped ($0).
- One FAIR-FIGHT failure alone does nothing; two failures of any kind -> bench (= the B2 rule).
Compare remaining-day $ / signal after WORKED vs after RUN OVER vs after FAIR-FIGHT; the switch vs always-on, vs plain B2 (row 175), vs a random bench with the same count (1,000 draws); halves H1 <= 2026-10-10 / H2 >= 2026-10-13; RTH and Globex separately; three-bucket reporting.

## Data
scratch/fire_sim/fire_sim_outcomes.parquet (clean loader, A30 / ODTE_ORB blind rows masked), 2026-07-09..2026-11-23; columns mfe_pts_LIVE, mae_pts_LIVE, t_entry_LIVE, t_exit_LIVE, outcome_LIVE, dollars_LIVE; stop / entry geometry from fires.parquet.

## Questions for the critique
1. Are WORKED / FAIR-FIGHT / RUN OVER the right cut, and the right thresholds (1R, median-MFE reaction, P25 time-to-stop)? Simpler / better ways to say 'run over'?
2. Unit: family per session, or per level (the user also said 'don't keep trading off a level')? Both?
3. Traps: cluster siblings, simultaneous signals before the first resolves, families with 1 signal per day, overlap with B2 / L2 (rows 175), multiple testing.
4. Power per unit; which units can be judged; how to fold this into the forward shadow journal (row 177) and Engine B-ML as a feature.


## FROZEN SPEC (Hydrogen J84 section 4, adopted verbatim by Claude)

# 'First or Second Time' Tell: Does Early Run-Over Predict Remaining-Session Edge? (Prereg, 2026-11-25)

- **Family:** `first_two_tell_20261125`
- **Kind:** `EXPLORE` (offline `fire_sim` replay; forward shadow journal / Sim1 is the judge)
- **Plan / Context:** `docs/FLUID_EDGE_PLAN_20261125.md`; Row 175 (`L2`/`B2`), Row 176/J82 (unit defs), Row 177 (`onoff_shadow_journal.py`).

## 1. Data, Window, and Causality
- **Source:** `scratch/fire_sim/fire_sim_outcomes.parquet` + `scratch/fire_sim/fires.parquet` loaded via `leaderboard.load_clean_sim_data` (`is_cluster_primary == True`, `pass_real == True`, `create_lag_min <= 5` or null, `valid_geometry == True`, `cv-051` excluded, `SIMULABLE_MODELS` only, `A30*` + `ODTE_ORB` blind rows masked).
- **Window & Halves:** `2026-07-09..2026-11-23` (98 sessions, 18:00 ET boundary via `intraday_brakes.effective_session_date`); `H1 <= 2026-10-10`, `H2 >= 2026-10-13` (`hr-061`).
- **Payoff & Risk Geometry (pre-fill `R_pts`, strictly positive):**
  - `side = +1` if `is_long == 1` else `-1`.
  - `entry_ref = price_at_detection` if finite and `side * (price_at_detection - stop_level) > 0`, else `0.5 * (entry_zone_low + entry_zone_high)`.
  - `R_pts = side * (entry_ref - stop_level)` (points; excludes negative-risk delayed-fill artifacts).
  - `mfe_R = mfe_pts_LIVE / R_pts`; `pnl_R = (side * (exit_LIVE - entry_LIVE)) / R_pts` (points before $2.00 RT commission); `dt_sec = t_exit_LIVE - t_entry_LIVE`.
- **Causality:** A resolved signal enters the unit-session's state **only** for subsequent fires `i` with `exit_abs < fired_ts_i` (ordered by `(exit_abs, id)`, resolution order). Already-open trades are never exited early; blocked fires score `$0` (`dollars_LIVE = 0.0`).

## 2. Total Signal Classification (Mutually Exclusive, Collectively Exhaustive)
For each clean fire:
1. **`NEUTRAL`** *(skipped; does not advance the first-two counter)*: `filled_LIVE == False` OR (`outcome_LIVE == 'TIME_EXPIRED'` AND `abs(pnl_R) < 0.25` AND `mfe_R < 1.0`).
2. **`WORKED`**: `filled_LIVE == True` AND (`outcome_LIVE == 'TARGET_HIT'` OR `mfe_R >= 1.0` OR (`outcome_LIVE == 'TIME_EXPIRED'` AND `pnl_R >= 0.25`)).
3. **`LOSS`** *(split into `FAIR-FIGHT` vs `RUN OVER`)*: `filled_LIVE == True` AND NOT `WORKED` AND (`outcome_LIVE == 'STOP_HIT'` OR (`outcome_LIVE == 'TIME_EXPIRED'` AND `pnl_R <= -0.25`)).
   - **Causal trailing distributions (`hr-003`):** Computed within pool `(bet_class, sess)` (using `kind|bet_class|sess` for `LEVEL`/`STRUCTURE`, `kind|sess` for `MARKET_MECHANICS`) over prior resolved `LOSS` / `STOP_HIT` fires in the trailing 60 sessions (`exit_abs < fired_ts_i`), requiring **`N_prior_losses >= 15`** (during warm-up `< 15`, losses default to `FAIR-FIGHT`).
   - **Primary `RUN OVER` (`RO_2D`):** `LOSS` with `mfe_R < P50_trail60(loss mfe_R)` AND `dt_sec <= P33_trail60(stop dt_sec)`.
   - **Ablation `RUN OVER` (`RO_1D`, live-DB parity):** `LOSS` with `mfe_R < P33_trail60(loss mfe_R)` (no `dt_sec` required; matches `active_setups.mfe_points`).
   - **`FAIR-FIGHT`:** Any `LOSS` not classified as `RUN OVER`.

## 3. Units & Power Pre-Filter (Fixed Before Outcomes)
- **Track A (Per-Level, Primary for `LEVEL`):** `(level_lock_key, eff_session_date, sess)` where `level_lock_key` uses `levelLockKey(setup_type)` with `base_level` fallback for any unmatched `LEVEL` setup. Evaluated separately for `RTH` and `GLX`.
- **Track B (Family-Session, J82 Units):** `(switching_family, eff_session_date, sess)` **pre-filtered strictly** to units with `rem_after_2 >= 60`, `rem_after_2_H1 >= 20`, `rem_after_2_H2 >= 20`, and `sessions_ge3 >= 10` in both `H1` and `H2` (giving the 4 powered `LEVEL` family-session units: `LEVEL|VALUE_FADE|RTH`, `LEVEL|VALUE_FADE|GLX`, `LEVEL|GLOBEX_LEVEL|GLX`, `LEVEL|GLOBEX_LEVEL|RTH`). All other units (`MARKET_MECHANICS`, `STRUCTURE`) are automatically recorded as `CAN'T TELL YET` (unpowered) without spending hypothesis tests.
- **Diagnostic Sub-Split (non-counted):** `LEVEL|VALUE_FADE|SAME_DAY_FORMING|RTH` vs `LEVEL|VALUE_FADE|PRIOR_DAY_OR_DEVELOPING|RTH`.

## 4. Arms & Incremental Tests (Isolating `RUN OVER` Beyond Row 175 `L2` / `B2`)
For each unit-session, let `first_two` be the first `<= 2` non-`NEUTRAL` signals with `exit_abs < fired_ts_i`:
- **Descriptive Table (strictly non-overlapping, conditioning on resolved signals only):** Remaining-day `$/signal` (`dollars_LIVE`) after: (a) 1st resolved signal `WORKED` vs `FAIR-FIGHT` vs `RUN OVER`, and (b) after 2nd resolved signal (`BOTH_WORKED`, `MIXED_NO_RO`, `ANY_RUN_OVER`, `TWO_LOSSES`).
- **Counted Switch Arms (Track A uses `L2` baseline; Track B uses `B2` baseline):**
  1. **`BASE_2LOSS` (`L2` on Track A / `B2` on Track B):** Bench remaining unit-session after 2 resolved `LOSS` signals of any kind (Row 175 baseline; NOT a new claim).
  2. **`RO1_ONLY`:** Bench remaining unit-session after `>= 1` `RUN OVER` in `first_two` (no 2-loss rule).
  3. **`BASE_PLUS_RO1` (Primary Hypothesis):** Bench remaining unit-session after 2 resolved `LOSS` signals OR immediately after `1` `RUN OVER` in `first_two`.
  4. **`BASE_PLUS_FF1` (Severity-Inversion Placebo):** Same 1-strike upgrade, but triggering on `1` `FAIR-FIGHT` in `first_two` instead of `1` `RUN OVER` (tests whether *how* it failed beats arbitrary 1-loss benching `L1`/`B1`).
- **Placebos (`1,000` draws per unit):**
  - **Full-arm matched random-skip:** Same `K_sess` fires blocked per session as `BASE_PLUS_RO1`.
  - **Incremental delta random-skip:** Keep `BASE_2LOSS` blocks fixed, and randomly skip the exact `K_extra_sess` remaining fires per session where `BASE_PLUS_RO1` blocks beyond `BASE_2LOSS`.

## 5. Success Rule, Multiplicity, & Three-Bucket Reporting
- **Primary Counted Tests (`m = 6`):** Track A `RTH`, Track A `GLX`, plus the `4` powered Track B units (`BASE_PLUS_RO1` vs `BASE_2LOSS` and vs `RO1` delta random-skip; `RO_1D` logged as 1 sensitivity check).
- **Success (`WORKS`):** On `BASE_PLUS_RO1`:
  1. **Beats `BASE_2LOSS` incrementally:** `delta_vs_base > 0` (or cuts `BASE_2LOSS` max drawdown `>= 15%` while keeping `>= 90%` of `BASE_2LOSS` net `$`) AND `>= 90th` percentile of the **incremental delta random-skip** placebo;
  2. **Beats `Always-On` & `BASE_PLUS_FF1`:** Same-sign positive delta vs `Always-On` and vs `BASE_2LOSS` in **both** `H1` and `H2`, AND outperforms `BASE_PLUS_FF1` (severity matters, not just `L1`/`B1`);
  3. **Multiplicity:** Survives Holm-Bonferroni (`alpha = 0.05` on day-block bootstrap or permutation p-value across the `m = 6` counted tests).
- **Failure (`DOESN'T WORK (ENOUGH DATA)`):** Powered unit fails incremental `BASE_2LOSS` or `>= 90th` pct delta random-skip placebo, or flips sign across `H1`/`H2` -> keep plain `L2`/`B2` and fold nothing new into live gating.
- **Inconclusive (`CAN'T TELL YET`):** Unpowered units (`MARKET_MECHANICS` / `STRUCTURE`) or `< 20` triggered `RUN OVER` sessions in either half.
