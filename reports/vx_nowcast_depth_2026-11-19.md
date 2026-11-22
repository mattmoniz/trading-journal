# 15-Minute `VX` Nowcaster & Market-Depth Hedging / Iceberg Test (`N1–N5`) (`2026-07-10..2026-11-18`)

* **Pre-Registration:** `docs/VX_NOWCAST_AND_DEPTH_HEDGE_PREREG_20261119.md`
* **Script:** `scripts/backtest_vx_nowcast_depth_20261119.mjs` (`scratch/build_depth_1m_cache_20261119.py`)
* **Window:** `FORWARD` (`2026-07-10..2026-11-18`; `82` clean RTH front-month `.depth` dates, `91` total RTH eval days `2026-07-15..2026-11-18`; `hr-023` sealed window and June `NQM6` depth files excluded)
* **Look Ledger:** `vx_nowcast_depth_hedge_20261119` (`FORWARD`, `5` counted tests, Holm-Bonferroni α = 0.10, 3,000 day-blocked bootstrap resamples)

---

## Executive Summary

1. **15-Minute `VX` Nowcaster Works (`N1` PASSED, `Holm p = 0.000`):** Across `6,596` checkpoints (`91` days), a causal rolling Ridge model trained solely on completed delayed prints (`<= t - 15m`) + live `0-delay` NQ returns/range/delta explains **`37.92%` (`R² = 0.3792`)** of the missing 15-minute `ΔVX1` variance and cuts `VX1` level Mean Absolute Error by **`15.5%`** (`0.0756 -> 0.0639`, paired reduction `0.0117`, `95% CI [0.0055, 0.0180]`). Adding NQ `.depth` 40-level book changes slightly reduced out-of-sample $R^2$ (`0.3792 -> 0.3590`).
2. **Market Depth Cannot See "Silent" VIX Options Hedges (`N2` NOT SHOWN):** On `2,818` quiet NQ checkpoints (`79` days), `.depth` neither improved `VX1` nowcasting (`-0.00006`, `p = 0.638`) nor predicted future 15-minute `VX1` spikes (`+0.0046`, `p = 0.492`, `Holm p = 0.738`). Institutional option/VIX hedges execute on CBOE/OTC rather than visibly on the CME NQ DOM before price moves.
3. **Market Depth Shows Local Iceberg & Thin-Book Physics (`N3` Exploratory / Borderline):**
   * **`N3a` (`OR5_FADES` Iceberg Absorption, `55` days):** High absorption (`>= P67`, `n=178`) earned **`+$5.29/tr`** vs **`-$8.32/tr`** when weak (`n=144`) — diff **`+$13.61/tr`** (`[-$0.63, +$28.07]`, `raw p = 0.057`, `Holm p = 0.229`).
   * **`N3b` (`Liq Pull` RTH Thin Book, `76` days):** Thin 40-level book (`<= P33`, `n=159`) earned **`+6.95 pt/tr`** vs **`-7.93 pt/tr`** on Thick books (`n=153`) — diff **`+14.88 pt/tr`** (`[-3.13, +34.04]`, `raw p = 0.101`).
4. **Mid-Trade `+10m` Nowcasted `VX` Exits (`N4`, `N5` — NOT SHOWN):**
   * **`N4` (`Liq Pull` RTH, `N=572`, `90d`):** Cutting `108` losing trades when Nowcasted `ΔVX1 <= 0` shifted mean from `+0.16` to `+1.22 pt/tr` (`+1.06 pt/tr`, `[-0.78, +2.86]`, `raw p = 0.268`, `Holm p = 0.738`).
   * **`N5` (`AMT Tell`, `N=104`, `16d`):** Extreme bailout triggered only **`2` times**, saving **`+$478.00`** on those 2 trades (`-$813.50 -> -$335.50`, `+$4.60/tr` overall, `p = 0.246`, `Holm p = 0.738`).

---

## Detailed Results

| Test | Sample (Days) | Comparison / Effect | 95% Day-Blocked CI | Raw `p` | Holm `p` | Status |
|---|---|---|---|---|---|---|
| **N1: 15m `VX1` Nowcaster** | `6,596` (`91d`) | MAE `0.0756 -> 0.0639` (`R²=0.3792`) | `[+0.0055, +0.0180]` | `0.000` | **`0.000`** | **PASSED** |
| **N2: Quiet `.depth` Spike** | `2,818` (`79d`) | Thin vs Thick `+0.0046` `VX1` | `[-0.0076, +0.0185]` | `0.492` | `0.738` | NOT SHOWN |
| **N3a: `OR5` Iceberg Score** | `322` (`55d`) | `+$5.29` High vs `-$8.32` Low (`+$13.61/tr`) | `[-$0.63, +$28.07]` | `0.057` | `0.229` | Exploratory Lead |
| **N3b: `Liq Pull` Thin Book** | `312` (`76d`) | `+6.95 pt` Thin vs `-7.93 pt` Thick (`+14.88 pt`) | `[-3.13, +34.04]` | `0.101` | *n/a* | Exploratory Note |
| **N4: `Liq Pull` `+10m` Mgr** | `572` (`90d`, `108` cut) | `+1.22` vs `+0.16 pt/tr` (`+1.06 pt/tr`) | `[-0.78, +2.86]` | `0.268` | `0.738` | NOT SHOWN |
| **N5: `AMT Tell` `+10m` Bail** | `104` (`16d`, `2` cut) | `-$1,524.5` vs `-$2,002.5` (`+$4.60/tr`) | `[+$0.00, +$12.29]` | `0.246` | `0.738` | NOT SHOWN (`2` hits) |
