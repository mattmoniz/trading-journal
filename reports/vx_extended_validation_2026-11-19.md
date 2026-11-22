# Extended Validation Report: Delayed `VX` Term Structure (`V1–V6`) (`2026-06-29..2026-11-18`)

* **Pre-Registration:** `docs/VX_EXTENDED_VALIDATION_PREREG_20261119.md`
* **Script:** `scripts/backtest_vx_extended_validation_20261119.mjs`
* **Window:** `FORWARD` (`2026-06-15..2026-11-18`; scored `2026-06-29..2026-11-18`; `hr-023` sealed window untouched)
* **Look Ledger:** `vx_extended_validation_20261119` (`FORWARD`, `6` counted tests, Holm-Bonferroni α = 0.10, 3,000 day-blocked bootstrap resamples)

---

## Executive Summary

1. **`V1` (`Sim1 Fwd (12)` Rigor & Per-Setup Breakdown):** Top 5 Stress days (`Oct 14, 29, 26, 20, 08`) account for **`53.9%`** (`$4,536.75 / $8,412.30`) of Stress dollars — above the `35%` concentration rule. Dropping all 5 top days, `Sim1 Fwd (12)` still makes **`+$12.75/tr`** in Stress (`n=304`) vs **`+$0.19/tr`** in Contango (`n=397`), diff **`+$12.56/tr`** (`[+$0.73, +$25.55]`, `raw p = 0.035`, `Holm p = 0.173`). Inside the 12, `GLOBEX_VWAP_FADE_SHORT` (`+$13.03` vs `-$7.36`), `FLOOR_PIVOT_FADE_SHORT_OVERNIGHT` (`+$58.14`), and `CAM_S1_FADE_LONG` (`+$28.36` vs `+$6.00`) carry the Stress edge, while `IB_HIGH_FADE_SHORT` (`+$13.23` Stress / `+$11.73` Contango) and `STOP_SWEEP_SHORT` (`+$10.46` / `+$12.79`) work in both regimes.
2. **`V2` (`AMT Tell` Shadow Books `A–F`, `N=77`, `5–7` days — Directional `<20d`):**
   In Stress/Flat (`VX2 - VX1 <= P33`), `Book A` lost `-$1,459.50` (`37` trades). **`Book B` (edge stop)** cut that loss in half to `-$717.78` (`+$20.05/tr`, `raw p = 0.065`). **`Book C` (flip)** turned `-$1,459.50` into **`+$504.00`** (`+$53.07/tr`, `raw p = 0.165`, `Holm p = 0.661`), driven by `3` flipped trades (`-$318.17` -> `+$336.33/tr`). **`Book D`** (`-$183.50` Stress / `+$1,233.50` Contango) and **`Book F`** (`-$294.50` Stress / `+$1,283.00` Contango) also improved both sides over `5–6` days. Needs `30+` days before judging.
3. **`V3` (`Turn Signal`, `N=52`, `7d` — Directional):** Negative in both regimes (`-24.92 pt` Contango vs `-3.35 pt` Stress; `Holm p = 0.764`).
4. **`V4` (`Argon`, `FFC N=237`, `CAND N=3`, `7d` — Directional `<10d`):** `FFC` behaves like `Liq Pull` (`+7.38 pt/tr` Stress vs `-1.28 pt/tr` Contango, `diff = -8.67 pt`, `Holm p = 0.000`, **`7` days only — heavily day-clustered**). `CAND` only has `3` resolved events (`+0.25`, `-52.50` in Stress; `+66.25` in Contango).
5. **`V5` (`Liq Pull` `bar6`, `N=150`, `8d` — Directional):** `DETERIORATING` trades (`n=57`) lose worst in Stress (`-16.43 pt` vs `-4.63 pt` Contango), while `RECOVERING` (`n=74`) wins in both (`+29.82 pt` Contango, `+24.33 pt` Stress). Blindly scratching `DETERIORATING` at bar 6 still loses vs holding (`b - a = -3.65 pt`, `c - a = -4.09 pt`, `Holm p = 0.764`).
6. **`V6` (Curve Velocity `dSpread30` & Regime-Routed `$2,000` Prop Sim):**
   * **V6a:** 30-minute curve velocity `dSpread30` adds **zero signal** on `Sim1 Fwd (12)` (`+$3.11/tr`, `Holm p = 0.764`) or `Liq Pull` RTH (`-0.45 pt`, `p = 0.953`). The **regime level (`VX2 - VX1`)** is what carries the signal.
   * **V6b:** Routing first (`Liq Pull` RTH + `Sim1 Fwd` in Stress, `OR5_FADES` in Contango) boosts simulated `$2,000`-Trailing-DD Prop Net from **`+$813.33` (`Calmar 0.413`, `MaxDD $1,969.17`)** to **`+$7,941.50` (`Calmar 3.677`)**, **but** at `avgK = 2.92 MNQ` (`max 3 MNQ`), an adverse excursion hit **`$2,160.00` Max Trailing DD (`1` breach)** — confirming `1 MNQ` cap discipline (`orderSweep.js#L330`) or smaller `maxK` is needed even on routed streams.

