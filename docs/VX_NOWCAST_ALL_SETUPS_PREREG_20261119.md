# Pre-Registration: 15-Min `VX` Nowcast Bridge vs Plain Delayed `VX` Across **ALL** Setup Families (`2026-07-15..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `vx_nowcast_all_setups_20261119`  
**Window:** `FORWARD` ONLY (`2026-07-15..2026-11-18`, strictly inside forward era after `2026-07-01..07-14` Nowcaster warmup; `hr-023` sealed window `2025-05-17..2026-06-14` untouched; partial `2026-11-19` excluded).

---

## 1. Population & Causal Setup
* **Population:** Every `active_setups` row matching `REAL_TRADE_FILTER`, `is_cluster_primary = true`, `resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')`, `actual_pnl IS NOT NULL`, `trade_date` in `2026-07-15..2026-11-18`.
* **Features:** Causal dual Ridge Nowcaster (`spread_nowcast` + `vx1_nowcast` using strictly prior completed pairs `<= t - 15m` + `0-delay` NQ features over `[t - 15m .. t]`) vs Plain 15m-Delayed (`spread_delayed`, `vx1_delayed`).

---

## 2. Counted Tests (`A1–A5`, Holm-Bonferroni α = 0.10, Day-Blocked Bootstrap `B = 3,000`)
On each setup class, evaluate:
1. **Does Nowcasted `Spread` (`Stress <= P33` vs `Steep >= P67`) improve separation over Delayed `Spread`?**
2. **Paired daily P&L difference `(Nowcast-Filtered - Delayed-Filtered)`** using the class's best regime direction:
   * **A1 (`LEVEL` RTH):** Filter for `Steep Contango` (`>= P67`).
   * **A2 (`GLOBEX_LEVEL`):** Filter for `Stress/Flat` (`<= P33`).
   * **A3 (`MARKET_MECHANICS` ex-Tell/Vac):** Filter for `Stress/Flat` (`<= P33`).
   * **A4 (`STRUCTURE`):** Filter for `Steep Contango` (`>= P67`).
   * **A5 (`ALL PRIMARY POOLED` — `Nowcasted VX1 <= P33` vs `Delayed VX1 <= P33`):** Filter for lower `VX1`.

**Comprehensive Family Table (Exploratory, `N >= 40` and `days >= 15`):** Automatically group ALL `setup_type`s by base family (stripping `_LONG/_SHORT/_OVERNIGHT` or exact family prefix) and report `Delayed Stress`, `Delayed Contango`, `Nowcast Stress`, `Nowcast Contango`, `Nowcast-vs-Delayed` delta, and `Holm` / `raw p` + halves stability!
