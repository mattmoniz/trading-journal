# Pre-Registration: New Market-Mechanics Candidates on 1-Minute NQ Bars (`J35` Design / `J36` Run)

**Date:** 2026-11-23  
**Author:** Antigravity (Hydrogen High) — Job `J35` (`hydrogen/J35`, design-only, zero outcome reads)  
**Executor:** Job `J36` (Hydrogen Medium)  
**Look Ledger Family:** `mm_candidates_design_20261123` (`tests = 6` registered at creation; zero outcome reads)  
**Status:** FROZEN before any candidate outcome is computed or inspected.

---

## 0. Prior-Art Exclusion & Novelty Audit

Before proposing any candidate, the live roster (`server/config/setupTypes.js`, `server/config/setupDefinitions.js`), `docs/IMPROVEMENT_REGISTER_20261104.md`, `docs/CANDIDATE_QUEUE.md`, `docs/CLAUDE_MD_ARCHIVE/where_to_look.md`, `docs/DISCRETIONARY_READS_CANDIDATES_20261112.md`, `node scripts/record_claim.mjs --list`, and `scripts/study_*.mjs` were audited. None of the 6 registered candidates duplicates an existing setup or re-runs a retired / powered-null family:

- **Excluded (already live / shadow):** `AMT_TELL_` (500V node-ladder), `VACUUM_EXP_` (500V ROC10 Z-band thrust), `TURN_SIGNAL` (climax cluster ignition), `STOP_SWEEP_` / `FAILED_SWEEP_REVERSAL_` (static `level_prices` pokes), `RTH_FLUSH_` / `GLOBEX_FLUSH_` (post-IB/ON/VA break 30-bar balance box + 50-pt resolution), `POC_ROTATION_JOIN_` (65-pt ZigZag convergence to 24h median fair value), `OPEN_DRIVE_` / `OPENING_DRIVE_15MIN_` / `OPEN_TEST_DRIVE_` (immediate 5m/15m OR drives), `IB_LOW_PNR_` (cum-delta Z below IB low), `MAJOR_PIVOT_DEFENDED_BREAK_` / `MINOR_DEFENDED_LEVEL_` / `STALL_DEFENDED_LEVEL_` (ZigZag pivots / 5m stalls at `level_prices`), `MOMENTUM_CHASE_` (5m close beyond PDH/PDL), `OVERNIGHT_ORDERFLOW_` (12 AM >=6-leg flow).
- **Excluded (tested `NOT SHOWN` / `RETIRED` under `co-025`):** carried-forward levels & IB day types (row 8), overnight inventory / open vs prior VA / overnight close location (`wl-039`, `wl-052`, row 14), MTF 60/240-bar trend at level touches (`wl-041`), VBP acceptance / 80%-rule / first excursion beyond VA/IB (`wl-044`, `wl-054`, `wl-055`), 4H defended levels (`wl-045`), stuffed big orders / dealer 100-pt grid (`wl-046`, row 120), 100V..2000V ROC1..20 thrusts & 500V bar-rate turning bursts (rows 36–41, 52–54, 65–72, 84, 96–97, 102, 105–107, `BAR_RATE_TURN_PREREG`), 15:30–15:55 EOD continuation (row 55), day-long open displacement noise band (row 56), opening-drive continuation `09:35–11:00` with stop at open (row 63), session handoffs (row 64), `ATR_15m / ATR_1m` quiet-grind (row 113), CPI/NFP/FOMC post-release follow/fade (row 115), setup-free 5m push + depth absorption / Globex VWAP hook (`SETUP_FREE_PIVOT_PREREG_20261119`), `amt_exhaust` / `amt_flow` (`wl-056`, `wl-058`).

---

## 1. Common Data, Causality, Execution & Statistical Protocol

### 1.1 Data & Frozen Windows (`hr-023`, `hr-061`)
- **Source Data:** 1-minute NQ bars from `scratch/msm/minutes/NQ_minutes.parquet` (`scripts/msm/build_minutes.py`, built from `scripts/msm/store.py` front-month stitched ticks, stamped at **minute start** `sec` in seconds since `18:00 ET` prior calendar day: `09:30 ET = 55800`, `16:00 ET = 79200`, `buy` / `sell` = exchange aggressor volume) and raw tick sessions via `scripts/msm/store.load_session(d, 'NQ')`.
- **Exclusions:** Exclude NQ quarterly roll-week dates (`server/services/acdShared.js` `isInsideNqRollWeek()`). Exclude `evening_missing == True` sessions from `ONH`/`ONL`-dependent triggers (`MM1`).
- **Frozen Date Windows:**
  - **Explore (primary inference):** `2023-03-09..2025-05-16` (~541 clean sessions; first 20 sessions `2023-03-07..2023-04-05` serve as rolling-quantile warm-up, scored strictly once `>= 10` prior sessions exist in each clock bucket).
    - **Explore Half A:** `2023-03-09..2024-04-12`
    - **Explore Half B:** `2024-04-15..2025-05-16`
  - **Sealed Window (`hr-023`):** `2025-05-17..2026-06-14` — **NEVER READ OR LOADED.**
  - **Validation Block (separate lead check, not pooled with Explore):** `2026-06-15..2026-11-20` (111 clean sessions ex roll weeks):
    - **2026 Half H1 (`hr-061` pre-confound):** `2026-06-15..2026-10-10` (81 sessions)
    - **2026 Half H2 (`hr-061` post-confound):** `2026-10-13..2026-11-20` (29 sessions; `2026-10-11/12` excluded across the boundary)

### 1.2 Causality & Bar-Stamping Rules (`cv-118`, `hr-020`, `hr-003`)
- **Minute-bar stamping (`cv-118`):** Every 1-minute bar `b_i` starting at `sec_i` closes at `sec_i + 60.0`. At decision time `t_dec = sec_i + 60.0`, triggers may read ONLY completed bars with `sec <= sec_i` (equivalently `bar_start <= floor(t_dec) - 60s`). Future bars `sec > sec_i` are strictly inaccessible.
- **Rolling volatility & clock quantiles (`hr-003`):**
  - `ATR15_i`: causal 15-bar rolling mean of 1-minute True Range `TR_k = max(h_k - l_k, |h_k - c_{k-1}|, |l_k - c_{k-1}|)` within the current session ending at bar `i`.
  - All volume, range, delta, and displacement percentiles (`P15`, `P50`, `P60`, `P67`, `P75`, `P80`) are computed strictly from the **trailing 20 completed prior sessions** (`< current date`) inside the **same 30-minute clock bucket** `cb = sec // 1800` (minimum 10 prior sessions / 20 observations required; no in-sample full-window quantiles).
