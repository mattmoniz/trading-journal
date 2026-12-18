# Research Handoff to Claude: 10-Year ES & NQ Intraday Session, Microstructure & `active_setups` Overlay

**Author:** Gemini (Antigravity) — per user request (2026-12-15)  
**Status:** Exploratory raw-bar discovery + read-only `active_setups` cross-check. **No files or DB rows in `trading-journal` were modified.**  
**Audit Note (`hr-034` / `hr-023`):** Per house rules, Claude should independently re-query 3–5 key claims (especially the `active_setups` cohort numbers, day-blocked CIs, and B0 replay overlap) and log a `research_looks` entry before wiring any gate, sizing rule, or dashboard card.

---

## 1. Data Sources, Methodology & Reproducibility

### Raw Bar Dataset (10.4 Years, Zero Lookahead)
* **Source:** Public 1-minute CME continuous futures Parquet (`syncster-data/historical-market-data`) stored locally at `/home/mmoniz/.gemini/antigravity-cli/scratch/es-nq-intraday-study/data/` (`ES.parquet`, `NQ.parquet`, `VIX.parquet`).
* **Session Definition:** Globex Open **18:00 ET** → Cash Close **16:00 ET** (22 hours = **1,320 one-minute bars** / **264 five-minute bars** per session; excludes 16:00–17:59 maintenance/post-cash and excludes holidays/half-days with `< 200` five-minute bars or missing open/close anchors).
* **Sample Size:** `ES` = **2,588** full weekday sessions (`2016-05-31` to `2026-10-20`), `NQ` = **2,572** full weekday sessions (`2016-06-09` to `2026-10-20`).
* **Replication Standard:** Every market-behavior finding was split **In-Sample (`2016–2021`) vs. Out-of-Sample (`2022–2026`)**, and minute/5-minute scans applied **Benjamini-Hochberg FDR (`q < 0.05`)**.

### `trading_journal` Read-Only Joins (Zero Lookahead)
* **`iv_daily_history`:** Strictly prior trading day close (`shift(1)`): `VIX`, `VIX9D`, `VXN`, `VVIX`, `VIX1D`. Derived `vix_daily = prev_VIX / 16.0` and `term_ratio = prev_VIX9D / prev_VIX`.
* **`amt_daily_state` (`symbol='NQ'`, `2023–2026`, `N=842` overlapped sessions):** `s1_state` (known 09:30 ET), `s2_state` (known 10:30 ET).
* **`event_calendar` (`2023–2026`):** `CPI`, `NFP`, `FOMC_DECISION`.
* **`active_setups` (`2026-07-08` to `2026-12-15`):** Filtered strictly per `CLAUDE.md` (`hr-006`, `hr-007`, `cv-001`, `cv-051`, `cv-073`):
  * `origin_status IN ('ACTIVE', 'SHADOW')` AND `is_cluster_primary = true`
  * `status IN ('RESOLVED', 'EXPIRED')` AND `actual_pnl IS NOT NULL`
  * All 5 `*_basis` columns (`ib_window_stale_basis`, `stale_entry_price_basis`, `late_fill_past_expiry_basis`, `bad_bars_basis`, `stale_levels_basis`) = `false`
  * Excluded `2026-07-09`..`2026-09-16` `EXTRACT(HOUR FROM fired_at) IN (16, 17)` flood rows (`fired_at` treated as naive ET, matching DB timezone `America/New_York`).
  * Clean counts: **`ACTIVE N = 1,532` (106 days)**, **`SHADOW N = 11,127` (127 days)**.
  * Scored with **`sum(actual_pnl) / N`** (`hr-062`) and **day-blocked 95% bootstrap CIs** (1,000 resamples by `trade_date`, `hr-038`/`cv-025`), split by `is_rth` (`hr-002`/`hr-039`).

### Reproducible Scripts & Full Reports
* Pass 1 (Cones, Sub-Sessions, HOD/LOD, Conditionals): `/home/mmoniz/.gemini/antigravity-cli/scratch/es-nq-intraday-study/analyze_sessions.py`
* Pass 2 (IV Term Structure, Stat Book, AMT, ES/NQ SMT, Events, `active_setups`): `/home/mmoniz/.gemini/antigravity-cli/scratch/es-nq-intraday-study/pass2_deep_study.py`
* Pass 3 (1,320-Min Volatility Clock, Fade-vs-Momentum Clock): `/home/mmoniz/.gemini/antigravity-cli/scratch/es-nq-intraday-study/pass3_minute_microstructure.py`

---

## 2. Verified Market-Behavior Findings (10-Year Raw Bars, IS vs. OOS)

