# Signal-Skip ML Pre-Registration (J88 — `hr-031` Phase 2a, Explore Only)

**Date:** 2026-11-25
**Branch:** `hydrogen/J88-signal-skip`
**Status:** Pre-registered BEFORE reading any outcome labels in `2026-07-09..2026-11-24` (and without touching sealed `2025-05-17..2026-06-14` or blind forward tests).
**Scope:** In-the-moment per-signal skip model at each `active_setups` fire's `fired_at` decision instant (`hr-031` Phase 2a explore) + `--shadow-latest` tag writer (`scratch/onoff_journal/signal_skip_tags.jsonl`). Zero live order gating, zero `nightly.sh` / `onoffShadowSummary.mjs` edits, zero server restarts.

---

## 1. Observation Unit, Window, & Exclusions
- **Unit:** One clean `fire_sim LIVE` fire, keyed strictly by integer `active_setups.id` (never by `fired_at`, per `cv-023`).
- **Loader & Filters:** `leaderboard.load_clean_sim_data()` -> `simulable_df`, enriched via `switch_day_replay.prepare_fires()` and `first_two_tell.load_enriched_fires()` / `classify_signals_causally()`:
  - `is_cluster_primary == True`
  - `pass_real == True` (`REAL_TRADE_FILTER`)
  - `create_lag_min <= 5.0` or `NaN`
  - `valid_geometry == True`
  - `~is_cv051_flood`
  - `sim_exit_model in SIMULABLE_MODELS`
  - Blind masking enforced by `load_clean_sim_data`: all 12 `SIM_FORWARD_TEST` (`A30*`) streams after `addedDate` and `ODTE_ORB_*` (`>= 2026-11-25`) are masked.
- **Window:** `eff_session_date` (18:00 ET boundary via `intraday_brakes.effective_session_date`) in `2026-07-09..2026-11-24`.
- **Warm-up & Guards:**
  - Sealed `2025-05-17..2026-06-14` is **never** read (`assert_no_sealed_dates`).
  - `BACKFILL < 2026-06-15` is **never** included in training or OOS (`assert_no_backfill_in_oos`).
  - Raw bars/IV/VA/depth warm-up begins `2026-06-15` (`BACKFILL_MIN`); model training and OOS strictly use `2026-07-09..2026-11-24` with `WARMUP_SESSIONS = 40`.
  - OOS halves (`hr-061`): `H1 <= 2026-10-10`, `H2 >= 2026-10-13` (never crossing `2026-10-11/12`).

---

## 2. Targets & Decision Architecture (Frozen)
1. **Primary Binary Target (`y_skip`):**
   - `y_skip = 1[sig_class_2d in ('RUN_OVER', 'FAIR-FIGHT')]` (causal `first_two_tell.classify_signals_causally()`).
   - `WORKED` and `NEUTRAL` (unfilled limits / timed scratches) have `y_skip = 0`.
2. **Secondary Continuous Target (`dollars_LIVE`):**
   - Realized net dollars in the `LIVE` fill band (`$2/pt` MNQ minus `$2.00` RT commission, `hr-005`).
   - For `P2_GBM_DOLLARS`, training-fold `dollars_LIVE` is winsorized at training-fold `P01`/`P99` and fit with `loss='squared_error'`.
3. **Decision Rules (Frozen `q = 0.85`):**
   - **Primary Arm (`WITHIN_UNIT_Q`):** Skip fire `i` if `p_skip[i] >= q85_train(unit_dir[i])`, where `q85_train` is the `85th` percentile of training-fold `p_skip` within `unit_dir` (falling back to `switching_family|sess` then global training `Q85` when `< 30` training rows in `unit_dir`). Zero static thresholds (`hr-003`).
   - **Secondary Challenger (`E_DOLLARS`):** `E[dollars | x] = (1 - p_skip) * mu_nonloss_tr(u) + p_skip * mu_loss_tr(u)` using strictly training-fold empirical-Bayes-shrunk mean P&L of non-loss vs loss outcomes per `unit_dir`, skipping below training-fold `Q15` of `E[dollars]`.
   - **Continuous Challenger (`P2_GBM_DOLLARS`):** Skip below training-fold `Q15` of predicted `dollars_LIVE` within `unit_dir` (same `< 30` fallback).
   - **Sensitivity Log Only:** `q = 0.90` logged as a single sensitivity check.

---

## 3. Strictly Causal Features at `fired_at`
All 1-minute bars from `price_bars_primary` (`symbol='NQ'`) use `ts <= floor(fired_ts) - 1 min` (`cv-118`, `cv-100`). All 500V depth bars from `depth_sessions` (`2026-06-15..2026-10-09` + `DS.LIVE_SOURCES` after `2026-10-10`) use only depth bars closed strictly before `floor(fired_ts) - 1 min` (`bar_end_ts < floor(fired_ts) - 1 min`). Zero signed return / ROC features are permitted.

