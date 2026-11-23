# Pre-registration: Model R Forward-Volatility Sizing Variants (`H1_MAX` & `IV_RIDGE_MAX`) vs EWMA Baseline (2026-11-23)

Status: **DESIGN + PREREGISTRATION (SHADOW ONLY; J40)** — written BEFORE any `2026-07-09..2026-11-20` exploratory outcome read or `>= 2026-11-24` forward sizing comparison. User go `2026-11-23` ("Yep") to a shadow-only Model R variant.
Spec reference: `docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md` §5 (`Model R`, lines `73–92`), §9 (`Amendment A1`, lines `120–131`), §10 (`Amendment A2`, line `144`), §12 (`Amendment A4`, lines `154–158`); `docs/FORWARD_TEST_SIX_WEEK_CAP_AMENDMENT_20261123.md`.
Ledger registration (pre-outcome `EXPLORE` registration, `0` outcome reads): family `model_r_forecast_sizing_20261123`, `tests = 2`.
Build job: **J41 (Medium)** implements, runs the `2026-07-09..2026-11-20` exploratory replay, and wires the nightly `>= 2026-11-24` forward shadow tracker.

---

## 1. Correction of Prior Note & Verified Code Context

An earlier note described `model_r_shadow.py` as using only a 60-session trailing volatility estimate. Direct inspection of `scripts/fire_sim/model_r_shadow.py` shows that **`sigma_eff` is ALREADY reactive at the 1-minute EWMA timescale**:

1. **Per-contract holding-period VaR (`scripts/fire_sim/model_r_shadow.py#L173-L211`, `fit_var_hold`):**
   - Computes `norm_mae = sub['mae_pts_R'] / sub['sigma_at_fire']` across filled causal training fires (`session_date < d`), requiring `min_var_samples = 20` per `family` with fallback to `kind` (`model_r_shadow.py#L74,193-202`).
   - Sets:
     $$\text{VaR\_hold} = Q_{95}\!\left(\frac{\text{mae\_pts\_R}}{\sigma_{\text{at\_fire}}}\right) \times \sigma_{\text{eff}} \times \$2/\text{pt} + Q_{95}(\text{exit\_slip}) + \$2.00\text{ RT}$$
     using `fills.DOLLARS_PER_POINT` (`2.0`) and `fills.COMMISSION_RT` (`2.0`) (`model_r_shadow.py#L204-L210`).
2. **Current `sigma_eff` is causal 1-minute EWMA (`scripts/fire_sim/model_r_shadow.py#L109-L140,617-620,679-680`):**
   - `_load_ewma_span` (`#L109-L113`) loads `span = 30` from `scratch/msm/events/params.json`.
   - `build_ewma_sigma_lut` (`#L116-L124`) builds the continuous cross-session 1-minute log-return EWMA via `events.build_all` and `features_2g.compute_ewma_lut`.
   - `lookup_sigma_at_fire` (`#L127-L140`) enforces `cv-118` (`features_2g.cutoff_bar_sec(t_dec)` + `lookup_decayed_ewma`), reading strictly closed 1-minute bars `< fired_at`.
   - At line `#L679-L680`, `sigma_eff = sigma` (`T-IV1` / `sigma_IV_floor` is currently off per `MODEL_SPEC_V3` §6).
3. **Where the 60-session trailing window actually lives (`scripts/fire_sim/model_r_shadow.py#L75,143-L161`):**
   - Only `compute_kill_buffer_per_contract` uses `KILL_BUFFER_SESSIONS = 60` (`Q95((h - l) * $2/pt)` over the last 60 non-sealed sessions `< cutoff_date`) for the intraday equity-kill trigger (`_check_breach_and_kill`, `#L454-L473`), NOT `sigma_eff`.
4. **Account state machine & sizing (`scripts/fire_sim/model_r_shadow.py#L63-L75,274-524`):**
   - `size_fire` (`#L274-L383`): `f_risk = clip(0.25 * shrunk_mean * VaR_hold / trade_sd^2, 0, c_max)` with `C_MAX_DEFAULT = 0.10`, `KELLY_FRAC_DEFAULT = 0.25`, `K_CAP_DEFAULT = 1`; `k_kelly = floor(f_risk * cushion / VaR_hold)`, `k_budget = max(0, floor((c_max * cushion - open_var_sum) / VaR_hold))`, `K_shadow = min(k_kelly, k_budget)`, `K_taken = min(K_shadow, k_cap)`.
   - `EvaluationAccount` (`#L404-L523`): `+$3,000` target (`trail_stop_equity`), `-$2,000` intraday trailing drawdown (`trailing_drawdown`), floor stops trailing at `best_eod_equity = +$3,000` (`locked_floor = +$1,000`), intraday kill at `equity <= floor + kill_buffer_1ct * open_contracts`, `EVALUATION_HALT` when `cushion < VaR_hold`.

