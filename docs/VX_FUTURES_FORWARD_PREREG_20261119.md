# Pre-Registration: Delayed `VX` Futures (`15-min` Lag + Term Structure + Roll Guard) Forward Test (`2026-06-15..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `vx_futures_delayed_forward_20261119`  
**Window:** `FORWARD` ONLY (`2026-06-15` to `2026-11-18`).  
**Sealed-Window Guard (`hr-023`):** Zero bars, warmups, or outcomes are read from `2025-05-17..2026-06-14` (`ts >= '2026-06-15'` and `ts < '2026-11-19'` enforced at load time). Warmup rolling percentiles run strictly inside `2026-06-15..2026-06-26`; full-window replay outcomes start `2026-06-29` (`~100` trading days). Partial today (`2026-11-19`) is excluded.

---

## 1. Data, Causality, `15-min` Delay & Contract-Roll Guard (`hr-003`, `hr-005`, `cv-118`)
* **Futures Data (`NQ`):** `price_bars_primary` (`symbol = 'NQ'`, 1-minute bars stamped at bar **start** in naive ET, `2026-06-15..2026-11-18`).
* **Implied Volatility Data (`VX` Futures):** Tick `.scid` files `/mnt/c/SierraChart-DTC/Data/VX{N,Q,U,V,X,Z}26_FUT_CFE.scid` + `VXF27_FUT_CFE.scid`, converted from UTC ticks via DST-aware `America/New_York` (`2026-03-08 07:00 UTC..2026-11-01 06:00 UTC`) to 1-minute close bars stamped at bar **start** in naive ET.
* **Strict `15-min` Delay (`t_vx < floorMinute(t) - 15 min`):** For any decision at timestamp `t`, only completed `VX` 1-minute bars strictly before `floorMinute(t) - 15 minutes` are visible (latest bar within 60 minutes prior).
* **Deterministic Forward-Only Contract-Roll Guard:**
  * Ordered chain of `(VX1, VX2)` pairs: `(VXN26, VXQ26) -> (VXQ26, VXU26) -> (VXU26, VXV26) -> (VXV26, VXX26) -> (VXX26, VXZ26) -> (VXZ26, VXF27)`.
  * Roll forward permanently (never roll backward) at `18:00 ET` on the first day where `VX_{k+1}`'s completed RTH (`09:30..16:00`) volume exceeds `VX_k`'s RTH volume, or 3 trading days before `VX_k` expiration (`VXN26`: Jul 22, `VXQ26`: Aug 19, `VXU26`: Sep 16, `VXV26`: Oct 21, `VXX26`: Nov 18).
  * `term_spread = VX2(t_vx) - VX1(t_vx)` is computed strictly within the same locked `(k, k+1)` pair at the same delayed timestamp.
  * Any `ΔVX1` difference requires both `t_vx` and `t_vx - lookback` to reside on the **same contract `k`** (otherwise null; never diff across a contract roll).
* **Zero Static Thresholds (`hr-003`):** `VX1_rank`, `term_spread` tertiles (`P33`, `P67`), `|ROC10|` trigger (`P95`), and `ATR15` baseline ratios are computed strictly from past rolling distributions (`min 300` bars / up to `20` trading days prior to `t`). *(Exception: `term_spread < 0` is a mathematical structural boundary between backwardation and contango, zero slope/inversion point, tested alongside empirical `P33`/`P67` tertiles.)*
* **Costs & Sizing:** `$2.00` per NQ point (`1 MNQ`), `$2.00` round-trip commission (`1.0 pt` subtracted per trade). Ambiguous intra-bar stop/target ties resolve conservatively (`STOP` first).

---

## 2. Counted Tests (`5`, Holm-Bonferroni α = 0.10, Day-Blocked Bootstrap, 3,000 Resamples)
1. **T1 (`AMT Tell` — Delayed `VX` Level & Term-Structure Conditioning):**
   On all real closed `amt_tell_trades` (`book = 'V1'`, `bar_rule = 'split'`, `2026-10-28..2026-11-18`, `$2.00` RT already in `net_dollars`), compare mean `net_dollars` in **Flat/Backwardated (`term_spread <= P33`)** vs **Steep Contango (`term_spread >= P67`)** (and report `VX1 >= P67` vs `VX1 <= P33` as subgroup diagnostic). Flag `days < 20` if fewer than 20 trading days exist.
2. **T2 (`AMT Tell` — Bad-Refire / Stress Guard via Delayed `VX`):**
   On `amt_tell_trades` (`V1/split`), compare **Baseline (Take All `V1/split`)** vs **Delayed-VX Refire Guard** (after the day's first trade, skip subsequent refires when `term_spread <= P33` AND `VX1 >= P67` — i.e., stressed/flattening vol regime). Primary metric: paired session-level net P&L difference and max intraday give-back from peak (`$`).
3. **T3 (`Liq Pull` — `2026-06-29..2026-11-18` Full Replay + `vacuum_live_events` Cross-Check):**
   On non-overlapping (`1` open position per `RTH` / `GBX` track) `|ROC10| >= P95` continuation trades (`stop = 2.5 * ATR15`, `30-bar` hold or session flat `09:29:50` / `15:55`, `-1.0 pt` RT cost), compare net points in **`term_spread <= P33` (stress/flattening)** vs **`term_spread >= P67` (contango)** separately for RTH and Globex, plus directional cross-check on real logged `vacuum_live_events` (`2026-11-09..2026-11-18`).
4. **T4 (`VaR Drawdown Control` — `$2,000` Trailing-DD Prop Simulator, `2026-06-29..2026-11-18`):**
   On the full `Liq Pull` forward stream (`1–3 MNQ` dynamic sizing, `Cushion = Equity - HWM + $2,000`, `Contract_VaR = 3.0 * ATR15 * $2`, explicit `VAR_VETO` when `Cushion < Contract_VaR`), compare:
   * **Arm A (ATR-only VaR + `VAR_VETO`)**
   * **Arm B (Delayed `VX1` + Backwardation Floor + `VAR_VETO`: `scale_var = max(ATR_ratio, VX1_ratio) * (1.25 if term_spread < 0 else 1.0)`)**
   Measure intraday MFE/MAE trailing DD, `$2,000` breach count, net `$` P&L, and Calmar ratio (`Net / MaxDD`) (plus paired replay on the `2026-10-28..2026-11-18` `AMT Tell` + `Liq Pull` overlap window).
5. **T5 (`Forward Turbulence Verification` — Does Delayed `VX` Still Predict Next-30m NQ Range Inside Matched ATR Buckets?):**
   Across 15-minute RTH checkpoints (`09:45..15:00`, `2026-06-29..2026-11-18`), split `ATR15` into rolling tertiles (`Low / Mid / High`) and test within-bucket difference in next-30-min NQ range (`pts`) when delayed `VX1 >= P67` vs `VX1 <= P33` (and `term_spread <= P33` vs `>= P67`).

---

## 3. Pass / Park Rules
* **PASS (Forward Evidence):** Day-blocked 95% CI excludes zero and Holm-adjusted `p < 0.10` with `N >= 20` and `>= 10` distinct days (and for `T4`, strictly lower max trailing DD or higher Calmar with zero extra breaches).
* **DIRECTIONAL / UNDERPOWERED:** `N >= 20` but `< 10`–`20` distinct days (e.g., 16-day `amt_tell_trades` / 9-day `vacuum_live_events`) — report explicitly as directional/insufficient days rather than overclaiming.
* **NOT SHOWN / PARK:** Report exact estimates and CIs honestly without modifying live code.
