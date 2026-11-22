# Pre-Registration: 15-Minute `VX` Nowcaster & Market-Depth Hedging / Iceberg Test (`N1–N5`) (`2026-07-10..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `vx_nowcast_depth_hedge_20261119`  
**Window:** `FORWARD` ONLY (`2026-07-10..2026-11-18`, 101 clean RTH front-month `.depth` sessions; `hr-023` sealed window `2025-05-17..2026-06-14` and the 4 June `NQM6` `.depth` sessions strictly excluded; partial `2026-11-19` excluded).

---

## 1. Data Sources & Causality (`hr-003`, `hr-005`, `cv-118`)
* **True Target & Anchor `VX`:** `/home/mmoniz/trading-journal/scratch/vx_1m_2026_forward.json` (`VX1`, `VX2`, `spread = VX2 - VX1`). For any nowcast target timestamp `t`, only completed `VX` bars `< t - 15m` (plus prior completed `(t - 30m -> t - 15m)` training pairs on the same contract pair) are visible to the model; `VX1(t)` is strictly held out as ground truth for `N1–N2` evaluation only.
* **Real-Time (`0-delay`) `NQ` Bars:** `price_bars_primary` (`symbol = 'NQ'`, `open, high, low, close, bid_volume, ask_volume`, `2026-07-01..2026-11-18`, stamped at bar start ET).
* **Real-Time (`0-delay`) Market Depth:** `scratch/depth_persec_20261021/2026-{07..11}-*.tsv` (`101` clean front-month sessions), aggregated causally to 1-minute ET bars (mean `bid10`, `ask10`, `bid40`, `ask40`, and end-of-minute top-10 queue imbalance `(bid10 - ask10) / (bid10 + ask10)`), paired with rolling 5-day causal medians.
* **Zero Static Thresholds (`hr-003`):** Every cutoff (`quiet |r15| <= P50`, `absorb >= P67` vs `<= P33`, `depth40_ratio <= P33` vs `>= P67`, `ΔVX_now >= P67`, adverse heat `< -0.5 * ATR15`) uses rolling empirical distributions or volatility-scaled multiples, never static dollar/point cutoffs.

---

## 2. Counted Tests (`N1–N5`, Holm-Bonferroni α = 0.10, Day-Blocked Bootstrap `B = 3,000`)
1. **N1 (15-Min `VX1` Nowcaster Accuracy):**
   Across 5-minute RTH checkpoints (`09:50..15:45`, `2026-07-15..2026-11-18`), a causal rolling Ridge regression (`min 200` prior completed 15m pairs `<= t - 15m`, max `500` pairs, zero cross-roll pairs) predicts $\Delta VX1_{t-15\to t}$ from `[t - 15m .. t]` NQ features (`min(0, r15/ATR15)`, `max(0, r15/ATR15)`, `range15/ATR15 - 1`, signed aggressive volume delta normalized by rolling volume, and `log(depth40_t / depth40_{t-15})`). Test paired `|err_delayed| - |err_nowcast|` on `VX1(t)` and report out-of-sample $R^2(\Delta VX1_{15m})$.
2. **N2 (Market Depth on "Quiet" Price Checkpoints):**
   On 5-minute checkpoints where `|r15|` is below its rolling median (`quiet market`), compare:
   * `|err_price_only| - |err_with_depth|`
   * Whether 40-level book thinning (`depth40_ratio <= P33`) or quiet-book imbalance anticipates larger `ΔVX1_{t -> t+15m}` spikes (`>= P67` vs `<= P33`).
3. **N3 (Iceberg Absorption & Book Thinning on Setup Entries):**
   * Causal pre-entry 5-min **Iceberg Absorption Score**: `absorb = (vol_5m / (|close - open|_5m + 0.25 * ATR15)) * (defended_depth10 / rolling_med_depth10)`.
   * **N3a:** On `OR5_FADES` (`RTH`), compare `actual_pnl` when `absorb >= P67` vs `<= P33`.
   * **N3b:** On `Liq Pull` RTH (`|ROC10| >= P95`), compare 30-bar net points when `depth40_ratio <= P33` (Thin Book) vs `>= P67` (Thick Book).
4. **N4 (Mid-Trade Nowcasted `VX` Manager on `Liq Pull` RTH):**
   At `+10m` after entry (`t + 10m`) on `Liq Pull` RTH trades, compare **Baseline (30-bar hold / `2.5 * ATR15` stop)** vs **Mid-Trade Nowcast Manager** (if still open at `+10m`, unrealized move `< 0`, AND Nowcasted $\widehat{\Delta VX1}_{0\to 10m} <= 0$ indicating vol compression/rejection rather than continuation, exit at bar `+10m` close `- 1.0 pt` cost).
5. **N5 (Mid-Trade Nowcasted `VX` Bailout on `AMT Tell`):**
   On closed real `amt_tell_trades` (`V1/split`, `2026-10-28..2026-11-18`), evaluate at `+10m` after `entry_at`: if still open (`exit_bar_start > entry_at + 10m`), unrealized move `< -0.5 * ATR15`, AND Nowcasted $\widehat{\Delta VX1}_{0\to 10m}$ spikes into top tertile (`>= P67`) while delayed `spread <= P33` (Stress), bail out at the `+10m` NQ bar close (`$2.00` RT included) vs riding to `net_dollars`.

---

## 3. Pass / Park Rules
* **PASS:** Day-blocked 95% CI excludes zero and Holm-adjusted `p < 0.10` with `N >= 20` and `>= 10` distinct days (`16` days for `AMT Tell` explicitly flagged directional `< 20d`).
* **NOT SHOWN / PARK:** Report all errors, $R^2$, CIs, and trade effects honestly without editing live execution code.
