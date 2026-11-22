DONE
# Model Spec v3 Design Critique (Job J1)

## 1. Lookahead, Leakage & Causality
1. **[important] FFD roll reset (`3.1`) relies on static `nq_roll_stitches.json` and misses gaps.**
   `scripts/lib/data/nq_roll_stitches.json` ends at `2026-11-21` (breaks live/forward rolls), contains an early metadata anomaly (`2023-03-03` `NQH24->NQM23`), and has a 9-day `hole_min: 13471` (`2025-09-28`) plus `bad_dates`. Also, ADF-selected `d` and any feature scaling fit across folds leak.
   **Fix:** Detect rolls causally from `store.day_meta(d)['code']` (`scripts/msm/store.py:25-49`) rather than static JSON; hard-reset FFD on any contract change OR gap `> 1` trading day / `bad_dates`; fit `d` and standardization strictly inside each fold (`date < fold_test_start`).
2. **[blocker] HMM `predict_proba(X[:t+1])[-1]` (`3.2`) is fragile O(T^2) and breaks on NaNs / refit boundaries.**
   `hmmlearn` `predict_proba(X)` runs full-sequence forward-backward smoothing — passing an un-sliced array leaks future bars silently, `GaussianHMM` crashes on `NaN`s after FFD roll resets, and `rolling P67` of `P(Z_t = k_worst)` mixes posteriors across monthly refits where emission parameters shift. Intraday/same-day GARCH(1,1) refits also leak unless strictly `date < d` (`features2.py:178,209`).
   **Fix:** Implement an explicit O(T) incremental forward filter `alpha_t = normalize((alpha_{t-1} @ A) * emit(x_t))` with a unit test asserting `filter(X[:t+1])[-1] == filter(X)[t]`; carry forward or mask `NaN` segments cleanly without future imputation; fit GARCH on `date < d` (or `ts <= floor(t)-1min`, `cv-118`).
3. **[important] CBOE `OPEN` timing (`6`) and Globex `trade_date` join ambiguity.**
   Historical `<SYM>_History.csv` has no publication timestamp, so assuming CBOE `OPEN` is known at `09:35:00 ET` creates unverifiable backtest-vs-live divergence (`hr-020`, `hr-022`). Separately, in `active_setups` (`hour >= 18`), `1,188` rows store `trade_date > fired_at::date` (`session_date`) while `46` rows store `trade_date = fired_at::date` — naive `iv.trade_date < setup.trade_date` either leaks or drops prior-day `16:15 ET` closes.
   **Fix:** Use prior-session CBOE `CLOSE` everywhere in v1 (including RTH) until live scheduled checks log real `OPEN` publish times; join IV closes by `(fired_at_et_calendar_date - 1 session)` if before `16:15 ET` else `<= fired_at_et_calendar_date` (never via `active_setups.trade_date`).
4. **[blocker] `VaR_hold` (`5.2`) and `leaderboard.py` EV/variance (`5.3`) leak across folds and omit `sigma_ref`.**
   Spec `5.2` scales Q95 MAE by `sigma_eff / sigma_ref` without defining `sigma_ref`, and `scripts/fire_sim/leaderboard.py:542` computes `shrunk_mean` over ALL `clean_unmasked` dates with no `date < cutoff` filter. Feeding full-sample `leaderboard.json` into fold `k` or walk-forward `K_shadow` is direct outcome leakage.
   **Fix:** Compute fold-causal `VaR_hold` as `Q95(mae_pts_i / sigma_i) * sigma_eff` (unit-normalized on training fires `< test_start`) plus Q95 exit slippage (`fills.py:3-5`), and compute fold-scoped `leaderboard` (`date < test_start`) inside Model R backtests.

## 2. Model R: `K_shadow`, `VAR_VETO`, Step-Down & Trailing-Floor Breach
5. **[blocker] `K_shadow` (`5.3`) has a unit mismatch and reads a variance field `leaderboard.py` does not output.**
   `leaderboard.py:228-238,293-307` outputs `shrunk_mean` (`$`) and `post_se` (SE of the *mean*, shrinking as `1/sqrt(N)`), NOT per-trade variance `Var(X_i)`. Plugging `post_se^2` into Kelly blows up `f_kelly` with `N`. Furthermore, raw Kelly `mu / sigma^2` has units `1/$`, so multiplying by `cushion_t / VaR_hold` is dimensionally invalid unless `f_kelly` is explicitly dimensionless risk-share `min(0.25 * mu * VaR_hold / Var_trade, c_max)`.
   **Fix:** Add `trade_sd` (or shrunk per-trade variance) to `leaderboard.py`, define dimensionless risk-share `f_risk = clip(0.25 * shrunk_mean * VaR_hold / trade_var, 0, c_max)` (`c_max in [0.10, 0.15]`), and compute `K_shadow = floor(f_risk * cushion_t / VaR_hold)`.
