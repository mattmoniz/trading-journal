# Strategy & Regime Research Principles (Future-Run Checklist)

**Purpose:** Timeless methodology and verification principles for future backtests, feature audits, and weekly regime checks. Keep tests strictly causal, unbundled, and validated across independent time horizons.

---

## 1. Core Causal & Anti-Leakage Principles

1. **Strict Timestamp Causality (Zero Sub-Day Lookahead):**
   - A rule evaluated at entry timestamp $t$ may **only** read price bars, opening/session ranges, indicator pivots, and statistics whose formation window is **already closed before or at $t$**.
   - Never apply an end-of-window feature (e.g., `OR15`, `IB30`, daily close, full-session range, or `day_type`) retroactively to fires that occurred earlier in the same session.
   - Multi-bar pivot / swing indicators (e.g., Swing Length $L$) confirm **only after bar $p + L$ closes** (usable starting at bar $p + L + 1$).
2. **Causal Quantiles Only (Zero Static Thresholds):**
   - Never hardcode fixed point, dollar, or raw volatility cutoffs. Normalize ranges/distances by causal volatility (`ADR20`, rolling `1m ATR`, etc.) and compute percentile/median cutoffs strictly from trailing completed observations (e.g., rolling `60d`–`250d` windows for session regime features; trailing `500` completed fires for trade-level features).
   - Reset indicators and skip dates inside NQ futures roll weeks (`buildRollWeekDateSet`).
3. **Conservative Execution Mechanics:**
   - Begin trade simulation on bar `k = fireIdx + 1` (never enter inside the signal bar).
   - Apply gap-aware stop fills (`min(stop, open)` for longs / `max(stop, open)` for shorts), commission, and realistic slippage when re-simulating stops/targets/trailing exits.
   - Enforce **non-overlapping** positions (`1` active trade at a time per `(setup_type, session)`) under the exact exit timeline being evaluated (`BASE`, `TRAIL`, or `RUNNER`).

---

## 2. Anti-Bias & Decomposition Principles

4. **Never Hide Behind Bundled Cohorts:**
   - Partition and test at the individual `(setup_type, session)` level (`RTH` vs `Globex` kept strictly separate).
   - If grouping setups into a family/cohort, verify **every member individually**; never let strong winners mask negative expectancy in a sibling setup.
5. **Always Separate `ACTIVE/SHADOW` (`Real-Only`) From Historical `BACKFILL`:**
   - Historical backfill and live/shadow generation can differ in firing cadence, timestamps, or target/stop geometry.
   - A candidate edge must be evaluated **separately** in `ACTIVE+SHADOW` (`Real-Only`) and across the full 3-year span (`BACKFILL + ACTIVE + SHADOW`). Reject any rule that thrives only in `BACKFILL` while losing in real forward data, and clearly distinguish setups that **lack backfill** from setups that **failed historically**.
6. **Guard Against Multiple-Testing Luck:**
   - When scanning hundreds of setup-condition combinations, treat isolated borderline passes as exploratory hypotheses until they clear out-of-sample / dual-horizon checks and bootstrap confidence intervals.

---

## 3. Mandatory Statistical Rigor Scorecard

Every reported candidate edge must be checked and annotated against **all five** criteria:

1. **Chronological Thirds Consistency (`3/3`):** Positive EV across all 3 equal chronological thirds of Full History (`Y1 / Y2 / Y3` or `T1 / T2 / T3`) **and** all 3 thirds of `Real-Only` (`R1 / R2 / R3`) — or explicitly flagged if partial (`2/3` / `1/3` / no backfill).
2. **Sample Thickness (`N >= 20`, `Days >= 10`):** Flag any candidate with `< 20` total trades, `< 10` distinct trading days, or **any single third with `minN < 20`**.
3. **Tail / Outlier Independence (`Top5%`):** Measure what % of cumulative net profit comes from the top 5% of winning trades (`< 80%` preferred; explicitly flag `> 100%` as tail-driven rather than broad edge).
4. **Day-Blocked Bootstrap Confidence Interval (`1,000` Resamples):** Resample **whole trading days** (preserving intra-day correlation) and check 90% CI lower bound (`ci90_lo > 0`) and `P(mean > 0) >= 0.90`.
5. **Dual-Horizon Robustness (Weekly Re-Check):** Re-run the clean pipeline periodically across **Trailing 13 Weeks (~60d), `Real-Only`, and Full Multi-Year** windows to catch regime drift or edge decay early.

---

## 4. Standard How-It-Was-Run Pipeline

1. **Data Extraction (Read-Only):** Pull clean `active_setups` (`MTM_CLAUSE_V2` + all 5 stale/bad-bar flags `IS NOT TRUE` + valid `stop_level`/`t1_level`/`actual_pnl`) and 1-minute NQ bars (`price_bars_primary`); or raw `500V` bar files (`*.bars.tsv`) aggregated causally within session boundaries for volume-bar strategies.
2. **Feature Construction (Causal Pass):** Compute trailing daily regime quantiles (`PrevDay`, `ADR20`, `ON_Range/ADR20`, `OR5/ADR20`, `OR15/ADR20`, `IB30/ADR20`, early `1m ATR` ratios) strictly prior to each day/window, and bar-by-bar indicators (`ATR(14)`, zero-lookahead swing lines, break direction, opposing wall distance).
3. **Simulation & Matrix Output:** Simulate non-overlapping exits (`BASE`, `TRAIL`, `RUNNER`), score every `(setup_type, session, causal_condition)` row independently, compute thirds (`Y` + `R`), `Top5%`, and day-blocked 90% CI, and emit both a machine-readable CSV (`reports/`) and summary report without touching production code.
