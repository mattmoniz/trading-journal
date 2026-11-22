# Multi-Feed Incremental Ablation & `1m`-Path Stop/Target Audit (`2026-06-29..2026-11-18`)

* **Pre-Registration:** `docs/MULTI_FEED_INCREMENTAL_PREREG_20261119.md`
* **Scripts:** `scripts/backtest_multi_feed_ablation_20261119.mjs` (`scratch/build_multifeed_1m_cache_20261119.mjs`)
* **Window:** `FORWARD` (`2026-06-29..2026-11-18`, post-seal warmup `2026-06-15..2026-06-28`, split chronologically `H1: 06/29..09/08` vs `H2: 09/09..11/18`; `hr-023` sealed `2025-05-17..2026-06-14` strictly untouched).
* **Methodology Fixes Audited (`2026-11-19`):** Cache & NQ warmup clamped strictly post-seal (`>= 2026-06-15`); `ABVDIFF-NQ` `15m` delta constrained strictly same-day (`<= 20m` gap) to eliminate prior-day close carryover at `09:35..09:49 ET`; `active_setups` `1m`-path replay bounded by ex-ante `expires_at` / RTH `15:55` close (never `resolved_at`); post-lockout skips tracked in `vetoed` rather than inflating `breaches`.
* **Look Ledger:** `multi_feed_incremental_ablation_20261119` (`FORWARD`, `8` counted tests, Holm-Bonferroni α = `0.10`, `3,000` day-blocked bootstrap resamples).

---

## Executive Takeaway
1. **Stacking extra feeds onto `VX2 - VX1` adds noise and fails Holm correction (`0/8` Holm-Bonferroni passes):** Combining `ZN` + `FESX` + `UDVR` (`4_AllCombined`) choked trades from `617 -> 210` and slashed `1 MNQ` Net from `+$9,964.13 -> +$4,174.84` (`$4.5k` VaR15: `+$27,870.51 -> +$15,065.59`).
2. **Original setup stops & targets beat generic `1m`-path replacements (`T7`/`T8` `NOT SHOWN`):** Using unbiased ex-ante `expires_at` horizons, neither `VX1`-scaled stops/targets (`-$1.29/tr` on `Liq Pull`; `-$4.01/tr`, `raw p = 0.061` worse on `active_setups`) nor `1m` partial profit-locks (`-$10.47/tr` on `Liq Pull`; `-$12.46/tr`, `raw p = 0.047` significantly worse on `active_setups`) beat the original setups' fixed stops and targets (`+$10,935.80` DB net on `N=609` routed `active_setups`).
3. **Exploratory Leads Only (Log Prospectively, Do NOT Treat as Confirmatory):**
   * **`ES` 30m Alignment (`3c_+ES_NoDivRth`):** Lifted full-window `1 MNQ` Net (`+$9,964.13 -> +$10,980.42`, `Calmar 5.05 -> 5.57`), `$4.5k` VaR15 (`+$27,870.51 -> +$33,725.60`, `Calmar 7.81 -> 9.65`), and `H1` Calmar (`3.72 -> 6.32`), **but** was flat in held-out `H2` (`+$6,433.09` vs `+$6,458.63`, `T6` paired `-$0.50/day`, `CI [-$41.95, +$47.16]`, `Holm p = 1.000`). Keep `ES` as an exploratory feature / structural tie-breaker rather than a standalone confirmed gate.
   * **Exploratory Breadth Leads (consistent sign across `H1` & `H2`, outside `T1..T8`):** `NISS-NQ` extreme breadth (`|NISS| >= P67`) in `Liq Pull` Stress (`+$27.82` vs `-$21.02`, `diff -$48.84/tr`, `raw p = 0.004`, `H1 -$60.27 / H2 -$41.06`); calm same-day `ABVDIFF-NQ` in `OR5_FADE` (`+$11.51` vs `-$2.87`, `diff +$14.39/tr`, `raw p = 0.034`, `H1 +$4.93 / H2 +$21.29`). Both are exploratory (`Holm p = 1.000`) and stay passive shadow-logged for prospective `2026-11-19+` confirmation.

---

## 1. Pre-Registered Counted Tests (`T1..T8`, Holm-Bonferroni α = `0.10`)

| Test | Description | Group A / Base | Group B / Alt | Diff `[95% Day CI]` | Raw p | Holm p | Result |
|---|---|---|---|---|---|---|---|
| **T1** | `ZN_ATR15` Calm vs Shock (`Sim1 Fwd`) | `+$4.81` (`n=191`) | `+$12.76` (`n=422`) | `-$7.95` `[-23.84, +7.29]` | `0.282` | `1.000` | **NOT SHOWN** |
| **T2** | `FESX_ATR15` Calm vs Shock (`02:00–09:30` GBX) | `-$73.00` (`n=4`) | `+$43.92` (`n=53`) | `-$116.92` *(underpowered)* | `1.000` | `1.000` | **NOT SHOWN** |
| **T3** | `ES` 30m Aligned vs Divergent (RTH Fades) | `+$8.14` (`n=240`) | `+$2.96` (`n=554`) | `+$5.19` `[-6.23, +18.67]` | `0.374` | `1.000` | **NOT SHOWN** |
| **T4** | `UDVR-NQ` Balanced vs Skew (RTH Fades) | `+$6.36` (`n=371`) | `-$0.31` (`n=408`) | `+$6.67` `[-3.44, +17.08]` | `0.207` | `1.000` | **NOT SHOWN** |
| **T5** | `TICK-NQ` High vs Low Burst (`Liq Pull` Stress) | `-$4.93` (`n=156`) | `+$30.14` (`n=72`) | `-$35.06` `[-72.37, -1.09]` | `0.043` | `0.342` | **NOT SHOWN** |
| **T6** | Held-Out `H2` Overlay (`ES_SkipExtDivInRthFade`) | `+$6,458.63` (`Arm 2`) | `+$6,433.09` (`+ES`) | `-$0.50/d` `[-41.95, +47.16]` | `0.950` | `1.000` | **NOT SHOWN** |
| **T7** | `1m` `VX1`-Adaptive Stop/Target (`Liq Pull` Stress) | `+$3,197.58` (`Base`) | `+$2,795.56` (`Adapt`) | `-$1.29/tr` `[-9.42, +7.82]` | `0.733` | `1.000` | **NOT SHOWN** |
| **T8** | `1m` Partial Profit-Lock (`2 MNQ` `Liq Pull` Stress) | `+$6,395.17` (`2 MNQ`) | `+$3,137.53` (`Part`) | `-$10.47/tr` `[-30.95, +8.06]` | `0.266` | `1.000` | **NOT SHOWN** |

