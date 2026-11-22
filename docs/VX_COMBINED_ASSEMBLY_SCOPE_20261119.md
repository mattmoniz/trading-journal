# Scope Note: Combined July–Nov 2026 Assembly Audit (`1 MNQ` Full Stack)

**Date:** 2026-11-19  
**Family / Claim Slug:** `vx_combined_assembly_audit_20261119`  
**Window:** `FORWARD` (`2026-07-15..2026-11-18`; `hr-023` sealed window `2025-05-17..2026-06-14` untouched).  
**Important Classification:** **In-Window Assembly Check (Non-OOS).** Because the individual routing weights/families (`Sim1 Fwd`, `Liq Pull` RTH, `FAILED_SWEEP_REVERSAL`, `OR5_FADES`, `OR30_HIGH_FADE`, `AMT Tell Book C`, `.depth` cues) were surfaced during `2026-06-29..2026-11-18` tests, this script measures how the assembled pipeline behaves operationally at `1 MNQ` on a `$2,000` Trailing-DD account (`Arm 0` Unrouted vs `Arm 1` `VX2 - VX1` Routed vs `Arm 2` Full Stack + `VaR` Veto), NOT as a fresh out-of-sample proof. Prospective `2026-11-19+` trades will provide true OOS validation.

---

## Arms Tested (`1 MNQ`, `$2.00` RT Commission, Sequential 1 Position at a Time)
1. **Arm 0 (`Unrouted Baseline 1 MNQ`):** Sequential 1-position-at-a-time replay across `Sim1 Fwd (12)`, `Liq Pull` RTH, `FAILED_SWEEP_REVERSAL`, `OR5_FADES`, and `OR30_HIGH_FADE` (`2026-07-15..2026-11-18`), no `VX` filtering.
2. **Arm 1 (`Regime-Routed 1 MNQ`):** Same candidate pool routed strictly by causal 15m-delayed `VX2 - VX1`:
   * `VX2 - VX1 <= P33` (Stress/Flat): take `Sim1 Fwd (12)`, `Liq Pull` RTH, `FAILED_SWEEP_REVERSAL`.
   * `VX2 - VX1 >= P67` (Steep Contango): take `OR5_FADES`, `OR30_HIGH_FADE`.
3. **Arm 2 (`Full Stack 1 MNQ`: Regime-Routed + `.depth` Guard + `VAR_VETO`):**
   * Adds causal `.depth` filter on `Liq Pull` RTH (skip Thickest tertile `>= P67` when depth available) and `OR5_FADES` (skip Weakest iceberg tertile `<= P33` when depth available), plus explicit `VAR_VETO` (`Cushion = Equity - HWM + $2,000 < Contract_VaR` using `max(ATR_ratio, VX1_ratio) * (1.25 if spread < 0 else 1.0)`).
4. **Overlap Sub-Window (`2026-10-28..2026-11-18`, `16` days with real `AMT Tell`):** Also shows `Arm 0/1/2` with real `amt_tell_trades` (`V1/split`) + `Book C` flip (`tell_shadow_trades` when active) layered in cleanly.
