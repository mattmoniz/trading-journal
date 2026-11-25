# Environment "All-Clear" Check & Probation Re-Entry — Pre-Registration (2026-11-25)

- **Job:** J96 (includes Probation Re-Entry Amendment)
- **Family:** `env_allclear_20261125`
- **Kind:** `EXPLORE` (out-of-sample walk-forward within explore windows; sealed `2025-05-17..2026-06-14` untouched; blind `SIM_FORWARD_TEST`, `H60`, `U1`, `ODTE_ORB` rows masked)
- **Register:** Row 184 (`docs/IMPROVEMENT_REGISTER_20261104.md`)
- **Base Comparator (`E0`):** J95 winner `S2_RATE_SCALED_WF` (`scripts/fire_sim/adaptive_switch.py`).

---

## 1. Datasets, Units, and Train / Test Splits (Identical to J95, Frozen)

**Candidate Pool Rule:** All arms (`S0`, `S1`, `E0`–`E4`) judge the **exact same candidate fire set** within each dataset.

### Dataset (a): AMT 500-Volume-Bar Tell (2-Year Explore)
- **Source:** `scripts/amt_vbars/trades_V1_explore.csv` (`2023-04-04..2025-05-16`, 1,760 RTH trades, 488 active dates, 1 MNQ, $2/pt, $2 RT commission).
- **Units:** `AMT_TELL|LONG|RTH` (`dir == 1`, 897 trades), `AMT_TELL|SHORT|RTH` (`dir == -1`, 863 trades).
- **Exact Timestamps:** Signal bar end `fired_ts = (date - 1d 18:00) + S['end'][sig]` and `exit_abs = (date - 1d 18:00) + S['end'][xj]` from `scratch/volbars500_full_20261028/{date}.bars.tsv` (verified 1,760/1,760 non-missing, all between `10:00:01` and `14:29:43` ET).
- **Train / Test Split:** First 40% of active dates (`195` dates: `2023-04-04..2024-01-25`, 611 trades) for parameter grid selection; remaining 60% (`293` dates: `2024-01-26..2025-05-16`, 1,149 trades) for out-of-sample testing (`H1_test` / `H2_test` split at midpoint).

### Dataset (b): Unified Account Pool (`fire_sim`, Recent Explore)
- **Source:** `scripts/fire_sim/engine_b_ml.py` `prepare_all_fires(window_end='2026-11-24')` (`2026-07-09..2026-11-24`, 9,462 clean simulable fires, 99 effective sessions, 59 `unit_dir` units, `dollars_LIVE` 1 MNQ with $2 RT commission; `cv-051` excluded; blind `SIM_FORWARD_TEST` and `ODTE_ORB` rows masked).
- **Train / Test Split:** Train `eff_session_date <= '2026-09-30'` (3,998 fires); Test `eff_session_date >= '2026-10-01'` (5,464 fires, 39 sessions; `H1_test` = `2026-10-01..2026-10-27`, `H2_test` = `2026-10-28..2026-11-24`).
- **Secondary Stacked Check:** On Dataset (b) Test, also report each arm stacked with `off-for-the-day` (`BASE_PLUS_RO1`) for live Sim1 (`J89`) comparability.

---

## 2. Causal ALL-CLEAR Environment Model (Pre-Decision, Sigma-Scaled, Zero Directional ROC/Momentum)

Reuses feature builders from `scripts/fire_sim/engine_b_ml.py` (`load_macro_sources`, `build_macro_features_for_session`) and `scripts/fire_sim/signal_skip_ml.py` (`_prepare_bar_arrays`, `load_all_sources`).