---

## 2. Hypothesis

Because a 30-minute EWMA (`sigma_ewma`) reacts only to realised 1-minute returns already printed, it can understate upcoming risk right before intraday volatility expansions (e.g., at the `09:30 ET` open or into predictable intraday/event volatility regimes).

Replacing `sigma_eff` with a **safety-first floor** $\sigma_{\text{eff}} = \max(\sigma_{\text{ewma}}, \sigma_{\text{forecast}})$ using a causal forward volatility forecast $\sigma_{\text{forecast}}$ available at or before the fire reduces synthetic-account breaches of the `-$2,000` EOD trailing floor and intraday-kill count while preserving `P(pass +$3,000 before -$2,000)` within a non-inferiority margin, relative to the `BASELINE_EWMA` rule on the exact same fires.

---

## 3. Candidate Arms (2 Candidate Arms vs Baseline, `m = 2`)

All three arms run on the **exact same clean fires** and share the exact same `q95_norm` (fitted on `train_df` with denominator `sigma_at_fire = sigma_ewma`), `q95_slip`, `shrunk_mean`, `trade_sd`, and `kill_buf_1ct`; **only `sigma_eff` at fire evaluation time differs across arms**.

### `ARM_0`: `BASELINE_EWMA` (Control)
- $\sigma_{\text{eff}} = \sigma_{\text{ewma}}$ everywhere (exact existing `scripts/fire_sim/model_r_shadow.py#L679-L680`).

### `ARM_1`: `H1_MAX` (Head 1 Move-Size Forecast Safety-First Floor)
- **What it is:** The causal 60-minute move-size forecast (`live_pred_y60 = log(range_60m / price)`, `forecast_range_pts = exp(live_pred_y60) * price`) produced by Head 1 (`RANDOM` population live learning policy: `scripts/msm/learning_policy.py#L45-L101`, `scripts/msm/live.py#L20-L53`, `scripts/msm/sidecar.py#L189-L200`).
- **Causal prediction store & timestamps (`cv-118`):**
  - **Live / Forward (`>= 2026-11-17`, and `>= 2026-11-24` nightly):** Logged minute-by-minute (`09:35..15:00 ET`) to `scratch/msm/live/<session_date>.jsonl` (`sidecar.py#L5,199`). For a fire at `t_dec`, read ONLY the entry with `dec_sec == m_fire = floor(t_dec / 60) * 60` (`dec_sec <= t_dec`; `day.inputs(m_fire)` uses strictly closed 1-min bars `mb.sec + 60 <= m_fire`). Reuse `scripts/fire_sim/forward_variants.py#L516-L550` (`load_head1_forecasts` extended to return `(forecast_range_pts, price)` or `live_pred_y60`).
  - **Exploratory History Replay (`2026-07-09..2026-11-16`, before live JSONL existed):** `scratch/msm/forward/predictions_r1.parquet` only stores `~40` sampled `CUSUM`/`RANDOM` events/day (`events_rth_live.parquet`), not every fire minute. Therefore, J41 causally scores Head 1 (`RANDOM` population) at each clean RTH fire minute `m_fire` in `56100..75600` using `scripts/msm/features.py#L38-L57` (`build`), `scripts/msm/features2.py#L167-L224` (`build_step2(ev=..., workers=2)`), and `scripts/msm/learning_policy.py#L45-L101` (`Policy.walk` + `Policy.predict`, strictly `date < d` models + carried `c_d`).
- **Coverage:** Clean RTH fires (`session == 'RTH'`) with `56100 <= m_fire <= 75600` (`09:35..15:00 ET`), `session_date` not in `eval_head1.exclusions(mn)` (`bad | unsafe | roll | thin`), and finite `forecast_range_pts > 0`, `price > 0`. In `2026-07-09..2026-11-20`, this covers `6,141 / 7,026` (`87.4%`) RTH fires and `6,141 / 9,140` (`67.2%`) total fires. Outside `09:35..15:00 ET` (early open `09:30..09:34`, late RTH `15:01..15:59`), on Globex, or on excluded/missing minutes, `ARM_1` falls back to $\sigma_{\text{ewma}}$.
- **Causal Unit Calibration (Explore `2023-04-06..2025-05-16`, `N = 5,010` RANDOM RTH events, `0` outcome/sealed/2026 data):**
  On `scratch/msm/head1/oof_RANDOM_y60.parquet` merged with `scratch/msm/events/events_rth.parquet`, `exp(pm) / (sigma * sqrt(60))` has **median `= 1.4333`** (`mean = 1.4698`, `IQR = [1.2625, 1.6418]`, `corr(log_est, log_sigma) = 0.8997`). Frozen conversion constant:
  $$\kappa_{H1} = 1.4333, \qquad \sigma_{\text{H1}}(t) = \frac{\text{forecast\_range\_pts}(m_{\text{fire}}) / \text{price}(m_{\text{fire}})}{\kappa_{H1}\sqrt{60}}$$
