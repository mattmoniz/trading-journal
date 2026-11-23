# Pre-registration: Model T Trade-Management `T-run` (`RUNNER_PLAIN` & `RUNNER_SNAP`) on `MARKET_MECHANICS` `STOP_TARGET_EXPIRY` Fires (2026-11-22)

Status: FROZEN at merge commit `ef7cfd6` (2026-11-22, audited by Claude; F_date = 2026-11-23); **ZERO post-freeze outcomes read prior to freeze**).
Spec reference: `docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md` §4 (`Model T`), §9 (`A1.10`), §11 (`Amendment A3`).
Register row: `docs/IMPROVEMENT_REGISTER_20261104.md` row `134`.
Ledger family (at read time only): `model_t_trun_20261123` (`kind = 'CONFIRM'`, `tests = 2`).

---

## 1. Hypothesis

On clean RTH (`09:35–15:00 ET`) `MARKET_MECHANICS` `STOP_TARGET_EXPIRY` fires from **`2026-11-23`** onward, cancelling the fixed target `t1_level` at the first target touch **iff Head 1's causal 60-minute forecast range is expanding** (`forecast_range_pts(m_touch) > forecast_range_pts(m_fire)`), and managing the open trade either with the original stop (`RUNNER_PLAIN`) or a floor-preserving snap stop at `t1_level` (`RUNNER_SNAP`, `cv-035`) until stop or designed expiry `t_close`:
1. Increases paired `1 MNQ` net dollars/fire on the **`LIVE` delay band** (`fills.live_band`) relative to the setup's `DESIGNED` exit (`simulate_fire`), and
2. Improves the payoff distribution and `EvaluationAccount` (`scripts/fire_sim/model_r_shadow.py`) **`P(pass +$3,000 before -$2,000 trailing floor)`** without increasing breach risk.

---

## 2. MDE Printed First (`co-025`)

- **House retirement bar (`co-025`):** `0.015 * ADR20`.
  - Outcome-blind `NQ_minutes.parquet` (`2026-07-09..2026-11-20`): RTH-only (`09:30–16:00 ET`) `ADR20` median = **`340.5 pt`** -> `0.015 * 340.5 = 5.1 pt = $10.2 / trade` on `1 MNQ` (full-session `ADR20` median = `512.4 pt` -> `7.7 pt = $15.4 / trade`). Realized `0.015 * median(ADR20)` over the counted forward RTH sessions will be computed at read time.
- **Pre-read portfolio MDE `[GUESS]`:** Because `DESIGNED`, `RUNNER_PLAIN`, and `RUNNER_SNAP` are identical on every fire that stops out or expires before `t1` (~55–65% of fires) AND on every `t1` touch where the expansion predicate is `False` (~55–65% of `t1` touches), only `~12–20%` of fires differ between arms (`N_act >= 60` modified trades at `N ~ 400` total fires). If modified-trade `Delta` SD is `~ $35–$50`, unconditional per-fire `Delta` SD is `~ sqrt(0.15) * 42 ~ $16`, giving `SE ~ $0.8–$1.2/fire` (including `1.5x` day-clustering) and 80%-power Holm MDE `~ $2.5–$3.7 / fire` (`3.05 * SE`, well below `$10.2 / fire`). Conditional on activated runners (`N_act >= 60`), `SE ~ $5.5/activated` (`MDE ~ $17/activated`).

---

## 3. Population & Blind Rules (Outcome-Blind)

- **Scope & Clock (RTH Head 1 Window):** All clean `MARKET_MECHANICS` fires (`setupKind(setup_type) === 'MARKET_MECHANICS'`, `server/config/setupTypes.js#L771-L783`) with `sim_exit_model == 'STOP_TARGET_EXPIRY'`, `session == 'RTH'`, and `fired_at` ET clock in **`09:35–15:00 ET`** (`56100 <= dec_sec <= 75600` matching Head 1 live sidecar window `scripts/msm/sidecar.py#L15`: `A0 = 56100, A1 = 75600`), on **`session_date >= '2026-11-23'`**.
  - **Out-of-scope (`hr-002`):** Globex and post-`15:00 ET` `STOP_TARGET_EXPIRY` fires (`278` Globex + `113` post-`15:00` RTH in `2026-07-09..2026-11-20` vs `748` in `09:35–15:00 ET`) have no live Head 1 forecast and stay on `DESIGNED` exit (Globex T-run waits for its own prereg once `vxTermStructure.js` / Model G expansion is live).
