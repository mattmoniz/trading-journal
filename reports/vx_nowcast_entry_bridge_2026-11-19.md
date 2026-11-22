# Report: 15-Min `VX` Nowcast Entry Bridge (`B1–B5`) & All-Setup Scan (`A1–A5`) (`2026-07-15..2026-11-18`)

* **Pre-Registrations:** `docs/VX_NOWCAST_ENTRY_BRIDGE_PREREG_20261119.md`, `docs/VX_NOWCAST_ALL_SETUPS_PREREG_20261119.md`
* **Scripts:** `scripts/backtest_vx_nowcast_entry_bridge_20261119.mjs`, `scripts/backtest_vx_nowcast_all_setups_20261119.mjs`
* **Window:** `FORWARD` (`2026-07-15..2026-11-18`; `9,469` real cluster-primary setups across `60` families)

---

## Executive Summary

1. **The Spread Nowcaster predicts `ΔSpread_15m` accurately (`B1` PASSED, `Holm p = 0.007`):** Across `6,596` checkpoints (`91` days), `R²(ΔSpread_15m) = 0.2134`, cutting `VX2 - VX1` MAE from `0.0409` to `0.0380` (`95% CI [+0.0010, +0.0047]`).
2. **However, adding the Nowcaster to entry filtering adds ZERO improvement over Plain 15-Min Delayed `VX2 - VX1` (`B2–B5` & `A1–A5` ALL `NOT SHOWN`, `Holm p = 0.52..1.00`):**
   * Across `9,469` setups, the 15-minute Nowcast only flipped **1.1%–2.2%** of regime classifications (`19/860` on `Sim1 Fwd`, `12/572` on `Liq Pull` RTH, `3/591` on `OR5_FADES`, `67/5,207` on `LEVEL` RTH).
   * Plain 15-minute delayed `VX2 - VX1` already captures **98–99%** of the exact same trade decisions with zero extra complexity.
3. **60-Family Scan Highlights (`2026-07-15..2026-11-18`, exploratory):**
   * **`OR30_HIGH_FADE` (`N=91`, `24d`):** `+$38.60/tr` in Steep Contango vs `-$4.87/tr` in Stress (`p = 0.000`).
   * **`FAILED_SWEEP_REVERSAL` (`N=190`, `49d`):** `+$27.84/tr` in Stress vs `-$18.84/tr` in Steep Contango (`p = 0.023`).
   * **`PD_SESSION_MID_FADE` (`N=79`, `20d`):** `+$10.24/tr` in Stress vs `-$18.97/tr` in Steep Contango (`p = 0.039`).
   * **`GLOBEX_VWAP_MAGNET` (`N=299`, `46d`):** `+$2.09/tr` in Stress vs `-$13.96/tr` in Steep Contango (`p = 0.065`).

---

## Counted Tests: Nowcast vs Plain Delayed (`B1–B5`, `A1–A5`)

| Test | Total `N` (`Days`) | Flipped Decisions | Delayed Total / Mean | Nowcast Total / Mean | Paired Daily Diff (Now - Del) | Holm `p` | Verdict |
|---|---|---|---|---|---|---|---|
| **B1: `ΔSpread_15m` MAE** | `6,596` (`91d`) | n/a | `0.0409` MAE | **`0.0380`** MAE (`R²=0.2134`) | **`-0.0028`** `[0.0010, 0.0047]` | **`0.007`** | **PASSED** |
| **B2: `Sim1 Fwd (12)`** | `860` (`86d`) | `19` (`2.2%`) | `+$8,412.3` (`+$22.61/tr`) | `+$8,267.8` (`+$22.78/tr`) | `-$1.68/d` `[-11.12, +9.03]` | `1.000` | NOT SHOWN |
| **B3: `Liq Pull` RTH** | `572` (`90d`) | `12` (`2.1%`) | `+1,063.8 pt` (`+3.49/tr`) | `+1,038.0 pt` (`+3.47/tr`) | `-0.29 pt/d` `[-4.90, +4.08]` | `1.000` | NOT SHOWN |
| **B4: `OR5_FADES`** | `591` (`75d`) | `3` (`0.5%`) | `+$533.5` (`+$2.38/tr`) | `+$603.5` (`+$2.68/tr`) | `+$0.93/d` `[0.00, +2.75]` | `1.000` | NOT SHOWN |
| **B5: `AMT Tell` Guard** | `104` (`16d`) | `2` (`1.9%`) | `-$331.5` | `-$366.5` | `-$2.19/d` `[-35.06, +28.50]` | `1.000` | NOT SHOWN |
| **A1: `LEVEL` RTH (Steep)** | `5,207` (`91d`) | `67` (`1.3%`) | `-$891.0` (`-$0.51/tr`) | `-$655.0` (`-$0.38/tr`) | `+$2.59/d` `[-9.53, +19.66]` | `1.000` | NOT SHOWN |
| **A2: `GLOBEX_LEVEL` (Str)** | `1,148` (`83d`) | `20` (`1.7%`) | `+$126.1` (`+$0.21/tr`) | `-$489.5` (`-$0.81/tr`) | `-$7.42/d` `[-25.14, +6.10]` | `1.000` | NOT SHOWN |
| **A3: `Mkt Mech` (Stress)** | `1,395` (`91d`) | `15` (`1.1%`) | `-$306.0` (`-$0.51/tr`) | `-$101.1` (`-$0.17/tr`) | `+$2.25/d` `[-9.12, +12.75]` | `1.000` | NOT SHOWN |
| **A4: `STRUCTURE` (Steep)** | `661` (`62d`) | `2` (`0.3%`) | `+$1,014.0` (`+$2.41/tr`) | `+$948.0` (`+$2.26/tr`) | `-$1.06/d` `[-3.10, 0.00]` | `1.000` | NOT SHOWN |
| **A5: All (`VX1 <= P33`)** | `9,469` (`98d`) | `110` (`1.2%`) | `-$7,613.3` | `-$9,390.8` | `-$18.14/d` `[-47.48, +2.87]` | `0.520` | NOT SHOWN |