- **No overlapping same-candidate clutter:** At most 1 open position per candidate per session track; a cooldown (`15` or `20` minutes after exit, specified per candidate) applies before the next trigger.

### 1.3 Execution & Costs (`hr-005`, `fills.py`, `flushStudyLib.mjs`)
- **Economics (`1 MNQ`):** `$2.00 / point` (`DOLLARS_PER_POINT = 2.0`), `$2.00` round-trip commission (`COMMISSION_RT = 2.0` subtracted per trade).
- **Replay Engine Reuse (`J36`):**
  1. **Fast 1-minute bar-level replay (screening & parity):** Mirror `scripts/lib/flushStudyLib.mjs` `realistic()` — enter at `o[i + 1]` (open of the bar starting at `t_dec = sec_i + 60`), gap-aware stop-first tie-breaking (`min(stop, o[k])` / `max(stop, o[k])` for stops, `max(tgt, o[k])` / `min(tgt, o[k])` for targets), hard flat at `min(t_entry + max_hold, session_close_cut)` (`15:55 ET = 78900s` for RTH; `09:25 ET = 55500s` or `16:55 ET = 82500s` for Globex).
  2. **Tick-exact confirmation (`scripts/msm/fire_sim.py`):** Verify every candidate using `simulate_fire(sec, px, t_dec=sec_i + 60.0, t_close=min(t_dec + max_hold, session_close_cut), side, entry_lo=c[i], entry_hi=c[i], stop, t1, band, rth=...)` under **both `REALISTIC` (`+15 s` after bar close, 1 tick slip, 1 tick through)** and **`STRESS` (`+90 s` after bar close, 3/4 ticks slip, 2 ticks through)**, plus `LIVE` `acd`-source band (`fills.live_band(90.78)` from `scratch/fire_sim/live_lag.json`, `min(REALISTIC, LIVE)` sensitivity).

### 1.4 Counted Hypothesis Tests, Holm Correction & Hold Rules
- **Family size:** `m = 6` primary RTH candidate tests (`MM1`..`MM6`).
- **Primary Test Statistic per Candidate:**
  1. **Direction-placebo excess (`cv-029`):** `S1_i = (PnL_cand(i) - PnL_flip(i)) / 2`, where `PnL_flip(i)` trades the exact opposite direction at the exact same entry timestamp with identical `R_pts` stop distance, target distance, and `max_hold`. (Units: `$/fire`, equal to candidate P&L minus a 50/50 random coin-flip baseline at the same events, removing market drift and barrier-asymmetry artifacts.)
  2. **Absolute Net Expectancy:** `PnL_cand(i)` (`$/fire` net of `$2.00` RT cost).
  3. **Same-Day Control Excess:** Mean daily / per-fire difference between candidate fires and the candidate's pre-registered same-day control group.
- **Inference:** Day-block bootstrap (`B = 10,000` resamples over active/session trade dates, seed `20261123`), one-sided `alpha = 0.025` before Holm-Bonferroni adjustment across `m = 6` (step-1 threshold `alpha_1 = 0.025 / 6 = 0.004167`, `z_alpha1 = 2.638`; step-`k` Holm-adjusted 95% lower bound > `0`). Reuse `day_block_mean_ci` / `day_block_paired_bootstrap` (`scripts/fire_sim/limit_vs_market_entry.py`, `scripts/fire_sim/globex_exit_variants.py`) or `boot_mean` (`scripts/msm/eval_head2.py`).
- **HOLD / PASS Rule (all 4 required on `REALISTIC` and confirmed on `LIVE`-lag/bar-open parity):**
  1. **Holm 95% lower bound `> $0 / fire`** on Explore (`2023-03-09..2025-05-16`) for **both** `S1` (vs randomized-direction placebo) AND absolute `PnL_cand` (`$` net of `$2.00` RT), AND candidate mean `>` same-day control mean (with `STRESS` point estimate `> $0`).
  2. **Both Explore halves agree in sign (`Half A > 0` AND `Half B > 0`)** on `S1` and `PnL_cand`.
  3. **2026 Validation block consistency (lead, not proof):** `2026-06-15..2026-11-20` shows the same positive sign (`> $0` on `S1` and `PnL_cand`, with `hr-061` `H1` and `H2` reported separately; `top-5-day share` also reported per `cv-075`).
- **Pre-Result Blind Power Standard (`MDE80 <= $15.00 / fire`):**
  - Unconditional `SD` on Explore (`541` clean sessions, `~2.15` years) measured blindly on a fixed 30-minute clock grid (`57600..75600` RTH, `3600..50400` Globex) at `1.5 * ATR15` stop scale:
    - `RTH 1R:1.5R 45m`: absolute `SD = $50.19`, paired `SD((X-P)/2) = $46.95`.
    - `RTH 1R:2.0R 45m`: absolute `SD = $56.62`, paired `SD((X-P)/2) = $49.68`.
    - `RTH 1R:2.0R 60m`: absolute `SD = $57.26`.
    - `GBX 1R:1.5R 45m`: absolute `SD = $19.16`.
    - `GBX 1R:2.0R 45m`: absolute `SD = $21.49`.
  - Holm step-1 `80%`-power factor (`m = 6`, `alpha_1 = 0.00417` one-sided, `power = 0.80`): `z_MDE = 2.638 + 0.842 = 3.480`.
  - Both realistic `DEFF`-adjusted `MDE80 = 3.480 * SD * sqrt(DEFF / N)` AND worst-case day-clustered `MDE80_max = 3.480 * SD / sqrt(N_eff)` are printed below for every candidate BEFORE any outcome is computed. Any candidate exceeding `$15.00 / fire` was dropped (Section 4).

---

## 2. Pre-Registered Market-Mechanics Candidates (`m = 6`)

### Summary Power Table (Outcome-Blind Counts on Explore `2023-03-09..2025-05-16`, `~2.15 yrs`)

