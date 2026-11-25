# Adaptive Per-Trade On/Off Switch — Pre-Registration (2026-11-25)

- **Job:** J95
- **Family:** `adaptive_switch_20261125`
- **Kind:** `EXPLORE` (out-of-sample walk-forward within explore windows; sealed `2025-05-17..2026-06-14` untouched; blind `SIM_FORWARD_TEST` / `ODTE_ORB` rows masked)
- **Register:** Row 183 (`docs/IMPROVEMENT_REGISTER_20261104.md`)
- **Motivation:** J94 (`tell_switch_2yr_20261125`, look 549, row 182) showed that `W5/C5/U7` (`S1`) starves low-frequency setups (`AMT_TELL` ~2.2 trades/day/direction) because unbenching requires `>= 20` fires in 7 active days + `ci80_lb > 0` + both sub-halves positive. Once benched in 2023, `AMT_TELL` sat out almost all of 2024–2025 and lost `-$4,593.50` vs always-on.

---

## 1. Datasets, Units, and Train / Test Splits (Frozen Before Results)

**Candidate Pool Rule:** All models (`S0`–`S5`) judge the **exact same candidate fire set** within each dataset.

**Unit Definition:** `unit_dir = switching_family|DIR|SESS` (matching `scripts/fire_sim/unified_account.py`).

### Dataset (a): AMT 500-Volume-Bar Tell (2-Year Explore)
- **Source:** `scripts/amt_vbars/trades_V1_explore.csv` (`2023-04-04..2025-05-16`, 1,760 RTH trades, 488 active dates, 1 MNQ, $2/pt, $2 RT commission).
- **Units:** `AMT_TELL|LONG|RTH` (`dir == 1`, 897 trades), `AMT_TELL|SHORT|RTH` (`dir == -1`, 863 trades).
- **Causality:** Within each day, `fired_ts = date + 10:00 + ei seconds`, `exit_abs = date + 10:00 + xj seconds`, so trade $j$ updates state strictly before trade $i$ iff `exit_abs_j < fired_ts_i` (`xj_j < ei_i` intraday, or `date_j < date_i`). For day-switch arms (`S1`, `S2`), only prior active days with `exit_abs < 09:25 ET` on day `d` enter.
- **Train / Test Split:** First 40% of active dates (`195` dates: `2023-04-04..2024-01-25`, 611 trades) for parameter grid selection; remaining 60% of active dates (`293` dates: `2024-01-26..2025-05-16`, 1,149 trades) for out-of-sample testing. Test halves `H1_test` / `H2_test` split the 293 test dates at the midpoint.

### Dataset (b): Unified Account Pool (`fire_sim`, Recent Explore)
- **Source:** `scripts/fire_sim/engine_b_ml.py` `prepare_all_fires(window_end='2026-11-24')` (`2026-07-09..2026-11-24`, 9,462 clean simulable fires, 99 effective sessions, 59 `unit_dir` units, `dollars_LIVE` 1 MNQ with $2 RT commission; `cv-051` excluded; blind `SIM_FORWARD_TEST` and `ODTE_ORB` rows masked).
- **Causality:** Per-trade arms update only from closed fires with `exit_abs < fired_ts` (where `exit_abs` is `sd - 6h + t_exit_LIVE` for filled fires, or `fired_ts` when unfilled). Day-switch arms (`S1`, `S2`) update only from prior active days with `exit_abs < decision_time(d, sess)` (`09:25 ET` RTH, `17:55 ET` prior day GLX).
- **Train / Test Split:** Train `eff_session_date <= '2026-09-30'` (3,998 fires); Test `eff_session_date >= '2026-10-01'` (5,464 fires, 39 sessions). Test halves: `H1_test` = `2026-10-01..2026-10-27` (19 sessions), `H2_test` = `2026-10-28..2026-11-24` (20 sessions).
- **Secondary Stacked Check:** On Dataset (b) Test, also report each switch arm stacked with `off-for-the-day` (`BASE_PLUS_RO1` from `unified_account.py`) for direct comparison with live Sim1 (`J89`).

