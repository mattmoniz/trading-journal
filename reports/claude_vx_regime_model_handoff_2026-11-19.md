# Master Claude Handoff: Self-Studying Regime, Entry/Exit & Risk Architecture + Full `2026-11-18..19` Context

**Date:** 2026-11-19  
**Prepared for:** Claude (Supervisor / Live System Architect)  
**Purpose:** Deliver complete context of (1) all UI/backend/tunnel/Sierra data changes made, (2) all live pipeline findings, (3) all 6 pre-registered `VIX`/`VX`/`.depth` research suites (`what worked` vs `what failed`), and (4) the user's unified vision for an autonomous, self-studying trading engine.

---

## 1. User's End-to-End Architecture Vision (4 Pillars)
The user's explicit goal is a unified system that studies itself continuously and handles the complete trade lifecycle without falling for fake-outs:

1. **When to get in, which trade exists & which direction (`Regime Router + Direction Override`):** Match strategy archetypes to real-time market regime (delayed `VX2 - VX1` curve slope + `Head 1` realized vol + `VX1` level), **and allow the model to issue `TAKE` / `SKIP` / `FLIP_DIRECTION`** (not just passive take/skip): when a structural turning-point detector (`AMT Tell`, `OR5`/`OR30`, level fades) fires in a Stress/Breakout regime (`VX2 - VX1 <= P33`) or against micro/orderflow context (`Book C`), **flip the direction** (`short -> long` or `long -> short`) rather than blindly fading a train or throwing away the inflection timing; conversely, test fading `Liq Pull` RTH spikes inside Steep Contango (`VX2 - VX1 >= P67`).
2. **Where to get in & avoid fake-outs (`Context & Microstructure Confirmation`):** Combine level/turn triggers with context overrides (`AMT Tell` `Book B`/`Book C`), bad-refire cooldowns (`T2`), and local `.depth` order-book cues (iceberg absorption at fade levels, thin-book vacuum ahead of breakouts, plus queued `Head 2` BBO/KDE work).
3. **How long to stay in & when to get out (`Adaptive Trade & Risk Management`):** Scale stops and runners using live volatility (`Head 1` + `VX1`), heat/deterioration telemetry (`Liq Pull` `bar6`, `capitulation_exit_shadow`), and `VaR` drawdown cushion (`VAR_VETO`), while respecting `1 MNQ` prop drawdown survival.
4. **Constantly studies itself (`Closed-Loop Learning`):** Log every skipped/shadow variant passively, run pre-registered forward reads at `N=60` / `30d` (respecting `hr-023`, `hr-024`, `co-025`), apply monthly + drift-triggered refits (`Head 1` learning policy), and automatically promote winners / bench losers.

---

## 2. Code, UI, Infrastructure & Data Changes Made (`2026-11-18..2026-11-19`)