- **Blend rule (fixed safety-first floor):**
  $$\sigma_{\text{eff, H1}} = \max(\sigma_{\text{ewma}},\, \sigma_{\text{H1}})$$

### `ARM_2`: `IV_RIDGE_MAX` (Frozen 2023–2025 Pre-Open IV + Globex Ridge Forecast Safety-First Floor)
- **What it is:** The frozen `2023–2025` 16-feature `RobustScaler + Ridge(alpha=20.0)` pre-open RTH range model (`scratch/t_iv1_2026_validation.py#L232-L246`, fitted strictly on `2023-06-27..2025-05-16` Explore data; claims `nq_es_iv_explore_mining_20261123` / `t_iv1_oos_and_mm_vol_gate_20261123`), predicting `log(rth_range_pct)` before `09:30 ET` from strictly causal prior-close CBOE IV (`scripts/lib/iv_features.py#L112-L211`: `iv_exp_move_pct`, `iv_term_ratio`, `iv_term_ratio_pct_roll60`, `vrp_z`, plus `vxn_vix_spread`, `iv_slope_9d_30d`, `vvix_pct_roll60`), pre-open Globex NQ+ES features (`18:00..09:29 ET`: `glx_nq_range_ratio`, `glx_es_range_ratio`, `glx_nq_es_div_z`, `glx_nq_close_pos`, `glx_end_ewma_bp`, `glx_vol_ratio`, `glx_vs_iv_exp`), and trailing RTH baselines (`adr20_pct`, `prev_rth_range_ratio`).
- **Why this IV forecast instead of binary `T-IV1` (`VIX1D/VIX >= P75`):**
  1. Binary `T-IV1` is a 0/1 flag that requires an ad-hoc multiplier to convert to `sigma` units, and in `2026` (`reports/claude_handoff_iv_and_5setups_2026-11-23.md#L58-L66`) `ADR20 + 09:30 VX1` absorbed `T-IV1` incremental power (`p = 0.218`), so `sigma_IV_floor` stayed off.
  2. By contrast, the frozen `2023–2025` Ridge model directly outputs a continuous, level-calibrated pre-open range estimate (`2026 OOS Spearman = 0.552` vs `0.482` baseline), incorporates `VIX1D/VIX`, `VXN`, `VIX9D/VIX`, `VVIX`, `VRP_z`, and overnight Globex volatility, and covers **all RTH fires (`09:30..15:59 ET`)** including the `09:30..09:34` opening burst and `15:00..15:59` close missed by Head 1.
- **Causality:** Uses ONLY `iv_daily_history` with `trade_date < session_date` (excluding sealed `2025-05-17..2026-06-14`; using `trade_date >= '2026-06-15'` with `min_periods=20` up to 60-session rolling windows, and `iv_piv.ffill()` / holiday-safe `iv_features.py` alignment) and Globex bars strictly `< 09:30:00 ET`. Applied to RTH fires only; Globex fires (`18:00..09:29 ET`) and roll/missing-IV sessions fall back to $\sigma_{\text{ewma}}$.
- **Causal Unit Calibration (Explore OOF `2023-06-27..2025-05-16`, `N_days = 308`, `N_events = 3,080`, `0` outcome/sealed/2026 data):**
  Explore walk-forward Ridge OOF `exp(pred) / 100` divided by `(ewma_med * sqrt(390))` has **median `= 1.7800`** (`mean = 1.8169`, `IQR = [1.4408, 2.0909]`, `corr(log_est, log_ewma) = 0.7903`; at event level `P(sigma_IV_RIDGE > sigma_ewma) = 0.4711`). Frozen conversion constant:
  $$\kappa_{\text{IV}} = 1.7800, \qquad \sigma_{\text{IV\_RIDGE}}(d) = \frac{\exp(\hat{y}_{\text{ridge}}(d)) / 100}{\kappa_{\text{IV}}\sqrt{390}}$$
- **Blend rule (fixed safety-first floor):**
  $$\sigma_{\text{eff, IV}} = \max(\sigma_{\text{ewma}},\, \sigma_{\text{IV\_RIDGE}})$$

*(Why only 2 arms: testing `ARM_1` and `ARM_2` separately keeps `m = 2` Holm multiplicity clean and isolates intraday structure vs pre-open IV without over-parameterized blending. A combined `max(sigma_ewma, sigma_H1, sigma_IV_RIDGE)` is reserved as a follow-up only if one/both arms show promise.)*