| ID | Candidate Name | Session (Primary) | Blind `N` | Fires/Yr | Active Days | `N_eff` | Half A / B | Uncond `SD` | `MDE80` (`DEFF`) | `MDE80` (`N_eff` max) |
|---|---|---|---|---|---|---|---|---|---|---|
| `MM1` | ON/IB Breakout That Builds | RTH `09:36–15:15` | `918` | `427.6` | `496` | `435.7` | `478 / 440` | `$56.6` | **`$7.27`** (`1.25`) | **`$9.44`** |
| `MM2` | Session Extreme Sweep & Reclaim | RTH `10:00–15:20` | `760` | `354.0` | `408` | `322.0` | `398 / 362` | `$50.2` | **`$7.08`** (`1.25`) | **`$9.73`** |
| `MM3` | Micro-Vol Squeeze Volume Break | RTH `09:50–15:20` | `913` | `425.3` | `345` | `253.4` | `509 / 404` | `$56.6` | **`$7.29`** (`1.25`) | **`$12.38`** |
| `MM4` | Morning Impulse Pullback Resume | RTH `09:45–11:15` | `346` | `161.2` | `346` | `346.0` | `183 / 163` | `$57.3` | **`$10.98`** (`1.05`) | **`$10.71`** |
| `MM5` | Afternoon Exhaustion Snapback | RTH `13:30–15:15` | `345` | `160.7` | `202` | `166.0` | `168 / 177` | `$50.2` | **`$10.51`** (`1.25`) | **`$13.56`** |
| `MM6` | 1m Delta Absorption Trap | RTH `09:45–15:20` | `567` | `264.1` | `316` | `246.0` | `294 / 273` | `$50.2` | **`$8.20`** (`1.25`) | **`$11.14`** |

*(All 6 pass the `<= $15.00 / fire` MDE80 gate even under the ultra-conservative worst-case `N_eff` bound.)*

---

### Candidate 1 (`MM1_ON_IB_BUILD_BREAKOUT`): Overnight / IB Breakout That Builds Acceptance
1. **Market Mechanism:** When price exits an established session auction boundary (`ONH`/`ONL` or formed `IBH`/`IBL`) and *holds* outside for two consecutive closes with expanding new extremes and above-median volume (instead of immediately poking and snapping back like a stop sweep), breakout liquidity takers are confirmed right, resting buy/sell stops beyond the range are triggered, and trapped counter-trend faders who leaned on the boundary are forced to cover into the new value migration. (Implements the untested discretionary read in `docs/DISCRETIONARY_READS_CANDIDATES_20261112.md` §1, Register row 81.)
2. **Exact Outcome-Blind Trigger (`1m` bars, `cv-118`):**
   - Boundaries: `ONH = max(h)` and `ONL = min(l)` over `0 <= sec < 55800` (`18:00–09:29 ET`, skipped if `evening_missing == True`), active `09:36..15:15 ET` (`56160 <= sec <= 76500`); `IBH = max(h)` and `IBL = min(l)` over `55800 <= sec < 59400` (`09:30–10:29 ET`), active `10:31..15:15 ET` (`59460 <= sec <= 76500`).
   - At completed bar `i` (`t_dec = sec_i + 60`): for a boundary `L` not yet fired in `(L, side)` today:
     - **LONG (`ONH` or `IBH`):** `c[i-2] <= L` AND `c[i-1] > L` AND `c[i] > L` AND `h[i] > h[i-1]` AND `(v[i] + v[i-1]) > 2.0 * P50_clock_vol1(20d)`.
     - **SHORT (`ONL` or `IBL`):** `c[i-2] >= L` AND `c[i-1] < L` AND `c[i] < L` AND `l[i] < l[i-1]` AND `(v[i] + v[i-1]) > 2.0 * P50_clock_vol1(20d)`.
   - Max 1 open position; `20`-minute cooldown after exit; at most 1 fire per `(boundary, side)` per session.
3. **Exit Rule (Fixed Structural + Rolling Distribution, `hr-003`, `cv-022`):**
   - Entry: `o[i+1]` (or `fire_sim` at `t_dec = sec_i + 60`).
   - Structural risk: `raw_dist = |c[i] - L| + 0.5 * ATR15[i]`; `R_pts = clamp(raw_dist, 0.75 * ATR15[i], 2.0 * ATR15[i])`. Stop = `entry - side * R_pts`.
   - Target = `entry + side * 2.0 * R_pts`. Max hold = `45` minutes (clamped at `15:55 ET`).
4. **Placebo (`cv-029`) & Same-Day Control:**
   - **Placebo:** Opposite direction (`-side`) at identical entry timestamps with identical `R_pts` stop, `2.0 * R_pts` target, and `45`-min hold (`S1 = (PnL_cand - PnL_flip) / 2`).
   - **Same-Day Control:** Non-building 1-bar breaks of the same boundaries (`ONH`/`ONL`/`IBH`/`IBL`) on the same sessions (`c[i-1] <= L < c[i]` for LONG, `c[i-1] >= L > c[i]` for SHORT, where bar `i+1` fails the 2nd-close/new-extreme/volume-build check), traded with identical `R_pts` / `2.0 * R_pts` / `45`-min hold.
5. **Expected Frequency & Pre-Result MDE80:**
   - Blind Explore: **`N = 918` (`427.6 / yr`)**, `496` days, `N_eff = 435.7`, `Half A = 478 / Half B = 440`.
   - Unconditional `SD = $56.62` -> **`MDE80 = $7.27 / fire`** (`DEFF = 1.25`), worst-case **`$9.44 / fire`** (`N_eff`).
6. **Code Reuse:**
   - `scripts/msm/fire_sim.py` (`simulate_fire`), `scripts/msm/store.py` (`load_session`), `scripts/msm/fills.py` (`REALISTIC`, `STRESS`, `live_band`), `scripts/lib/flushStudyLib.mjs` (`realistic()` bar-level cross-check), `scripts/fire_sim/limit_vs_market_entry.py` (`day_block_mean_ci`, `day_block_paired_lift`).
7. **RTH & Globex Arms (`hr-002`, `hr-039`):**
   - **RTH (Primary Counted Arm):** `09:36–15:15 ET` continuation (`ONH`/`ONL`/`IBH`/`IBL`).
   - **Globex (Secondary Arm):** `18:30–09:15 ET` (`1800 <= sec <= 54900`) on Prior RTH High/Low (`PD_HIGH`/`PD_LOW`) using the same 2-bar building trigger (`Blind N = 667`, `310.7/yr`, `256 days`, `N_eff = 166.4`, `SD = $21.5`, `MDE80 = $5.78` on `N_eff`). Per `hr-039`, pre-register Globex test direction as **BOTH** continuation and reversal (`-side`, primary expectation per `hr-039`: thin-book overnight breakout builds reverse rather than continue), reported separately from the `m = 6` Holm family.