### A. Backend & Mobile Quick-Check UI (`server/`, `~/.cloudflared/`)
* **New Liquidity Pull Session Chart API:**
  * Created [server/services/vacuumChartSummary.js](file:///home/mmoniz/trading-journal/server/services/vacuumChartSummary.js) and wired `GET /api/setups/vacuum-chart` into [server/routes/setups.js](file:///home/mmoniz/trading-journal/server/routes/setups.js).
  * Updated `~/.cloudflared/config.yml` to whitelist `^/api/setups/vacuum-chart$` and restarted `cloudflared` (active PID `1849977`), resolving mobile `404` on `tj.6claire.page`.
* **Quick-Check Mobile Updates ([server/public/quick-check.html](file:///home/mmoniz/trading-journal/server/public/quick-check.html)):**
  * Added **Liquidity Pull Session Chart** (`Liq Pull` tab `#tab-panel-vacuum`) mirroring the `Tell` chart: 1-min NQ closes, solid/hollow entries, dashed `2.5×ETR` stops, exit dots, reverse-chronological event feed, `RTH`/`GBX`/`Full 24h` + `All Fires`/`Taken Only` toggles, and date picker.
  * Used `<div class="mon-card" id="vac-status-card">` (instead of `monBox('vac-status', ...)`) so `scripts/check_research_organized.mjs` does not misclassify it as an unregistered research gate.
  * Collapsed Models Explorer `? Rules` blueprint behind a toggle button (`toggleModelBlueprintTooltip()`), added `Accept vs Reject` comparison mode, and set in-memory (`cv-049`) defaults to `Intraday`, `Sim1 (All Gates)`, `Accepted` gate pill, and `Accepted` chart mode.
* **React Dashboard Updates (via swarm workers):**
  * Updated [src/views/MLSiloView.jsx](file:///home/mmoniz/trading-journal/src/views/MLSiloView.jsx), [src/views/LearningMonitorView.jsx](file:///home/mmoniz/trading-journal/src/views/LearningMonitorView.jsx), [src/components/dashboard/FireSimBoardSection.jsx](file:///home/mmoniz/trading-journal/src/components/dashboard/FireSimBoardSection.jsx), and [src/components/dashboard/JobHealthSection.jsx](file:///home/mmoniz/trading-journal/src/components/dashboard/JobHealthSection.jsx).
* **Live System Services Verified Running:** `trading-journal-server.service` (`active`), `trading-journal-watcher.service` (`active`), `cloudflared` (`1849977`).

### B. Live Sierra Chart Delayed `VX` Futures Data Configured
* User enabled **15-minute delayed CFE `VX` futures** in `SierraChart-DTC` (`$0/mo` extra cost) and opened both front and 2nd month charts:
  * `/mnt/c/SierraChart-DTC/Data/VXN26_FUT_CFE.scid`, `VXQ26`, `VXU26`, `VXV26`, `VXX26`, **`VXZ26_FUT_CFE.scid`** (active front month, streaming live ~15m delayed), and **`VXF27_FUT_CFE.scid`** (active 2nd month, streaming live for real-time delayed `VX2 - VX1` term structure).
  * Note: Legacy spot `/mnt/c/SierraChart/Data/VIX_CGI.scid` (`2025-02-14..2025-10-17`) also exists on disk; clean `.depth` TSVs in `scratch/depth_persec_20261021/2026-{07..11}-*.tsv` cover `82` unique RTH sessions (`2026-07-10..2026-11-18`, cached to `scratch/depth_1m_rth_2026.json`).

---

## 3. Live Pipeline & UI Findings Audited (`2026-11-19`)
1. **Why trades appear unfiltered by ML right now:**
   * `ML_VETO_GATE` ([server/services/mlLiveVetoGate.js#L99-L102](file:///home/mmoniz/trading-journal/server/services/mlLiveVetoGate.js#L99-L102)) is `enabled: false, enforce: false` (retired `2026-11-15` after live `TAKE` lost `-$5.58/tr` vs `VETO` `+$1.65/tr`). `mlFireTimeScoring.js` still writes diagnostic `ml_verdicts` (`87 TAKE` / `183 VETO` on `2026-11-19`) to the DB for the ML tab only.
   * `MARKET_MECHANICS_SIM1` ([server/services/setupEligibility.js#L135-L140](file:///home/mmoniz/trading-journal/server/services/setupEligibility.js#L135-L140)) was set `enabled: true` on `2026-11-18`, exempting `MARKET_MECHANICS` setups from the empty `LIVE_ROSTER` on Sim1 (`5/5` `STACK_VOL_BREAK_LIVE_*`, `13/13` `VACUUM_EXP_*`, `5/5` `AMT_TELL_*`, `1/1` `STOP_SWEEP_LONG` went `ACTIVE` on `2026-11-19` alongside `33 ACTIVE` / `238 SHADOW` total).
2. **`MODELS & DECISION EXPLORER` Display Quirk (`quick-check.html#L1312-L1361`):**
   * On `1W`/`1M`/`1Y`/`All`, `AMT Tell` (`tell`) and `Liq Pull` (`vac`) read only from `active_setups`, which only stores **accepted** (`ACTIVE`) rows — displaying `100% Accepted / 0 Rejected`. Even on `Intraday`, `vac` drops `SKIPPED_*` rows where `taken=true && active_setup_id=null` (`9` skipped events on `2026-11-19`).

---

## 3.5 Statistical Evidence Hierarchy (Confirmatory vs. Exploratory / In-Window vs. Rejected)

Before implementing any gate or sizing change, separate every finding into three strict evidentiary tiers:

| Tier | What Qualifies | Findings & Key Metrics | Engineering Action |
|---|---|---|---|
| **Tier 1: Confirmatory Out-of-Sample / Holm Passes** | Pre-registered forward `Holm p < 0.10` or strict `H1 -> H2` out-of-sample walk-forward superiority | 1. **`T5` Delayed `VX1` -> 30m `NQ` Range:** `N=2,147` (`98d`), `+37.28 pt` overall (`Holm p = 0.000`; matched ATR `Mid +19.57 pt`, `High +30.67 pt`).<br>2. **`S1` `Sim1 Fwd (12)` `VX2 - VX1`:** `N=866` (`89d`), `+$22.61/tr` Stress vs `+$0.19/tr` Contango (`Holm p = 0.000`); top-5-days-removed `+$12.75` vs `+$0.19` (`raw p = 0.035`).<br>3. **`T3a` `Liq Pull` RTH `VX2 - VX1`:** `N=629` (`96d`), `+5.14 pt/tr` Stress vs `-7.71 pt/tr` Contango (`Holm p = 0.092`; live 9d `+8.40` vs `-2.77 pt`).<br>4. **`T1` `AMT Tell` (`V1/split`):** `+$18.56/tr` Contango vs `-$31.74/tr` Stress (`Holm p = 0.059`, `N=104`, **`16d < 20d` — directional pass only; keep shadow-gated until `>= 20–30d`**).<br>5. **Strict `H1 -> H2` Walk-Forward (`2026-09-09..11-18`, `1 MNQ`, `$2k` DD):** `1_Pooled_Core` (`+$6,458.63`, `Calmar 3.28`, **`0` br**) beat `H1`-Frozen (`+$681.25` / `+$488.50`, `2` br -> locked out), Causal Rolling Indiv (`+$1,938.00` / `+$1,677.58`, `1–2` br -> `1,076–1,492` locked out), and Non-Causal `21`-Setup Oracle (`+$3,184.00`, `Calmar 1.67`). | Wire `vxTermStructure.js` (`15m`-delayed forward-only roll chain) and begin prospective shadow tagging across all `~262` types (`hr-023` compliant; never modify active `A30` mid-stream). |
| **Tier 2: Exploratory / In-Window Leads** *(Need `2026-11-19+` Shadow Proof)* | Nominal/unadjusted `p < 0.10`, small `< 20d` samples, full-window assembly, or full-window `H1+H2` scans | 1. **Pooled Rare Stress-Catalyst Sleeve (`RTH_FLUSH_SHORT` `N=18 +$72.18/tr`, `GLOBEX_FLUSH_LONG` `N=18 +$24.92/tr` / Stress `n=13 +$42.66/tr`, `MAJOR_PIVOT_DEFENDED_BREAK_SHORT` `N=10 +$65.19/tr` / Stress `n=8 +$118.38/tr`, + `FAILED_SWEEP_REVERSAL` `+$27.84/tr` Stress vs `-$18.84/tr` Contango).**<br>2. **`Book C` (`followed_a = false`) `FLIP_DIRECTION`:** `AMT Tell` Stress `+$504.00` (`6d`, `n=3` flips `-$318.17 -> +$336.33/tr`, `Holm p = 0.661`).<br>3. **`ES` `30m` Alignment (`3c_+ES_NoDivRth`):** Full-window `1 MNQ` `+$10,980.42` (`Calmar 5.57`), `$4.5k` VaR15 `+$33,725.60` (`Calmar 9.65`), `H1 Calmar 3.72 -> 6.32`; **flat in `H2`** (`-$0.50/d`, `Holm p = 1.000`).<br>4. **`NISS-NQ` & Same-Day `ABVDIFF-NQ`:** `NISS` `Liq Pull` Stress (`-$48.84/tr`, `raw p = 0.004`, `H1 -60.27 / H2 -41.06`); `ABVDIFF` `OR5_FADE` (`+$14.39/tr`, `raw p = 0.034`, `H1 +4.93 / H2 +21.29`; both `Holm p = 1.000`).<br>5. **`.depth` Book Physics (`N3`):** `OR5` Iceberg (`+$13.61/tr`, `raw p = 0.057`, `Holm p = 0.229`); `Liq Pull` Thin Book (`+14.88 pt`, `raw p = 0.101`).<br>6. **In-Window Assembly (`+$8,910.13`, `0` br vs `146` unrouted steps) & `21` `H1+H2` Scan (`+$7,534` / `+$8,626.46` reg-matched):** Upper-bound / in-window reference only. | Log prospectively (`2026-11-19+`) in shadow; enforce Pooled Promotion Rule (`N >= 25`, `>= 15d`, single-setup cap `<= 50%`, `LOSO EV > $0`, `>= 10` shadow trades) before live sizing. Wire `ES` 1m reader as exploratory tie-breaker / `A26` plumbing only. |
| **Tier 3: Tested & Rejected** *(Do Not Build)* | Failed pre-registered Holm tests or degraded out-of-sample risk-adjusted return | 1. **`VX` Nowcast Entry Bridge (`N=9,469`):** `Holm p = 0.52..1.00` (plain delayed `VX2 - VX1` suffices).<br>2. **Quiet `.depth` Hedge (`N2`):** `Holm p = 0.738`; `.depth` degraded `N1` `R²` (`0.3792 -> 0.3590`).<br>3. **`+10m` Exits (`N4/N5`) & Naive `bar6` Scratch (`V5`):** `Holm p = 0.738..0.764`, `-3.65 pt`.<br>4. **Multi-Feed Stacking (`M2–M5`, `ZN`, `FESX`, `TICK-NQ`, `UDVR-NQ`):** `0/8` Holm passes; `4_AllCombined` cut `1 MNQ` Net `+$9,964 -> +$4,175`.<br>5. **Generic `1m` Exit Swaps (`T7`/`T8`):** `VX1`-adapt (`-$1.29/tr` Liq, `-$4.01/tr` `raw p = 0.061` `active_setups`) & partial profit-lock (`-$10.47/tr` Liq, `-$12.46/tr` `raw p = 0.047` `active_setups`) lost to original setup stops/T1.<br>6. **Setup-Free 1m Pivots (`P1–P4`):** `0/4` net-profitable passes (`P1` `n=20` `-$17.46`, `P3` `-$4.01` `Holm p = 0.000` `< $0`). | Closed/dropped (`ZN`, `FESX`, `TICK-NQ`, `UDVR-NQ` closed); keep original setup stops & targets as baseline until bespoke exits prove OOS. |

---

## 4. Empirical Findings Across All Pre-Registered & Exploratory Suites (`2026-11-18..2026-11-19`)
*(All `hr-023` compliant: `2025-05-17..2026-06-14` sealed window untouched; multi-feed warmup clamped strictly `>= 2026-06-15`; `research organization check: all clear`.)*

### What PASSED / Showed Strong Signal (Confirmatory + Walk-Forward + Exploratory Leads)
1. **`VX2 - VX1` Curve Separates Strategies by Regime (`2026-06-29..2026-11-18`, strict 15m delay + forward-only roll guard):**
   * **`Sim1 Fwd (12)` (`S1`, `N=866`, `89d`) — PASSED (`Holm p = 0.000`, `stableSign = true`):**
     * **Stress/Flat (`VX2 - VX1 <= P33`, `n=372`):** **`+$22.61/tr`** vs **Steep Contango (`>= P67`, `n=397`):** **`+$0.19/tr`** (diff **`-$22.42/tr`**, `CI [-37.43, -9.13]`).
     * Concentration check (`V1`): Top 5 Stress days (`Oct 14, 29, 26, 20, 08`) produced **`53.9%`** of Stress dollars (`> 35%` caution), **but** removing all 5 top days still leaves **`+$12.75/tr` vs `+$0.19/tr`** (`+$12.56/tr`, `CI [+$0.73, +$25.55]`, `raw p = 0.035`, `Holm p = 0.173`).
     * Workhorses inside the 12: `GLOBEX_VWAP_FADE_SHORT` (`+$13.03` Stress vs `-$7.36` Contango, `N=330`), `FLOOR_PIVOT_FADE_SHORT_OVERNIGHT` (`+$58.14` Stress), `CAM_S1_FADE_LONG` (`+$28.36` vs `+$6.00`); All-weather: `IB_HIGH_FADE_SHORT` (`+$13.23`/`+$11.73`), `STOP_SWEEP_SHORT` (`+$10.46`/`+$12.79`); Weak: `STOP_SWEEP_LONG` (`-$0.74` overall).
   * **`Liq Pull` RTH (`T3a`, `N=629`, `96d`) — PASSED (`Holm p = 0.092`):**
     * **Stress/Flat (`<= P33`, `n=313`):** **`+5.14 pt/tr`** vs **Steep Contango (`>= P67`, `n=210`):** **`-7.71 pt/tr`** (diff **`-12.85 pt`**, `CI [-24.72, -1.05]`). Confirmed by 9-day live `vacuum_live_events` log (`+8.40 pt` vs `-2.77 pt`).
   * **`AMT Tell` (`T1`, `V1/split`, `N=104`, `16d` — directional `< 20d`):**
     * **Opposite sign!** **Steep Contango (`n=35`):** **`+$18.56/tr`** vs **Stress/Flat (`n=57`):** **`-$31.74/tr`** (diff **`+$50.29/tr`**, `CI [+$8.70, +$105.95]`, `Holm p = 0.059`).
     * `T2` Bad-Refire Guard (skip 2nd+ trade when `spread <= P33 && vx1 >= P67`): cut loss `-$2,002.50 -> -$331.50` (`48/104` refires skipped) and halved daily peak give-back (`$331.63 -> $160.25/day`, `p = 0.053`, `Holm p = 0.107`).
   * **Additional Families from 60-Family Scan (exploratory, `2026-07-15..2026-11-18`):**
     * `OR30_HIGH_FADE` (`N=91`, `24d`): `+$38.60/tr` Contango vs `-$4.87/tr` Stress (`raw p = 0.000`).
     * `FAILED_SWEEP_REVERSAL` (`N=190`, `49d`): `+$27.84/tr` Stress vs `-$18.84/tr` Contango (`raw p = 0.016–0.023`).
     * `OR5_FADES` (`N=595`, `77d`): `+$3.66/tr` Contango vs `-$9.95/tr` Stress (`raw p = 0.025`).
     * `PD_SESSION_MID_FADE` (`N=79`, `20d`): `+$10.24/tr` Stress vs `-$18.97/tr` Contango (`raw p = 0.039`).
2. **Delayed `VX1` Predicts Forward 30m Range Beyond `ATR15`:**
   * `T5` (`N=2,147`, `98d`, `2026` forward): **PASSED (`Holm p = 0.000`)** — `+37.28 pts` overall (`Mid ATR +19.57 pt p=0.000`, `High ATR +30.67 pt p=0.011`). Matches `EXPLORE` (`2025` `VIX_CGI`, `+26..+64 pt`).
3. **Regime Routing Transforms Prop Equity (`V6b`), `1 MNQ` Required:**
   * Unrouted Prop Sim (`$2,000` Trailing DD): `+$813.33` net, `$1,969.17` Max DD (`Calmar 0.413`); Regime-Routed first: **`+$7,941.50` net (`Calmar 3.677`)**, **but** scaling to `3 MNQ` tripped 1 `$2,160.00` breach -> stick to `1 MNQ`.
4. **15m `VX` Nowcaster Predicts Live `ΔVX` Statistically (`N1`, `B1`):**
   * `N1` (`VX1`, `R² = 0.3792`, `15.5%` MAE drop, `Holm p = 0.000`); `B1` (`Spread`, `R² = 0.2134`, `Holm p = 0.007`).
5. **Promising Shadow Leads Needing `30+` Days (`V2`, `V4`, `N3`):**
   * `AMT Tell` shadow books in Stress (`6d`): `Book B` halved loss (`-$1,459.5 -> -$717.8`, `p = 0.065`); `Book C` turned positive (`+$504.0`; `n=3` flips `-$318.2 -> +$336.3/tr`); `Book D`/`Book F` improved both sides.
   * Local `.depth` (`82d`): `OR5_FADES` Iceberg Absorption `+$5.29` vs `-$8.32` (`+$13.61/tr`, `raw p = 0.057`, `Holm p = 0.229`); `Liq Pull` Thin 40-level Book `+6.95 pt` vs `-7.93 pt` (`+14.88 pt`, `raw p = 0.101`).
   * `Argon FFC` (`7d`, `N=237`): `+7.38 pt` Stress vs `-1.28 pt` Contango (`7d` only — clustered).

6. **Strict `H1 -> H2` Out-of-Sample Walk-Forward Proof (`scripts/backtest_individual_vs_pooled_wf_h2_20261119.mjs`, Held-Out `H2: 2026-09-09..2026-11-18`, `1 MNQ` `$2,000` Trailing-DD Account):**
   | Arm (`H2` Out-of-Sample) | `1 MNQ` Taken (`Skipped`) | `WR` | Net P&L | Max Trailing DD | Actual Breaches (`Locked Out?`) | Calmar | `$4.5k` VaR15 Net (`Calmar`, `br`) |
   |---|---|---|---|---|---|---|---|
   | **`1_Pooled_Core (VX + .depth)`** | `451` (`0`) | `48.8%` | **`+$6,458.63`** | `$1,972.00` | **`0` (`No`)** | **`3.28`** | **`+$19,571.51` (`5.50`, `0` br)** |
   | `2_Indiv_H1_Frozen (N>=20, EV>0, NoVX)` | `586` (`175`) | `39.4%` | `+$681.25` | `$2,081.50` | **`2` (`Yes`)** | `0.33` | `+$2,951.50` (`0.75`, `0` br) |
   | `3_Indiv_H1_Frozen (N>=12, EV>0, +VX)` | `214` (`254`) | `45.3%` | `+$488.50` | `$2,073.83` | **`2` (`Yes`)** | `0.24` | `+$4,375.50` (`1.02`, `0` br) |
   | `4_Indiv_CausalRolling (N>=20, NoVX)` | `329` (`1,492`) | `43.2%` | `+$1,938.00` | `$2,035.50` | **`2` (`Yes`)** | `0.95` | `-$131.50` (`-0.03`, `0` br, `1,952` skp) |
   | `5_Indiv_CausalRolling (N>=15, +VX)` | `210` (`1,076`) | `44.3%` | `+$1,677.58` | `$2,056.50` | **`1` (`Yes`)** | `0.82` | `+$6,062.33` (`1.57`, `0` br) |
   | `6_ORACLE_InSample21 (Non-Causal Ref)` | `213` (`0`) | `45.1%` | `+$3,184.00` | `$1,909.50` | `0` (`No`) | `1.67` | `+$7,886.50` (`0.78`, `1` br / `50` skp) |
   * **Key Lesson:** Individual setup-by-setup winner picking at `N >= 15–20` overfit noisy 2-month winners (`H1 -> H2` blew out `$2k` trailing DD with `175–1,492` locked-out skips), whereas **Pooled Regime Routing (`VX2 - VX1` + `.depth`)** delivered **more than double** the out-of-sample profit and Calmar of even the hindsight `21`-setup oracle (`+$6,458.63` vs `+$3,184.00`) with `0` breaches. Note: In the audit cleanup, post-lockout skips (`175..1,492` here; `1,404` on `0_Unrouted` vs `3` real breaches) are reported separately so breach counts reflect real DD blowouts rather than skipped candidates.
   * **In-Window Reference Benchmarks Only *(NOT OOS)*:** Full-window Combined Assembly ([reports/vx_combined_assembly_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/vx_combined_assembly_2026-11-19.md)) hit `+$8,910.13` (`0` br vs `+$4,991.75` unrouted / `146` post-breach trade steps), and the `21` `H1+H2`-consistent scan setups ([docs/VX_ALL_262_TYPES_SCAN_20261119.md](file:///home/mmoniz/trading-journal/docs/VX_ALL_262_TYPES_SCAN_20261119.md)) summed `+$7,534` (`N=1,164`; `+$8,626.46` regime-matched). Both are non-causal upper-bound benchmarks ONLY; use the `H1 -> H2` walk-forward table above for true OOS expectations.

### What FAILED / Was NOT SHOWN (Do Not Re-Build)
1. **Nowcast Entry Bridge vs Plain Delayed `VX2 - VX1` (`B2–B5`, `A1–A5`, `N=9,469`):** `NOT SHOWN` (`Holm p = 0.52..1.00`). Only flips `0.3%–2.2%` of entries; **plain 15m-delayed `VX2 - VX1` is sufficient and simpler.**
2. **30-Min Curve Velocity `dSpread30` (`V6a`):** `NOT SHOWN` (`p = 0.761`/`0.953`).
3. **Quiet `.depth` Institutional Hedge Detection (`N2`):** `NOT SHOWN` (`p = 0.492`/`0.638`) — CBOE/OTC option hedges don't show on quiet CME NQ DOM, and `.depth` degraded `N1` Nowcaster $R^2$ (`0.3792 -> 0.3590`).
4. **Mid-Trade `+10m` Exits (`N4`, `N5`) & Naive `bar6` Scratch (`V5`):** `NOT SHOWN` (`+1.06 pt/tr p = 0.268`, `AMT Tell` `2` hits `p = 0.246`, blind `bar6` scratch `-3.65 pt`).
5. **Pooled `VX1` (`S6`, `+$0.91/tr`, `p = 1.000`), `Liq Pull` GBX (`T3b`, `p = 0.779`), `Turn Signal` (`V3`, `p = 0.301`), `VIX` Runner Hold (`T2` 2025), Broad `S2–S5` (`Holm p = 0.337..1.000`):** All `NOT SHOWN`.
6. **Multi-Feed Incremental Ablation & Generic `1m` Partial Profit-Locks ([reports/multi_feed_ablation_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/multi_feed_ablation_2026-11-19.md), `0/8` Holm passes, strictly post-seal `2026-06-15` warmup + unbiased `expires_at` horizon):**
   * **Rejected Feeds (`DROPPED`):** **`ZN`** (`10Y` Note — cut `1 MNQ` Net `+$9,964 -> +$5,073`, opposite sign `T1`), **`FESX`** (`Euro Stoxx` — hurt `H2` Calmar `3.28 -> 1.92`), **`TICK-NQ`** (cut `1 MNQ` Net `+$7,901`, `$4.5k` VaR15 `+$27.9k -> +$20.0k`), and **`UDVR-NQ`** (hurt `1 MNQ` `+$8,716` & `$4.5k` VaR15 `+$23.9k`). Stacking `ZN+FESX+UDVR` (`4_AllCombined`) choked trades (`617 -> 210`) and slashed Net (`+$9,964 -> +$4,175`).
   * **Rejected Generic Exit Swaps (Unbiased Ex-Ante `expires_at` Horizon):** Neither `VX1`-scaled targets/stops (`-$1.29/tr` `Liq Pull`; `-$4.01/tr`, `+$6,973.82` vs `+$9,413.55` fixed `1m`, `raw p = 0.061` on `active_setups`) nor `1m` partial profit-locks (`-$10.47/tr` `Liq Pull`; `-$12.46/tr`, `+$11,239.20` vs `+$18,827.11` `2 MNQ`, `raw p = 0.047` significantly worse on `active_setups`) beat the original setup stops & targets (`+$10,935.80` DB net). Keep original setup stops/targets until bespoke replacements prove OOS!
7. **Setup-Free 1-Minute Bar Pivots ([reports/setup_free_pivots_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/setup_free_pivots_2026-11-19.md), `0/4` Net-Profitable Passes):** `P1` RTH Contango `.depth` Iceberg Fade (`n=20`, `-$17.46/tr`, `Holm p = 1.000` after unconditional 5-bar `iceWin` fix), `P2` Thin-Book Push (`+$2.68` vs `+$5.02` random, `Holm p = 1.000`), `P3` GBX Stress VWAP-Stretch Hook (`+$8.87/tr` lift `Holm p = 0.000` **but Net `-$4.01/tr` < `$0`**), `P4` GBX Contango Hook (`-$0.79/tr`, `Holm p = 0.390`). Generic bar-level hooks don't replace named structural levels.

---

## 5. Actionable Next Build Plan for Claude
1. **Build `server/services/vxTermStructure.js`:** Tail-read `/mnt/c/SierraChart-DTC/Data/VX*_FUT_CFE.scid` every 60s with the deterministic forward-only RTH-volume/expiry roll chain, strict `< floorMinute(now) - 15m` causal delay, and rolling 20-day `P33`/`P67` quantiles (`vx1`, `spread = vx2 - vx1`).
   * **Contract Continuity Note:** User currently has `VXZ26` + `VXF27` streaming (`VX1` + `VX2`). Keep 3–4 consecutive `VX` contracts open/downloading in Sierra Chart (`VXZ26`, `VXF27`, **`VXG27`**, **`VXH27`**) so mid-December expiry doesn't drop `VX2` and optionally allow `VX3 - VX2` smoothing during expiry week (`$VIX3M` index not required).
2. **Start Prospective Shadow Tagging (Never Modify Active `A30` Reads Mid-Stream):**
   * Tag **all `~262` setup types** prospectively (`2026-11-19+`) with `{ vx1, vx2, spread, spreadPct, isSteepContango, isStressFlat }` + local `.depth` iceberg/thin-book score (`N3`) + candidate `ES` / `NISS-NQ` / `ABVDIFF-NQ` tags.
   * **Preserve Infrequent / Rare High-Selectivity Setups (`Pooled Promotion Rule`):** User explicitly noted on `2026-11-19` not to drop infrequent triggers just because single-type `N < 40–60`. Pool selective triggers (`RTH_FLUSH_SHORT` `N=18 +$72.18/tr` / Stress `n=13 +$46.91/tr`, `GLOBEX_FLUSH_LONG` `N=18 +$24.92/tr` / Stress `n=13 +$42.66/tr`, `MAJOR_PIVOT_DEFENDED_BREAK_SHORT` `N=10 +$65.19/tr` / Stress `n=8 +$118.38/tr`, plus `OPEN_DRIVE_SHORT`, `MINOR_DEFENDED_LEVEL`, `STALL_DEFENDED_LEVEL`, `OPENING_DRIVE_15MIN`, `IB_LOW_PNR`) into a **pooled Rare Stress-Catalyst / Contango-Fade sleeve** alongside `FAILED_SWEEP_REVERSAL`. **Mandatory Pooled Promotion Gate (Exploratory -> Live):** pooled `N >= 25` across `>= 15` unique days, single-setup contribution cap `<= 50%`, leave-one-setup-out (LOSO) EV `> $0`, positive prospective forward shadow verify (`>= 10` shadow trades), and explicit exclusion of negative outliers like `RTH_FLUSH_LONG` (`-$23.55/tr`). Also keep the `21` `H1+H2`-consistent scan candidates ([docs/VX_ALL_262_TYPES_SCAN_20261119.md](file:///home/mmoniz/trading-journal/docs/VX_ALL_262_TYPES_SCAN_20261119.md)) in `VX` shadow watch for OOS confirmation.
   * Evaluate `AMT Tell` (`T1`/`T2` refire guard & `Book B/C/D/F` in Stress — note in [reports/vx_combined_assembly_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/vx_combined_assembly_2026-11-19.md), `AMT Tell` in Stress should only be active on `Book C` flip signals `followed_a = false`, not `followed_a = true`) and `Liq Pull` RTH (`T3a`) once fresh prospective samples hit `30` days / `N=60`.
   * **Generalize `FLIP_DIRECTION` (`Book C` pattern) in shadow:** Whenever `AMT Tell` (or other high-accuracy inflection setups) fires in `isStressFlat` (`VX2 - VX1 <= P33`), or `Liq Pull` RTH fires in `isSteepContango` (`>= P67`), log a prospective shadow counterfactual for **flipping the entry direction** (`TAKE` vs `SKIP` vs `FLIP_DIRECTION`) with symmetric causal stops so the model learns when a turning point is a reversal vs a breakout inflection.
3. **1-Minute Path Replay & Model-Managed Stops / Targets / Exits (Explicit User Mandate):**
   * **User Approval:** User explicitly noted on `2026-11-19` that they are *"totally open to having [1-minute path ideas] replace stops and targets if that proves out in backtesting."*
   * **Why 1-Minute Paths Matter vs Summary `MAE/MFE`:** `active_setups` rows (`SIM1_FWD`, `OR5_FADE`, `FAILED_SWEEP`) currently record only aggregate `mae_points` and `mfe_points`, losing intra-trade time order. Moving setup simulation onto true causal 1-minute paths from `price_bars_primary` (conservative stop-first within each 1m candle, identical to [scratch/sim_4500dd_adds_20261119.mjs](file:///home/mmoniz/trading-journal/scratch/sim_4500dd_adds_20261119.mjs)) allows rigorous testing of **replacing fixed setup stops/targets/time-expiries with regime-adaptive management** — e.g.:
     * `VX1` + `Head 1` realized-vol adaptive stops (`2.5×ATR15` vs level stops) & dynamic runner holds / time-stops (`Contango` tighter fades vs `Stress` trend holds).
     * Causal heat/deterioration exits and **partial scale-outs (profit-lock)** *without* the naive breakeven-stop trap: testing a naive `+1.5×ATR15` winner-add moving the combined stop to breakeven on `Liq Pull` RTH Stress collapsed bar-by-bar Net P&L from `+$6,376.42 -> +$509.75` (`15%` cushion VaR) by choking normal noise and permanently raising intraday trailing `HWM`. Any future add/exit replacement must lock realized partials or adapt trail width on `1m` paths and prove out strictly out-of-sample (never peeking `2025-05-17..2026-06-14` without `hr-023` approval).
4. **Integrate Into Model 1 (Trade Manager / VaR) & Model 2 (HMM / Depth):**
   * Keep `1 MNQ` live cap ([orderSweep.js#L333](file:///home/mmoniz/trading-journal/server/services/sierraChart/orderSweep.js#L333)) for `$2,000` trailing-DD prop survival (`0` breaches vs `146` post-breach trade steps unrouted in [reports/vx_combined_assembly_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/vx_combined_assembly_2026-11-19.md), and `0` breaches vs `1–2` H2 walk-forward blowouts for individual `N>=20` selection).
   * **Prop Scaling Reference (`$4,500` DD / `1–10 MNQ` In-Window Check, Non-OOS):** Dynamic VaR at **`10%–15%` of remaining cushion per trade** (`2.65–3.34` avg `MNQ`) hit `+$22,730–$26,089` Net with `0` breaches (Calmar `7.38–9.04`), whereas Fixed `3 MNQ` blew (`64` breaches) and `>= 20%` cushion starved after peak pullbacks (`585–642` setups skipped). Prospective forward proof (`2026-11-19+`) required before any multi-micro promotion.
5. **Real-Time `ES` Model Input (`ESZ26.scid` Tail-Reader, Structural/Macro Only):**
   * **Current Gap:** `price_bars_es` (`1.50M` bars) is only refreshed *nightly* by [scripts/refresh_es_bars.sh](file:///home/mmoniz/trading-journal/scripts/refresh_es_bars.sh#L5) (`nothing live reads price_bars_es`), even though `/mnt/c/SierraChart-DTC/Data/ESZ26.scid` streams live tick-by-tick.
   * **Respect Existing Studies (`A26` & `hr-023`):** Do **not** interrupt active `A26` (`SHARED` vs `NQ_ONLY` on `Liq Pull`, waiting on `N=60` forward `NQ_ONLY` RTH rows in `vacuum_forward_labels`). Do **not** repeat 1-minute `NQ/ES` return divergence (`study_nq_es_divergence_20261026.mjs` `-3.03 pt` RTH / `-2.51 pt` Globex) or 1m level corroboration (`ES_CORROBORATION_PREREG_20261026.md`, `NOT SHOWN` because 1m `NQ`/`ES` correlate `~0.916`).
   * **How to Wire `ES` Cleanly:**
     * Mirror `vxTermStructure.js` with a lightweight tail-reader on `/mnt/c/SierraChart-DTC/Data/ES[HMUZ][0-9][0-9].scid` (`ts < floorMinute(now)`) for zero-latency causal `ES` context (`15m–60m` scale, not 1m tick noise).
     * Expose two slow structural features to the Regime Router / `FLIP_DIRECTION` & setup shadow tests: (1) **`15m–60m` beta-adjusted rotation & vol ratio** (`NQ_ret - β·ES_ret`, `NQ_ATR / ES_ATR` to tell tech-led rotation from broad macro S&P impulse), and (2) **structural session-level confirmation (`SMT`)** at `IBH`/`IBL`/`OR30`/`PDH`/`PDL` (`did ES also break or hold its equivalent level?`). If `A26` passes at `60` rows, the same live `.scid` reader unlocks real-time `SHARED`/`NQ_ONLY` gating immediately.
   * **Passive Multi-Feed Final Selection (`2026-11-19` Exploratory Ablation):** Per [reports/multi_feed_ablation_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/multi_feed_ablation_2026-11-19.md), user **closed `ZN`, `FESX`, `TICK-NQ`, and `UDVR-NQ`** and kept **only** two lightweight `$0` Market Stats symbols open strictly for prospective `2026-11-19+` shadow logging (both exploratory, `Holm p = 1.000`): (1) **`NISS-NQ`** (`Liq Pull` Stress extreme `|NISS| >= P67` earned `+$27.82` vs `-$21.02` balanced, `raw p = 0.004`, consistent `H1 -$60.27 / H2 -$41.06`), and (2) **`ABVDIFF-NQ`** (strictly same-day `<= 20m` delta on `OR5_FADE`: calm earned `+$11.51` vs `-$2.87`, `raw p = 0.034`, consistent `H1 +$4.93 / H2 +$21.29`). **Exploratory `ES` note (`3c_+ES_NoDivRth`):** lifted full-window `1 MNQ` Net (`+$9,964 -> +$10,980`, `Calmar 5.05 -> 5.57`), `$4.5k` VaR15 (`+$27.9k -> +$33.7k`, `Calmar 7.81 -> 9.65`), and `H1` Calmar (`3.72 -> 6.32`), **but** was flat in held-out `H2` (`-$0.50/d`, `Holm p = 1.000`) — wire `ES` as an exploratory macro/SMT tie-breaker rather than a standalone confirmed gate. Do not re-test dropped feeds unless prospectively pre-registered.
6. **Quick-Check UX Fixes (Optional Cleanup):**
   * Fix `MODELS & DECISION EXPLORER` in [quick-check.html](file:///home/mmoniz/trading-journal/server/public/quick-check.html) so `vac` shows `SKIPPED_*` (`taken=true, active_setup_id=null`) events and multi-day `vac`/`tell` tabs also read rejected detections, and confirm with user whether `MARKET_MECHANICS_SIM1` (`setupEligibility.js#L138`) should stay on or use `VX` gating once ready.

---

## 6. Complete Artifact & Verification Index
* **Pre-Registrations:**
  * [docs/VIX_INTRADAY_EXPLORE_PREREG_20261118.md](file:///home/mmoniz/trading-journal/docs/VIX_INTRADAY_EXPLORE_PREREG_20261118.md)
  * [docs/VX_FUTURES_FORWARD_PREREG_20261119.md](file:///home/mmoniz/trading-journal/docs/VX_FUTURES_FORWARD_PREREG_20261119.md)
  * [docs/VX_SETUPS_FORWARD_PREREG_20261119.md](file:///home/mmoniz/trading-journal/docs/VX_SETUPS_FORWARD_PREREG_20261119.md)
  * [docs/VX_EXTENDED_VALIDATION_PREREG_20261119.md](file:///home/mmoniz/trading-journal/docs/VX_EXTENDED_VALIDATION_PREREG_20261119.md)
  * [docs/VX_NOWCAST_AND_DEPTH_HEDGE_PREREG_20261119.md](file:///home/mmoniz/trading-journal/docs/VX_NOWCAST_AND_DEPTH_HEDGE_PREREG_20261119.md)
  * [docs/VX_NOWCAST_ENTRY_BRIDGE_PREREG_20261119.md](file:///home/mmoniz/trading-journal/docs/VX_NOWCAST_ENTRY_BRIDGE_PREREG_20261119.md)
  * [docs/VX_NOWCAST_ALL_SETUPS_PREREG_20261119.md](file:///home/mmoniz/trading-journal/docs/VX_NOWCAST_ALL_SETUPS_PREREG_20261119.md)
  * [docs/MULTI_FEED_INCREMENTAL_PREREG_20261119.md](file:///home/mmoniz/trading-journal/docs/MULTI_FEED_INCREMENTAL_PREREG_20261119.md)
  * [docs/SETUP_FREE_PIVOT_PREREG_20261119.md](file:///home/mmoniz/trading-journal/docs/SETUP_FREE_PIVOT_PREREG_20261119.md)
  * [docs/VX_ALL_262_TYPES_SCAN_20261119.md](file:///home/mmoniz/trading-journal/docs/VX_ALL_262_TYPES_SCAN_20261119.md)
  * [docs/INDIVIDUAL_VS_POOLED_WALKFORWARD_SCOPE_20261119.md](file:///home/mmoniz/trading-journal/docs/INDIVIDUAL_VS_POOLED_WALKFORWARD_SCOPE_20261119.md)
* **Reports:**
  * [reports/vx_futures_forward_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/vx_futures_forward_2026-11-19.md)
  * [reports/vx_setups_forward_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/vx_setups_forward_2026-11-19.md)
  * [reports/vx_extended_validation_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/vx_extended_validation_2026-11-19.md)
  * [reports/vx_nowcast_depth_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/vx_nowcast_depth_2026-11-19.md)
  * [reports/vx_nowcast_entry_bridge_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/vx_nowcast_entry_bridge_2026-11-19.md)
  * [reports/vx_combined_assembly_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/vx_combined_assembly_2026-11-19.md)
  * [reports/multi_feed_ablation_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/multi_feed_ablation_2026-11-19.md)
  * [reports/setup_free_pivots_2026-11-19.md](file:///home/mmoniz/trading-journal/reports/setup_free_pivots_2026-11-19.md)
* **Scripts & Cache Builders:**
  * [scripts/backtest_vix_intraday_explore_20261118.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_vix_intraday_explore_20261118.mjs)
  * [scripts/backtest_vx_futures_forward_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_vx_futures_forward_20261119.mjs)
  * [scripts/backtest_vx_setups_forward_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_vx_setups_forward_20261119.mjs)
  * [scripts/backtest_vx_extended_validation_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_vx_extended_validation_20261119.mjs)
  * [scripts/backtest_vx_nowcast_depth_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_vx_nowcast_depth_20261119.mjs)
  * [scripts/backtest_vx_nowcast_entry_bridge_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_vx_nowcast_entry_bridge_20261119.mjs)
  * [scripts/backtest_vx_nowcast_all_setups_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_vx_nowcast_all_setups_20261119.mjs)
  * [scripts/backtest_vx_combined_assembly_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_vx_combined_assembly_20261119.mjs), [scripts/backtest_multi_feed_ablation_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_multi_feed_ablation_20261119.mjs)
  * [scripts/backtest_setup_free_pivots_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_setup_free_pivots_20261119.mjs), [scripts/backtest_vx_all_262_scan_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_vx_all_262_scan_20261119.mjs), [scripts/backtest_individual_vs_pooled_wf_h2_20261119.mjs](file:///home/mmoniz/trading-journal/scripts/backtest_individual_vs_pooled_wf_h2_20261119.mjs)
  * **Key Result JSONs:** [scratch/multi_feed_ablation_20261119.json](file:///home/mmoniz/trading-journal/scratch/multi_feed_ablation_20261119.json), [scratch/setup_free_pivots_20261119.json](file:///home/mmoniz/trading-journal/scratch/setup_free_pivots_20261119.json), [scratch/individual_vs_pooled_wf_20261119.json](file:///home/mmoniz/trading-journal/scratch/individual_vs_pooled_wf_20261119.json), [scratch/all_262_setups_vx_scan_20261119.json](file:///home/mmoniz/trading-journal/scratch/all_262_setups_vx_scan_20261119.json)
  * [scratch/sim_4500dd_adds_20261119.mjs](file:///home/mmoniz/trading-journal/scratch/sim_4500dd_adds_20261119.mjs), [scratch/build_multifeed_1m_cache_20261119.mjs](file:///home/mmoniz/trading-journal/scratch/build_multifeed_1m_cache_20261119.mjs)
  * [scratch/build_vx_1m_cache_20261119.py](file:///home/mmoniz/trading-journal/scratch/build_vx_1m_cache_20261119.py), [scratch/build_depth_1m_cache_20261119.py](file:///home/mmoniz/trading-journal/scratch/build_depth_1m_cache_20261119.py)
* **Governance Check:** `node scripts/build_research_index.mjs && node scripts/check_research_organized.mjs` -> `all clear`.
