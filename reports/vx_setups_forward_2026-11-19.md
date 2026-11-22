# 2026 Forward Test: Delayed `VX` Futures (`15-min` Lag + Term Structure) Across All Major Setup Families

* **Pre-Registration:** `docs/VX_SETUPS_FORWARD_PREREG_20261119.md`
* **Script:** `scripts/backtest_vx_setups_forward_20261119.mjs`
* **Window:** `FORWARD` (`2026-06-15..2026-11-18`; scored `2026-06-29..2026-11-18`, `9,514` cluster-primary real setups, `hr-023` sealed window untouched)
* **Look Ledger:** `vx_setups_delayed_forward_20261119` (`FORWARD`, `6` counted tests, Holm-Bonferroni α = 0.10, 3,000 day-blocked bootstrap resamples)

---

## Executive Summary

Across `9,514` real cluster-primary setups (`2026-06-29..2026-11-18`), raw `VX1` level pooled across all setups (`S6`) has **zero** signal (`+$0.91/tr`, `Holm p = 1.000`). However, **`VX2 - VX1` term structure** delivers one **decisive, stable `Holm p = 0.000` pass**:

* **`Sim1 Fwd (12)` (`S1`, `N=866`, `89` days) — PASSED (`Holm p = 0.000`, `stableSign = true`):**
  * **Flat / Backwardated Stress (`VX2 - VX1 <= P33`, `n=372`):** **`+$22.61 / trade`**
  * **Steep Contango (`VX2 - VX1 >= P67`, `n=397`):** **`+$0.19 / trade`**
  * **Difference:** **`-$22.42 / trade`** (`95% CI [-$37.43, -$9.13]`; 1st half `-$12.42`, 2nd half `-$25.08`).
* **`S2–S5` (`LEVEL` RTH, `GLOBEX_LEVEL`, `MARKET_MECHANICS ex-Tell/Vac`, `STRUCTURE`) — NOT SHOWN** after Holm correction (`Holm p = 0.337..1.000`).
* **Exploratory subgroup signals (`stableSign = true`):**
  * **`FAILED_SWEEP_REVERSAL_*` (`N=190`, `49` days):** **`+$27.84/tr`** in Stress (`n=57`) vs **`-$18.84/tr`** in Steep Contango (`n=117`), diff `-$46.68/tr` (`CI [-$110.65, -$6.34]`, raw `p = 0.016`, `h1 -$59.00` / `h2 -$50.39`).
  * **`OR5_FADES` (`N=595`, `77` days):** Opposite sign (like `AMT Tell`) — **`+$3.66/tr`** in Steep Contango vs **`-$9.95/tr`** in Stress (`+$13.62/tr`, `CI [+$1.79, +$24.98]`, raw `p = 0.025`, `h1 +$11.49` / `h2 +$10.82`).

---

## Counted Tests (`S1–S6`)