---

## 4. Population, Blind Rules & Evaluation Windows

- **Clean fire population:** `leaderboard.load_clean_sim_data` (`scripts/fire_sim/leaderboard.py#L512-L580`): `is_cluster_primary == True`, `pass_real == True`, `create_lag_min <= 5` (or null), `valid_geometry == True`, `~is_cv051_flood`, `sim_exit_model IN SIMULABLE_MODELS`, and **blind `SIM_FORWARD_TEST` streams masked (`trade_date >= addedDate` excluded)**. Note: `model_r_shadow.py` currently uses `REALISTIC` MTM (`_simulate_fire_with_mtm`, `#L526-L564`) and `fit_var_hold` uses `mae_pts_R`/`dollars_R` (`#L184-L188`); keep identical simulator band (`REALISTIC`) across all three arms (`hr-041`).
- **Sealed window guard:** `2025-05-17..2026-06-14` is **never read** (`assert_no_sealed` enforced on fires, outcomes, minutes, NQ/ES bars, and `iv_daily_history`).
- **Windows:**
  1. **Exploratory History Replay (`2026-07-09..2026-11-20`):** `98` clean sessions (`9,140` clean unmasked simulable fires; `H1 <= 2026-10-10` `68`d / `4,901` fires, `H2 >= 2026-10-13` `29`d / `4,166` fires per `hr-061`). Training cutoffs `session_date < d` use prior fires within `>= 2026-07-09` (warm-up `min_var_samples = 20` on `train_df` naturally gates earliest fires via `var_missing` until `>= 20` prior fires accumulate). **Must log an `EXPLORE` look via `log_look.mjs` BEFORE reading outcomes in J41.**
  2. **Confirmatory Forward Test (`session_date >= '2026-11-24'` nightly):** Runs nightly alongside `model_r_shadow.py`. Output JSON on disk during accumulation stores **counts only** (`fires`, `sessions`, `taken`, `K_shadow_dist`, `VAR_VETO_by_reason`, `halts` — **zero** `P(breach)`, `P(pass)`, `intraday_kills`, `breaches` per-arm comparison, or cumulative P&L exposed before read).
  3. **Six-Week Calendar Cap (`2027-01-04`, `27` NYSE sessions):** Strictly **blind and futility-only** per `docs/FORWARD_TEST_SIX_WEEK_CAP_AMENDMENT_20261123.md`. Prints ONLY `CONTINUE` or `STOPPED FOR FUTILITY` per arm (zero unblinding of `P(breach)`, `P(pass)`, kills, or P&L).
  4. **Planned Final Forward Read:** First nightly run with `>= 60` clean forward trading sessions from `2026-11-24` (`~2027-02-24`), provided the arm was not stopped for futility at `2027-01-04`. Logs ONE `CONFIRM` (`kind = 'FORWARD'`, `tests = 2`) look before unblinding.

---

## 5. Exact Simulation, Metrics, Bootstrap & Pass Rule

- **Sizing Regimes Simulated (both Shadow-Only; Live `orderSweep.js` stays `K_cap = 1 MNQ`):**
  1. **Primary Shadow Regime (`k_cap = 10`):** `c_max = 0.10`, `kelly_frac = 0.25`, `k_cap = 10` (`K_taken = min(K_shadow, 10)`). Directly tests Model R's volatility-scaled sizing across synthetic `$3k / -$2k` account trajectories (where `sigma_eff` scales contract count `K` on every fire, not only at `VAR_VETO` boundaries).
  2. **Co-reported Level-1 Throttling Regime (`k_cap = 1`):** `c_max = 0.10`, `kelly_frac = 0.25`, `k_cap = 1` (`K_CAP_DEFAULT = 1`, matching `model_r_shadow.py#L72`), where `sigma_eff` acts strictly via `VAR_VETO` / `budget_full` / `EVALUATION_HALT`.
- **Day-Block Synthetic Account Monte Carlo (`EvaluationAccount`, paired across arms):**
  - Pre-compute per-fire causal inputs `(var_hold_arm, shrunk_mean, trade_sd, kill_buf_1ct, t_dec, t_entry, t_exit, dollars_1ct, mtm_path, rth)` for each session `d` using strictly `session_date < d`.
  - **Outer day-block bootstrap (`B_outer = 250`, seed `20261124`) x Inner MC paths (`M_inner = 200`, `250`-session horizon):** In each outer draw `b`, sample `G` sessions with replacement from the window's `G` sessions; inside `b`, run `M_inner = 200` paired `250`-session `EvaluationAccount` replays (`EVAL_RULES`: `+$3,000` target, `-$2,000` trailing floor locked at `+$1,000`) using the **exact same resampled day-index matrix** across `ARM_0`, `ARM_1`, `ARM_2` (no manual halt reset inside a single attempt).
  - Also report the **full-sample `B = 1,000` MC point estimates** (`evaluate_p_pass_proxy` style, `scripts/fire_sim/globex_exit_variants.py#L499-L547`) and the **single chronological pass** counts (`breaches`, `intraday_kills`, `halts`, `VAR_VETO_by_reason`).
