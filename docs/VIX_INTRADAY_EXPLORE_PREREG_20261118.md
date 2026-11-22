# Pre-Registration: Intraday `VIX_CGI` & `NQ` Replay Test (EXPLORE `2025-02-14..2025-05-16`)

**Date:** 2026-11-18  
**Family / Claim Slug:** `vix_intraday_runner_var_20261118`  
**Window:** `EXPLORE` ONLY (`2025-02-14` to `2025-05-16`; warmup bars `2025-01-15..2025-02-27`, outcomes scored strictly `2025-02-28..2025-05-16`).  
**Sealed-Window Guard (`hr-023`):** The remainder of `/mnt/c/SierraChart/Data/VIX_CGI.scid` (`2025-05-17..2025-10-17`) lies inside `2025-05-17..2026-06-14` and is **NOT** read by this script (`ts < '2025-05-17'` enforced at data-load time).

---

## 1. Data & Causality (`hr-003`, `hr-005`, `cv-118`)
* **Futures Data:** `price_bars_primary` (`symbol = 'NQ'`, 1-minute bars stamped at bar **start** in naive ET).
* **Implied Vol Data:** `/mnt/c/SierraChart/Data/VIX_CGI.scid` (UTC ticks converted with DST-aware America/New_York offset to 1-minute bars stamped at bar **start** in naive ET, using closing print of the last completed tick strictly `< entry_bar_start`).
* **Zero Static Thresholds (`hr-003`):** Every volatility rank, `|ROC10|` trigger cutoff, and 15-minute `ΔVIX` cutoff uses rolling past-only empirical percentiles (`P33`, `P67`, `P95`) computed strictly on completed bars `< t`.
* **Session Scope:** RTH entries `09:35..15:00 ET` (`09:30..09:34` excluded per `cv-057`), hard flat at `15:55 ET`.
* **Costs & Sizing:** `$2.00` per NQ point (`1 MNQ`), `$2.00` round-trip commission (`1.0 pt` subtracted per trade). Ambiguous intra-bar stop/target conflicts resolve conservatively (`STOP` first).

---

## 2. Counted Tests (`4`, Holm-Bonferroni α = 0.10, Day-Blocked Bootstrap, 3,000 Resamples)
1. **T1 (Forward Turbulence Forecast):** Across 15-minute RTH checkpoints (`09:45..15:00`), compare next-30-min realized NQ range / `ATR15` when `iv_rv_spread = z(VIX) - z(ATR15)` is in top tertile (`>= P67`) vs bottom tertile (`<= P33`).
2. **T2 (Hanging On to Momentum Winners via Live `Δ15m VIX`):** On non-overlapping (`1` open position at a time) RTH `|ROC10| >= P95` continuation trades (`stop = 2.5 * ATR15`), compare **Arm A (Fixed 30-bar exit)** vs **Arm B (Hold winning position up to 90 bars with trailing stop if `Δ15m VIX >= P67`, else exit at bar 30)**. Primary stat: mean paired `(Arm B - Arm A)` pts/trade (`$2/pt`, net `-1.0 pt` cost).
3. **T3 (Fade / Bank When `Δ15m VIX` Crushes):** On the same non-overlapping RTH `|ROC10| >= P95` spikes, compare 30-bar mean-reversion/fade return when `Δ15m VIX <= P33` (IV crushing) vs `Δ15m VIX >= P67` (IV expanding).
4. **T4 (Trailing-DD `$2,000` Prop Simulator — Trailing ATR Sizing vs Causal `VIX` Floor):** Compare dynamic VaR drawdown-buffer sizing (`Cushion = Equity - HWM + $2,000`, `Contract_VaR` using `NQ ATR` alone vs `max(ATR_ratio, VIX_ratio)` floor, explicit `VAR_VETO` when `K < 1`), measuring bar-by-bar intraday MFE/MAE trailing drawdown, breaches, and Calmar ratio.

## 3. Pass / Park Rules
* **PASS (Exploratory Lead):** Day-blocked 95% CI excludes zero and Holm-adjusted `p < 0.10` with `N >= 20` and `>= 8` distinct dates. Must still replicate on `2026-FRESH` before any shadow or live wiring.
* **NOT SHOWN / PARK:** Report MDE and subgroup breakdown cleanly without changing live code.