8. **Next-Step Tree (`co-022`) & Failure Autopsy:**
   - **Confirm (Holm `p < 0.025`, halves agree, 2026 > 0):** Open prospective shadow logging (`active_setups` shadow stream or `forward_variants.py`-style nightly job) under `docs/PROMOTION_LADDER_PREREG_20261122.md` (`N >= 20`, `days >= 20`, `LIVE` + `STRESS` > 0) before any `Sim1` step.
   - **Fail (`MDE <= 0.015 * ADR20 ~ $10.2`):** Counts as powered null #1 (`co-025`) for building RTH boundary breakouts; park.
   - **Continue (Explore > 0, 2026 flat or `STRESS` marginal):** Freeze into a 60-session forward shadow log without parameter edits.
   - **Failure-Autopsy Line:** If `S1 <= 0` despite `MDE <= $9.44`, check whether the 2nd-bar confirmation already exhausts the impulse (`entry` too late beyond `L`, compare `|entry - L| / ATR15` terciles descriptively) or whether `ONH/ONL` and `IBH/IBL` diverge.

---

### Candidate 2 (`MM2_SESSION_EXTREME_SWEEP_RECLAIM`): Developing Session High/Low Liquidity Sweep & Reclaim
1. **Market Mechanism:** Unlike `STOP_SWEEP_` / `FAILED_SWEEP_REVERSAL_` (which watch static `level_prices`), today's *developing* session high (`SH`) and session low (`SL`) are the most prominent intraday liquidity pools where resting breakout stop orders accumulate. When an established session extreme (unbroken for `>= 20` consecutive 1-minute bars) is breached by `> 0.15 * ATR15` (clearing the resting stops) and price **snaps back inside** within `<= 3` bars with a rejection close in the return half of the bar, late breakout chasers who bought the new HOD / sold the new LOD are immediately trapped offside and forced to liquidate back toward VWAP/range midpoint.
2. **Exact Outcome-Blind Trigger (`1m` bars, `cv-118`):**
   - Window: RTH `10:00–15:20 ET` (`57600 <= sec <= 76800`, after 30 min of RTH price discovery).
   - Track running RTH high `SH` and its age `age_SH` (bars elapsed since `SH` was set, updated strictly after checking bar `i`).
   - At completed bar `i` (`t_dec = sec_i + 60`): check `k in {1, 2, 3}` lookback sweep windows:
     - **SHORT (Failed HOD Sweep):** Prior extreme `SH_{i-k}` had `age >= 20` bars before the sweep started, `max(h[i-k+1 .. i]) > SH_{i-k} + 0.15 * ATR15[i]`, `c[i] < SH_{i-k}`, AND `(h[i] - c[i]) / max(h[i] - l[i], 0.25) >= 0.50`.
     - **LONG (Failed LOD Sweep):** Symmetric (`age >= 20`, `min(l[i-k+1 .. i]) < SL_{i-k} - 0.15 * ATR15[i]`, `c[i] > SL_{i-k}`, `(c[i] - l[i]) / max(h[i] - l[i], 0.25) >= 0.50`).
   - Max 1 open position; `15`-minute cooldown after exit.
3. **Exit Rule (Fixed Structural + Rolling Distribution, `hr-003`, `cv-022`):**
   - Entry: `o[i+1]` (or `fire_sim` at `t_dec = sec_i + 60`).
   - Structural stop: `sweep_extreme + 0.25 * ATR15[i]` (SHORT) / `sweep_extreme - 0.25 * ATR15[i]` (LONG); `R_pts = clamp(|entry - stop|, 0.5 * ATR15[i], 2.0 * ATR15[i])`.
   - Target = `entry + side * 1.5 * R_pts` (mean reversion back into the range). Max hold = `45` minutes (clamped at `15:55 ET`).
4. **Placebo (`cv-029`) & Same-Day Control:**
   - **Placebo:** Opposite direction (`-side`) at identical entry timestamps with identical `R_pts` stop, `1.5 * R_pts` target, and `45`-min hold (`S1 = (PnL_cand - PnL_flip) / 2`).
   - **Same-Day Control:** Fresh breaks of `>= 20`-bar `SH`/`SL` by `> 0.15 * ATR15` that do **not** reclaim within 3 bars (entered at bar `i+1` in the same mean-reversion direction with identical `R_pts` / `1.5 * R_pts` / `45`-min hold), isolating whether the *reclaim* itself drives the edge.
5. **Expected Frequency & Pre-Result MDE80:**
   - Blind Explore: **`N = 760` (`354.0 / yr`)**, `408` days, `N_eff = 322.0`, `Half A = 398 / Half B = 362`.
   - Unconditional `SD = $50.19` -> **`MDE80 = $7.08 / fire`** (`DEFF = 1.25`), worst-case **`$9.73 / fire`** (`N_eff`).
6. **Code Reuse:**
   - `scripts/msm/fire_sim.py`, `scripts/msm/fills.py`, `scripts/lib/flushStudyLib.mjs` (`realistic()`), `scripts/study_stop_sweep_replay_20261021.mjs` (sweep extreme + structural buffer stop pattern & `simGen`), `scripts/study_fsr_replay_20261021.mjs` (no-sweep control comparison).
7. **RTH & Globex Arms (`hr-002`, `hr-039`):**
   - **RTH (Primary Counted Arm):** `10:00–15:20 ET`.
   - **Globex (Secondary Arm):** `19:00–09:00 ET` (`3600 <= sec <= 54000`) using Globex running session high/low (`18:00 ET` start, `age >= 20`, same sweep/reclaim rule; `Blind N = 1,856`, `864.5/yr`, `514 days`, `N_eff = 405.8`, `SD = $19.16`, `MDE80 = $3.31` on `N_eff`), reported separately.