---

## 2. Arms (Fixed Before Results)

All switching arms observe counterfactual closed outcomes (`SHADOW` resolutions) when `OFF`/`BENCHED` so recovery is never starved.

1. **`S0` (Always On):** Every fire in the candidate set is taken.
2. **`S1` (Current `W5/C5/U7` Day Switch):** Exact `scripts/fire_sim/switch_day_replay.py` `simulate_day_switch(w_down=5, c_min=5, w_up=7)` per `unit_dir`.
3. **`S2` (Rate-Scaled Day Switch — Quick Fix):** Same day-level hysteresis logic as `S1`, except the `15` (bench) and `20` (unbench) fire-count floors are replaced per unit and day by causal rate-scaled floors from the unit's trailing 60 prior active days:
   - `med_down` = median rolling `W_down`-day fire count over prior 60 active days (fallback `W_down * median_fires_per_day`), `floor_down = max(W_down, round(k_scale * med_down))` (optionally capped at `15` if `cap=True`).
   - `med_up` = median rolling `W_up`-day fire count over prior 60 active days (fallback `W_up * median_fires_per_day`), `floor_up = max(W_up, round(k_scale * med_up))` (optionally capped at `20` if `cap=True`).
   - Grid (6 points): `k_scale in [0.50, 0.75, 1.00]` x `cap in [False, True]`.