- **Primary Metrics (per arm vs `BASELINE_EWMA` under `k_cap = 10`, co-reported under `k_cap = 1`):**
  1. `P(breach)` and paired $\Delta P(\text{breach}) = P(\text{breach})_{\text{arm}} - P(\text{breach})_{\text{base}}$ (with outer day-block 95% CI and one-sided `p`-value for $\Delta P(\text{breach}) < 0$);
  2. `P(pass +$3k before -$2k)` and paired $\Delta P(\text{pass}) = P(\text{pass})_{\text{arm}} - P(\text{pass})_{\text{base}}$ (with outer day-block 95% CI); *(also report `P(halted)` and `P(undecided)`)*;
  3. Intraday-kill count (mean kills per 250-day MC attempt + chronological kill count);
  4. Mean contracts (`mean K_taken` under `k_cap = 10` and `mean K_shadow` under `k_cap = 1`, across all fires and taken fires).
- **Multiplicity:** Holm step-down across the `m = 2` candidate tests (`ARM_1 vs ARM_0`, `ARM_2 vs ARM_0`) at family-wise one-sided $\alpha = 0.05$.
- **Binding Six-Week Futility Rule (`2027-01-04`, blind, futility-only):**
  Using outer day-block `SE_1` of $-\Delta P(\text{breach})$ (`k_cap = 10`) at `t_cap = n_sessions / 60.0` (if `n_sessions >= 20`): compute $Z_1 = (-\overline{\Delta P(\text{breach})}) / \text{SE}_1$ and Lan-Wittes one-sided conditional power ($z_{\text{final}} = 1.960$):
  $$\text{CP}_{\text{obs}}(Z_1, t_{\text{cap}}) = \Phi\!\left(\frac{Z_1 / \sqrt{t_{\text{cap}}} - 1.960}{\sqrt{1 - t_{\text{cap}}}}\right)$$
  Stop that arm for futility iff $\text{CP}_{\text{obs}} < 0.10$ (at `27 / 60 = 0.450`, $Z_1 < 0.674$). No early-success stop. Output only `CONTINUE` or `STOPPED FOR FUTILITY`.
- **Fixed Forward Confirmatory Pass Rule (at `>= 60` sessions):**
  An arm **PASSES** iff ALL hold under `k_cap = 10`:
  1. Holm-adjusted one-sided day-block `p < 0.05` (`m = 2`) for $\Delta P(\text{breach}) < 0$ (and upper bound of 95% day-block CI on $\Delta P(\text{breach}) < 0$);
  2. Non-inferior pass probability: $\Delta P(\text{pass}) \ge -0.02$ (`-2.0 pp`) AND lower bound of 95% day-block CI on $\Delta P(\text{pass}) \ge -0.05$;
  3. Mean intraday-kill count $\le$ `BASELINE_EWMA`, AND $\Delta P(\text{breach}) \le 0$ in both chronological halves (`H1`, `H2`) of the forward window;
  4. At `k_cap = 1` (Level-1 throttling), `P(breach)` $\le$ `BASELINE_EWMA`.

---

## 6. Honest Power & MDE Statement

Expected statistical power on the forward windows is **LOW**:
- Day-block bootstrap resamples **whole trading days**, not individual fires. Even with `~93` clean fires/day (`~2,500` fires by `2027-01-04` and `~5,600` fires at `60` sessions), the effective cluster count is only **`G = 27` days** at the `2027-01-04` six-week cap and **`G = 60` days** at the final read.
- Because `EvaluationAccount` breaches are driven by rare multi-trade adverse day sequences, day-block `SE(Delta P(breach))` `[GUESS]` is **`~4–8 pp`** at `G = 27` days and **`~2.5–5 pp`** at `G = 60` days.
- Under Holm `m = 2` (`z_MDE ~ 3.05`), 80%-power MDE for $\Delta P(\text{breach})$ is **`~13–24 pp`** at `27` days and **`~8–15 pp`** at `60` days.
- **Consequence:** A realistic `2–5 pp` breach-rate improvement cannot reliably achieve 80% power in `60` sessions. Failing to clear `p_holm < 0.05` here is therefore **"not shown (underpowered)"**, NOT a `co-025` powered-null retirement unless realized 80%-power breach MDE is `<= 5 pp` (`0.05`).

---

## 7. Next-Step Tree (`co-022`) & No-Live-Change Guarantee