8. **Next-Step Tree (`co-022`) & Failure Autopsy:**
   - **Confirm:** Stage prospective shadow tracker on `active_setups` / `forward_variants.py`, evaluated under `PROMOTION_LADDER_PREREG_20261122.md`.
   - **Fail (`MDE <= $10.2`):** Powered null #1 (`co-025`) for intraday developing-extreme sweep-reclaims; park.
   - **Continue:** Forward shadow log only if Explore passes `S1` & halves while 2026 is thin/flat.
   - **Failure-Autopsy Line:** If `S1 <= 0`, check whether `age >= 20` is too short (breakouts on trend days reclaim briefly then resume — inspect `age` terciles and `STRESS` `90s` delay decay vs `REALISTIC` `15s`).

---

### Candidate 3 (`MM3_VOL_SQUEEZE_VOLUME_BREAK`): Micro-Balance Compression Squeeze -> Volume-Confirmed Breakout
1. **Market Mechanism:** Distinct from row 113 (`ATR_15m / ATR_1m` quiet-grind) and `STALL_DEFENDED_LEVEL_` (level-dependent fade). When 15-minute price range contracts into the bottom `15%` of its trailing 20-session clock-matched distribution, short-term mean-reversion traders stack limit bids/offers at the tight coil boundaries with tight stops immediately outside. When a bar breaks and closes decisively near its extreme outside the 15-minute box on top-quartile volume (`>= P75`), those clustered resting stops fire simultaneously and liquidity providers must re-price aggressively in the breakout direction.
2. **Exact Outcome-Blind Trigger (`1m` bars, `cv-118`):**
   - Window: RTH `09:50–15:20 ET` (`57000 <= sec <= 76800`).
   - Coil window `[i-15 .. i-1]` (15 completed bars strictly prior to breakout bar `i`): `box_hi = max(h[i-15:i])`, `box_lo = min(l[i-15:i])`, `box_rng = box_hi - box_lo`.
   - Contraction gate: `box_rng <= P15_clock_range15(20d)`.
   - Expansion bar `i` (`t_dec = sec_i + 60`): `v[i] >= P75_clock_vol1(20d)` AND:
     - **LONG:** `c[i] > box_hi` AND `(c[i] - l[i]) / max(h[i] - l[i], 0.25) >= 0.70`.
     - **SHORT:** `c[i] < box_lo` AND `(c[i] - l[i]) / max(h[i] - l[i], 0.25) <= 0.30`.
   - Max 1 open position; `20`-minute cooldown after exit.
3. **Exit Rule (Fixed Structural + Rolling Distribution, `hr-003`, `cv-022`):**
   - Entry: `o[i+1]` (or `fire_sim` at `t_dec = sec_i + 60`).
   - Structural stop: opposite coil edge `box_lo - 0.25 * ATR15[i]` (LONG) / `box_hi + 0.25 * ATR15[i]` (SHORT); `R_pts = clamp(|entry - stop|, 0.5 * ATR15[i], 2.0 * ATR15[i])`.
   - Target = `entry + side * 2.0 * R_pts`. Max hold = `45` minutes (clamped at `15:55 ET`).
4. **Placebo (`cv-029`) & Same-Day Control:**
   - **Placebo:** Opposite direction (`-side`) at identical entry timestamps with identical `R_pts` / `2.0 * R_pts` / `45`-min hold (`S1 = (PnL_cand - PnL_flip) / 2`).
   - **Same-Day Control:** Low-volume coil breakouts (`box_rng <= P15_clock` AND `c[i]` breaks box with `CLV >= 0.70`/`<= 0.30`, but `v[i] < P50_clock_vol1(20d)`) on the same sessions, testing whether the volume expansion itself carries the signal.
5. **Expected Frequency & Pre-Result MDE80:**
   - Blind Explore: **`N = 913` (`425.3 / yr`)**, `345` days, `N_eff = 253.4`, `Half A = 509 / Half B = 404`.
   - Unconditional `SD = $56.62` -> **`MDE80 = $7.29 / fire`** (`DEFF = 1.25`), worst-case **`$12.38 / fire`** (`N_eff`).
6. **Code Reuse:**
   - `scripts/msm/fire_sim.py`, `scripts/msm/fills.py`, `scripts/lib/flushStudyLib.mjs` (`realistic()`), `scripts/study_flush_box_width_skip_20261109.mjs` (box-width normalization patterns).
7. **RTH & Globex Arms (`hr-002`, `hr-039`):**
   - **RTH (Primary Counted Arm):** `09:50–15:20 ET` continuation.
   - **Globex (Secondary Arm):** `18:30–09:00 ET` (`1800 <= sec <= 54000`, `Blind N = 2,679`, `1,247.9/yr`, `465 days`, `N_eff = 348.2`, `SD = $21.49`, `MDE80 = $4.01` on `N_eff`). Per `hr-039`, pre-register the Globex arm as testing **reversal (`-side`)** vs continuation separately in secondary reporting.
8. **Next-Step Tree (`co-022`) & Failure Autopsy:**
   - **Confirm:** Prospective shadow stream on `active_setups` / `forward_variants.py` under `PROMOTION_LADDER_PREREG_20261122.md`.
   - **Fail (`MDE <= $12.38`):** Counts as powered null #1 (`co-025`) for 15-min squeeze volume breakouts; park.
   - **Continue:** Forward shadow log if Explore passes `S1` & halves while 2026 diverges across `H1`/`H2`.
   - **Failure-Autopsy Line:** If `S1 <= 0`, check whether `v[i] >= P75` selects climax exhaustion spikes that immediately mean-revert (`|entry - box_edge| / ATR15` too large at `t_dec + 15s/90s` delay).

---

