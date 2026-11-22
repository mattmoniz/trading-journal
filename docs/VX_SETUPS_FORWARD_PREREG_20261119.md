# Pre-Registration: Delayed `VX` Futures (`15-min` Lag + Term Structure) Across All Major Setup Families (`2026-06-29..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `vx_setups_delayed_forward_20261119`  
**Window:** `FORWARD` (`2026-06-15..2026-11-18`; rolling `VX` percentiles warmed up `2026-06-15..2026-06-26`, scored `2026-06-29..2026-11-18`; `hr-023` sealed window `2025-05-17..2026-06-14` untouched; partial `2026-11-19` excluded).

---

## 1. Data, Causality & Filters (`hr-003`, `hr-005`, `cv-118`, `REAL_TRADE_FILTER`)
* **Setups:** `active_setups` filtered by canonical `REAL_TRADE_FILTER`, `is_cluster_primary = true`, `resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')`, `actual_pnl IS NOT NULL`, `fired_at` within `2026-06-29..2026-11-18` (strictly `created_at` / causal `fired_at`, no late-fill/MTM/backfill rows).
* **Delayed `VX` Feature Store:** Exact same `scratch/vx_1m_2026_forward.json` causal store as `vx_futures_delayed_forward_20261119`: strictly `t_vx < floorMinute(fired_at) - 15 minutes`, forward-only RTH-volume/expiry contract roll guard, rolling 20-day `P33`/`P67` tertiles on `VX1` and `term_spread = VX2 - VX1`.

---

## 2. Counted Tests (`6`, Holm-Bonferroni α = 0.10, Day-Blocked Bootstrap, 3,000 Resamples)
1. **S1 (`Sim1 Fwd (12)`):** `Steep Contango (term_spread >= P67)` vs `Stress/Flat (term_spread <= P33)` mean `actual_pnl` (`$`).
2. **S2 (`LEVEL` RTH — `VALUE_FADE` during `09:30..16:00`):** `Steep Contango` vs `Stress/Flat` mean `actual_pnl` (`$`).
3. **S3 (`GLOBEX_LEVEL`):** `Steep Contango` vs `Stress/Flat` mean `actual_pnl` (`$`).
4. **S4 (`MARKET_MECHANICS` from `active_setups`, ex-Tell/Vac):** `Steep Contango` vs `Stress/Flat` mean `actual_pnl` (`$`).
5. **S5 (`STRUCTURE`):** `Steep Contango` vs `Stress/Flat` mean `actual_pnl` (`$`).
6. **S6 (`VX1 Level High vs Low` across ALL real primary setups pooled):** `VX1 <= P33` vs `VX1 >= P67` mean `actual_pnl` (`$`).

*Also reported descriptively (exploratory subgroup table, not counted separately):* Individual active/notable setup families with `N >= 40` and `>= 15` distinct days (`STOP_SWEEP`, `FAILED_SWEEP_REVERSAL`, `STACK_VOL_BREAK_LIVE`, `POC_ROTATION_JOIN`, `GLOBEX_VWAP_FADE`, `PD_VAL/VAH`, `IB_HIGH/LOW/MID`, `OR5_*`, `RTH_FLUSH`).

---

## 3. Pass / Park Rules
* **PASS:** Day-blocked 95% CI excludes zero and Holm-adjusted `p < 0.10` with `N >= 20` and `>= 10` distinct days, plus positive stability check (`first half` vs `second half` same sign).
* **NOT SHOWN / PARK:** Report exact estimates, `N`, days, and CIs cleanly without cherry-picking.