- **Clean filters (`leaderboard.py#L10-L13` + `eval_head1.exclusions`):** `is_cluster_primary == True`, `pass_real == True`, `create_lag_min <= 5` (or null), `valid_geometry == True`, and `session_date` NOT in `eval_head1.exclusions` (`bad | unsafe | roll | thin`, where Head 1 has no valid forecast).
- **Outcome-blind baseline cadence (`2026-07-09..2026-11-20`):** `748` clean `09:35–15:00 ET` `MARKET_MECHANICS` `STOP_TARGET_EXPIRY` fires across `86` RTH days (`~8.7` fires/day; `660` ex-`BRACKET_BREAKOUT` = `~7.7` fires/day).
- **Blind rules:**
  - Sealed window `2025-05-17..2026-06-14` untouched.
  - Blind `SIM_FORWARD_TEST` streams (`STOP_SWEEP_LONG/SHORT`, `OPEN_DRIVE_LONG`, `MAJOR_PIVOT_DEFENDED_BREAK_SHORT`) remain masked while still blind and enter the T-run evaluation only if/after their pre-registered `A30` read finishes (`MODEL_SPEC_V3` §1).
  - Counts only (`N_fires`, `N_days`, `N_t1_touches`, `N_activated_runners` — no outcome P&L) may be inspected nightly before the read.

---

## 4. Frozen Causal Expansion Predicate (Live Inputs Only)

From `MODEL_SPEC_V3` §4.2 (`Head 1 forecast range expanding, delayed VX1 rising, or IV rising with price once IV is live`), **only Head 1 forecast range** exists live today (`vxTermStructure.js` is unbuilt; CBOE IV `T-IV1` is untested daily close only).

- **Live implementation cited:** `scripts/msm/sidecar.py#L189-L190` (`forecast_range_pts = float(np.exp(pr) * row.close.iloc[0])`), calling `scripts/msm/live.py#L30-L53` (`Day.inputs(t)`), `scripts/msm/features.py#L17-L33` (`session_inputs`), and `scripts/msm/learning_policy.py#L95-L101` (`Policy.predict`, `RANDOM` population, `C3_C2_H20_cry`).
- **Frozen causal predicate `head1_range_expanding(sec_to_touch, px_to_touch, t_touch)`:**
  - Let `m_fire = floor(t_dec / 60) * 60` and `m_touch = floor(t_touch / 60) * 60` (seconds since session 18:00 ET open).
  - Return `False` (exit normally at `t1_level`) if `m_touch <= m_fire` or `m_touch > 75600` (`15:00:00 ET`, end of Head 1 window) or `m_fire < 56100` (`09:35:00 ET`) or either `forecast_range_pts(m_fire)` / `forecast_range_pts(m_touch)` is missing/`NaN`.
  - Otherwise return:
    $$\text{forecast\_range\_pts}(m_{\text{touch}}) > \text{forecast\_range\_pts}(m_{\text{fire}})$$
- **Causality (`cv-118`) & No-Static-Threshold (`hr-003`) guarantees:**
  - `Day.inputs(m)` (`live.py#L35`) strictly filters `mb.sec + 60 <= m <= t_touch`, so zero ticks or bars after `t_touch` can ever enter `forecast_range_pts(m_touch)`.
  - Uses zero static point or percentage cutoffs (`hr-003`); compares the live Head 1 forecast at `t_touch` against the exact same trade's own entry-minute Head 1 forecast.
  - Outcome-blind live-sidecar frequency check (`scratch/msm/live/2026-11-17..20.jsonl`): over 5–30 min RTH intervals, `P(F(t) > F(t - dt))` ranges from `0.27` to `0.49` (selective, non-degenerate).