- **PASS (`ARM_1` and/or `ARM_2` clears §5 Pass Rule on `>= 60` forward sessions):** Propose updating `scripts/fire_sim/model_r_shadow.py` (`sigma_eff`) to the winning forecast floor (if both pass, prefer the arm with lower `P(breach)` and non-inferior `P(pass)` / broader RTH coverage, or register a follow-up `max(sigma_ewma, sigma_H1, sigma_IV_RIDGE)` prereg). Live `orderSweep.js` **`K_cap` remains `1 MNQ`**; any sizing step-up requires `MODEL_SPEC_V3` §5.4 ladder clearance and explicit user `go`.
- **EXPLORATORY-POSITIVE / UNDERPOWERED FORWARD (`2026-07-09..11-20` replay reduces `P(breach)` without harming `P(pass)`, forward `p_holm >= 0.05` with MDE `> 5 pp`):** Record as **"not shown (underpowered)"** (no `co-025` powered-null increment). Either continue passive nightly shadow accumulation if user approves, or inspect whether gains concentrate on scheduled macro/high-IV days (`NFP/CPI/FOMC` or `T-IV1`) as a new targeted prereg.
- **FAIL / HARMFUL ($\Delta P(\text{breach}) > 0$, or $\Delta P(\text{pass}) < -0.02$, or `STOPPED FOR FUTILITY` at `2027-01-04`):** Stop tracking the failing arm, keep `model_r_shadow.py` on `sigma_ewma`, and log `co-025` bookkeeping (`powered null #1` iff realized breach MDE `<= 5 pp`, otherwise `"not shown"`).

---

## 8. Exact Build Instructions for J41 (Hydrogen Medium)

1. **Files to create / modify:**
   - **New module `scripts/fire_sim/model_r_forecast_sizing.py`:**
     - **Reuse (do NOT re-implement, `hr-022`):**
       - `scripts/fire_sim/model_r_shadow.py`: `EVAL_RULES`, `C_MAX_DEFAULT`, `KELLY_FRAC_DEFAULT`, `MIN_VAR_SAMPLES_DEFAULT`, `build_ewma_sigma_lut` (`#L116-L124`), `lookup_sigma_at_fire` (`#L127-L140`), `compute_kill_buffer_per_contract` (`#L143-L161`), `fit_var_hold` (`#L173-L211`), `lookup_ev_and_trade_sd` (`#L223-L271`), `size_fire` (`#L274-L383`), `OpenLeg` (`#L386-L401`), `EvaluationAccount` (`#L404-L523`), `_simulate_fire_with_mtm` (`#L526-L564`), `_fire_family` (`#L95-L106`), `_ts_to_session_sec` (`#L86-L92`).
       - `scripts/fire_sim/leaderboard.py`: `load_clean_sim_data` (`#L512-L580`), `leaderboard_as_of` (`#L831-L845`), `per_trade_sd` (`#L82-L87`).
       - `scripts/fire_sim/forward_variants.py`: `load_head1_forecasts` (`#L516-L550` — parse both `forecast_range_pts` and `price`, or `live_pred_y60`), `_load_exclusions` (`#L848-L853`).
       - `scripts/msm/features.py#L38-L57`, `scripts/msm/features2.py#L167-L224`, `scripts/msm/learning_policy.py#L17-L101` (for historical `2026-07-09..2026-11-16` causal Head 1 `RANDOM` replay where `scratch/msm/live/*.jsonl` does not exist).
       - `scripts/lib/iv_features.py#L112-L211` and the `2023–2025` frozen Ridge specification in `scratch/t_iv1_2026_validation.py#L101-L250` (`fit_frozen_2023_2025_models` saved once to a deterministic artifact `scripts/lib/data/iv_ridge_frozen_2023_2025.pkl` or refitted strictly on `<= 2025-05-16` with `assert_not_sealed`). Note: use `price_bars_es_front` (never raw `price_bars_es`), mask NQ+ES roll sessions, and handle post-holiday VIX-only rows via `iv_features.py` / `.ffill()`.
     - **Modes:**
       - `--mode explore --from 2026-07-09 --to 2026-11-20`: logs an `EXPLORE` look (`family = 'model_r_forecast_sizing_20261123'`, `tests = 2`) via `node scripts/msm/log_look.mjs` BEFORE reading outcomes, computes causal per-fire records for `BASELINE_EWMA`, `H1_MAX`, `IV_RIDGE_MAX`, runs paired `B_outer = 250 x M_inner = 200` day-block `EvaluationAccount` MC (`k_cap = 10` primary + `k_cap = 1` co-reported), prints H1/H2 (`<= 2026-10-10`, `>= 2026-10-13`) breakdown, and writes `reports/model_r_forecast_sizing_explore_20261123.json`.
       - `--mode forward --forward-start 2026-11-24`: incremental / nightly shadow pass writing **counts-only** telemetry to `scratch/fire_sim/model_r_forecast_sizing_counts.json` (plus per-fire `sigma_eff`, `var_hold`, `K_shadow`, `decision` cache in `scratch/fire_sim/model_r_forecast_sizing_cache.parquet` with **zero** `P(breach)`/`P(pass)`/`P&L` summary printed). At `session_date >= 2027-01-04` (`--cap-check`), runs the **blind futility-only** check printing ONLY `CONTINUE` or `STOPPED FOR FUTILITY`.
       - `--mode confirm-read`: ONLY callable once `>= 60` forward sessions exist (or user go), logs ONE `CONFIRM` (`kind = 'FORWARD'`, `tests = 2`) look before unblinding.
   - **Nightly wiring (`scripts/msm/nightly.sh`):**
     - Add non-fatal call immediately after `model_r_shadow.py` (`nightly.sh#L77`):
       `$G scripts/fire_sim/model_r_forecast_sizing.py --mode forward || echo "fire_sim: model_r_forecast_sizing FAILED (non-fatal)"`
     - Do NOT modify `scripts/fire_sim/model_r_shadow.py` core logic (`K_CAP_DEFAULT = 1`, `sigma_eff` unchanged) or `server/services/sierraChart/orderSweep.js`.
