# Pre-Registration: Setup-Free Bar-Level Pivot Entries vs. Matched Random Minutes (`2026-07-15..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `setup_free_pivot_detection_20261119`  
**Window:** `FORWARD` (`2026-07-01..2026-11-18` warmup `2026-07-01..2026-07-14`, evaluation `2026-07-15..2026-11-18`; `H1 = 07/15..09/14`, `H2 = 09/15..11/18`). `hr-023` sealed window `2025-05-17..2026-06-14` strictly untouched.

---

## 1. Execution, Costs & Causality (`hr-003`, `hr-005`)
* **No formal setup required:** Any 1-minute bar meeting causal trigger criteria opens at `bars[i + 1].o` (`30`-bar cooldown after exit, conservative stop-first inside each bar, `$2.00` RT commission per `1 MNQ`).
* **Symmetry & Exits:** Fixed symmetric causal `2.5 × ATR15` stop and `2.5 × ATR15` target, or `30`-bar close (capped before RTH close `15:55` / Globex end `09:25`).
* **Control Benchmark:** Every signal is compared paired-by-day against **matched random minutes** in the *same session window (`RTH` / `Globex`) and `VX` regime* (median outcome across `20` seeded random draws per trade date, evaluated with exact same exit/cost rules so drift and volatility scaling cancel!).
* **Causal Rolling Cutoffs (`hr-003`):** Zero hardcoded thresholds; all quantiles (`P33`, `P67`, `P85`, `P90`) computed strictly from prior completed bars before updating the rolling buffer.

---

## 2. Counted Tests (`4`, Holm-Bonferroni α = 0.10, Day-Blocked Bootstrap, 3,000 Resamples)
1. **P1 (`RTH Contango Absorption Fade`):** `09:35..15:25 ET`, `VX2 - VX1 >= P67`, 5m push `>= P85`, counter-side `.depth` iceberg absorption `>= P67`; fade (`dir = -sign(move5)`) minus matched-regime random RTH control (`$`).
2. **P2 (`RTH Stress Thin-Book Push`):** `09:35..15:25 ET`, `VX2 - VX1 <= P33`, 5m push `>= P85`, 40-level `.depth` thin book (`<= P33`); go-with (`dir = +sign(move5)`) minus matched-regime random RTH control (`$`).
3. **P3 (`Globex Stress VWAP-Stretch Hook`):** `18:30..09:20 ET`, `VX2 - VX1 <= P33`, `|C - gVWAP| / ATR15 >= P90` + counter-close rejection bar (`dir = sign(gVWAP - C)`) minus matched-regime random Globex control (`$`).
4. **P4 (`Globex Contango VWAP-Stretch Hook`):** Same as `P3` in `VX2 - VX1 >= P67` minus matched-regime random Globex control (`$`).

---

## 3. Pass Bar
* **PASS:** Signal net `$` > `$0`, beats matched random-minute control (`Holm p < 0.10`, 95% CI > 0), and keeps positive sign in both `H1` (`07/15..09/14`) and `H2` (`09/15..11/18`). Otherwise `NOT SHOWN` — do not deploy setup-free entries.