4. **`S3` (Bayes-Hysteresis, Per-Trade Posterior):**
   - At decision time `t = fired_ts` for candidate trade `i` of unit `u`, build the causal empirical-Bayes prior from all closed trades `< t` across all units in the dataset:
     - Unweighted unit long-run stats `(N_v, mean_v, var_v)` and pooled variance `s2_pool`.
     - DerSimonian-Laird between-unit variance `tau2` and grand pool mean `mu_pool` (shrunk via `_eb_shrink` toward `mu_pool` to obtain unit `u`'s causal prior mean `mu0_u`, and stabilized spread `s2_u0 = (N_u * var_u + 10 * s2_pool) / (N_u + 10)`). If total pool closed trades `< 10`, fallback `mu0_u = 0.0`.
   - Exponential forgetting over unit `u`'s closed trades `(y_1, ..., y_m)` ordered by `exit_abs < t`, with half-life `h` in **trades** (`lambda = 2^(-1/h)`):
     - `W_m = sum_{k=1..m} lambda^(m-k)`, `ybar_ew = sum(lambda^(m-k) * y_k) / W_m`.
     - Stabilized posterior variance with prior strength `n_0` pseudo-trades:
       `s2_post = (n_0 * s2_u0 + sum(lambda^(m-k) * (y_k - ybar_ew)^2)) / (n_0 + W_m)`
     - Posterior mean and scale:
       `mu_post = (n_0 * mu0_u + W_m * ybar_ew) / (n_0 + W_m)`
       `se_post = sqrt(s2_post / (n_0 + W_m))`
     - Student-$t$ tail probability with `df = n_0 + W_m`:
       `p_pos = P(mu_u > 0) = 1 - t_cdf(-mu_post / se_post, df=n_0 + W_m)`.
   - Sequential per-unit state starts `ON`. After updating `p_pos` at decision time `t` from all trades closed `< t`, state flips `ON` if `p_pos >= p_on`, flips `OFF` if `p_pos <= p_off`, else holds previous state (`p_on > p_off`).
   - Grid (48 points): `half_life in [10, 20, 40, 80]` x `(p_on, p_off) in [(0.55, 0.45), (0.60, 0.40), (0.65, 0.35), (0.60, 0.45)]` x `prior_n0 in [5, 15, 30]`.
5. **`S4` (Thompson Sampling, Sim1-Style):**
   - Uses the exact same causal per-trade posterior `p_pos` as `S3`.
   - Each fire `i` is taken independently with probability `p_pos` (Bernoulli draw).
   - Grid (12 points): `half_life in [10, 20, 40, 80]` x `prior_n0 in [5, 15, 30]`. Parameter selection uses the 20-seed mean score (`seeds 0..19`); test evaluation reports **200 seeds** (`20261125..20261125+199`: mean, median, std, P10, P90).
6. **`S5` (Two-Sided Standardized CUSUM):**
   - Uses unit `u`'s causal stabilized spread `sigma_u = sqrt(s2_u0)` (zero static `$` thresholds, `hr-003`).
   - On each newly closed trade `y_k` (`exit_abs < t`), `z_k = y_k / sigma_u`:
     - While `ON`: `C_neg = max(0, C_neg - z_k - k_ref)`; if `C_neg >= h_cusum`, flip `OFF` and reset `C_pos = 0`.
     - While `OFF`: `C_pos = max(0, C_pos + z_k - k_ref)`; if `C_pos >= h_cusum`, flip `ON` and reset `C_neg = 0`.
   - Grid (6 points): `k_ref in [0.05, 0.10]` x `h_cusum in [2.0, 3.0, 4.0]`.

---

## 3. Parameter Selection Rules (`hr-044` / `hr-045`, Zero Test Tuning)

To prevent degenerate "always-off" grid winners on negative train periods (such as 2023 AMT tell), grid selection maximizes risk-adjusted net P&L subject to a 25% minimum participation floor:
- **Objective:** `score = net_usd - 0.5 * daily_max_dd` subject to `trades_taken >= 0.25 * N_total` (tie-broken by higher `net_usd`, then higher `trades_taken`; if no point satisfies the 25% floor, take highest `trades_taken`).
- **Two OOS evaluation modes (both strictly causal):**
  1. **Train-Frozen (`*_TR`):** Pick the single winning grid tuple on the Train split (`<= 2024-01-25` or `<= 2026-09-30`), freeze it, and evaluate on Test.
  2. **Expanding Weekly Walk-Forward (`*_WF`):** At the start of each ISO week `w` in Test, evaluate the full grid on all closed history `< week_start(w)` using the exact same objective, and apply that week's selected tuple to fires in week `w` (state/posterior evolves continuously from dataset start).
- **Full Grid Reporting:** Every grid point's train performance is exported in full to the JSON report and summarized in the report.

---

## 4. Judging Criteria & 3-Bucket Verdict

On the OOS Test window of each dataset, report per arm:
- `trades_taken`, `on_frac`, `net $`, `$/trade`, `trade_max_dd`, `daily_max_dd`, `H1_test` & `H2_test`
- Day-block bootstrap 90% CI (`2,000` draws, clustered by `eff_session_date`, seed `20261125`) of `arm - S0` and `arm - S1`
- Random-switch placebo (`1,000` draws, seed `20261125`) matching the **exact ON-fraction (fire count) per unit**: report percentile of `arm` net $
- Top-5 days' share of `arm` net $ and `arm - S0` diff
- Per-unit breakdown including **flip counts** (`ON<->OFF` transitions per unit)

**Verdict Buckets:**
- **WORKS:** On OOS Test, an adaptive arm beats both `S0` and `S1` (or preserves `>= 80%` of positive `S0` net with `>= 25%` daily max DD reduction while beating `S1`), achieves `>= 90th` percentile vs ON-fraction-matched random placebo, has positive delta vs `S1` (and non-negative or DD-justified vs `S0`) in both `H1_test` and `H2_test`, and shows CI90 lower bound > 0 vs `S1` (and vs `S0` on net or DD-adjusted basis) across the primary pool (Dataset b) without starving Dataset (a).
- **DOESN'T WORK (with enough data):** Powered OOS Test across datasets fails to beat `S0` (and fails to beat `S1` on Dataset b), falls below the 90th placebo percentile, or fails half-split consistency.
- **CAN'T TELL YET:** Beats `S1` (e.g., cures low-frequency starvation on AMT tell) or shows directional edge in one half/dataset, but trails `S0` / fails placebo / CI90 straddles 0.
