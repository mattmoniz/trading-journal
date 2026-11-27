# Engine B-ML Pre-Registration (J86 — `hr-031` Phase 2a, Explore Only)

**Date:** 2026-11-25
**Branch:** `hydrogen/J86-engine-b-ml`
**Status:** Pre-registered BEFORE reading any outcome labels in `2026-07-09..2026-11-24` (and without touching sealed `2025-05-17..2026-06-14` or blind forward tests).
**Scope:** Day-level pre-session machine-learning on/off model (`09:25 ET` RTH / `17:55 ET` Globex) + nightly SHADOW writer (`--shadow-next`). Phase 2a explore only — zero live order gating, zero `nightly.sh` edits, zero server restarts. (The in-the-moment per-signal model is Phase 2, NOT this job.)

---

## 1. Units & Pooling (Amendment A1)
- **Primary unit (`unit_dir`):** `switching_family | direction | session`, matching `scripts/fire_sim/onoff_shadow_journal.py` addition 2:
  - `switching_family`: `mm_family` when `kind == 'MARKET_MECHANICS'`, else `kind|bet_class` (via `switch_day_replay.prepare_fires()`).
  - `direction`: `'LONG'` if `'_LONG'` in `setup_type`, `'SHORT'` if `'_SHORT'` in `setup_type`, else `'NA'`.
  - `session`: `'RTH'` or `'GLX'`.
- **Secondary view:** Pooled `switching_family | session` (aggregating `LONG` + `SHORT` OOS P&L).
- **Model pooling:** ONE pooled model trained across all `unit_dir` observations with unit/direction/session/regime indicator features (not one model per unit).

---

## 2. Data, Windows, & Blind/Sealed Exclusions (Amendment A3)
- **Source:** `scratch/fire_sim/fire_sim_outcomes.parquet` via `leaderboard.load_clean_sim_data(..., fires_path=...)['simulable_df']`.
  - `A30*` (`SIM_FORWARD_TEST`) and `ODTE_ORB_*` blind rows are masked by `load_clean_sim_data` and never enter training or scoring.
  - `cv-051` post-close flood and `NON_SIMULABLE` rows are excluded.
  - `BACKFILL` (`< 2026-06-15`) is never included in training or OOS scoring.
  - Sealed window `2025-05-17..2026-06-14` is never read (`assert_no_sealed`).
- **Explore window:** `2026-07-09..2026-11-24` (by `eff_session_date`).
- **Warm-up & OOS halves (`hr-061`):** Minimum `>= 40` trading sessions warm-up before first OOS prediction; OOS evaluation split into `H1 <= 2026-10-10` and `H2 >= 2026-10-13`.

---

## 3. Target & Probability Hysteresis
- **Observation:** `(unit_dir, eff_session_date = d)` for days with `>= 1` clean simulable `fire_sim LIVE` fire.
- **Primary target:** `y_bin = 1[sum(dollars_LIVE) > 0]`.
- **Hysteresis decision rule on `p_hat = P(y_bin = 1 | x_{u,d})`:**
  - Inside each training fold (strictly `< week_start`), compute in-sample/OOF `p_hat` and set `(p_lo, p_hi)` to the `45th` and `55th` percentiles of the training fold's `p_hat` distribution (`hr-003`, zero hardcoded static thresholds).
  - For each unit `u` on OOS day `d`: if `p_hat >= p_hi` -> `'ON'`; if `p_hat <= p_lo` -> `'BENCHED'`; else hold previous state (initial state `'ON'`).

---

## 4. Strictly Causal Features (`<= 09:25 ET` RTH, `<= 17:55 ET` GLX)
Decision timestamp `dec_t(d, sess)`:
- `RTH`: `d 09:25:00 ET`
- `GLX`: `(d - 1 calendar day) 17:55:00 ET`

Every feature satisfies strict causality (`cv-118` minute bars stamped at START -> `ts <= dec_t - 1 min`; `cv-009` both bounds; `iv_daily_history.trade_date < dec_t.date()` so CBOE prior close is posted; `exit_abs < dec_t` for prior `fire_sim` outcomes; never `acd_daily_log.day_type` of date `d`):