---

## 5. Arms Compared & Why No Entry-Price-Only Control (`hr-042`)

All three arms are simulated on `store.py` NQ ticks on the **`LIVE` delay band** (`scripts/msm/fills.py#L29-L37`, `live_band(resolve_live_delay(...))` from `scratch/fire_sim/live_lag.json`, `1 MNQ = $2/pt - $2 RT`), with `t_close = min(expires_at, RTH_CLOSE_S)`:
1. **`DESIGNED` (Baseline):** `scripts/msm/fire_sim.py#L139-L170` `simulate_fire(..., return_mtm=True)` — fixed `stop_level`, `t1_level`, `t_close`.
2. **`RUNNER_PLAIN`:** `scripts/msm/fire_sim.py#L284-L293` `simulate_runner_plain(..., predicate=head1_range_expanding, runner_target=None, return_mtm=True)` — on `predicate == True` at `t_touch`, cancels `t1` and holds with original `stop_level` until stop or `t_close` (the designed timer, `MODEL_SPEC_V3` §4.2).
3. **`RUNNER_SNAP` (`cv-035`):** `scripts/msm/fire_sim.py#L296-L305` `simulate_runner_snap(..., predicate=head1_range_expanding, runner_target=None, snap_level=None, return_mtm=True)` — on `predicate == True` at `t_touch`, cancels `t1` and snaps `active_stop` to `t1_level` (`max(stop, t1)` for long, `min(stop, t1)` for short; fills via realistic stop model minus 1-tick slip or gap print minus 1-tick per `A3`).

- **Why `hr-042` entry-price-only control is NOT needed:** `simulate_fire` and `simulate_runner_fire` both execute the exact same `_resolve_entry(...)` (`scripts/msm/fire_sim.py#L40-L78`) on the exact same `live_band(delay_s)`. Every entry fill price, fill mode, pre-touch stop, and pre-touch expiry is bit-identical across all three arms (`test_fire_sim.py#L816-L852`). Differences arise exclusively from post-`t_touch` trade management.

---

## 6. Exact Metrics, Evaluation-Rule `P(pass)`, Sample Size & Tests

- **Primary metrics (`T1` & `T2`):**
  1. **Mean $ per fire (`LIVE` band):** Paired `RUNNER_PLAIN - DESIGNED` (`T1`) and `RUNNER_SNAP - DESIGNED` (`T2`), with `RUNNER_SNAP - RUNNER_PLAIN` reported descriptively.
  2. **Evaluation-rule `P(pass)` & Payoff Distribution (`MODEL_SPEC_V3` §4.4):** For each arm, replay `1,000` day-block resampled `1 MNQ` sequences (`250`-session cap, seed `20261123`) of the arm's realized `mtm_path`s (`_build_mtm_path`, `fire_sim.py#L81-L112`) through `EvaluationAccount` (`scripts/fire_sim/model_r_shadow.py#L63-L68,404-523`: `+$3,000` realized equity target before `best_eod_equity - $2,000` intraday trailing floor, locked at `+$1,000`, with `compute_kill_buffer_per_contract` telemetry). Report:
     - `P(pass)`, `P(breach)`, `P(undecided_at_250d)`, `Delta P(pass)` with 95% bootstrap CIs, and observed single-path max intraday DD;
     - Full payoff distribution per fire: mean, median, `P10 / P25 / P75 / P90 / P95 / P99`, skewness, win rate, payoff ratio (`avg_win / |avg_loss|`), and share of activated `t1` touches finishing `>= t1` vs `< t1`.