### Available Pre-Decision Environment Features (Available on BOTH Datasets)
All continuous features are causally standardized against rolling prior history (`trailing 60 prior sessions < d`, `min_periods=10`, clipped to `[-4, 4]`, zero static thresholds, zero signed ROC/momentum):
1. **VIX1D / VIX day flag (`row 163`):** `vix1d_vix_z60` and `vix1d_high_flag` (`vix1d_vix_pct60 >= 2/3`), strictly `trade_date < decision_date` from `iv_daily_history`.
2. **Prior-session range / ADR20 (`prev_rth_range_z60`):** `prev_rth_range / adr20` standardized vs trailing 60 prior RTH days (`< d`).
3. **Overnight range sigma (`overnight_range_z60`):**
   - For RTH: `glx_range_adr20` (`18:00..min(09:29, floor(fired_ts)-1m)`) standardized vs trailing 60 prior overnight sessions (`< d`).
   - For GLX: current Globex range so far (`18:00..floor(fired_ts)-1m`) standardized vs trailing 60 prior GLX sessions at the same 15-min TOD bucket.
4. **Opening type / open vs value area (unsigned, non-directional):**
   - `open_abs_va_dist_z60`: `|sess_open - prev_poc| / max(prev_vah - prev_val, 1.0)` z-scored vs trailing 60 prior sessions (`developing_value_log`, `trade_date < eff_session_date`).
   - `open_outside_va`: binary flag `sess_open > prev_vah` or `sess_open < prev_val`.
   - `or_exp_z60`: unsigned opening range / drive magnitude up to `min(10:00, floor(fired_ts)-1m)` (for RTH; or first-30m range for GLX) divided by trailing-60d same-minute median and z-scored.
5. **Realized-vol sigma (`rv_15m_sigma`, `range_exp_15m_z`):**
   - Strictly `ts <= floor(fired_ts) - 1 min`: 15-min 1-bar return realized volatility and 15-min H-L range standardized against trailing 60 sessions at the **exact same `(sess, 15-min tod_bucket)`**.
6. **Time-of-day bucket (`tod_bucket`, 15-min, RTH / GLX separate):**
   - `(hm // 15) * 15` evaluated at `fired_ts`, kept strictly separate across `RTH` and `GLX`.

### Causal Hierarchical Empirical-Bayes Estimator
Updated at each session boundary `dec_t(d, sess)` using ONLY closed trades `exit_abs < dec_t` (winsorized at causal `[P01, P99]` of prior trades, demeaned per `unit_dir`):
1. **Group prior slope $\beta_{\text{grp}}$:** Ridge regression ($\lambda_{\text{grp}} = 100$) within `(style_group, sess)` (where `style_group` is `FADE` vs `CONT` for `unified_pool`, and `AMT_TELL` for `amt_tell`). Fallback `0` when `< 30` closed trades.
2. **Unit shrunk slope $\beta_u$:** Ridge shrinkage toward $\beta_{\text{grp}}$: $(Z_u^T Z_u + \lambda_u I)(\beta_u - \beta_{\text{grp}}) = Z_u^T (r_u - Z_u \beta_{\text{grp}})$ with $\lambda_u = 50$.
3. **EB shrunk 15-min TOD effect $\delta_{u, b}$:** Group bucket mean shrunk toward 0 ($m_{\text{grp}} = 30$), then unit bucket mean shrunk toward group bucket mean ($m_u = 20$).
4. **Unit causal environment score & rank:**
   - $\text{env\_score}_u(i) = \beta_u^T z_i + \delta_{u, \text{tod}(i)}$.
   - $\text{env\_pct}_u(i) \in [0, 1]$: causal percentile rank of $\text{env\_score}_u(i)$ against unit $u$'s prior fires (`< d`, fallback to `(style_group, sess)` prior fires when $N_{\text{prior}, u} < 15$) scored under current $\beta_u, \delta_u$.

---

## 3. Arms (Frozen Before Results)

