# Pre-Registration: Extended Validation of Delayed `VX` Term Structure (`V1–V6`) (`2026-06-15..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `vx_extended_validation_20261119`  
**Window:** `FORWARD` ONLY (`2026-06-15` to `2026-11-18`; rolling `VX` quantiles warmed up `2026-06-15..2026-06-26`, scored `2026-06-29..2026-11-18`; `hr-023` sealed window `2025-05-17..2026-06-14` strictly untouched; partial `2026-11-19` excluded).

---

## 1. Data, Causality & Feature Construction (`hr-003`, `hr-005`, `cv-118`)
* **Delayed `VX` Store:** `/mnt/c/SierraChart-DTC/Data/VX*_FUT_CFE.scid` cached via `/home/mmoniz/trading-journal/scratch/vx_1m_2026_forward.json`, using strict 15-minute delay (`bar_start < floorMinute(t) - 15m`) and forward-only RTH-volume/expiry contract roll schedule.
* **Rolling Quantiles (5-min checkpoint window, up to 20 trading days prior, min 60 checkpoints):**
  * `vx1` (`P33`, `P50`, `P67`)
  * `spread = vx2 - vx1` (`P33` = Stress/Flat, `P67` = Steep Contango)
  * `dSpread30 = spread(t_vx) - spread(t_vx - 30m)` (`P33`, `P67`), computed strictly when both timestamps share the exact same `(c1, c2)` contract pair (`contract-roll guard`).
* **Costs & Ties:** `$2.00` per NQ point (`1 MNQ`), `$2.00` round-trip commission (`-1.0 pt` per trade); conservative `STOP`-first intra-bar resolution.

---

## 2. Counted Tests (`V1–V6`, Holm-Bonferroni α = 0.10, Day-Blocked Bootstrap `B = 3,000`)
1. **V1 (`Sim1 Fwd (12)` Rigor & Concentration Check):**
   On all `SIM_FORWARD_TEST` (`12` types) rows from `active_setups` (`REAL_TRADE_FILTER`, `is_cluster_primary = true`, `resolution IN ('TARGET_HIT','STOP_HIT','TIME_EXPIRED')`, `actual_pnl IS NOT NULL`, `2026-06-29..2026-11-18`):
   * Verify Stress/Flat (`spread <= P33`) minus Steep Contango (`spread >= P67`) after **dropping the top 5 Stress days** (`top-5-day removed` test) and report **top-5-day profit share** (`< 35%` concentration rule) + per-type breakdown across all 12 `Sim1 Fwd` streams.
2. **V2 (`AMT Tell` Shadow Books `A–F` Under Stress vs Contango):**
   Join `tell_shadow_trades` (`book IN ('A','B','C','D','E','F')`, `status = 'CLOSED'`) with `amt_tell_trades` on `tell_trade_id` (`trade_date < '2026-11-19'`) to inspect whether any override/flip/edge-stop book (`B–F`) beats `Book A` paired inside `Stress/Flat (spread <= P33)` (`~12` days — flagged directional `<20d`).
3. **V3 (`Turn Signal` — `turn_signal_events`):**
   On resolved `turn_signal_events` (`outcome_at IS NOT NULL`, `net_stop25 IS NOT NULL`, `trade_date < '2026-11-19'`), compare `Steep Contango` vs `Stress/Flat` mean `net_stop25` (and `net_nostop`) (`~7` days — flagged directional `<10d`).
4. **V4 (`Argon Fast-Flow` — `argon_vacuum_shadow`):**
   On resolved `argon_vacuum_shadow` (`outcome_at IS NOT NULL`, `fwd_30 IS NOT NULL`, net of `1.0 pt` cost = `fwd_30 - 1.0`, `trade_date < '2026-11-19'`), compare `Steep Contango` vs `Stress/Flat` for `FFC` (and report `CAND` `N=3`) (`~7` days — flagged directional `<10d`).
5. **V5 (`Liq Pull` `bar6` Early-Exit Coupling — `vacuum_live_events`):**
   On resolved `vacuum_live_events` with `b6_status IN ('DETERIORATING', 'RECOVERING')` (`trade_date < '2026-11-19'`), measure `(b6_net_b - b6_net_a)` and `(b6_net_c - b6_net_a)` across `b6_status` and test whether cutting `DETERIORATING` trades early at bar 6 inside `Steep Contango` vs `Stress/Flat` improves points (`~7–9` days — flagged directional `<10d`).
6. **V6 (Intraday Curve-Flattening Velocity `dSpread30` + Regime-Routed `$2,000` Trailing-DD `VaR` Prop Simulator):**
   * **V6a:** On `Sim1 Fwd (12)` and `Liq Pull` RTH (`2026-06-29..2026-11-18`), compare `dSpread30 <= P33` (fast curve flattening/inversion) vs `>= P67` (curve steepening).
   * **V6b:** Run the `$2,000` Trailing-DD Prop Simulator (`1–3 MNQ` dynamic sizing, `Cushion = Equity - HWM + $2,000`, `Contract_VaR`, `VAR_VETO` when `K < 1`) across `2026-06-29..2026-11-18` on:
     1. **Unrouted Portfolio** (`Liq Pull` RTH + `OR5_FADES` + `Sim1 Fwd (12)` `active_setups` — non-overlapping 1 position at a time)
     2. **Regime-Routed (ATR-only VaR):** Take `Liq Pull` RTH & `Sim1 Fwd (12)` ONLY when `!spSteep` (`spread <= P33` or mid? Specifically causal `spread <= P33` Stress/Flat), and take `OR5_FADES` ONLY when `spSteep` (`spread >= P67`).
     3. **Regime-Routed (Delayed-VX Floor VaR):** Same routed trades, with `Contract_VaR` floored by `max(ATR_ratio, VX1_ratio) * (1.25 if spread < 0 else 1.0)`.

---

## 3. Pass / Park Rules
* **PASS:** Day-blocked 95% CI excludes zero and Holm-adjusted `p < 0.10` with `N >= 20`, `>= 10` distinct days, and top-5-day profit share `< 35%` (or positive expectation remaining after removing top 5 days).
* **DIRECTIONAL / UNDERPOWERED:** Samples with `< 10`–`20` distinct days (`V2–V5`) are explicitly marked directional-only, never overstated.
* **NOT SHOWN / PARK:** Report all estimates, CIs, and concentration shares honestly.