- **Sample size / read date:** Counts only until the first RTH session **`>= 2027-01-08`** with **`N_activated_runners >= 60` AND `N_days >= 40`** (or **`60` clean RTH sessions** from `2026-11-23`, ~`2027-02-20`, whichever comes LATER, capped at `60` clean RTH sessions provided `N_activated_runners >= 20`).
- **Bootstrap & Holm (`m = 2`):**
  - 1-day AND 5-day day-block bootstrap (`B = 10,000`, seed `20261123`) on paired per-fire `Delta $`.
  - **Holm step-down** across `{T1: RUNNER_PLAIN - DESIGNED, T2: RUNNER_SNAP - DESIGNED}` at family-wise one-sided `alpha = 0.05`.
- **Placebos & Parity (`cv-111`, `cv-007`, `cv-029`):**
  1. **Bit-identity parity (`cv-111`):** `simulate_runner_*(..., predicate=lambda s, p, tt: False)` equals `simulate_fire(...)` on 100% of fires.
  2. **Matched-rate random-touch placebo (`cv-007`):** Among fires reaching `t1`, randomly trigger runner mode on the exact empirical activation fraction `p_act` (`200` day-blocked draws); winning arm's $\bar{\Delta}$ must exceed the random-trigger placebo mean `+ 2 SD`.
  3. **Opposite-predicate sanity (`~predicate`):** Report `~head1_range_expanding` (running when forecast range is contracting) to confirm expansion selectivity.

---

## 7. Pass / Fail / Continue Tree (`co-022`) & Retire Rule (`co-025`)

An arm (`RUNNER_PLAIN` or `RUNNER_SNAP`) **PASSES** iff ALL hold:
1. Holm-adjusted one-sided 1-day block `p < 0.05` AND **both** 1-day and 5-day block 95% CI lower bounds of paired `Delta $` are `> $0`;
2. Both chronological halves (`H1`, `H2`) have paired `Delta $ > 0`;
3. Evaluation-rule requirement (`MODEL_SPEC_V3` §4.4): `EvaluationAccount` `Delta P(pass) > 0` AND `P(breach)_runner <= P(breach)_designed` (with 95% CI lower bound on `Delta P(pass) > 0`, or `Delta P(pass) > 0` alongside `Delta $` CI `> 0`);
4. Beats the matched-rate random-touch placebo (`+ 2 SD`) and keeps positive sign under `STRESS` slippage (`fills.STRESS`).

**Decision Tree (`co-022`):**
- **PASS (`RUNNER_SNAP` and/or `RUNNER_PLAIN`):** Recommend the passing arm (preferring `RUNNER_SNAP` if both pass and `RUNNER_SNAP` has equal/higher `P(pass)` and lower drawdown) for a live Sim1 order-management wiring spec + user `go` (never auto-wired). Report `RUNNER_PLAIN` vs `RUNNER_SNAP` gamble-the-win tradeoff (`cv-035`).
- **PASS on `mean $` ONLY, FAIL on `P(pass)` / drawdown (or `RUNNER_PLAIN` loses banked wins):** Park `RUNNER_PLAIN`; if `RUNNER_SNAP` preserves `P(pass)` with `Delta $` positive in `0` or one half, register a targeted follow-up (e.g., adding `runner_target = next_structural_level` per `MODEL_SPEC_V3` §4.2 instead of unbounded `t_close`).
- **FAIL (`p_holm >= 0.05` or CI spans 0):**
  - If realized Holm MDE `<= 0.015 * ADR20` (`~$10.2/fire` RTH): record as **powered null #1** (`co-025`) for Head-1-expansion T-run and park; a second pre-registered powered null (e.g., `vxTermStructure.js` delayed-VX1 expansion predicate once live) retires T-run target-cancel on RTH `STOP_TARGET_EXPIRY` (`co-025`, user revives only).
  - If realized MDE `> 0.015 * ADR20`: underpowered — continue forward count accumulation only if user approves, else park with realized MDE.

## Claude audit note (2026-11-22, at freeze)
Accepted as written: runner_target = None for T-run v1 (designed timer / stop / snap; a structural opposite-level target is a follow-up only if T-run passes); the predicate is causal (Head 1 forecasts at the fire minute and the touch minute, both logged live every minute 09:35-15:00 ET; missing -> normal exit).

