# Pre-Registration: Does the 15-Min `VX` Nowcast Bridge Improve Setup Selection & Rigor? (`B1–B5`) (`2026-07-15..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `vx_nowcast_entry_bridge_20261119`  
**Window:** `FORWARD` ONLY (`2026-07-15..2026-11-18`, strictly inside forward era after `2026-07-01..07-14` Nowcaster warmup; `hr-023` sealed window `2025-05-17..2026-06-14` untouched; partial `2026-11-19` excluded).

---

## 1. Causal Nowcast Entry Bridge (`hr-003`, `hr-005`, `cv-118`)
* **Anchors & Targets:** Uses `scratch/vx_1m_2026_forward.json` (`VX1`, `VX2`, `spread = VX2 - VX1`) and `price_bars_primary` (`NQ`, `2026-07-01..2026-11-18`).
* **Dual Rolling Ridge Models (5 features from `0-delay` NQ over `[t - 15m .. t]`):**
  `priceX = [1, min(0, r15/ATR15), max(0, r15/ATR15), range15/ATR15 - 1, signed_delta / vol15]`
  Trained strictly on up to 500 prior completed 15m pairs whose outcomes arrived `<= t - 15m` (same contract pair `(c1, c2)`):
  1. `wVx1` -> predicts $\widehat{\Delta VX1}_{15m}$, giving $\widehat{VX1}(t) = VX1(t - 15m) + \widehat{\Delta VX1}_{15m}$
  2. `wSpread` -> predicts $\widehat{\Delta \text{Spread}}_{15m}$, giving $\widehat{\text{Spread}}(t) = \text{Spread}(t - 15m) + \widehat{\Delta \text{Spread}}_{15m}$
* **Classification:** Same causal rolling 20-day `P33`/`P67` quantiles (`sp_p33`, `sp_p67`, `vx1_p67`).

---

## 2. Counted Tests (`B1–B5`, Holm-Bonferroni α = 0.10, Day-Blocked Bootstrap `B = 3,000`)
1. **B1 (`Nowcasted Spread Accuracy`):** Across 5m RTH checkpoints (`09:50..15:45`), test paired `|err_delayed_spread| - |err_nowcast_spread|` and report `R²(ΔSpread_15m)`.
2. **B2 (`Sim1 Fwd (12)` — Nowcasted vs Delayed Stress Filter):**
   Compare taking `Sim1 Fwd (12)` when `spread_nowcast <= P33` vs `spread_delayed <= P33` (`paired` daily net `$` difference + `Stress - Contango` spread, top-5-day concentration, and halves stability).
3. **B3 (`Liq Pull` RTH — Nowcasted vs Delayed Stress Filter):**
   Compare taking `Liq Pull` RTH (`|ROC10| >= P95`, 30-bar hold, `2.5 * ATR15` stop, `-1.0 pt` cost) when `spread_nowcast <= P33` vs `spread_delayed <= P33` (`paired` daily net points difference).
4. **B4 (`OR5_FADES` — Nowcasted vs Delayed Steep Contango Filter):**
   Compare taking `OR5_FADES` when `spread_nowcast >= P67` vs `spread_delayed >= P67` (`paired` daily net `$` difference).
5. **B5 (`AMT Tell` `V1/split` — Nowcasted vs Delayed Stress Refire Guard, `16d` directional):**
   Compare the `T2` bad-refire guard (`skip 2nd+ trade when spread <= P33 && vx1 >= P67`) using **Nowcasted** `(spread_hat, vx1_hat)` vs **Delayed** `(spread, vx1)` (`paired` daily net `$` difference).

---

## 3. Pass / Park Rules
* **PASS:** Day-blocked 95% CI excludes zero and Holm-adjusted `p < 0.10` with `N >= 20` and `>= 10` distinct days (`B5` flagged directional `< 20d`).
* **NOT SHOWN / PARK:** If Nowcasted filtering adds zero or negative delta over plain 15m-Delayed `VX2 - VX1`, state clearly that plain delayed `VX2 - VX1` is already sufficient without extra Nowcast complexity.