---

## 2. Stepwise Incremental Ablation Ladder (`H1: 06/29..09/08` vs `H2: 09/09..11/18`)

| Portfolio Arm | `1 MNQ` Trades (`WR`) | `1 MNQ` Net | `1 MNQ` Max DD | `1 MNQ` Calmar | `H1` Calmar | `H2` Calmar | `$4.5k` VaR15 Net (`Calmar`, `0` br) |
|---|---|---|---|---|---|---|---|
| `0_Unrouted` *(locked out: `3` br, `1,404` skipped)* | `534` (`45.7%`) | `+$1,643.25` | `$2,046.25` | `0.80` *(3 br)* | `0.80` | `2.16` | `+$653.92` (`0.17`, `1,688` skipped) |
| `1_VX2_VX1` | `696` (`49.0%`) | `+$10,207.71` | `$1,972.00` | `5.18` | `2.56` | `3.81` | `+$28,054.51` (`7.32`) |
| `2_+Depth` (**Current Core**) | `617` (`50.1%`) | `+$9,964.13` | `$1,972.00` | `5.05` | `3.72` | `3.28` | `+$27,870.51` (`7.81`) |
| `3a_+ZN_NoShock` | `240` (`50.8%`) | `+$5,073.34` | `$939.00` | `5.40` | `1.57` | `4.53` | `+$18,725.93` (`6.55`) |
| `3b_+FESX_NoEuroShock` | `601` (`49.8%`) | `+$7,284.71` | `$1,972.00` | `3.69` | `3.72` | `1.92` | `+$21,128.14` (`5.88`) |
| `3c_+ES_NoDivRth` *(Exploratory Lead)* | `509` (`51.1%`) | `+$10,980.42` | `$1,972.00` | `5.57` | `6.32` | `3.26` | `+$33,725.60` (`9.65`) |
| `3d_+UDVR_NoExtFade` | `562` (`49.5%`) | `+$8,716.13` | `$1,972.00` | `4.42` | `3.18` | `2.90` | `+$23,870.34` (`6.23`) |
| `3e_+TICK_NoLowLiq` | `568` (`48.9%`) | `+$7,900.88` | `$1,737.92` | `4.55` | `2.60` | `3.14` | `+$19,952.92` (`5.28`) |
| `3f_+NISS_NoExtFade` | `584` (`50.3%`) | `+$9,785.63` | `$1,972.00` | `4.96` | `3.92` | `3.09` | `+$27,483.68` (`7.74`) |
| `4_AllCombined` *(Over-Filtered)* | `210` (`50.0%`) | `+$4,174.84` | `$1,001.00` | `4.17` | `1.32` | `3.48` | `+$15,065.59` (`5.11`) |

---

## 3. Notable 1-by-1 Feed × Setup Findings & `1m` Path Audits (Exploratory Diagnostics)
* **`NISS-NQ` Balanced vs Extreme on `Liq Pull` Stress (`N=102` vs `130`, `53d`):** Balanced `-$21.02/tr` vs Extreme `+$27.82/tr`, diff **`-$48.84/tr`** `[-82.67, -15.90]`, **`raw p = 0.004`**, consistent sign across halves (`H1 -$60.27` / `H2 -$41.06`).
* **`ABVDIFF-NQ` Calm vs Extreme on `OR5_FADE` (same-day `<= 20m` delta, `N=133` vs `262`, `68d`):** Calm `+$11.51/tr` vs Extreme `-$2.87/tr`, diff **`+$14.39/tr`** `[+1.32, +29.45]`, **`raw p = 0.034`**, consistent sign across halves (`H1 +$4.93` / `H2 +$21.29`).
* **`TICK-NQ` + `UDVR-NQ` Exhaustion Early Exit (`Liq Pull` Stress `N=311`):** `+$3,520.67` vs `+$3,197.58` (`+$1.04/tr`, `CI [-7.45, +8.68]`, `raw p = 0.786`) — inconclusive.
* **`1m` Replay on Routed `active_setups` (`N=609` with `stop_lv` + `t1_lv`, ex-ante `expires_at` / RTH close horizon):** Original DB `actual_pnl` **`+$10,935.80`** (`1 MNQ`); `1m` fixed `stop/T1` replay `+$9,413.55` (`1 MNQ`) / `+$18,827.11` (`2 MNQ`); `1m` `VX1`-adaptive `+$6,973.82` (`-$4.01/tr`, `[-8.05, +0.20]`, `raw p = 0.061`); `1m` partial profit-lock (`2 MNQ`) **`+$11,239.20`** (`-$12.46/tr`, `[-24.34, -0.15]`, `raw p = 0.047` — significantly worse).