### Candidate 4 (`MM4_MORNING_IMPULSE_PULLBACK_RESUME`): First Orderly Pullback-Resumption After Morning Displacement (`09:45–11:15 ET`)
1. **Market Mechanism:** Look 280 (`fable_variance_ratio_map_20261111`) established significant 15-minute continuation in `09:30–11:00 ET` (`VR = 1.26 [1.07, 1.46]`), yet row 63 (`fable_opening_drive_20261111`) showed entering immediately on the open-displacement break with stop at the open fails because half of morning drives pull back first. Waiting for (a) a clean one-sided morning impulse away from `09:30` open, (b) an orderly `25%–70%` retracement that does not break the `09:30` open, and (c) the first resumption close back in the impulse direction puts the stop behind the actual pullback swing while capturing institutional trend-allocation legs and squeezing early pullback faders.
2. **Exact Outcome-Blind Trigger (`1m` bars, `cv-118`):**
   - Window: RTH `09:45–11:15 ET` (`56700 <= sec <= 62100`; max 1 fire per morning).
   - Let `O_0 = o[idx_0930]` (first RTH bar `55800 <= sec < 56100`). Track running RTH high/low since `09:30`.
   - **Arming (clean one-sided morning impulse, `s >= 56700`):** `fav_up = run_hi - O_0`, `fav_dn = O_0 - run_lo`. Impulse arms LONG if `fav_up >= P75_clock_disp930(20d)` AND `fav_up >= 2.0 * max(fav_dn, 1.0)`; arms SHORT symmetrically (`fav_dn >= P75` AND `fav_dn >= 2.0 * max(fav_up, 1.0)`).
   - **Trigger (`t_dec = sec_i + 60`):** While armed (e.g. LONG), track `pb_peak = max(h)` since open and `pb_low = min(l)` since peak; trigger when bar `i-1` closed in an orderly pullback `0.25 <= (pb_peak - c[i-1]) / (pb_peak - O_0) <= 0.70`, bar `i` closes back above `h[i-1]` (`c[i] > h[i-1]`) AND `c[i] > O_0` (open intact). Mirror for SHORT (`0.25 <= (c[i-1] - pb_trough) / (O_0 - pb_trough) <= 0.70`, `c[i] < l[i-1]`, `c[i] < O_0`).
3. **Exit Rule (Fixed Structural + Rolling Distribution, `hr-003`, `cv-022`):**
   - Entry: `o[i+1]` (or `fire_sim` at `t_dec = sec_i + 60`).
   - Structural stop: `pb_low - 0.25 * ATR15[i]` (LONG) / `pb_high + 0.25 * ATR15[i]` (SHORT), clamped so `R_pts = clamp(|entry - stop|, 0.5 * ATR15[i], 2.0 * ATR15[i])`.
   - Target = `entry + side * 2.0 * R_pts`. Max hold = `60` minutes.
4. **Placebo (`cv-029`) & Same-Day Control:**
   - **Placebo:** Opposite direction (`-side`) at identical entry timestamps with identical `R_pts` / `2.0 * R_pts` / `60`-min hold (`S1 = (PnL_cand - PnL_flip) / 2`).
   - **Same-Day Control:** Random morning timestamp (`09:45–11:15`) on non-impulse days (or pre-pullback bar on impulse days) in the dominant `09:30`-to-`t` direction with identical `R_pts` / `2.0 * R_pts` / `60`-min hold.
5. **Expected Frequency & Pre-Result MDE80:**
   - Blind Explore: **`N = 346` (`161.2 / yr`)**, `346` days, `N_eff = 346.0` (strictly 1/day), `Half A = 183 / Half B = 163`.
   - Unconditional `SD = $57.26` -> **`MDE80 = $10.98 / fire`** (`DEFF = 1.05`), **`$10.71 / fire`** (`N_eff`).
6. **Code Reuse:**
   - `scripts/msm/fire_sim.py`, `scripts/msm/fills.py`, `scripts/lib/flushStudyLib.mjs` (`realistic()`), `scripts/fire_sim/limit_vs_market_entry.py` (`day_block_mean_ci`).
7. **RTH & Globex Arms (`hr-002`):**
   - **RTH (Primary Counted Arm):** `09:45–11:15 ET`.
   - **Globex Arm:** **Recorded as "does not apply overnight (`hr-002`)"** — the mechanism specifically trades the RTH `09:30 ET` cash equity open institutional imbalance and initial pullback clearing (`VR = 1.26` is RTH `09:30–11:00` specific; `18:00` Globex open lacks a cash auction and exhibits `VR = 0.95` reversal).
8. **Next-Step Tree (`co-022`) & Failure Autopsy:**
   - **Confirm:** Prospective shadow stream on `active_setups` / `forward_variants.py` under `PROMOTION_LADDER_PREREG_20261122.md`.
   - **Fail (`MDE <= $10.98`):** Powered null #1 (`co-025`) for morning-impulse pullback continuation; with row 63, closes the `09:30–11:00` opening-drive continuation mechanism on 1m bars.
   - **Continue:** Forward shadow log if Explore passes `S1` & halves while 2026 is thin (`~40–60` fires in 111 sessions).
   - **Failure-Autopsy Line:** If `S1 <= 0`, check whether `0.25..0.70` pullback resumption still catches dead bounces on failed drives (`c[i] > h[i-1]` vs requiring reclaim of developing VWAP or `pb_peak` proximity).

---