2. **Unit & Integration Tests (`scripts/fire_sim/test_model_r_forecast_sizing.py`):**
   - **Unit conversion & floor invariant:** verify `sigma_H1 == (fc/px) / (1.4333 * sqrt(60))`, `sigma_IV == (exp(y)/100) / (1.7800 * sqrt(390))`, and `sigma_eff >= sigma_ewma` everywhere; Globex fires always keep `sigma_ewma`.
   - **Causality (`cv-118`):** poisoning `scratch/msm/live/<date>.jsonl` entries with `dec_sec > m_fire` (`m_fire + 60`) or poisoning `iv_daily_history` with `trade_date >= session_date` or `NQ_minutes` bars `>= m_fire` leaves `sigma_H1`, `sigma_IV`, `VaR_hold`, and `K_shadow` bit-identical.
   - **Sealed-window & blind-stream guards:** assert `RuntimeError` if any date in `2025-05-17..2026-06-14` enters calibration/simulation, and verify blind `SIM_FORWARD_TEST` rows remain excluded.
   - **Same-fires & paired MC identity:** when `sigma_H1 <= sigma_ewma` and `sigma_IV <= sigma_ewma` on synthetic sessions, all three arms produce bit-identical `P(breach)`, `P(pass)`, `intraday_kills`, and `mean_K_taken` across `EvaluationAccount` MC.
   - **Counts-only forward leak test:** verify `model_r_forecast_sizing_counts.json` contains zero forbidden outcome keys (`p_breach`, `p_pass`, `cum_pnl`, `total_pnl`, `breaches`, `intraday_kills`).
   - **Memory / runtime:** run under `scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ...` (confirm RSS well under budget).