- **TOD Normalizers:** 15-minute TOD buckets, separate for `RTH` (`09:30–15:59 ET`) and `GLX` (`18:00–09:29 ET`), normalized by causal trailing-60-session same-TOD-bucket medians from strictly prior dates (`bdate < eff_session_date`). Activity uses `num_trades` (ticks, `hr-070`), falling back to `volume` only where `num_trades` is `0` or `NULL` (with `ticks_fallback_used` flag).
- **Group A — Market Speed & Expansion (Unsigned, in SD / TOD-median / ADR20 units):**
  `speed_5m_adr20`, `speed_15m_adr20`, `range_exp_5m`, `range_exp_15m`, `ticks_rel_5m`, `dist_travelled_30m_adr20`, `net_dist_30m_adr20`.
- **Group B — Approach Character (Stall vs Slice, Unsigned):**
  `efficiency_5m`, `efficiency_15m`, `range_accel_5_15`, `bar_overlap_5m`, `stall_ratio_3m`.
- **Group C — Pre-Fill Geometry:**
  `risk_pts_adr20`, `dist_to_entry_adr20`, `is_inside_entry` (zero `*_LIVE` fields).
- **Group D — Same-Unit Resolved Today (`exit_abs < fired_ts`, keyed by `id`):**
  `u_resolved_cnt_today`, `u_loss_cnt_today`, `u_ro_cnt_today`, `u_worked_cnt_today`, `u_big_loss_flag_today` (causal trailing P90), `u_pnl_today_z` (trailing-60d `sd_60`), `u_min_since_last_loss`, `lvl_loss_cnt_today`, `lvl_worked_cnt_today`.
- **Group E — Other Families Resolved Today (`exit_abs < fired_ts`):**
  `mkt_loss_cnt_today`, `mkt_worked_cnt_today`, `mkt_ro_cnt_today`, `mkt_loss_rate_today`, `mkt_same_dir_loss_rate_today`.
- **Group F — Pre-Open State (`engine_b_ml.build_macro_features_for_session`):**
  `vix_level`, `vix_z20`, `vix_chg_1d`, `vix1d_vix_pct60`, `prev_rth_range_adr20`, `vol5_adr20`, `glx_range_adr20`, `overnight_gap_adr20`, `open_vs_va`, `is_event_day`, `dow_sin`, `dow_cos`, `u_pnl_3d_z`, `u_pos_rate_10d`.
- **Group G — Signal Metadata:**
  `tod_sin`, `tod_cos`, `min_from_sess_open`, `is_rth`, `is_long`, `is_fade`, plus `switching_family` one-hot indicators (dropped in `P2_GBM_NO_FAM_FEATS`).
- **Group H — 500V Real-Depth Ratio Features (J87 Amendment):**
  - `ratio_z_all`, `ratio_z_top10` (`depth_sessions.ratio_z` for `ALL` and `TOP10` books at last closed 500V bar with `bar_end_ts < floor(fired_ts) - 1 min`).
  - `ratio_out_band_all`, `ratio_out_band_top10` (`1[|ratio_z| >= 2.0]`).
  - `ratio_z_spd5_all`, `ratio_z_spd5_top10` (`abs(ratio_z[t] - ratio_z[t-5])`, unsigned speed, never direction).
  - `ratio_z_resid_all`, `ratio_z_resid_top10` (volatility-residualised ratio z: `ratio_z - (a + b * etr_z)` fit causally on trailing/prior bars within the session or prior-day OLS, isolating the book-only component).
  - `has_depth` (`1.0` when valid causal depth bar exists, `0.0` with `NaN` ratio features when missing).

---

## 4. Models, Walk-Forward Protocol, & Counted Arms
- **Walk-Forward:** `WARMUP_SESSIONS = 40`, weekly expanding-window retrain every Monday (`week_start`), training rows strictly `eff_session_date < week_start` and `exit_abs < decision_time_for_session(week_start, 'GLX')`.
- **Day-Blocked Internal CV:** `DayBlockedTimeSeriesSplit(n_splits=3)` grouping by `eff_session_date` inside `LogisticRegressionCV`.
- **Hyperparameters:**
  - `P2_LOGISTIC`: `SimpleImputer(median)` -> `StandardScaler` -> `LogisticRegressionCV(Cs=[0.005, 0.01, 0.05, 0.1, 0.5], cv=DayBlockedTimeSeriesSplit(3), l1_ratios=(0.0,), max_iter=1000, random_state=42)`.
  - `P2_GBM`: `HistGradientBoostingClassifier(max_depth=2, min_samples_leaf=50, l2_regularization=15.0, learning_rate=0.03, max_iter=80, random_state=42)`.
  - `P2_GBM_DOLLARS`: `HistGradientBoostingRegressor(loss='squared_error', max_depth=2, min_samples_leaf=50, l2_regularization=15.0, learning_rate=0.03, max_iter=80, random_state=42)` on P01/P99-winsorized `dollars_LIVE`.