6. **[blocker] `K_shadow` can still breach the intraday floor, and `VAR_VETO` (`5.3-5.4`) creates a permanent recovery deadlock.**
   Assume `VaR_hold = $120/ct` (60pt Q95 MAE), `c_max = 0.15`, `floor_t = best_EOD - $2,000` (intraday open P&L counts):
   - **Cushion `$2,000`:** `0.15 * 2000 = $300 -> K_shadow = floor(300/120) = 2` (capped at `K_cap`). Safe for one Q95 trade (`-$240`), **but breaches** if `orderSweep.js:278` stacks concurrent setups (up to 10 slots; 4 concurrent trades at `K=2` = 8 MNQ breaching on a 125pt shock) because `5.3` checks `cushion_t` *per trade* without subtracting existing open risk (`total_open_risk + K*VaR_hold <= c_max * cushion_t`), OR if a >Q95 gap exceeds `VaR_hold`.
   - **Cushion `$900`:** `0.15 * 900 = $135 -> K_shadow = floor(135/120) = 1`. Still fires `1` MNQ; if step-down lowered `K_cap` (e.g. `2 -> 1`, not `0`) and 5 concurrent trades each get `K=1` or one trade hits a >Q95 tail, intraday open P&L breaches `$900`.
   - **Cushion `$150`:** `0.15 * 150 = $22.50 < $120 -> K_shadow = 0 -> VAR_VETO`. Actually `VAR_VETO` triggers as soon as `cushion < VaR_hold / c_max` (`$800` here!). Because `floor_t` never lowers, `K = 0` ("trades nothing until cushion recovers", `5.4`) is an **absorbing deadlock**: with 0 trades, `equity_t` can never recover, permanently bricking the account (`reference_prop_account_rules_20261102.md:12`). Meanwhile, any already-open trade whose unrealized loss pushed cushion to `$150` still breaches (`VAR_VETO` only blocks *new* entries).
   **Fix:** (a) Enforce a **portfolio-wide** open-risk budget across all open legs (`sum(open_VaR) + K * VaR_hold <= c_max * cushion_t`); (b) add a hard intraday equity-kill flatten (`equity_t <= floor_t + buffer`) to protect open trades; (c) resolve the `K=0` deadlock explicitly — either treat `VAR_VETO` at 1-MNQ minimum risk (`cushion < VaR_hold`) as a terminal "evaluation halt / human reset" or allow 1 MNQ on highest-tier setups with a hard stop `<= cushion / 2` (never claim `VAR_VETO` "recovers" at `K=0`).