## Amendment A1 (Claude, 2026-11-23 ~01:00 ET, before any post-freeze outcome is read)
The LIVE band's per-family delays come from a FROZEN copy of scratch/fire_sim/live_lag.json as generated 2026-11-22 17:17 ET (before the freeze at ef7cfd6): scripts/lib/data/live_lag_frozen_20261122.json, now the default of scripts/fire_sim/forward_variants.py --live-lag. Reason: the nightly job is about to recompute live_lag.json (Hydrogen J18, which also changes how two families are classified); a running test's band must not move. Same rule as the later-entry prereg's frozen 12.83 s / 11.63 s constants.

---

## Amendment: interim futility (J25, 2026-11-23, pre-outcome)

Added before any post-freeze outcome exists (`scratch/fire_sim/forward_variants_counts.json` at `2026-11-23T06:16:20+00:00` confirms `0` fires and `0` activated runners; `watermark: null`).

1. **Interim look schedule (fixed fractions; paired difference ONLY):**
   Information in T-run accrues only on activated runner trades (`N_activated_runners` where `head1_range_expanding == True` at `t1_touch`), because non-activated fires have bit-identical outcomes ($\Delta_i = 0$) across all three arms. Both test arms (`T1: RUNNER_PLAIN - DESIGNED`, `T2: RUNNER_SNAP - DESIGNED`) are monitored independently at two fixed checkpoints of the planned `N_activated_runners = 60` and `N_days = 40` read trigger, inspecting **ONLY** each arm's unconditional paired per-fire dollar difference $\Delta_{i,k} = \text{dollars}_{i,\text{arm}_k} - \text{dollars}_{i,\text{DESIGNED}}$ across all clean RTH fires accrued through the checkpoint (zero `EvaluationAccount P(pass)` Monte Carlo, zero payoff quantiles, zero placebos, and zero `STRESS` runs at interim looks):
   - **Look 1 ($t_1 = 1/3$):** first clean RTH session where `N_activated_runners >= 20` (`1/3` of `60`, meeting the house `N >= 20` floor) AND `N_days >= 14` (`~1/3` of `40` days).
   - **Look 2 ($t_2 = 2/3$):** first clean RTH session where `N_activated_runners >= 40` (`2/3` of `60`) AND `N_days >= 27` (`~2/3` of `40` days).
   - If one arm hits futility at Look $k$, that arm stops (`STOPPED FOR FUTILITY at look k`) while the other continues if it has not hit futility; the entire T-run test stops early iff **both** `RUNNER_PLAIN` and `RUNNER_SNAP` meet the stopping criterion.

