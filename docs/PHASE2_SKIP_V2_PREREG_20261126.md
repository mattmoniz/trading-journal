# Phase 2 Signal-Skip Model `v2` (Corrected VIX Inputs) — Pre-Registration (2026-11-26)

- **Job:** J114
- **Date:** 2026-11-26
- **Branch:** `hydrogen/J114-phase2-v2`
- **Family:** `phase2_skip_v2_20261126` (ONE `EXPLORE` ledger look via `scripts/msm/log_look.mjs`, `tests = 9`)
- **Register:** row `195` (renumbered at merge: J115 also took 194) (`docs/IMPROVEMENT_REGISTER_20261104.md`)
- **Claim:** `phase2_skip_v2_20261126` (`scripts/record_claim.mjs`)
- **Supersedes / Compares To:** Legacy Phase 2 model (`docs/SIGNAL_SKIP_ML_PREREG_20261125.md`, J88, look `#548`), which remains untouched as a running shadow record (`scripts/fire_sim/signal_skip_ml.py`, `scratch/fire_sim/signal_skip_oos_rows.parquet`, `scratch/onoff_journal/signal_skip_tags.jsonl`).
- **Scope:** Strictly **SHADOW-ONLY** (`p2_gbm_v2`). Zero live order-path changes, zero edits to legacy running files, and `implemented: false` kept in `scripts/fire_sim/tournament_queue.json` until Claude's audit.

---

## 1. Motivation & Exact Scope of Change (`hr-040`)

In J111 (`docs/SHADOW_TOURNAMENT_PREREG_20261125.md` Amendment 5), the legacy IV feature builder in `scripts/fire_sim/engine_b_ml.py` was found to read `iv_daily_history` strictly before `dec_t.date()`, which is one trading day stale for Tuesday–Friday Globex fires (whose `dec_t` is `17:55 ET` on the prior calendar day, after the `16:15 ET` CBOE close is already known) and used an interrupted 60-day `<=` percentile. J111 added versioned `_v2` macro features (`trade_date < eff_session_date`, uninterrupted `close > 0`, strict-less 60-day percentile matching `odteOrbOrders.computeDayFlag` and `tournament.vix1d_high_latest_by_session`) and blocked `phase2_signal_skip_gbm` (`BLOCKED_REFIT_V2`, Amendment 6) until a `v2` refit is completed alongside the running legacy record.

### What Changes
**ONLY** the 4 VIX columns in `PREOPEN_FEATURE_COLS` are swapped to their J111 `_v2` versions from `engine_b_ml.build_macro_features_for_session(eff_session_date, sess, sources)`:
- `vix_level` -> `vix_level_v2`
- `vix_z20` -> `vix_z20_v2`
- `vix_chg_1d` -> `vix_chg_1d_v2`
- `vix1d_vix_pct60` -> `vix1d_vix_pct60_v2`

### What Stays Strictly Identical
- **Observation pool & window:** `prepare_clean_fires(window_end='2026-11-24')` (`2026-07-09..2026-11-24`), keyed by `active_setups.id`, blind streams masked, sealed window `2025-05-17..2026-06-14` never read, backfill `< 2026-06-15` excluded from training/OOS.
- **Walk-forward folds & OOS window:** `WARMUP_SESSIONS = 40`, weekly expanding-window retrain every Monday (`exit_abs < decision_time_for_session(wk_start, 'GLX')`), OOS window `2026-09-03..2026-11-24` (`H1 <= 2026-10-10`, `H2 >= 2026-10-13`).
- **All non-VIX features:** Identical Group A–E intraday features, identical remaining 10 Group F pre-open features, identical Group G metadata and family one-hots, identical Group H 500V depth ratio features (`build_fire_feature_table` from `signal_skip_ml.py` reused directly).
- **Model classes, hyperparameters, seeds, thresholds:** Identical `make_p2_logistic(cv=DayBlockedTimeSeriesSplit(3))`, `make_p2_gbm()` (`HistGradientBoostingClassifier(max_depth=2, min_samples_leaf=50, l2_regularization=15.0, learning_rate=0.03, max_iter=80, random_state=42)`), `make_p2_gbm_dollars()`, `within_unit_quantile_thresholds(..., q=0.85, min_rows=30)`, `compute_edol_scores(..., eb_prior=20.0)`, `q=0.90` sensitivity, and all 9 counted arms (`tests = 9`).

---

## 2. Protocol & Success Criterion

1. **Legacy Parity Check:** Re-run legacy `scripts/fire_sim/signal_skip_ml.py` unchanged inside the isolated worktree and verify exact parity against `reports/signal_skip_ml_explore_2026-11-25.json` (and report any gap). Main repo legacy files (`signal_skip_oos_rows.parquet`, `signal_skip_tags.jsonl`, `signal_skip_ml.py`) remain hash-identical before and after.
2. **Versioned `v2` Pipeline (`scripts/fire_sim/signal_skip_ml_v2.py`):** Run the exact same walk-forward pipeline with ONLY the 4 VIX columns swapped to `_v2`. Write `scratch/fire_sim/signal_skip_oos_rows_v2.parquet`, `reports/phase2_skip_v2_explore_2026-11-26.json`, and nightly-shadow-compatible tags to `scratch/onoff_journal/signal_skip_tags_v2.jsonl`.
3. **Side-by-Side Comparison (Same OOS Window `2026-09-03..2026-11-24`):**
   Report **both ways**:
   - **Unified Pool:** Skip-set overlap (Jaccard, disagreed fires, session breakdown), `$` effect vs `ALWAYS_ON` and `OFF_FOR_DAY` (`+RULE`), `H1`/`H2`, `RTH`/`GLX`, chronological thirds, day-blocked bootstrap CI95, day-level and within-unit-day placebo percentiles.
   - **Tournament `B0` Book (`tournament.simulate_book`):** Replay comparison of `B0` (`DEFAULT_CHAMPION_SPEC`) vs `B0 + p2_gbm` (legacy) vs `B0 + p2_gbm_v2` on the exact same candidate pool (`2026-07-09..2026-11-24`), reporting disagreed fires, `$ delta vs B0`, `CI80`, `jackknife_delta`, `max_trailing_dd`, `prop_score`, `RTH`/`GLX`, and chronological thirds.
   - **VIX Feature Importances:** Legacy vs `v2` logistic coefficients and GBM permutation importances across the 4 VIX terms.
4. **Success Rule:** `p2_gbm_v2` is **no worse than legacy `p2_gbm`** on the same OOS window (non-inferior on both unified-pool delta vs `ALWAYS_ON` / `+RULE` and `B0` book paired delta vs `B0` within day-block uncertainty), passes the `hr-040` feature invariant (`0` mismatches vs `engine_b_ml` `v2` / `odteOrbOrders.computeDayFlag` alignment), passes lookahead poison tests on the `v2` fold builder, and leaves legacy outputs byte-identical.
5. **Tournament Wiring (Shadow-Only, Not Enabled):** Add `tournament.load_p2_skip_set(version='v2')` and `model: 'p2_gbm_v2'` support in `scripts/fire_sim/tournament.py` and `scripts/fire_sim/tournament_queue.json`, keeping `implemented: false` until Claude's audit.