### A. Time-of-Day Range Budget (Expected Move Cone)
* **Full-session median / 90th range:** `ES` = **1.11% / 2.49%** (`1.02× VIX/16`); `NQ` = **1.55% / 3.16%** (`1.41× VIX/16`).
* **Cumulative range completion (median % of full-day range already printed):**
  * `03:00` (London): `38%` ES / `37%` NQ
  * `09:30` (RTH Open): `64%` ES / `62%` NQ
  * `10:30` (IB Close): **`78%` ES / `80%` NQ** (median remaining expansion = `0.23%` ES / `0.28%` NQ)
  * `12:00` (Noon): **`89%` ES / `91%` NQ**
  * `14:00`: **`99%` ES / `100%` NQ** (most afternoon movement stays *inside* the established day's high/low).
* **Sub-session intensity (median range per hour):** `09:30–10:30` (`0.449%/hr` ES, `0.720%/hr` NQ) is **10×–12×** Asia (`0.043%` / `0.059%/hr`) and **~6×–7.5×** London (`0.074%` / `0.096%/hr`).
* **HOD/LOD Timing (`chi2 p ≈ 0`):** Overnight sets LOD more often than HOD (`46.1%` vs `38.1%` ES; `43.3%` vs `36.3%` NQ). Final hour (`15:00–16:00`) sets HOD far more often than LOD (`24.7%` vs `16.0%` ES; `22.9%` vs `15.0%` NQ).

### B. Range-Sizing Upgrades Over Flat `VIX / 16`
1. **`VIX9D / VIX` Term Structure (Massive Range Scaler, Direction-Neutral):**
   * Deep Contango (`< 0.92`, `N=1,217`): `ES` `0.83%` (**`0.88× VIX/16`**), `NQ` `1.17%` (**`1.23×`**)
   * Normal (`0.92–1.02`, `N=887`): `ES` `1.30%` (**`1.13× VIX/16`**), `NQ` `1.71%` (**`1.49×`**)
   * Backwardation (`> 1.02`, `N=453`): `ES` `1.92%` (**`1.34× VIX/16`**), `NQ` `2.47%` (**`1.71×`**)
   * High `VVIX (> 110)` also lifts NQ whipsaw rate from `14.3%` (`< 90`) to `19.3%`.
2. **Day-over-Day Red/Green Streaks (Volatility Expansion vs. Compression):**
   * `ES` median daily range: After 3+ Green = **`0.85%`** → 1 Green = `0.96%` → 1 Red = `1.22%` → 2 Red = `1.35%` → 3+ Red = **`1.52%`** (**1.8× wider**).
   * `NQ` median daily range: After 3+ Green = **`1.17%`** → 1 Red = `1.68%` → 2 Red = `1.85%` → 3+ Red = **`1.96%`** (**1.7× wider**).
   * Modest bounce skew on NQ after Red days: `57.3%–57.5%` green (`p ≤ 0.04`), mean return `+0.14% / +0.17% / +0.25%` after 1/2/3+ Red days vs `+0.03%` after 1 Green.
3. **Monthly Volatility Cycle (`N=10–11y`, context only):** Widest daily ranges in **March** (`1.86%` ES / `2.31%` NQ); quietest in **Jul–Aug** (`0.80–0.84%` ES / `1.24–1.29%` NQ) and **Dec** (`0.89%` / `1.20%`). Strongest directional months (IS & OOS): **Jan** (NQ 90%), **May** (ES 90%), **Jul** (ES 91%, NQ 82%), **Nov** (80% both). Weakest: **Feb** (NQ 30%, ES 40%).

### C. Structural Boundaries, Stat Book Codes & Directional Tilts (All Verified IS & OOS)
* **Overnight & IB Boundaries (10-year):**
  * RTH breaks ≥1 overnight extreme: **`94.4%` ES / `95.5%` NQ**; ≥1 overnight extreme holds all day: **`78.6%` ES / `75.2%` NQ**.
  * IB (`09:30–10:30`) breaks ≥1 side by 16:00: **`97.8%` ES / `96.2%` NQ**; breaks *both* sides (whipsaw): only **`21.8%` NQ** (`28.6%` ES).
  * First IB break closes on that side of IB midpoint: **`71.9%` ES / `74.3%` NQ** (`NQ IS 72.0% → OOS 77.0%`); hits `+0.5× IB`: **`59.7%` ES / `53.7%` NQ**.
* **Stat Book Codes (`loc_pd`, `loc_on`, `ibpos`):**
  * `loc_pd = INSIDE_PD`: Gap fills **`70.5%` ES / `70.6%` NQ** (`NQ IS 70.8% → OOS 70.3%`).
  * `loc_pd = ABOVE_PDH`: Gap fill drops to `44–47%`; holds above PDH at close **`70.8%` ES / `69.6%` NQ**.
  * `loc_on` top/bottom 1/3 → sweeps nearest ON extreme **`80–85%`** (vs `33–38%` opposite).
  * `ibpos` top/bottom 1/3 at 10:30 → breaks nearest IB extreme first **`81.8%–83.7%`**.
* **ES vs. NQ 10:00 AM Leadership (SMT):**
  * When `09:30–10:00` has **`NQ > 0` & `ES < 0`** (`N=264`), `10:00–16:00` closes green **`60.6%` on NQ** (`IS 61.1% / OOS 59.8%`) and drags **ES green `60.2%`**. The reverse (`ES > 0 & NQ < 0`, `N=237`) is weak (`53.6–54.0%`).
* **Day-of-Week & Macro Events:**
  * **Monday RTH Green:** `NQ` **`59.5%`** (`IS 59.3% → OOS 59.7%`, `N=479`); `ES` **`57.1%`** (`IS 55.2% → OOS 59.3%`, `N=482`). Thursday has the widest median range (`1.65%` NQ / `1.18%` ES).
  * **FOMC (`2023–2026`, `N=29`):** **`41.4%` dual-IB whipsaw rate** (**2.6×** normal `15.7%`), compressed overnight (`0.70%` vs `0.86%`).
* **AMT `s2_state` (known 10:30 AM, `N=842`):** `MIGRATE_UP` → `58.5%` RTH green & `44.3%` trend-day rate; `MIGRATE_DN` → `58.2%` RTH red (`41.8%` green).

### D. 1,320-Minute Volatility Clock & Fade-vs.-Momentum Clock
* **Exact-Minute Volatility Shocks (both ES & NQ):** `18:00` (`2.58×/2.84×` local baseline), `20:00` (`1.57×/1.55×`), `02:00/03:00` (`1.57×–1.68×`), `08:30` (`p90 = 27.9 bps` NQ), `09:30` (`14.58 bps` med NQ), `10:00` (`1.38×` ES), `15:50` MOC (`1.72×/1.89×`), `15:59` (`1.97×/1.69×`).
* **Replicated Fade Windows** (top-10% 5m impulse bar reverses over next 15m in **BOTH** IS & OOS on **BOTH** ES & NQ):
  * **`09:00–09:30`** (`-1.94 bps` ES / `-2.05 bps` NQ), **`11:30–12:00`** (`-1.32` / `-1.30`), **`12:30–13:00`** (`-1.17` / `-1.88`), **`14:00–14:30`** (`-1.61` / `-1.81`), plus **`22:30–23:30`** on ES (`58.1%` fade).
* **Replicated Momentum Windows** (big 5m impulse continues over next 15m in BOTH IS & OOS):
  * **`08:30–09:00`** (`+0.48` / `+0.88 bps`), **`20:30–22:00`** (`+0.64` to `+0.91 bps`), **`03:00–03:30`** (`+0.72 bps` NQ).

### E. Negative Findings (Do NOT Over-Engineer Around These)
* **Minute-by-minute standalone directional drift:** `0 / 88` 15-min blocks (ES & NQ) and `0 / 264` 5-min bars (NQ) survived FDR `q < 0.05` + IS/OOS replication.
* **Raw clock-pivot reversal myths:** Unconditioned `10:00` reversal (`47–48%`), `11:30` reversal (`47%`), and `14:00` continuation (`49–50%`) are ~50/50.
* **Extended overnight (`> 0.5× VIX`) → RTH continuation:** Drifted to `50.2%` ES / `49.1%` NQ in OOS (`2022–2026`).
* **Big prior-day bounce (`<-1× VIX`):** Flipped from `63.2%` IS to `45.9%` OOS on ES.

---

## 3. Cross-Check Against Clean Real `active_setups` (Jul–Dec 2026)

### Statistically Significant Findings (Day-Blocked 95% CI Excludes Zero)
1. **`09:30–10:30 ET` `ACTIVE` Bleed:** `N=255` (`87d`), **WR `32.9%`**, **Avg `-$19.69`**, **CI `[-$35.9, -$3.7]`**, **Sum `-$5,021`** (>60% of total `ACTIVE` drawdown).
   * Broad-based across two clusters: early directional/expansion (`STRONG_OPEN_LONG -$672`, `OPEN_DRIVE_SHORT -$596`, `AMT_TELL_LONG -$562` 2/14, `IB_BEARISH -$522` N=15, `VACUUM_EXP_SHORT -$414` N=26, `VACUUM_EXP_LONG -$241` N=25) and opening-range/level short fades (`GLOBEX_VWAP_FADE_SHORT -$234` N=21, `OR10_LOW_FADE_SHORT -$226` 0/4, `OR5_HIGH_FADE_SHORT -$172` 1/9, `OR5_MID_FADE_SHORT -$165` 0/3, `PD_VAH_FADE_SHORT -$154` 0/4). Only `N ≥ 10` winner: `AMT_TELL_SHORT +$588` (N=15, WR `26.7%`, wide CI).
2. **`VIX9D / VIX > 1.02` (Backwardation) Hurts RTH, Not Globex (`hr-039` confirmed):**
   * `ALL REAL RTH (ACT+SHD)`: `N=2,233` (`16d`), WR `41.1%`, **Avg `-$3.77`**, **CI `[-$6.4, -$1.5]`**, Sum `-$8,424` (`ACTIVE RTH` alone: `N=120`, WR `37.5%`, Avg `-$11.36`).
   * `ALL REAL Globex`: `N=593` (`16d`), Avg `+$1.31` (CI straddles zero). **Do not apply any backwardation gate to Globex.**
3. **`loc_pd = ABOVE_PDH` Hurts `ACTIVE RTH`:** `N=119` (`17d`), WR `36.1%`, **Avg `-$12.68`**, **CI `[-$21.8, -$0.4]`**, Sum `-$1,509`.
4. **`08:30–09:30 ET` `SHADOW` Cohort (Positive Edge Candidate):** `N=86` (`37d`), WR `46.5%`, **Avg `+$30.84`**, **CI `[+$3.0, +$71.6]`**, Sum `+$2,652` (aligns with the 10-year `09:00–09:30` Fade Clock; individual setup N's are `< 10`, so evaluate at window/family level on historical replay).

### Promising Directional Context (CIs Straddle Zero on 5-Month Window — Replay Needed)
* Fading AMT `s1_state` (`FADE_S1_VA`: `-$10.51`, WR `38.2%`, `N=387`) and fading `s2_state` (`FADE_S2_MIGRATION`: `-$8.74`, WR `35.8%`, `N=162`) underperformed `INSIDE_VA` (`-$2.12`) and `S2_OVERLAP` (`+$0.07`, WR `45.6%`).

---

## 4. Recommended Implementation & Replay Plan for Claude

### Workstream A: Ongoing Daily Tracker & Phone Dashboard (`quick-check.html`)
* **Rolling Range Budget Card (Zero Static Thresholds per `hr-003`):** Compute rolling percentiles of `(cum_range / (prev_VIX/16))` conditioned on **`VIX9D / VIX` tercile** and **prior Red/Green streak** so the user sees live: *"Current range vs. expected 50th/90th for this exact 5-min timestamp, and median remaining range left today."*
* **Intraday Context Strip:** Display live **10:00 AM ES/NQ leadership** (`NQ > 0 & ES < 0`), **Fade vs. Momentum clock state**, **Monday / FOMC whipsaw** badge, and **next scheduled shock minute** (`08:30`, `09:30`, `10:00`, `15:50`). Remember `cv-048` (`cache: 'no-store'`) and `hr-058` (`~/.cloudflared/config.yml` if adding a new endpoint).

### Workstream B: Combined B0 Replay Audits (`hr-073`, `hr-023`, `hr-002`)
Before changing any live gate or `sizeMultiplier`, run the three surviving hypotheses through the combined B0 replay (checking overlap with existing trade-prevention gates in `docs/TRADE_PREVENTION_REGISTER.md` and logging in `research_looks`):
1. **Opening-Hour (`09:30–10:30`) RTH Gate / Size-Down:** Test sizing down or gating `ACTIVE` fades & opening-range shorts during `09:30–10:30` (separately evaluating `AMT_TELL_SHORT` and momentum families).
2. **RTH-Only Backwardation (`VIX9D/VIX > 1.02`) & `ABOVE_PDH` Size-Down:** Test rolling-quantile backwardation and `loc_pd = ABOVE_PDH` filters strictly on **RTH** fades (keeping Globex untouched).
3. **`08:30–09:30` Pre-Market Fade Replay:** Audit why the `08:30–09:30` `SHADOW` cohort is `+$30.84`/trade (`CI [+$3.0, +$71.6]`) and test on multi-year raw bars + B0 replay (checking gap-through artifacts per `cv-019`).