| Group | Features | Cutoff Guard |
|---|---|---|
| **Unit recent days** | `u_pnl_1d_z`, `u_pnl_3d_z`, `u_pnl_5d_z` (normalized by causal trailing-60d unit daily SD), `u_pos_rate_10d`, `u_consec_loss_days`, `u_fire_vol_ratio` | Prior active days `d_prev < d` with `exit_abs < dec_t` |
| **Engine A cross-link** | `prev_sess_locked_cnt`, `prev_sess_locked_share` | Causal `L2` replay on most recently completed session (`exit_abs < dec_t`) |
| **VIX / Options (`iv_daily_history`)** | `vix_level`, `vix_z20`, `vix_chg_1d`, `vix1d_vix_ratio`, `vix1d_vix_pct60` | `trade_date < dec_t.date()` (RTH `< d`, GLX `< d-1`) |
| **Prior-day Range & Vol (`price_bars_primary`)** | `prev_rth_range_adr20`, `vol5_adr20` | Completed RTH sessions (`15:59 ET < dec_t`), normalized by trailing-20d median RTH range (`ADR20`) |
| **Overnight / Open Context** | `glx_range_adr20`, `overnight_gap_adr20`, `open_vs_va` (`developing_value_log.trade_date < d`) | RTH only (`ts <= d 09:24:00 ET`); `0.0` for GLX |
| **Calendar / Events (`event_calendar`)** | `dow_sin`, `dow_cos`, `is_event_day` (`CPI`/`NFP`/`FOMC_DECISION`) | Known pre-open |
| **Unit / Regime Structure** | `is_rth`, `is_long`, `is_fade`, plus `is_fade * macro` vs `is_continuation * macro` interactions (~18–22 features total) | Static setup metadata |

---

## 5. Models & Walk-Forward Protocol
- **Primary (`ML_LOGISTIC`):** `SimpleImputer(median)` + `StandardScaler` + `LogisticRegressionCV(Cs=[0.005, 0.01, 0.05, 0.1, 0.5], cv=TimeSeriesSplit(n_splits=3), l1_ratios=(0.0,))` (L2 penalty).
- **Challenger (`ML_GBM`):** `HistGradientBoostingClassifier(max_depth=2, min_samples_leaf=30, l2_regularization=10.0, learning_rate=0.03, max_iter=80)`.
- **Walk-forward cadence:** Minimum `40` trading sessions warm-up, then **weekly expanding-window retrain** every Monday (`week_start`), using strictly training rows with `eff_session_date < week_start` and `exit_abs < dec_t(week_start, 'GLX')`. Score the upcoming week strictly OOS.

---

## 6. Comparators & Success Rule (Amendment A2)
All comparators evaluated on the **exact same** `(unit_dir, d)` OOS rows and `fire_sim LIVE` dollars in the same pass (`hr-041`):
1. `ALWAYS_ON`: sum of `dollars_LIVE`.
2. `SIMPLE_RULE`: `W5 / C5 / U7` via `switch_day_replay.simulate_day_switch`.
3. `PLACEBO`: Markov run-length-matched random day-bench (`1,000` draws >= `500`) matching the ML on-share.
4. `OFF_FOR_DAY`: user's in-day off-for-the-day rule (`1 RUN_OVER OR 2 losses OR 1 BIG loss > trailing P90`) via `first_two_tell.simulate_unit_session_arms`, reported alone (`OFF_FOR_DAY`) and stacked under ML (`ML_PLUS_OFF_FOR_DAY`).

**Success rule (`WORKS`):**
- ML beats `ALWAYS_ON` (net `$` > `ALWAYS_ON`, or preserves `>= 80%` of positive `ALWAYS_ON` net `$` with `>= 25%` max DD reduction) **AND** beats `SIMPLE_RULE` (`W5/C5/U7`) **AND** `>= 90th` percentile of `PLACEBO` **AND** positive delta vs `ALWAYS_ON` in both `H1` and `H2` (with `>= 20` OOS days in each half).
- **Three-bucket reporting:** `WORKS`, `DOESN'T WORK (ENOUGH DATA)`, `CAN'T TELL YET` (`< 20` OOS days in either half or `< 60` OOS fires).