## 3. Model T: Add Gating & `fire_sim.py` Fidelity
7. **[blocker] `fire_sim.py` (`4.3`) is single-fire, single-stage, and drops tick-level MTM paths.**
   Faithfully simulating `T-stop`, `T-run`, and `T-add` (`4.2`) requires 5 changes in `scripts/msm/fire_sim.py` and `scripts/fire_sim/simulate_fires.py`:
   - `fire_sim.py:48-121` (`simulate_fire`): currently finds first `fs`/`ft` on `px[i_fill+1:iend]` (`86-95`) and exits at `t1` (`101-104`). For `T-run`, it must evaluate a causal expansion predicate at `t_t1 = sec[j]`, optionally cancel `t1`, and walk `px[j+1:iend]` to an updated target/stop (plus a floor-preserving stop-snap arm per `cv-035`). `simulate_timed_fire` (`124-185`) and `simulate_volbar_timed_fire` (`201-204`) have no `t1` and need explicit runner/add semantics (does Leg 2 use Leg 1's `volbar_end_sec` `188-198` or its own?).
   - `fire_sim.py:110` & `fills.py:29-30`: `dollars()` charges `$2.00` flat RT commission for 1 MNQ; multi-leg/multi-contract sims must scale `COMMISSION_RT * K_leg`.
   - `fire_sim.py:111-121` & `simulate_fires.py:192-238`: currently only scalar `mae_pts`/`mfe_pts` are returned; must emit a timestamped MTM equity series `(sec, open_pnl_per_ct)` (or 1-min/tick checkpoints) so a chronological **portfolio pass** can track concurrent open trades against `floor_t` (`5.1`) and compute exact `cushion_t` at add time `t_add`.
   - Cross-setup `VACUUM_EXP` + `L_def` coupling (`4.2`): `simulate_fires.py:146-227` iterates fires independently and cannot call Node's `minorDefendedLevelDetector.js` / `majorPivotDefendedBreakDetector.js` (`hr-022`). Must export causal `(ts_created, price, direction)` `VACUUM_EXP` and `L_def` streams from JS (observing `t_add >= ts_created + band.delay_s` and `L_def` strictly between `entry_add` and `stop_add`).

## 4. Model G Test G1: Power, Fold Design & Placebo
8. **[blocker] G1 (`3.3`) is severely underpowered and 66% dependent on `APPROXIMATE` `POC_ROTATION_JOIN`.**
   Read-only count on `active_setups` (`trade_date >= '2026-06-15'`, `origin_status IN ('ACTIVE','SHADOW')`, outside `09:30..15:59 ET`, NO outcome columns read): `641` raw Globex `MARKET_MECHANICS` rows -> `363` excluding `16:00-17:59 ET` (`cv-051`/`cv-058`) -> **`301` clean unmasked fires** (`61` unique `trade_date`s, `2026-09-01..2026-11-20`; **zero** clean rows in `2026-06-15..2026-08-31`).
   - `200 / 301` (`66.4%`) are `POC_ROTATION_JOIN`, flagged `APPROXIMATE` in `leaderboard.py:46-52` (`parity_pnl_corr = 0.464`).
   - Only **`101` non-approximate fires** remain across 5 families (`GLOBEX_FLUSH`: 41, `VACUUM_EXP`: 20, `SWEEP_REVERSAL_OVERNIGHT`: 17, `OVERNIGHT_ORDERFLOW`: 12, `MAJOR_PIVOT_DEFENDED_BREAK`: 11).
   - Pre/post `2026-10-12` (`hr-061`/`hr-063`): `98` pre (`29` days) vs `203` post (`32` days); 3 of 5 non-approx families have `0` fires before `2026-10-12`.
   - With `N=101` non-approx (`N=11..41` per family) and day-clustering + Holm over 5-6 families, per-family 80% MDE is ~$30-$80/trade, far worse than `co-025`'s `0.015 ADR20` (~7pt = $14) ceiling.
   **Fix:** Report `N=101` (trustworthy) and `POC_ROTATION_JOIN` (`N=200`) separately; defer G1 until either live `vxTermStructure.js` + Model G accumulate forward `N` or run G0 on 2023-2025 raw Globex bars first.
9. **[important] G1 fold design (`3.3`) lacks outcome history and `random times` placebo violates `cv-007`.**
   With outcome fires starting `2026-09-01`, monthly walk-forward folds only give 1 month (`Sept`, `N=74`) to pick `k_worst` before crossing `2026-10-12` (`hr-061`), and `k_worst` can drift across monthly HMM refits. Moreover, `"same skip rate at random times"` breaks intraday regime/day clustering (`cv-007`) and setup-mix/hour-of-night confounding.
   **Fix:** Replace `"random times"` with day-block regime permutation within `(session_segment, mm_family)` (`cv-007`) plus a plain `EWMA/GARCH >= rolling P67` baseline (`hr-053`); separate `2026-10-12` folds (`hr-061`).

## 5. Contradictions with `CLAUDE.md` Rules
10. **[important] Multiple rule conflicts require explicit fixes before preregistration:**
    - `hr-057` & `hr-053`: Spec jumps to `active_setups` outcomes (`3.3`) without first validating HMM stability/separation on raw explore Globex bars (`2023-03..2025-05-16`).
    - `hr-061` & `hr-063`: G1 pools across `2026-10-12` and 3 newly-added post-Oct-12 families without split/roster controls.
    - `hr-022`: Spec relies on static `nq_roll_stitches.json` (`3.1`), RTH-only `features.py`/`features2.py` (`3.1`), and Python re-use of JS `L_def` detectors (`4.2`) instead of shared single-source-of-truth helpers.
    - `hr-005`: `VaR_hold` (`5.2`) specifies `$2/pt` but omits `$2` RT commission per contract.
    - `cv-035`: `T-run` (`4.2`) cancels fixed targets without testing a floor-preserving stop-snap arm separately.
    - `cv-007` & `hr-039`: `3.3` uses random-times placebo; `6` proposes prior-close SPX `VIX1D/VIX` (`sigma_IV_floor`) for Globex without Globex-specific validation.

## 6. Three Highest-Value Build-Order Changes (`section 8`)
11. **[important] Reorder `section 8` to fix bottlenecks and stop wasting forward data:**
    1. **Move `vxTermStructure.js` (item 5) UP to run alongside J2/J3:** start tagging every new live/shadow fire with causal VX + Model G states now instead of waiting after J3.
    2. **Insert a raw-bar `G0` check inside J3 (`hr-057`, `hr-053`) before G1 prereg:** validate FFD+GARCH+3-state HMM stability, determinism, and next-hour Globex range/volatility separation on `2023-03..2025-05-16` explore bars; defer G1 until forward non-approx `N` clears MDE.
    3. **Fix Model R (`leaderboard.py` `trade_var` + portfolio open-risk + `VAR_VETO` escape) and split `fire_sim` (`4.3`) into Stage A (`T-stop`/`T-run` + MTM path for Model R shadow logger) before Stage B (`T-add` multi-leg + `L_def` bridge), deferring J2 (CBOE IV) until Model R shadow logging is live.**