- **`S0_ALWAYS_ON`**, **`S1_W5_C5_U7`**: Reference baselines.
- **`E0_J95_WINNER`**: Exact J95 `S2_RATE_SCALED_WF` (`k_scale, cap_at_s1` selected weekly walk-forward on `S2_GRID`). `E1`, `E2`, `E4` inherit `E0`'s exact causal `(k_scale, cap_at_s1)` schedule.
- **`E1_EARNED_AND_ALLCLEAR`**: Starts `ON`, benches identically to `E0`. Once `BENCHED`, waits until `E0` says `EARNED` **AND** fire `i` passes `ALL-CLEAR` (`env_pct_u(i) >= q_clear`). Once `ALL-CLEAR` passes, flips `ON` until `E0` benches it again.
  - Grid (4 points): `q_clear in [0.33, 0.50, 0.60, 0.67]`.
- **`E2_ALLCLEAR_MODULATES_EARNED`**: `ALL-CLEAR` shortens `EARNED` in good environments (`env_pct_u >= q_clear`: `w_up_eff = max(3, w_up - delta_w)`, `c_min_eff = max(2, c_min - delta_w)`, `active_req = 2`) and lengthens `EARNED` in bad environments (`env_pct_u <= 1 - q_clear`: `w_up_eff = w_up + delta_w`, `c_min_eff = c_min + delta_w`, `active_req = 4`).
  - Grid (6 points): `q_clear in [0.50, 0.60, 0.67] x delta_w in [2, 3]`.
- **`E3_ALLCLEAR_STANDALONE`**: Standalone gate on always-on: take fire `i` iff `env_pct_u(i) >= q_clear`.
  - Grid (4 points): `q_clear in [0.33, 0.50, 0.60, 0.67]`.
- **`E4_PROBATION_REENTRY` (Amendment)**: Starts `ON`, benches identically to `E0`. Once `E0` says `EARNED`, transitions to **`PROBATION`**:
  - In `PROBATION`, fires are taken ONLY in the unit's top environment band (`env_pct_u(i) >= q_prob`).
  - Closed probation trades (`exit_abs < fired_ts_i`) update probation count `m_prob`, running result `sum_prob`, and consecutive probation loss streak `streak_prob`.
  - Promotes `PROBATION -> ON` when `m_prob >= k_prob` AND `sum_prob >= 0.0`.
  - Fails `PROBATION -> BENCHED` immediately when `streak_prob >= 2` (or if `E0` re-benches on counterfactual closed history), resetting cooldown from that bench event.
  - Grid (6 points): `k_prob in [2, 3, 5] x q_prob in [0.50, 0.67]`.

### Parameter Selection (Exact J95 Rule, Zero Test Tuning)
- Objective: `score = net_usd - 0.5 * daily_max_dd` subject to `on_frac >= 0.25`.
- Evaluate both Train-Frozen (`*_TR`) and Expanding Weekly Walk-Forward (`*_WF`).

---

## 4. Judging & Verdict Criteria

Evaluated on OOS Test identically to J95: `trades_taken`, `on_frac`, `net $`, `$/trade`, `trade_max_dd`, `daily_max_dd`, `H1_test`, `H2_test`, day-block bootstrap CI90 (`2,000` draws) vs `S0` and vs `E0`, unit-ON-fraction-matched random placebo (`1,000` draws), top-5-days share, per-unit breakdown, and flip counts. Plus `E4` probation diagnostics (`n_reentries`, `n_survived`, `n_failed`, `$ saved vs E0 on failed re-entries`, `$ missed on good ones`).
- **WORKS:** Beats `E0` (and `S0`, or >=80% positive `S0` with >=25% DD cut) on OOS Test, achieves >=90th percentile vs ON-fraction-matched random placebo, positive delta vs `E0` in both `H1_test` and `H2_test`, and CI90 lower bound > 0 vs `E0`.
- **DOESN'T WORK (with enough data):** Fails to beat `E0` across datasets, falls below 90th placebo percentile, or splits halves negatively.
- **CAN'T TELL YET:** Directional improvement over `E0` / `S0` or in one dataset/half, but CI90 vs `E0` straddles 0 or placebo < 90th percentile.