### Candidate 5 (`MM5_AFTERNOON_EXHAUSTION_SNAPBACK`): Expanded-Session Late-Day Failed Extension Snapback (`13:30–15:15 ET`)
1. **Market Mechanism:** Look 280 (`fable_variance_ratio_map_20261111`) found `14:00–16:00 ET` is the *only* RTH block with 30-minute Variance Ratio `< 1.0` (`VR = 0.90`, mean-reverting), while row 55 tested only the final 25 minutes (`15:30–15:55`). When a session has already expended wide range (`running_RTH_range >= P60_clock(20d)`) and attempts a fresh afternoon 30-bar extreme in `13:30–15:15 ET` that immediately rejects (long rejection wick `>= 35%` of bar range, closes counter to the extreme and past the prior bar's close on at least median bar size), late afternoon chasers are caught extended ahead of EOD de-risking / MOC balancing and are forced to liquidate back inside the afternoon range.
2. **Exact Outcome-Blind Trigger (`1m` bars, `cv-118`):**
   - Window: RTH `13:30–15:15 ET` (`70200 <= sec <= 76500`).
   - Session expansion gate: `(rth_run_hi - rth_run_lo) >= P60_clock_rth_range(20d)` (computed strictly up to bar `i`).
   - At completed bar `i` (`t_dec = sec_i + 60`): `rng_i = h[i] - l[i] >= P50_clock_bar_range(20d)` AND:
     - **SHORT:** `(h[i] > hi30[i] or h[i-1] > hi30[i])` (where `hi30[i] = max(h[i-30:i])`) AND `c[i] < c[i-1]` AND `c[i] < o[i]` AND `(h[i] - max(o[i], c[i])) / max(rng_i, 0.25) >= 0.35`.
     - **LONG:** `(l[i] < lo30[i] or l[i-1] < lo30[i])` AND `c[i] > c[i-1]` AND `c[i] > o[i]` AND `(min(o[i], c[i]) - l[i]) / max(rng_i, 0.25) >= 0.35`.
   - Max 1 open position; `20`-minute cooldown after exit.
3. **Exit Rule (Fixed Structural + Rolling Distribution, `hr-003`, `cv-022`):**
   - Entry: `o[i+1]` (or `fire_sim` at `t_dec = sec_i + 60`).
   - Structural stop: `max(h[i], h[i-1]) + 0.25 * ATR15[i]` (SHORT) / `min(l[i], l[i-1]) - 0.25 * ATR15[i]` (LONG); `R_pts = clamp(|entry - stop|, 0.5 * ATR15[i], 1.5 * ATR15[i])`.
   - Target = `entry + side * 1.5 * R_pts`. Max hold = `45` minutes (clamped at `15:55 ET`).
4. **Placebo (`cv-029`) & Same-Day Control:**
   - **Placebo:** Opposite direction (`-side`) at identical entry timestamps with identical `R_pts` / `1.5 * R_pts` / `45`-min hold (`S1 = (PnL_cand - PnL_flip) / 2`).
   - **Same-Day Control:** Fresh 30-bar extremes in `13:30–15:15 ET` on similarly expanded sessions (`>= P60`) *without* a rejection wick close, faded in the same way with identical `R_pts` / `1.5 * R_pts` / `45`-min hold.
5. **Expected Frequency & Pre-Result MDE80:**
   - Blind Explore: **`N = 345` (`160.7 / yr`)**, `202` days, `N_eff = 166.0`, `Half A = 168 / Half B = 177`.
   - Unconditional `SD = $50.19` -> **`MDE80 = $10.51 / fire`** (`DEFF = 1.25`), worst-case **`$13.56 / fire`** (`N_eff`).
6. **Code Reuse:**
   - `scripts/msm/fire_sim.py`, `scripts/msm/fills.py`, `scripts/lib/flushStudyLib.mjs` (`realistic()`), `scripts/fire_sim/globex_exit_variants.py` (`day_block_paired_bootstrap`, `apply_holm_and_verdict`).
7. **RTH & Globex Arms (`hr-002`, `hr-039`):**
   - **RTH (Primary Counted Arm):** `13:30–15:15 ET`.
   - **Globex (Secondary Arm):** `00:00–07:30 ET` (`21600 <= sec <= 48600`, Asia/Europe thin-book extension window where `VR_5m = 0.95`) when overnight running range `>= P60_clock_gbx_range(20d)`, same rejection rule, reported separately.
8. **Next-Step Tree (`co-022`) & Failure Autopsy:**
   - **Confirm:** Prospective shadow stream on `active_setups` / `forward_variants.py` under `PROMOTION_LADDER_PREREG_20261122.md`.
   - **Fail (`MDE <= $13.56`):** Powered null #1 (`co-025`) for expanded-session afternoon failed-extension snapbacks; park.
   - **Continue:** Forward shadow log if Explore passes `S1` & halves while 2026 is thin (`~70` fires expected in 111 sessions).
   - **Failure-Autopsy Line:** If `S1 <= 0`, check whether `P60` expansion selects runaway trend days (`> P85` range days that squeeze into the close) vs moderate (`P60..P85`) days.

---

### Candidate 6 (`MM6_DELTA_ABSORPTION_TRAP`): High-Effort / Zero-Progress 1-Minute Bid/Ask Absorption Trap
1. **Market Mechanism:** Distinct from `amt_exhaust` (`wl-058`, 500V ticks + 90th-pct push + faded leader) and `amt_flow` (`wl-056`, static level confluence). Directly uses exchange aggressor volume (`ask_volume - bid_volume`) on 1-minute NQ bars: when aggressive market buyers/sellers fire a top-quintile 3-minute cumulative delta burst (`|delta_3| >= P80_clock(20d)`) on heavy total volume (`vol_3 >= P67_clock(20d)`), yet price achieves near-zero or negative net displacement over those 3 minutes (`<= 0.15 * ATR15`) and closes in the opposite half of the 3-minute range, passive limit liquidity has absorbed the entire aggressive burst. The trapped market-order cohort is immediately offside and forced to unwind.
2. **Exact Outcome-Blind Trigger (`1m` bars, `cv-118`):**
   - Window: RTH `09:45–15:20 ET` (`56700 <= sec <= 76800`).
   - Over completed 3-bar window `[i-2, i-1, i]`: `delta3 = sum(buy - sell)`, `vol3 = sum(v)`, `hi3 = max(h)`, `lo3 = min(l)`, `rng3 = max(hi3 - lo3, 0.25)`, `net3 = c[i] - o[i-2]`.
   - Effort gate: `|delta3| >= P80_clock_absdelta3(20d)` AND `vol3 >= P67_clock_vol3(20d)`.
   - Absorption / zero-progress gate (`t_dec = sec_i + 60`):
     - **SHORT (buyers absorbed):** `delta3 > 0` AND `net3 <= 0.15 * ATR15[i]` AND `c[i] < hi3 - 0.50 * rng3`.
     - **LONG (sellers absorbed):** `delta3 < 0` AND `net3 >= -0.15 * ATR15[i]` AND `c[i] > lo3 + 0.50 * rng3`.
   - Max 1 open position; `15`-minute cooldown after exit.
3. **Exit Rule (Fixed Structural + Rolling Distribution, `hr-003`, `cv-022`):**
   - Entry: `o[i+1]` (or `fire_sim` at `t_dec = sec_i + 60`).
   - Structural stop: `hi3 + 0.25 * ATR15[i]` (SHORT) / `lo3 - 0.25 * ATR15[i]` (LONG); `R_pts = clamp(|entry - stop|, 0.5 * ATR15[i], 1.5 * ATR15[i])`.
   - Target = `entry + side * 1.5 * R_pts`. Max hold = `45` minutes (clamped at `15:55 ET`).
4. **Placebo (`cv-029`) & Same-Day Control:**
   - **Placebo:** Opposite direction (`-side`, i.e., trading *with* the aggressive delta burst) at identical entry timestamps with identical `R_pts` / `1.5 * R_pts` / `45`-min hold (`S1 = (PnL_cand - PnL_flip) / 2`).
   - **Same-Day Control:** Matched high-effort 3-bar delta bursts (`|delta3| >= P80`, `vol3 >= P67`) on the same sessions that *did* produce price progress (`sign(delta3) * net3 >= 0.75 * ATR15[i]`), faded in the same direction (`-sign(delta3)`), isolating true effort-vs-result absorption from generic delta mean reversion.
5. **Expected Frequency & Pre-Result MDE80:**
   - Blind Explore: **`N = 567` (`264.1 / yr`)**, `316` days, `N_eff = 246.0`, `Half A = 294 / Half B = 273`.
   - Unconditional `SD = $50.19` -> **`MDE80 = $8.20 / fire`** (`DEFF = 1.25`), worst-case **`$11.14 / fire`** (`N_eff`).
6. **Code Reuse:**
   - `scripts/msm/fire_sim.py`, `scripts/msm/fills.py`, `scripts/lib/flushStudyLib.mjs` (`realistic()`), `scripts/fire_sim/limit_vs_market_entry.py` (`day_block_mean_ci`, `day_block_paired_lift`).
7. **RTH & Globex Arms (`hr-002`, `hr-039`):**
   - **RTH (Primary Counted Arm):** `09:45–15:20 ET`.
   - **Globex (Secondary Arm):** `18:30–09:00 ET` (`1800 <= sec <= 54000`, using Globex trailing 20-session clock-bucket `P80(|delta3|)` and `P67(vol3)`; `Blind N = 1,388`, `646.5/yr`, `458 days`, `N_eff = 283.6`, `SD = $19.16`, `MDE80 = $3.96` on `N_eff`), reported separately.
8. **Next-Step Tree (`co-022`) & Failure Autopsy:**
   - **Confirm:** Prospective shadow stream on `active_setups` / `forward_variants.py` under `PROMOTION_LADDER_PREREG_20261122.md`.
   - **Fail (`MDE <= $11.14`):** Powered null #1 (`co-025`) for 1-minute bid/ask absorption traps; combined with `amt_exhaust` (`wl-058`) and `amt_flow` (`wl-056`), closes minute/volume-bar delta absorption as a standalone entry.
   - **Continue:** Forward shadow log if Explore passes `S1` & halves while 2026 diverges across `H1`/`H2`.
   - **Failure-Autopsy Line:** If `S1 <= 0`, check whether 1-minute aggressor delta bursts require location context (`AT_LEVEL` or session extremes) or whether `90s` `STRESS` delay misses the snapback (`REALISTIC` `+15s` vs `STRESS` `+90s` decay curve).

---

## 3. Ranked Priority Order for `J36` (Top 3 to Run First & Why)

1. **Rank 1 — `MM2_SESSION_EXTREME_SWEEP_RECLAIM`:**
   - **Why first:** Lowest realistic `MDE80` (`$7.08 / fire`, `N = 760`, `408` days), directly mirrors the codebase's single strongest empirical market-mechanics lead (`STOP_SWEEP_` +$7.97/row, row 61/80) *without* needing static `level_prices` confluence, and targets the single cleanest forced-participant pool on any intraday chart (trapped breakout stops at established `>= 20`-bar HOD/LOD). High Globex sample too (`N = 1,856`, `MDE80 = $3.31`).
2. **Rank 2 — `MM1_ON_IB_BUILD_BREAKOUT`:**
   - **Why second:** Highest statistical power (`N = 918`, `N_eff = 435.7`, `496` days, `MDE80 = $7.27 / fire`), directly tests the user's #1 untested discretionary breakout read (Register row 81 / `DISCRETIONARY_READS_CANDIDATES_20261112.md` §1) on a clean, non-arbitrary 2-bar building acceptance rule, and fills the biggest structural gap in the library (genuine continuation breakouts beyond `ONH`/`ONL`/`IBH`/`IBL`).
3. **Rank 3 — `MM6_DELTA_ABSORPTION_TRAP` (just ahead of `MM3_VOL_SQUEEZE_VOLUME_BREAK`):**
   - **Why third:** Orthogonal microstructure axis (exchange aggressor `buy - sell` effort vs zero price displacement, `N = 567`, `MDE80 = $8.20 / fire`) with an exact falsifiable same-day control (high-delta bursts *with* price progress) and ample Globex count (`N = 1,388`). Running `MM2` (liquidity sweep reversal), `MM1` (boundary breakout continuation), and `MM6` (aggressor absorption) covers all three core mechanics axes immediately.

---

## 4. Candidates Evaluated Blindly and Dropped for Power (`MDE80 > $15 / fire`)

1. **`MM8_BALANCE_DAY_DEFENDED_EDGE` (Discretionary Read #3, Register row 83):**
   - **Blind Rule Checked:** After `11:00 ET` (`61200 <= sec <= 75600`), session range / IB range `<= P50_clock(20d)`, fade 3rd failed test within `0.15 * ATR15` of `IBH`/`IBL`.
   - **Blind Power Result:** `N = 239` (`111.3 / yr`), `147` days, **`N_eff = 117.8`**, `Half A/B = 138 / 101`, `SD = $50.19`. Worst-case day-clustered **`MDE80(N_eff) = 3.480 * 50.19 / sqrt(117.8) = $16.10 / fire > $15.00 / fire`** (and even higher at structural-stop `1.5–2.0 * ATR15` variance). **Dropped for power**; only viable via a forward-only shadow accumulator or a widened non-IB range definition.
2. **`MM7_PREOPEN_FLOW_CONTINUATION` (`08:15–09:15 ET` Drive into RTH Open):**
   - **Blind Rule Checked:** `08:15–09:15 ET`, displacement from `07:59` close `>= P75_clock(20d)` breaking prior `18:00–07:59` extreme, holding across `09:30` open to `09:55 ET` (or `60` min).
   - **Blind Power Result:** `N = 199` (`92.7 / yr`), `199` days (`1/day` cap), `Half A/B = 112 / 87`. While overnight `ATR15` at `08:30` is small (`SD = $24.82` at `1.5 * overnight ATR15`), holding through the `09:30–10:00` RTH open subjects the position to RTH volatility (`SD ~ $80–$100/fire` at RTH-viable stops so the trade isn't mechanically shaken out at `09:30:01`), yielding **`MDE80 ~ $19.7–$24.7 / fire > $15.00 / fire`**, compounded by `08:30` CPI/NFP news-spike overlap (row 115). **Dropped for power.**