## Amendment A1 (2026-11-23 ~16:05 ET, user go "Sure go for it add it"; written BEFORE any forward session exists and before Claude has seen any J41 replay result)
Adds **`ARM_3`: `GARCH_MAX`** (the project's daily GARCH(1,1) volatility forecast as a safety-first floor). Everything else unchanged.
- **Source (causal):** `performance_audit` rows `signal_type = 'GARCH_VOL_SCALE'`, one per date (`signal_name` = that date, walk-forward expanding fit from `scripts/backfill_garch_vol_scale_history.py`, roll weeks excluded from the return series), field `notes.scale` = the daily conditional sigma forecast as of that date's close. A fire in session `d` uses ONLY the row of the latest date strictly BEFORE the session start of `d` (a Globex fire after 18:00 ET belongs to the next session date; its forecast row is the close that just preceded it). Missing row = fall back to `sigma_ewma` (counted).
- **Unit conversion (explore only, before any evaluation-window read):** `kappa_G` = median over explore sessions 2023-08-03..2025-05-16 (sealed never read) of `scale(prior close) / (median over the session's minutes of sigma_ewma x sqrt(1380))` (1380 = minutes in a full Globex+RTH session, since GARCH is a close-to-close daily forecast); `sigma_GARCH(d) = scale / (kappa_G x sqrt(1380))`. Printed and frozen in the J42 report before any 2026 outcome is computed.
- **Applies to:** ALL clean fires (RTH and Globex), unlike ARM_1 (RTH 09:35-15:00) and ARM_2 (RTH only).
- **Blend rule:** `sigma_eff = max(sigma_ewma, sigma_GARCH)` (can only shrink size).
- **Multiplicity:** the confirmatory family becomes **m = 3** (Holm across ARM_1, ARM_2, ARM_3) with the same pass rule; the six-week futility check and the >= 60-session confirm read apply to ARM_3 identically.
- **Prior expectation (stated now):** GARCH and the EWMA are both built from past price moves only, so ARM_3 is expected to add little beyond the EWMA; it is included at the user's request as a direct test of that expectation.
- **Build:** a follow-up job (J42) adds ARM_3 to the J41 code after J41 is audited; the forward tracker must run all three arms from its first forward session (2026-11-24); if J42 is not merged before that night's run, ARM_3's forward window starts at its first nightly run and the late start is recorded.

## Amendment A2 (2026-11-23 ~17:50 ET, user: "why can't you backtest this in"; written before any explore or forward result has been seen)
Adds a **2-year history backtest** BEFORE the forward test, so a failing arm is dropped now instead of in February.
- **Population:** the J33 market-mechanics explore replays (STOP_SWEEP, FAILED_SWEEP_REVERSAL, RTH_FLUSH, GLOBEX_FLUSH, SETUP_D; 2023-03-09..2025-05-16; sealed 2025-05-17..2026-06-14 never read; market entries, cv-126), reused from branch `hydrogen/J33-vx-2yr` (and the J43 export `scripts/j43_export_explore_data.mjs` on `hydrogen/J43-mm-smart-gate`), fed into the same Model R account simulation (synthetic $2k EOD trailing / $3k target, the same model_r_shadow.py sizing functions, k_cap 10 primary and 1 co-reported).
- **Arms:** BASELINE_EWMA vs ARM_3 GARCH_MAX (all explore dates) and ARM_2 IV_RIDGE_MAX using ONLY the walk-forward OOF Ridge predictions (2024-02..2025-05-16, the dates where the forecast never saw its own day; RTH fires only; earlier dates excluded from ARM_2's comparison). ARM_1 (Head 1) is NOT tested on history (its explore predictions exist only at sampled events, not at fire minutes): stated, not hidden; ARM_1 stays forward-only.
- **Same metrics and pass rule as section 5** (lower P(breach) with a one-sided day-block bound, delta P(pass) >= -2 pp with the CI lower bound >= -5 pp), Holm m = 2 (ARM_2, ARM_3), both explore halves (A 2023-03-09..2024-04-12 / B 2024-04-15..2025-05-16; ARM_2 only has half B) must point the same way. One EXPLORE look logged before outcomes.
- **Consequences (fixed now):** an arm that FAILS here (harmful, or flat with MDE <= 5 pp) is dropped from the forward test and recorded (co-025 powered null #1 if powered); an arm that passes continues to the forward confirmation; nothing live changes either way without the user's go.

## Amendment A3 (2026-11-23 ~18:50 ET, after J44 / J45; adopts Hydrogen J45 recommendation (B); the user's standing instruction is to follow Hydrogen's recommendation unless Claude strongly objects)
J44 was INCONCLUSIVE (Model R vetoed 99.7% of history fires and halted most simulated accounts, so P(breach) = 0 in every arm; claim model_r_forecast_sizing_history_20261123). The forward three-arm tracker stays as is (nothing dropped on a degenerate run). Added: a **direct volatility-sizing yardstick** that isolates the forecast from Model R's veto / halt.
- **Sizing rule tested:** fixed 1-MNQ-equivalent baseline vs forecast down-scaling `w = min(1, sigma_ewma / max(sigma_ewma, sigma_forecast))` (fractional exposure, i.e. the P&L of each fire x w; a measurement of risk shape, not a tradable fractional contract).
- **Account:** synthetic $2k EOD trailing / $3k target with ONLY breach and pass (no EVALUATION_HALT, no Kelly veto), day-block MC as in section 5, plus direct per-session metrics on every day: session P&L SD, max drawdown, P5 and worst-day P&L, share of the worst-5% days the forecast had flagged.
- **Population:** the positive-EV market-mechanics families on explore (STOP_SWEEP, RTH_FLUSH, GLOBEX_FLUSH, SETUP_D; FAILED_SWEEP_REVERSAL reported separately, it has negative EV), and the 2026-07-09..11-20 fire_sim block as the second sample.
- **Fixes:** GARCH unit conversion recalibrated per session type (RTH: 390-minute scale, Globex: 990-minute scale, each kappa from explore only); Globex fires mapped with effective_session_date for every arm (J45 bug).
- **Pass (per arm, Holm m = 3 across ARM_1 forward-only excluded here, so m = 2 for ARM_2 / ARM_3 on history):** lower worst-5% day loss AND lower max drawdown with a one-sided day-block bound, P(pass) not lower by more than 2 pp, same direction in both explore halves and on the 2026 block. MDE stated first.