---

## Counted Tests Summary (`V1–V6`)

| Test | Sample (Days) | Primary Result | 95% Day-Blocked CI | Raw `p` | Holm `p` | Note |
|---|---|---|---|---|---|---|
| **V1: `Sim1 Fwd` (Top 5 Days Removed)** | `304` vs `397` (`82d`) | **`+$12.56/tr`** (`+$12.75` vs `+$0.19`) | `[+$0.73, +$25.55]` | `0.035` | `0.173` | Top 5 days = `53.9%` (`>35%`) |
| **V2: `AMT Tell` Book `C` vs `A` (Stress)** | `37` (`6d`) | `+$53.07/tr` (`+$504` vs `-$1,459.5`) | `[+$0.00, +$183.58]` | `0.165` | `0.661` | Directional (`6d`, `n=3` flips) |
| **V3: `Turn Signal` (`net_stop25`)** | `52` (`7d`) | `-21.56 pt` (`-24.92` vs `-3.35`) | `[-63.74, +13.97]` | `0.301` | `0.764` | Directional (`7d`), stays shadow |
| **V4: `Argon FFC` (`net1`)** | `237` (`7d`) | **`-8.67 pt`** (`-1.28` Cont vs `+7.38` Str) | `[-14.87, -4.22]` | `0.000` | `0.000` | Directional (`7d < 10d` caution) |
| **V5: `Liq Pull` `bar6` `DETERIORATING` (`b-a`)** | `57` (`8d`) | `-3.65 pt` (`b-a`) | `[-8.94, +2.78]` | `0.255` | `0.764` | Scratching blindly loses vs hold |
| **V6a: `dSpread30` on `Sim1 Fwd`** | `296` vs `348` (`86d`) | `+$3.11/tr` | `[-$14.60, +$20.71]` | `0.761` | `0.764` | NOT SHOWN (`p = 0.764`) |

---

## `Sim1 Fwd (12)` Per-Setup Breakdown (`2026-06-29..2026-11-18`)

| Setup Type | `N` (`Days`) | Overall Mean | Stress `N` (`Mean`, Total) | Contango `N` (`Mean`) |
|---|---|---|---|---|
| `GLOBEX_VWAP_FADE_SHORT` | `330` (`75d`) | `+$2.72` | `137` (**`+$13.03`**, `+$1,785.0`) | `156` (`-$7.36`) |
| `FLOOR_PIVOT_FADE_SHORT_OVERNIGHT` | `35` (`13d`) | `+$56.56` | `29` (**`+$58.14`**, `+$1,686.0`) | `5` (`+$42.70`) |
| `IB_HIGH_FADE_SHORT` | `153` (`51d`) | `+$16.43` | `73` (`+$13.23`, `+$965.5`) | `53` (`+$11.73`) |
| `MAJOR_PIVOT_DEFENDED_BREAK_SHORT` | `10` (`8d`) | `+$65.19` | `8` (`+$118.38`, `+$947.05`) | `2` (`-$147.56`) |
| `CAM_S1_FADE_LONG` | `55` (`18d`) | `+$18.30` | `29` (`+$28.36`, `+$822.5`) | `22` (`+$6.00`) |
| `PD_SESSION_MID_FADE_SHORT_OVERNIGHT` | `24` (`9d`) | `+$23.25` | `18` (`+$38.11`, `+$686.0`) | `2` (`-$58.00`) |
| `FLOOR_R1_FADE_SHORT_OVERNIGHT` | `20` (`8d`) | `+$48.60` | `11` (`+$52.18`, `+$574.0`) | `0` (`n/a`) |
| `OPEN_DRIVE_LONG` | `13` (`11d`) | `+$59.38` | `8` (`+$41.06`, `+$328.5`) | `3` (`-$23.50`) |
| `STOP_SWEEP_SHORT` | `65` (`21d`) | `+$10.84` | `31` (`+$10.46`, `+$324.25`) | `31` (`+$12.79`) |
| `FLOOR_R3_FADE_SHORT` | `18` (`7d`) | `+$16.83` | `2` (`+$77.00`, `+$154.0`) | `13` (`+$5.92`) |
| `STOP_SWEEP_LONG` | `126` (`29d`) | `-$0.74` | `22` (`+$4.48`, `+$98.5`) | `98` (`-$2.70`) |
| `VALUE_AREA_RESPONSIVE_SHORT` | `17` (`8d`) | `+$37.97` | `4` (`+$10.25`, `+$41.0`) | `12` (`+$44.21`) |