2. **Binding futility rule (Conditional Power `< 10%`):**
   At Look $k \in \{1, 2\}$ and for each active arm, run the pre-registered 1-day day-block bootstrap (`B = 10,000`, seed `20261123`) on all clean RTH fires' paired differences $\Delta_{1,k}, \dots, \Delta_{N_k,k}$ accrued through Look $k$ to obtain $\bar{\Delta}_k$, bootstrap standard error $\text{SE}_k$, and $Z_k = \bar{\Delta}_k / \text{SE}_k$ (if $\text{SE}_k = 0$ and $\bar{\Delta}_k \le 0$, set $Z_k = -\infty$). Using fixed information fractions $t_1 = 1/3, t_2 = 2/3$ and the Section 7 final 95%-CI / Holm step-1 critical value $z_{\text{final}} = 1.960$ ($\alpha/2 = 0.025$), compute one-sided conditional power assuming the observed paired effect continues (Lan & Wittes 1988):
   $$\text{CP}_{\text{obs}}(Z_k, t_k) = \Phi\!\left(\frac{Z_k / \sqrt{t_k} - 1.960}{\sqrt{1 - t_k}}\right)$$
   - **Stop that arm for futility iff $\text{CP}_{\text{obs}}(Z_k, t_k) < 0.10$**, which equals **$Z_1 < 0.527$** at Look 1 ($t_1 = 1/3$) and **$Z_2 < 0.996$** at Look 2 ($t_2 = 2/3$).
   - **Justification (why `CP_obs < 10%` rather than `UB_80 < 0.015 * ADR20`):** Because `~80–88%` of fires have $\Delta_i = 0$, the unconditional per-fire `SE` is tiny (`~$0.8–$1.2/fire` at `N ~ 400`, Section 2), so meaningful runner gains (`+$3–$5/fire` unconditional = `+$20–$35/activated`) are below the `$10.2/fire` (`0.015 * RTH ADR20`) house bar. `UB_80 < $10.2/fire` would falsely abort winning T-run variants at Look 1, whereas `CP_obs < 10%` scales directly to each arm's realized paired `SE_k` with zero static dollar cutoffs (`hr-003`).
   - **Why Type-I error cannot inflate:** Because there is no early-success stop, the futility-monitored rejection region is $R_{\text{futility}} = C_1 \cap C_2 \cap R_{\text{fixed}} \subseteq R_{\text{fixed}}$ ($C_k =$ continuation at Look $k$). Under any null $H_0$, $P_{H_0}(R_{\text{futility}}) \le P_{H_0}(R_{\text{fixed}}) \le \alpha$. Futility-only stopping can only lower Type-I error; Holm `m = 2` (retained at `m = 2` even if one arm stops early) and family-wise $\alpha = 0.05$ at the final read require zero upward adjustment. References: Jennison & Turnbull (2000), *Group Sequential Methods with Applications to Clinical Trials*, Ch. 3 (§3.3) & Ch. 10; Lan & Wittes (1988), *Biometrics* 44(2):579–585; Proschan, Lan & Wittes (2006), *Statistical Monitoring of Clinical Trials*, §3.2.

3. **No early-success stop:**
   An interim look can never declare `PASS` or run `EvaluationAccount` promotion checks. Any arm not stopped for futility continues to the Section 6 final read (`>= 2027-01-08` with `N_activated_runners >= 60` and `N_days >= 40`, or 60 clean RTH sessions cap), which stays the only place a pass can be declared ($\alpha = 0.05$ unchanged).

4. **Monitor page disclosure (strictly blind):**
   Until the arm/test ends, the Monitor & Learning page (`SimForwardTestSection.jsx` / `quick-check.html` via `forward_variants_counts.json`) may display **only** blind counts (`fires`, `days`, `t1_touches`, `activated_runners`, `clean_rth_sessions`) and the categorical interim state (`RUNNER_PLAIN` / `RUNNER_SNAP`): `PENDING` (before Look 1), `CONTINUE` (passed Look $k$), or `STOPPED FOR FUTILITY at look k` (`k in {1, 2}`). **Never** display $\bar{\Delta}_k$, $Z_k$, $\text{CP}_{\text{obs}}$, CIs, `p`-values, `P(pass)`, or arm P&L before the test ends.

5. **`co-025` bookkeeping on a futility stop:**
   If an arm stops at Look $k$, log one closing `CONFIRM` look (`scripts/msm/log_look.mjs`), record the claim (`recordClaim()`), and compute realized Holm 80%-power MDE = `3.05 * SE_k` against realized `0.015 * median(RTH ADR20_forward_to_k) * $2/pt` (`~$10.2/fire` historical reference):
   - If `3.05 * SE_k <= 0.015 * ADR20`: record as **one powered null (`co-025` count #1)** for that arm's Head-1-expansion T-run in `docs/IMPROVEMENT_REGISTER_20261104.md` with autopsy and reopen trigger (`co-022`).
   - Otherwise (`3.05 * SE_k > 0.015 * ADR20`): record as **"not shown, stopped early"** (does **not** increment the `co-025` powered-null counter; park with realized MDE and `co-022` salvage/next-step note).