- **Counted Arms (`tests = 9`):**
  1. `P2_LOGISTIC` (`WITHIN_UNIT_Q`, q=0.85)
  2. `P2_GBM` (`WITHIN_UNIT_Q`, q=0.85)
  3. `P2_LOGISTIC_EDOL` (`E_DOLLARS`, q=0.15)
  4. `P2_GBM_EDOL` (`E_DOLLARS`, q=0.15)
  5. `P2_GBM_DOLLARS` (continuous `WITHIN_UNIT_Q`, q=0.15)
  6. `P2_GBM_NO_FAM_FEATS` (`WITHIN_UNIT_Q`, q=0.85, no family identity)
  7. `P2_GBM_NO_RATIO` (`WITHIN_UNIT_Q`, q=0.85, without Group H ratio features)
  8. `P2_LOGISTIC_NO_RATIO` (`WITHIN_UNIT_Q`, q=0.85, without Group H ratio features)
  9. `P2_GBM_INTRADAY_ONLY` (`WITHIN_UNIT_Q`, q=0.85, without Group F pre-open features)
  *(Plus `MODEL_PLUS_RULE` stacked evaluations for primary arms and `OFF_FOR_DAY` / `ALWAYS_ON` / `PLACEBO_DAY` / `PLACEBO_UNIT_DAY` / incremental delta placebo in the same pass.)*

---

## 5. Success Rule & Three Buckets
An arm is `WORKS` only if ALL 5 hold on the exact same OOS fire set:
1. Beats `ALWAYS_ON` (net `$` > `ALWAYS_ON`, or preserves `>= 80%` of positive `ALWAYS_ON` net `$` with `>= 25%` max DD reduction), with 95% cluster-collapsed day-blocked bootstrap CI of daily delta clearing zero (or one-sided `p < 0.05`).
2. Either beats `OFF_FOR_DAY` standalone (`net_$ > OFF_FOR_DAY`) **OR** `MODEL_PLUS_RULE` beats `OFF_FOR_DAY` and hits `>= 90th` pct of the incremental delta placebo (`1,000` draws).
3. Hits `>= 90th` percentile of **both** `PLACEBO_DAY` and `PLACEBO_UNIT_DAY` (`1,000` draws).
4. Positive delta vs `ALWAYS_ON` in **both** `H1` (`>= 20` OOS days) and `H2` (`>= 20` OOS days).
5. Positive delta persists when excluding `LEVEL|VALUE_FADE|LONG|RTH` (or `>= 50%` of powered `unit_dir`s show positive delta).

**Buckets:**
- `WORKS`: passes all 5 checks.
- `DOESN'T WORK (ENOUGH DATA)`: powered (`>= 20` OOS days and `>= 20` skipped fires in each half, `>= 60` total OOS fires), fails any of checks 1–4.
- `CAN'T TELL YET`: `< 20` OOS days or `< 20` skipped fires in either half, or `< 60` OOS fires.

## Claude audit (2026-11-25, after the run)

- **Bug found and fixed:** `simulate_model_plus_rule()` turned a unit off on an earlier fire's loss in FIRE order, before that loss had closed (lookahead). Fixed to use only taken fires with `exit_abs < fired_ts` (the same semantics as `first_two_tell.simulate_unit_session_arms`); new test `test_rule_reacts_only_to_closed_losses_claude_audit`; 12/12 tests pass. Re-run under the same look 548 (the ML masks do not depend on the rule; only OFF_FOR_DAY and the +RULE arms changed).
- **Corrected comparator:** OFF_FOR_DAY +$13,867.50 -> **+$7,222.50** vs always-on (5,053 skipped; H1 +$291 / H2 +$7,086; day-matched placebo 27.7th pct), in line with J86's audited +$7,094.
- **Independent recompute** from `scratch/fire_sim/signal_skip_oos_rows.parquet` (event-driven replay written separately): always-on -$11,812.15 on 7,165 fires / 59 days; P2_GBM net -$6,500.05 with 1,992 skipped; OFF_FOR_DAY -$4,589.65 with 5,053 blocked; P2_GBM gain $4,886.50 in LEVEL|VALUE_FADE|LONG|RTH, $425.60 elsewhere. All match.
- **P2_GBM_NO_FAM_FEATS identical to P2_GBM:** not a bug; the skip threshold is a within-unit quantile, so a per-family constant shift cannot change which fires are skipped.
- **Corrected stacked table:** P2_GBM+RULE +$501.60 over the rule (71.1st pct); P2_LOGISTIC_NO_RATIO+RULE +$4,068 (80.6th pct, H2 +$1,033); none >= 90th.
- **Buckets (unchanged):** all arms DOESN'T WORK (ENOUGH DATA) on the preregistered 5 gates. Plain reading: the GBM times skips inside a family well (99.9% vs same-family-day random) but most of that is one family, and it does not add reliably on top of the off-for-the-day rule. Runs as nightly shadow tags; read at 40 forward sessions.