| Test | Total N (Days) | Steep Contango (`>= P67`) | Stress/Flat (`<= P33`) | Diff (`A - B`) & 95% CI | Raw `p` | Holm `p` | Half 1 / Half 2 | Status |
|---|---|---|---|---|---|---|---|---|
| **S1: `Sim1 Fwd (12)` (`VX2 - VX1`)** | `866` (`89d`) | `+$0.19/tr` (`n=397`) | **`+$22.61/tr`** (`n=372`) | **`-$22.42/tr`** `[-37.43, -9.13]` | `0.000` | **`0.000`** | `-$12.42` / `-$25.08` | **PASSED** |
| **S2: `LEVEL` RTH (`VX2 - VX1`)** | `5,225` (`95d`) | `-$0.18/tr` (`n=1,776`) | `-$3.80/tr` (`n=2,799`) | `+$3.62/tr` `[-0.26, +7.45]` | `0.067` | `0.337` | `+$4.76` / `+$5.89` | **NOT SHOWN** |
| **S3: `GLOBEX_LEVEL` (`VX2 - VX1`)** | `1,148` (`83d`) | `-$5.21/tr` (`n=399`) | `+$0.21/tr` (`n=615`) | `-$5.42/tr` `[-14.11, +2.98]` | `0.205` | `0.616` | `-$4.51` / `-$2.57` | **NOT SHOWN** |
| **S4: `MKT MECH ex-Tell/Vac`** | `1,403` (`94d`) | `-$5.63/tr` (`n=664`) | `-$0.51/tr` (`n=603`) | `-$5.12/tr` `[-22.22, +11.66]` | `0.565` | `1.000` | `-$21.14` / `+$8.09` | **NOT SHOWN** |
| **S5: `STRUCTURE` (`VX2 - VX1`)** | `672` (`64d`) | `+$3.42/tr` (`n=432`) | `-$15.10/tr` (`n=183`) | `+$18.52/tr` `[-8.04, +51.17]` | `0.147` | `0.587` | `+$22.94` / `+$35.68` | **NOT SHOWN** |
| **S6: All Primary (`VX1` level)** | `9,514` (`102d`) | `-$2.55/tr` (High `VX1`) | `-$1.64/tr` (Low `VX1`) | `+$0.91/tr` `[-2.81, +4.94]` | `0.600` | `1.000` | `+$4.37` / `+$4.00` | **NOT SHOWN** |

---

## Exploratory Subgroup Breakdown (`N >= 40`, `Days >= 15`)

| Family | N (Days) | Steep Contango (`>= P67`) | Stress/Flat (`<= P33`) | Diff (`Contango - Stress`) | Raw `p` | Halves Same Sign? |
|---|---|---|---|---|---|---|
| `FAILED_SWEEP_REVERSAL_*` | `190` (`49d`) | `-$18.84/tr` (`n=117`) | **`+$27.84/tr`** (`n=57`) | **`-$46.68/tr`** `[-110.65, -6.34]` | `0.016` | **Yes** (`-$59.0` / `-$50.4`) |
| `OR5_FADES` | `595` (`77d`) | **`+$3.66/tr`** (`n=228`) | `-$9.95/tr` (`n=287`) | **`+$13.62/tr`** `[+1.79, +24.98]` | `0.025` | **Yes** (`+$11.5` / `+$10.8`) |
| `GLOBEX_VWAP_MAGNET_*` | `299` (`46d`) | `-$13.96/tr` (`n=49`) | `+$2.09/tr` (`n=214`) | `-$16.05/tr` `[-29.25, +2.09]` | `0.071` | **Yes** (`-$14.5` / `-$19.4`) |
| `STOP_SWEEP_*` | `191` (`41d`) | `+$1.03/tr` | `+$7.98/tr` | `-$6.95/tr` `[-26.77, +12.79]` | `0.472` | No |
| `STACK_VOL_BREAK_LIVE_*` | `111` (`49d`) | `-$5.79/tr` | `-$1.04/tr` | `-$4.75/tr` `[-56.57, +46.21]` | `0.809` | No |
| `POC_ROTATION_JOIN_*` | `284` (`54d`) | `+$1.10/tr` | `+$5.58/tr` | `-$4.48/tr` `[-31.22, +30.05]` | `0.777` | No |
| `GLOBEX_VWAP_FADE_*` | `700` (`78d`) | `-$3.06/tr` | `+$2.29/tr` | `-$5.34/tr` `[-15.32, +4.46]` | `0.262` | No |
| `PD_VAL/VAH/POC_FADE` | `727` (`73d`) | `-$0.30/tr` | `-$5.14/tr` | `+$4.84/tr` `[-6.77, +15.68]` | `0.411` | No |
| `IB_HIGH/LOW/MID_FADE` | `715` (`87d`) | `-$3.54/tr` | `+$0.99/tr` | `-$4.53/tr` `[-13.91, +5.10]` | `0.355` | No |
| `RTH_FLUSH_*` | `43` (`43d`) | `+$87.91/tr` (`n=7`) | `+$1.00/tr` (`n=32`) | `+$86.91/tr` `[-113.6, +238.3]` | `0.342` | No |
