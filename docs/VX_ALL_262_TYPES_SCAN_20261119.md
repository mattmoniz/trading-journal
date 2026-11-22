# Exploratory Scope Note: Full `262`-Setup-Type `VX2 - VX1` Stress/Contango Stability Scan (`2026-06-29..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `vx_all_262_types_explore_scan_20261119`  
**Window:** `FORWARD` (`2026-06-29..2026-11-18`; `H1 = 06/29..09/08`, `H2 = 09/09..11/18`; `hr-023` sealed `2025-05-17..2026-06-14` untouched).  
**Classification:** **Exploratory Diagnostic Scan Only (NOT Confirmatory Proof).** Scanning `~162`–`262` individual `setup_type`s creates multiple-testing risk; any newly surfaced candidate MUST be registered and validated on prospective `2026-11-19+` trades before promotion.

---

## Stability Filter Rules
1. Evaluate all cluster-primary resolved setups (`TARGET_HIT`/`STOP_HIT`/`TIME_EXPIRED`, `actual_pnl IS NOT NULL`, `REAL_TRADE_FILTER`) with causal 15m-delayed `VX2 - VX1` (`Stress <= P33` vs `Contango >= P67`).
2. For `setup_type`s with `N >= 15`: report **Stress-Winning (`EV_Stress >= +$5/tr`, `Stress - Contango > $0` in BOTH `H1` and `H2`)**, **Contango-Winning (`EV_Contango >= +$5/tr`, `Contango - Stress > $0` in BOTH `H1` and `H2`)**, and **All-Weather (`>= +$5/tr` in BOTH Stress and Contango, positive in `H1` and `H2`)** — alongside exact counts of setups that **lose in both regimes** or **flip signs between `H1` and `H2`**.