## Claude audit + explore result (2026-11-25 08:40 ET, look 547)
Recomputed independently: always-on -$11,812.15 on 7,165 OOS fires (2026-09-03..11-24) matches; first_two_tell population identical (0 id mismatches, 0 unit-day diffs). Added (same look, same data): random-bench placebo for the SIMPLE rule per powered unit.
- Logistic (primary): DOESN'T WORK on this window (pooled -$1,380 vs always-on; halves +4,407 / -4,100; flat calibration 0.41 -> 0.46).
- GBM (challenger): +$6,239 vs always-on, both halves (+4,240 / +1,786), but behind the simple rule (+$9,317) and not placebo-checked -> CAN'T TELL YET; logged forward next to logistic.
- Simple rule W5/C5/U7: +$9,317 vs always-on (H1 +3,967, H2 +7,529) but only 1 of 8 powered units beats its random-bench placebo at the 90th pct (POC_ROTATION_JOIN|LONG|GLX 92.3); most of the gain = trading less of units that lost overall. Off-for-the-day rule: +$7,094 (H1 +534, H2 +6,714), $6,442 of it from LEVEL|VALUE_FADE|LONG|RTH.
Forward: `--shadow-next` nightly (scripts/msm/nightly.sh) writes logistic + GBM calls to scratch/onoff_journal/ml_decisions.jsonl; read at >= 40 forward sessions against always-on, the simple rule and the placebo. Phase 2 (in-the-moment per-signal model) is the next step; its labels are the inday_rule_tags / first_two_tags records.

---

## Amendment A4 (J132 — v2 VIX Inputs & Corrected Simulator Labels, 2026-11-27)
**Pre-registered BEFORE reading any rebuilt `fire_sim_outcomes.parquet` labels on this branch (`hydrogen/J132-bml-v2`).**

1. **Why refit:**
   - **J111 v2 VIX alignment (`hr-040`):** Legacy Globex features used `iv_daily_history.trade_date < dec_t.date()` (stale close on 88.8% of Globex sessions). `build_macro_features_for_session()` already computes causal `_v2` IV features (`trade_date < eff_session_date`, uninterrupted 60-day strict-less percentile).
   - **2026-11-26/27 `SIM_FIDELITY` fix (`scripts/fire_sim/simulate_fires.py`):** Market-entry fires now fill at market on arrival and `AMT_TELL` exits on `TELL_DETECTOR_EXIT`, rebuilding `fire_sim_outcomes.parquet` and changing outcome labels.
2. **What changes:**
   - Swap ONLY the 5 legacy VIX-derived inputs in `FEATURE_COLS` to their causal `_v2` counterparts: `vix_level -> vix_level_v2`, `vix_chg_1d -> vix_chg_1d_v2`, `vix1d_vix_pct60 -> vix1d_vix_pct60_v2`, `vix_z20 -> vix_z20_v2` (in `fade_vix_z20`, `cont_vix_z20`), and `vix1d_vix_ratio -> vix1d_vix_ratio_v2` (in `fade_vix1d_ratio`, `cont_vix1d_ratio`).
   - Train new model versions `ML_LOGISTIC_V2` and `ML_GBM_V2` on the rebuilt `fire_sim_outcomes.parquet` labels.
3. **What stays identical:**
   - Exact same 28-feature architecture, same model classes (`LogisticRegressionCV` L2, `HistGradientBoostingClassifier` shallow `max_depth=2`), same weekly expanding-window walk-forward (`2026-07-09..2026-11-24`, `WARMUP_SESSIONS = 40`, `H1 <= 2026-10-10`, `H2 >= 2026-10-13`), same `(45th, 55th)` training-fold hysteresis, same sealed (`2025-05-17..2026-06-14`) & blind (`tournament.compute_blind_mask`) exclusions, and nothing on/after `2026-11-27`.
4. **Comparison set & diagnostics:**
   - Evaluate on the exact same OOS `(unit_dir, d)` rows: `ALWAYS_ON`, `SIMPLE_RULE` (`W5/C5/U7`), `PLACEBO` (1,000 Markov run-length-matched draws), frozen `ML_LOGISTIC_V1` & `ML_GBM_V1` re-scored on the corrected labels, `OFF_FOR_DAY` / `ML_PLUS_OFF_FOR_DAY`, and the tournament's `B0` day switch (`s2` rate-scaled day switch `AS.run_s2_day_switch` and `B0` book replay on the same OOS population).
   - Report `H1 -> H2` halves, day-blocked bootstrap `CI80` / `CI95`, and leave-best-day-out jackknife.
5. **Shadow & tournament queue rules:**
   - Frozen legacy shadow models (`ML_LOGISTIC`, `ML_GBM`) and their `ml_decisions.jsonl` keys are NEVER overwritten.
   - New v2 shadow calls are appended in `--shadow-next` behind new keys (`gbm_v2_*`, `log_v2_*`, `vix_version: "v2"`).
   - If `ML_GBM_V2` beats `SIMPLE_RULE` in BOTH halves (`H1` and `H2`), add a `tournament_queue.json` candidate entry with `implemented: false` (Claude decides).
