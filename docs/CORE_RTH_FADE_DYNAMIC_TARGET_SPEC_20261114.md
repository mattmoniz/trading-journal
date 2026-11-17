# Specification: Dynamic Key-Level & Volatility Targeting for Core RTH Fades

**Date:** 2026-11-14  
**Author:** Antigravity (Analysis & Backtest) — Hand-off Spec for Claude Implementation  
**Evidence Scripts:**
- `scratch/verify_liquidity_targets_rigor.mjs` (control, buffer, ADR20 cap, pivot-sweep, and blanket-rollout falsification ablations)
- `scratch/backtest_final_target_ruleset.mjs` (end-to-end portfolio, strict 1-tick execution stress, 50x shuffled placebo, un-pooled RTH trailing stop, and year-by-year validation)

---

## 1. Executive Summary & Decision Boundary

### What Is Validated (In Scope)
Replace frozen historical `OPTIMAL_STOP` point-grid targets (`performance_audit.signal_type = 'OPTIMAL_STOP'`) **strictly and exclusively for the 5 qualified Same-Day RTH (`09:30–15:59 ET`) Core Fade setups**:

1. `GLOBEX_VWAP_FADE_LONG` (Same-Day RTH) -> **Opposing Key Level** (`0.0 * ATR` exact touch, band `[1.5 * ATR14, 0.50 * ADR20]`, fallback `0.12 * ADR20`)
2. `OR5_MID_FADE_LONG` when **`TIGHT_WALL`** -> **Opposing Key Level** (`0.0 * ATR` exact touch, band `[1.5 * ATR14, 0.50 * ADR20]`, fallback `0.12 * ADR20`)
3. `IB_HIGH_FADE_SHORT` when **`PREV<=67%`** -> **Opposing Key Level** (`0.0 * ATR` exact touch, band `[1.5 * ATR14, 0.50 * ADR20]`, fallback `0.12 * ADR20`)
4. `CAM_R1_FADE_SHORT` when **`ALIGNED`** -> **`0.12 * ADR20`** (scale-free volatility target; caveat on `N=36` stress sensitivity below)
5. `VALUE_AREA_RESPONSIVE_SHORT` when **`STRICT_OR_TIGHT`** -> **`1.5R`** (`1.5 * |entry - stop|`)

Plus **RTH vs. Globex Stop Un-Pooling (`RTH_P75_STOP`)**:
- Compute trailing `p75` MAE stops strictly from prior closed **RTH (`is_rth = true`)** trades of the same `setup_type`, floored at `1.5 * ATR14` (instead of pooling Globex and RTH trades in `scripts/update_optimal_stops.mjs`).

### Explicitly Out of Scope (Do NOT Ship Live)
- **No blanket rollout across the ~130 setup roster:** `ALL RTH FADES (Pooled)` (`N=9,955`) in `scratch/verify_liquidity_targets_rigor.mjs` was negative across every key-level variant (`-$2.88` to `-$4.97/trade`, vs baseline `-$4.17/trade`). Do not modify `scripts/update_optimal_stops.mjs` to force key-level or structural fallbacks roster-wide (consistent with the existing warning in `scripts/update_optimal_stops.mjs#L1253-L1285`).
- **No `+0.10 * ATR` front-running buffer:** Across `N=423` key-level Core Fades (`hasKey50`), front-running by `+0.10 * ATR` degraded mean EV by `-$1.29/trade` (`95% CI: [-2.02, -0.21]`) vs `0.00 * ATR` exact-level placement (`$20.09` vs `$21.38`), and `FINAL_EXACT_STRESS` (1-tick-through limit + 1-tick stop slip) slightly outperformed `FINAL_M1TK_STRESS` on `N=410` (`$26.39` vs `$26.28`).
- **No tighter `0.15–0.20 * ADR20` caps:** Tight caps cut `GLOBEX_VWAP_FADE_LONG` (`$21.77`/`$21.20` vs `$37.28` at `0.50*ADR20`) and Core Fades Pooled (`$15.79`/`$15.21` vs `$22.66` at `0.50*ADR20`).
- **No `OPEN_DRIVE_LONG` Swing-10 trailing exit live yet:** In `scratch/verify_liquidity_targets_rigor.mjs`, `OPEN_DRIVE_LONG` (`N=46`) showed `$75.25` vs `$43.10` (`SIM_ORIG_TGT`), but `Explore N=9` (`$44.11` vs `$70.22`), `Clean=false`, and diff CI `[-$5.04, +$71.42]` crossed zero. Keep any trailing exit check SHADOW-only until `Real N >= 20`.
- **No DOM / Bookmap absorption, wall, pulling, or stacking signals:** Rejected across prior codebase depth studies (`scripts/depth_stageb/run_stageb_output.txt`, `scripts/depth_stageb/run_pullstack_output.txt`, `scripts/event_snapshots/run_bookmap_bars_output.txt`, `scratch/stop_run_depth_20261021.txt`, `scratch/vacuum_sim_20261108/depth_tell2_output.txt`).

---

## 2. Exact Backtest Benchmark Numbers (For Implementation Parity Checks)

All metrics below are directly from `scratch/backtest_final_target_ruleset.mjs` (`price_bars_primary` NQ `2023-10-01..2026-11-13`, `active_setups` clean non-roll same-day RTH cluster-collapsed trades, MNQ `$2/pt`, `$2` RT commission, holdout `SPLIT_DATE = '2025-07-01'`).

### Portfolio Summary (`N=442` All Qualified vs `N=410` Strict 1-Position-At-A-Time Non-Overlapping)

| Case & Arm | N | WR | PF | Mean | 95% Day-Block CI | Clean | Thirds | NetSum | MaxDD | Sharpe | HO Mean (N) | Real Mean (N) |
|---|---:|---:|---:|---:|---:|:---:|---|---:|---:|---:|---:|---:|
| **All Qualified (`N=442`)** — `SIM_OPT_20261113` | 442 | 43.0% | 1.38 | `$13.73` | `[1.72, 25.65]` | `true` | `2.3 / 21.3 / 17.6` | `$6,069` | `$2,095` | 2.39 | `$20.61 (377)` | `$24.40 (247)` |
| **All Qualified (`N=442`)** — `FINAL_PROPOSED` | 442 | 59.5% | 1.77 | `$25.62` | `[13.49, 36.58]` | `true` | `16.7 / 33.0 / 27.1` | `$11,326` | `$1,747` | 4.62 | `$32.42 (377)` | `$35.87 (247)` |
| **All Qualified (`N=442`)** — `FINAL + RTH_P75_STOP` | 442 | 62.7% | 1.75 | `$26.50` | `[14.52, 37.66]` | `true` | `17.8 / 30.2 / 31.5` | `$11,713` | `$1,729` | 4.65 | `$33.34 (377)` | `$36.83 (247)` |
| **All Qualified (`N=442`)** — `SHUFFLED_50x_PLACEBO` | 442 | 55.7% | 1.51 | `$15.96` | `[5.52, 26.65]` | `true` | `6.8 / 21.8 / 19.3` | `$7,055` | `$1,669` | 3.25 | `$21.82 (377)` | `$24.73 (247)` |
| **All Qualified (`N=442`)** — `DIFF (FINAL - OPT)` | 442 | 49.3% | 1.48 | `$11.89` | `[2.71, 21.38]` | `true` | `14.4 / 11.8 / 9.5` | `$5,256` | `$882` | 2.73 | `$11.81 (377)` | `$11.47 (247)` |
| **All Qualified (`N=442`)** — `DIFF (FINAL - SHUF)` | 442 | 53.2% | 2.03 | `$9.66` | `[5.38, 14.17]` | `true` | `9.9 / 11.3 / 7.8` | `$4,270` | `$347` | 4.49 | `$10.60 (377)` | `$11.14 (247)` |
| **All Qualified (`N=442`)** — `S3. FINAL_EXACT_STRESS` | 442 | 59.0% | 1.73 | `$24.65` | `[13.09, 35.39]` | `true` | `14.4 / 32.8 / 26.7` | `$10,897` | `$1,755` | 4.45 | `$31.31 (377)` | `$35.54 (247)` |
| **1-Pos-At-A-Time (`N=410`)** — `SIM_OPT_20261113` | 410 | 43.2% | 1.40 | `$14.48` | `[1.22, 27.16]` | `true` | `5.4 / 17.7 / 20.3` | `$5,936` | `$1,963` | 2.38 | `$21.68 (349)` | `$24.59 (227)` |
| **1-Pos-At-A-Time (`N=410`)** — `FINAL_PROPOSED` | 410 | 60.5% | 1.83 | `$27.42` | `[16.12, 38.67]` | `true` | `20.1 / 33.9 / 28.2` | `$11,243` | `$1,707` | 4.62 | `$34.79 (349)` | `$37.84 (227)` |
| **1-Pos-At-A-Time (`N=410`)** — `FINAL + RTH_P75_STOP` | 410 | 63.9% | 1.82 | `$28.60` | `[15.95, 41.19]` | `true` | `21.0 / 30.7 / 34.1` | `$11,728` | `$1,689` | 4.65 | `$36.07 (349)` | `$39.44 (227)` |
| **1-Pos-At-A-Time (`N=410`)** — `SHUFFLED_50x_PLACEBO` | 410 | 56.6% | 1.56 | `$17.42` | `[6.16, 28.60]` | `true` | `8.8 / 22.5 / 20.9` | `$7,141` | `$1,598` | 3.31 | `$23.68 (349)` | `$26.93 (227)` |
| **1-Pos-At-A-Time (`N=410`)** — `DIFF (FINAL - OPT)` | 410 | 50.5% | 1.52 | `$12.94` | `[3.54, 22.76]` | `true` | `14.8 / 16.2 / 7.9` | `$5,307` | `$882` | 2.78 | `$13.11 (349)` | `$13.24 (227)` |
| **1-Pos-At-A-Time (`N=410`)** — `DIFF (FINAL - SHUF)` | 410 | 54.1% | 2.03 | `$10.01` | `[5.16, 14.47]` | `true` | `11.3 / 11.4 / 7.3` | `$4,103` | `$309` | 4.36 | `$11.11 (349)` | `$10.91 (227)` |
| **1-Pos-At-A-Time (`N=410`)** — `S2. OPT_STRESS` | 410 | 42.9% | 1.37 | `$13.42` | `[0.58, 26.79]` | `true` | `5.1 / 15.1 / 20.0` | `$5,503` | `$1,979` | 2.21 | `$20.49 (349)` | `$24.34 (227)` |
| **1-Pos-At-A-Time (`N=410`)** — `S3. FINAL_EXACT_STRESS` | 410 | 60.0% | 1.78 | `$26.39` | `[13.65, 39.16]` | `true` | `17.7 / 33.7 / 27.7` | `$10,821` | `$1,714` | 4.45 | `$33.61 (349)` | `$37.49 (227)` |

### Per-Setup Breakdown & Required Caveats

| Setup & Filter | N | OPT_20261113 Mean (WR, Clean, Real) | FINAL_PROPOSED Mean (WR, PF, Clean, Net, Real) | FINAL + RTH_P75_STOP | Important Nuance / Risk Flag |
|---|---:|---|---|---|---|
| `GLOBEX_VWAP_FADE_LONG` (Same-Day RTH) | 87 | `-$1.86` (37.9%, `false`, `-$1.86 N=87`) | `+$38.93` (69.0%, PF 2.44, `true`, `$3,387`, `+$38.93 N=87`) | `+$37.57` (`67.8%`, `true`) | All 87 clean RTH rows fall in `2026`; currently blocked live in `CAPITAL_EXPOSURE_OVERRIDE` (`STOP_NEVER_SWEPT`). |
| `OR5_MID_FADE_LONG \| TIGHT_WALL` | 77 | `+$25.36` (48.1%, `true`, `+$24.30 N=49`) | `+$30.92` (58.4%, PF 1.87, `true`, `$2,381`, `+$36.66 N=49`) | `+$31.15` (`62.3%`, `Real $33.86`) | Diff vs `OPT` CI crosses zero (`[-12.32, +21.56]`), though WR rises `+10.3pp` and Real lifts `+$12.36`. |
| `IB_HIGH_FADE_SHORT \| PREV<=67%` | 174 | `+$10.30` (35.6%, `false`, `+$51.14 N=76`) | `+$14.50` (56.3%, PF 1.43, `true`, `$2,523`, `+$29.32 N=76`) | **`+$17.31`** (`[1.27, 34.36]`, `true`, `$3,011`, `Real $36.01`) | `OPT` had `+$51.14` on `Real (N=76)` vs `FINAL $29.32` (`DIFF Real -$21.82`), though `OPT` failed `Clean` (`-18.9/14.2/35.6`) with `MaxDD $2,594` vs `$1,005`. Adding `RTH_P75_STOP` lifts CI strictly above 0. |
| `CAM_R1_FADE_SHORT \| ALIGNED` | 36 | `+$11.11` (47.2%, `false`, `+$13.00 N=18`) | `+$30.77` (`63.9%`, PF 2.28, `true`, `$1,108`, `+$26.79 N=18`) | `+$29.31` (`69.4%`, `true`, `Real $24.10`) | Small sample (`N=36`, `Real N=18`); under `FINAL_EXACT_STRESS`, drops to `$24.24`, CI `[-0.91, 52.81]`, `Clean=false` (first third `-3.2`). |
| `VALUE_AREA_RESPONSIVE_SHORT \| STRICT_OR_TIGHT` | 68 | `+$30.68` (60.3%, `true`, `+$51.62 N=17`) | `+$28.34` (54.4%, PF 1.67, `true`, `$1,927`, `+$56.91 N=17`) | `+$29.11` (`60.3%`, `true`, `Real $58.76`) | Essentially tied `OPT` overall (`DIFF -$2.35 [-13.24, 7.93]`); `1.5R` replaces the pre-rebaseline `128pt` target with risk-scaled exits and slightly leads on `Real (N=17)`. |

### Year-by-Year Composition & Regime Caveat (`N=442`)
- **2023–2024 (`N=57`: 21 in 2023, 36 in 2024):** Lost money under all target rules (`ORIG -$10.12`, `OPT_1113 -$29.31`, `FINAL_PROP -$18.92` (`-$1,078`), `FINAL_STRESS -$19.10`), with `0` `GLOBEX_VWAP_FADE_LONG` RTH rows in that window.
- **2025 (`N=45`):** `ORIG $46.91`, `OPT_1113 $55.05`, **`FINAL_PROP $70.77` (`$3,185`, `71.1%` WR, MaxDD `$412`)**, `FINAL_STRESS $70.65`.
- **2026 (`N=340` — 77% of sample):** `ORIG $16.13`, `OPT_1113 $15.48`, **`FINAL_PROP $27.11` (`$9,219`, `58.5%` WR, MaxDD `$1,212`)**, `FINAL_STRESS $25.90`.

---

## 3. Exact Mathematical Definitions (Zero Lookahead, Roll-Safe, Scale-Free)

Claude MUST preserve exact causal alignment (`<=` completed bar strictly prior to `fired_at` minute, never using future bars or same-day EOD fields):

### 3.1 Core Volatility Primitives (`ATR14` vs `ADR20` — CRITICAL UNIT DISTINCTION)
> **WARNING:** `server/services/dailyRthStats.js`'s `getRollingRthRange()` and `server/services/levelProximityService.js`'s `getRollingATR()` return the **trailing 20-day daily RTH session range (~350pt = `ADR20`)**, **NOT** the 14-bar 1-minute ATR (~15pt)! Calling `getRollingATR()` in place of 1m `ATR14` would inflate `1.5 * ATR14` by ~20× and break every target lookup.

1. **1-Minute `ATR14` (`atr14_1m`):**
   - Source: closed 1-minute NQ bars from `price_bars_primary` (`ts < floorMinute(fired_at)`).
   - Reset `trRing = []`, `trSum = 0`, `epochStart`, `activeHighs = []`, `activeLows = []`, `curBreak = 0` on every CME quarterly roll date (`buildRollWeekDateSet` from `server/services/acdShared.js`).
   - True range at bar `i`: `tr = Math.max(H[i] - L[i], Math.abs(H[i] - prevC), Math.abs(L[i] - prevC))`, where `prevC = (i > epochStart) ? C[i - 1] : O[i]`.
   - 14-bar SMA of `tr` (`trRing.slice(-14)`): `atr = Math.max(5, rawAtr14 || 15)`.

2. **Trailing 20-Day RTH Range (`ADR20`):**
   - Completed RTH sessions (`09:30 <= hh:mm < 16:00 ET`), strictly `trade_date < todayET`, excluding CME roll-week dates and incomplete sessions with `< 200` 1m bars.
   - `adr20` = arithmetic mean of `(sessionHigh - sessionLow)` over the newest `20` qualifying prior RTH days (fallback `350` only if `< 20` completed days exist).
   - Note: Validate against `daily_rth_stats` (`getRollingRthRange` in `server/services/dailyRthStats.js`); note whether `daily_rth_stats` filters roll-week dates — match the backtest exclusion cleanly if reusing it.

3. **Trailing Distribution Helpers (`LOOKBACK_DAYS = 60`, `MIN_PCT_OBS = 15`):**
   - `pctRank(arr, val)`: empirical percentile rank `count(x <= val) / arr.length`, returning `null` if `arr.length < 15` or `!Number.isFinite(val)`.
   - No hardcoded volatility thresholds (`docs/ANTIGRAVITY_CONSTRAINTS.md` rule 1): all cutoffs below use scale-free ATR/ADR multiples, `R` multiples, or empirical rolling percentiles.

---

### 3.2 Candidate Opposing Key Levels & Selection Algorithm
Used for **`GLOBEX_VWAP_FADE_LONG`**, **`OR5_MID_FADE_LONG` (`TIGHT_WALL`)**, and **`IB_HIGH_FADE_SHORT` (`PREV<=67%`)**:

1. **Causal Candidate Level Pool at `fired_at`:**
   - Static daily levels (`level_prices` for `todayET`):  
     `PD_POC`, `PD_VAH`, `PD_VAL`, `PD_HIGH`, `PD_LOW`, `PD_SESSION_MID`, `ONH`, `ONL`, `WEEKLY_OPEN`, `PW_POC`, `PW_VAH`, `PW_VAL`.
   - **`DAILY_OPEN` LIVE BUG WARNING:** `server/routes/acd.js#L322-L327` (`daily_open_level_prices_stale_since_20260831`) confirms `level_prices.DAILY_OPEN` is stale because `scripts/compute_levels.js` runs before 09:30 ET! Live code MUST source `DAILY_OPEN` from today's `09:30` ET RTH open bar in `price_bars_primary` (or `allRthBarsRow.rows[0].open`), **NEVER** from `level_prices.DAILY_OPEN`.
   - Dynamic intraday levels (strictly causal by ET clock time):
     - `RTH_VWAP`: cumulative typical price `*` volume VWAP across today's closed RTH bars (`>= 09:30`, strictly prior to detection / live bar). (Already computed around `acd.js#L5223`.)
     - `OR5_MID`: `(or5H + or5L) / 2` from `09:30–09:34` bars, added **only when `hh:mm >= '09:36'` and `or5BarCount >= 3`**.
     - `IB_MID`: `(ib30H + ib30L) / 2` from **`09:30–09:59` 30-min bars**, added **only when `hh:mm >= '10:01'` and `ib30BarCount >= 20`**.
     > **IMPORTANT DISAMBIGUATION:** `backtest_final_target_ruleset.mjs#L221` computes `ib30H/ib30L` over `09:30–09:59` (30-min IB, available `10:01`), whereas `detectionInputs.js#L60-L65` / `acd.js` uses 60-min IB (`09:30–10:29`, `etMinNow >= 630`, available `10:32`). In `Step 0 / parity audit`, check impact of 30m `ib30Mid` (`>=10:01`) vs 60m `ibMid` (`>=10:32`) on `N=442` before unifying; keep exact backtest parity unless 60m `ibMid` proves identical/better.

2. **Exact Selection Rule:**
   - Compute directional distance from `entry`:
     `d = isLong ? (lv.price - entry) : (entry - lv.price)`
   - Filter to levels inside `[1.5 * atr14_1m, 0.50 * adr20]`.
   - Pick the **nearest** qualifying level (`min d`), placed **at the exact level price (`0.0 * ATR` buffer)**: `bestPx`.
   - **Fallback (`0.12 * ADR20`):** If no level falls inside `[1.5 * atr14_1m, 0.50 * adr20]`, set target to `isLong ? entry + 0.12 * adr20 : entry - 0.12 * adr20`.
   - **Rounding / Tick Snapping:** Snap live NQ/MNQ price target to nearest `0.25` tick (`Math.round(px * 4) / 4` or direction-preserving rounding); ensure safety guard `(isLong ? t1 > entry : t1 < entry)`.

---

### 3.3 The 4 Causal Setup Regime Filters (`OR5_MID`, `IB_HIGH`, `CAM_R1`, `VALUE_AREA_RESPONSIVE`)

1. **`TIGHT_WALL` (for `OR5_MID_FADE_LONG`):**
   - Maintain 1-minute `SWING_LEN = 10` pivots across non-roll epochs (note: mirror `server/services/swingPivots.js` causal lag — pivot at bar `p = i - 10` confirms only once bar `i` is closed!).
   - Maintain `activeHighs` / `activeLows`: append newly confirmed highs/lows; delete any high `v` once a subsequent bar hits `H[k] >= v`, and any low `v` once `L[k] <= v`.
   - At signal bar `featIdx` (`< fired_at` minute): `oppWallAtr = min_{v in activeHighs, v > close}(v - close) / atr14_1m` (for LONG), or `min_{v in activeLows, v < close}(close - v) / atr14_1m` (for SHORT).
   - Rank `oppWallAtr` against trailing 500 non-roll same-day RTH **setup-observation** values of `oppWallAtr` across RTH detections (`pctRank < 0.50`, `n >= 15`).
   - > **Implementation Note:** Store `oppWallAtr` (or maintain a persistent trailing-500 ring/query over RTH `active_setups` detections) — **do NOT use 500 raw 1m bars instead of 500 prior RTH setup observations**, and verify cold-start behavior (`n < 15` -> `wPct = null` -> `isTightWall = false`).

2. **`PREV<=67%` (for `IB_HIGH_FADE_SHORT`):**
   - Rank prior completed non-roll RTH session range `(prevHigh - prevLow)` against the trailing `60` completed non-roll RTH session ranges (`pctRank <= 0.667`, requiring `>= 15` prior sessions).

3. **`ALIGNED` (for `CAM_R1_FADE_SHORT`):**
   - Using the same 1-minute `activeHighs` / `activeLows` state machine as `TIGHT_WALL` across the non-roll epoch up through `featIdx`:
     - On any bar where active swing highs are broken (`bh`) and no active swing lows are broken (`!bl`), set `curBreak = +1`.
     - When lows broken only (`!bh && bl`), set `curBreak = -1`.
     - When both broken on the same bar (`bh && bl`), set `curBreak = 2`. Otherwise persist `curBreak` from prior bar.
   - For `CAM_R1_FADE_SHORT` (`SHORT`), `isAligned = (breakDirCode[featIdx] === -1)`.

4. **`STRICT_OR_TIGHT` (for `VALUE_AREA_RESPONSIVE_SHORT`):**
   - `STRICT` (`strictNotActive = !causalActive`), where `causalActive` is:
     - If `hh:mm >= '09:45'`: `onPct > 0.5 && or15Pct > 0.5`
     - Else if `hh:mm >= '09:35'`: `onPct > 0.5 && or5Pct > 0.5`
     - Else: `false`
   - Here `onRat = (onHigh - onLow) / adr20` (`onBars >= 11` in `18:00 prev .. 09:29 today`), `or5Rat = (or5H - or5L) / adr20` (`>= 3` bars `09:30–09:34`), `or15Rat = (or15H - or15L) / adr20` (`>= 10` bars `09:30–09:44`), each percentile-ranked against its trailing `60` non-roll days (`n >= 15`).
   - `STRICT_OR_TIGHT = (!causalActive) || isTightWall`.

---

## 4. Codebase Integration Map & Subtle Hazards Claude Must Handle

> Every file/line reference below was directly inspected as of 2026-11-14.

### 4.1 Live Conflict #1: Active `SIM_FORWARD_TEST` (`A30` / `A30d`, `readAt: 60`)
In `server/services/setupEligibility.js#L119-L132`:
- **`IB_HIGH_FADE_SHORT`** (`addedDate: '2026-11-12'`, `prereg: 'A30'`, `readAt: 60`)
- **`VALUE_AREA_RESPONSIVE_SHORT`** (`addedDate: '2026-11-13'`, `prereg: 'A30d'`, `readAt: 60`)
- **`OPEN_DRIVE_LONG`** (`addedDate: '2026-11-13'`, `prereg: 'A30d'`, `readAt: 60`)
- **`GLOBEX_VWAP_FADE_SHORT`** (`addedDate: '2026-11-12'`, `prereg: 'A30b'`, `readAt: 60`)

**Hazard:** Mutating `t1_level` directly on `IB_HIGH_FADE_SHORT` or `VALUE_AREA_RESPONSIVE_SHORT` right now mid-experiment will contaminate their active `Sim1` 60-trade forward read (`SIM_FORWARD_TEST`).  
**Required Choice for User / Claude (Explicit Gate in Spec):**
- **Option A (Recommended Safe Rollout — Zero Test Contamination):**
  1. Ship a shared pure service module (e.g. `server/services/coreFadeDynamicTarget.js`) + additive shadow tracking columns / JSONB (`dynamic_target_level`, `dynamic_target_rule`, `dynamic_stop_level`, `core_fade_filter_flags`, counterfactual outcome columns walked post-resolution like `breakevenStopShadow.js` / `mlExtendedLabelWalker.js`) **immediately across all 5 setups** without altering `t1_level` on `A30`/`A30d` types yet.
  2. Put `OR5_MID_FADE_LONG`, `CAM_R1_FADE_SHORT`, and (once stop calibration is validated) `GLOBEX_VWAP_FADE_LONG` live on the dynamic target if approved, while `IB_HIGH_FADE_SHORT` and `VALUE_AREA_RESPONSIVE_SHORT` finish or explicitly supersede their `readAt: 60` `A30`/`A30d` test.
- **Option B (Immediate `Sim1` Switch — Requires Explicit User Confirmation to Supersede `A30`/`A30d`):**
  - Update `t1_level` live right away for qualified RTH fires, reset/re-register the affected `SIM_FORWARD_TEST` counters with `targetMode: 'DYNAMIC_CORE_FADE'`, and record old `OPTIMAL_STOP` targets in a shadow column for side-by-side comparison.

### 4.2 Live Conflict #2: `CAPITAL_EXPOSURE_OVERRIDE` Blocking `GLOBEX_VWAP_FADE_LONG`
In `server/services/setupEligibility.js#L195-L197`:
- `GLOBEX_VWAP_FADE_LONG` is currently **force-SHADOWed** (`reason: 'STOP_NEVER_SWEPT'`, `revisitWhen: getStopCalibrationConfidence() returns unvalidated:false` — real `N >= MIN_SWEEPABLE_N (27)`, non-placeholder sweep, `rigor.clustered !== true`).
- Furthermore, `scripts/update_optimal_stops.mjs#L1037-L1082` (`rawResExpanded` and `rawResReal`) **currently pools Globex (`is_rth = false`) and RTH (`is_rth = true`) trades together**, even though `backtest_final_target_ruleset.mjs` (`N=87` RTH) showed RTH `GLOBEX_VWAP_FADE_LONG` flips from `-$1.86/trade` under `OPT_20261113` to **`+$38.93/trade` (`69.0%` WR, `Clean=true`)** under dynamic targets!
- **Required Fix:** Un-pool `is_rth = true` vs `is_rth = false` for trailing `p75_mae` stop calibration (or scope `GLOBEX_VWAP_FADE_LONG` RTH stop calibration cleanly via `is_rth = true`, floored at `1.5 * ATR14`) before/alongside revisiting `CAPITAL_EXPOSURE_OVERRIDE`.

### 4.3 All 6 Target-Assignment Code Sites to Wire (Prevent Half-Wired Seams)
Do **NOT** patch only the winner path in `acd.js` — live data comes from **all** of these paths:
1. **`globexVwapFadeRTH`** (`server/routes/acd.js#L3364-L3405`, fed to `shadowCandidates` at `#L5376` -> `server/services/shadowPersister.js#L182-L215`):
   - Currently uses `_rthGlobexOpt?.[type]?.target ?? _rthVolDefault?.target ?? 40`.
   - Must apply dynamic opposing key level ONLY when `is_rth` (`globexVwapFadeRTH` is RTH-only). Leave `detectGlobexSetup()` (`#L685`, overnight `is_rth = false`) unchanged unless independently tested.
2. **Unified Level Fade — Winner Path** (`server/routes/acd.js#L4305-L4307` -> `candidates` -> `#L6233`):
   - Currently calls `getOptStopForType(liveStats._opt, type)`.
   - Applies to `OR5_MID_FADE_LONG` (`TIGHT_WALL`), `IB_HIGH_FADE_SHORT` (`PREV<=67%`), `CAM_R1_FADE_SHORT` (`ALIGNED`).
3. **Unified Level Fade — Cluster Sibling Touch Credit** (`server/routes/acd.js#L4168-L4176`, `#L4256`):
   - Under `ALL_LEVELS_LIVE.enabled`, cluster siblings can go `ACTIVE` (`sibLive`) too! Uses `getOptStopForType(liveStats._opt, candType)` anchored at `sibLevel = cand.level`. Must also use `sibLevel` as `entry` if dynamic key-level targeting applies.
4. **Unified Level Fade — Suppressed / Promotable Audit Path** (`server/routes/acd.js#L4706-L4715`, `#L4776`):
   - Note `auditCanPromote` can set `auditStatus = 'ACTIVE'` under `PROMOTABLE_SUPPRESS_REASONS` + `suppressAllDisabledOverrides(type)`.
5. **Unified Level Fade — Early Touch Backfill** (`server/routes/acd.js#L4962-L4980`, `#L5637`):
   - `btCanPromote` (`suppressAllDisabledOverrides(bt.type)`) can insert `ACTIVE`. **Causal guard required:** evaluate `atr14_1m`, `curBreak`, `oppWallAtr`, `RTH_VWAP`, `OR5_MID`, `IB_MID` strictly at `touchBar` (`bt.etMin`), NOT at poll-current `etMin` (matching existing `#L5596-L5604` backfill anti-lookahead discipline).
6. **`VALUE_AREA_RESPONSIVE_SHORT`** (`server/services/acdCandidateBuilder.js#L921-L956`, fed to `shadowCandidates` at `acd.js#L5412` -> `shadowPersister.js`):
   - Currently uses `_varOpt?.target ?? 28` (`_varStopPts = _varOpt?.stop ?? 30`). When `STRICT_OR_TIGHT`, set target to `entry - 1.5 * stopDist` (`1.5R`).

### 4.4 Exit-Modifier & Expiry Collisions to Prevent
1. **`wider_target_mult` (`server/services/widerTargetWalker.js`, `acd.js#L4176,#L4755,#L5666,#L6282`, `shadowPersister.js#L210-L211`):**
   - Live rows automatically get stamped with `wider_target_mult = WIDER_TARGET_MULT (1.5)` unless excluded (like `_TRAIL` variants).
   - **Hazard:** Extending a target 1.5× past a genuine opposing chart key level (`RTH_VWAP`, `IB_MID`, `PD_VAH`, etc.) when hit within `4` bars violates the `"no row sets more than one exit-mechanism flag"` invariant and was **NOT** active in `scratch/backtest_final_target_ruleset.mjs` (which closed 100% of `TARGET` trades cleanly at `targetPx`).
   - **Requirement:** Set `wider_target_mult = null` (or add a clean flag check / helper `usesDynamicCoreFadeTarget`) whenever a row uses the dynamic Core Fade Key-Level/`0.12*ADR20`/`1.5R` target — matching the `_TRAIL` mutual-exclusion invariant. Test explicitly before ever enabling `wider_target_mult` on top of dynamic targets.
2. **`EXPIRY_WINDOW` (`server/routes/acd.js#L5867-L5916`):**
   - `IB_HIGH_FADE_SHORT` currently has `EXPIRY_WINDOW = 30` minutes! `VALUE_AREA_RESPONSIVE_SHORT` has `null` (`16:00 ET`), while `GLOBEX_VWAP_FADE_LONG`, `OR5_MID_FADE_LONG`, and `CAM_R1_FADE_SHORT` are unlisted and default to `16:00 ET` (`sessionEndET`).
   - Wait: `scratch/backtest_final_target_ruleset.mjs#L327-L328` used each row's stored `expires_at` capped at `15:59:00` — meaning **`IB_HIGH_FADE_SHORT` already proved out at its 30-min expiry** and the others at `16:00 ET`. **Keep existing `EXPIRY_WINDOW` unchanged** (`backtest` parity).
3. **`test_invariants.mjs` Check `[8]` (`scripts/test_invariants.mjs#L893-L985`):**
   - Check `[8]` validates that recent real `active_setups` rows of non-`SUPPRESS`/`THIN_N` types match point-in-time `OPTIMAL_STOP.optimal_target` within `TOLERANCE_PT = 2`.
   - **Hazard:** Promoting dynamic targets to `t1_level` will cause check `[8]` to flag target mismatches on those 5 types (just as `DAY_TYPE_MANAGED` types behave differently).
   - **Requirement:** Once promoted to `t1_level`, update check `[8]` to validate dynamic-target types against their expected dynamic-target band / logged rule (`target_rule = 'DYNAMIC_CORE_FADE'`) instead of static `OPTIMAL_STOP.optimal_target` — do **not** silently disable check `[8]`.
4. **Live Concurrency vs Backtest Singleton (`server/services/sierraChart/orderSweep.js#L275-L279`):**
   - Live broker routing allows multi-position stacking (`cap = 10` per side/gates), whereas `N=410` enforced **1 position at a time** across the 5 Core Fades.
   - Note that **`N=442` (all qualified overlapping signals) ALSO performed almost identically** (`Mean=$25.62` vs `$27.42`, `NetSum=$11,326` vs `$11,243`, `PF=1.77` vs `1.83`, `MaxDD=$1,747` vs `$1,707`). Still, expose an explicit `maxConcurrentCoreFades` / singleton option in the execution/sizing monitor if desired.
5. **OCO Bracket Mode (`server/services/sierraChart/orderSweep.js#L298-L313`):**
   - Confirm `t1_level` is respected by both `resolveSetups.js` (simulated / live resolution) and `placeBracketEntryOrder` (when `SIERRA_USE_OCO_BRACKET=true`). Ensure `t1_label` clearly encodes the dynamic rule + chosen reference level (e.g., `KEY_LEVEL:RTH_VWAP`, `DYN_012_ADR20`, `1.5R_STRUCTURAL`) so live inspection and post-trade audits stay transparent.

---

## 5. Phased Implementation & Verification Plan

### Phase 0: Pre-Implementation Parity Check (Must Run First)
1. **Verify `30m ib30Mid (10:01)` vs `60m ibMid (10:32)` and `DAILY_OPEN` live source:** Run a quick diff check against `scratch/backtest_final_target_ruleset.mjs` swapping `ib30Mid` -> `60m ibMid` (matching `detectionInputs.js`) and excluding stale `DAILY_OPEN` post-`2026-08-31` -> confirm portfolio `Mean`/`WR`/`95% CI`/`Thirds` holds without material degradation.
2. **Audit unfiltered vs filtered complement:** Check performance of rejected trades (`!TIGHT_WALL` on `OR5_MID_FADE_LONG`, `PREV > 67%` on `IB_HIGH_FADE_SHORT`, `!ALIGNED` on `CAM_R1_FADE_SHORT`, `!STRICT_OR_TIGHT` on `VALUE_AREA_RESPONSIVE_SHORT`) under both `OPT_20261113` and `FINAL_PROPOSED`, so we know whether unqualified touches should:
   - keep existing targets (default in this spec), OR
   - be forced `SHADOW` / upgraded too.
3. **Check `daily_rth_stats` roll-week parity:** Verify whether `getRollingRthRange()` in `server/services/dailyRthStats.js` includes roll-week dates and normalize if needed.

### Phase 1: Shared Causal Feature & Target Module + Non-Disruptive Shadow Instrumentation
1. Create `server/services/coreFadeDynamicTarget.js`:
   - Shared pure target resolver + feature snapshot (`atr14_1m`, `adr20`, `curBreak`, `oppWallAtr`, `wPct`, `prevPct`, `onPct`, `or5Pct`, `or15Pct`, `chosenLevelName`, `chosenLevelPrice`, `proposedTarget`, `rthP75Stop`).
   - Strict unit tests (`scripts/test_core_fade_dynamic_target.mjs`): verify CME roll reset, 10-bar fractal lag (zero future peek), exact `[1.5 * ATR14, 0.50 * ADR20]` selection, `0.0 * ATR` touch vs `0.12 * ADR20` fallback, `1.5R` calculation, and live vs `DAILY_OPEN` `09:30` bar sourcing.
2. **Un-pooled RTH `p75_mae` Stop Computation (`RTH_P75_STOP`):**
   - Update `scripts/update_optimal_stops.mjs` (or add a dedicated `performance_audit` signal, e.g. `signal_type = 'OPTIMAL_STOP_RTH'` / metadata flag) that computes trailing 60 closed **`is_rth = true`** trades' `p75_mae`, floored at `1.5 * ATR14` at fire time, **without** breaking legacy `OPTIMAL_STOP` consumers outside the 5 Core Fades.
3. **Dual-Log Shadow Telemetry (Safe alongside `A30`/`A30d`):**
   - Wire all 6 insertion/build sites (`acd.js` lines `~3396`, `~4169`, `~4305`, `~4711`, `~4962`; `acdCandidateBuilder.js` line `~934`) to compute and store the dynamic target metadata alongside the row (and evaluate counterfactual P&L at resolution cleanly, mirroring `breakevenStopShadow.js`).

### Phase 2: Controlled Live Promotion & Continuous Review Loop
1. **Eligibility & Promotion Gates:**
   - **Immediate live candidate (if approved):** `OR5_MID_FADE_LONG | TIGHT_WALL` (`N=77`, `Clean=true`) and `CAM_R1_FADE_SHORT | ALIGNED` (`N=36` — monitor fill slippage closely on `LIVE`/`SIM1` due to small `N` and `Clean=false` under 1-tick stress).
   - **Coordinate with `A30`/`A30d`:** Either wait for `IB_HIGH_FADE_SHORT` and `VALUE_AREA_RESPONSIVE_SHORT` `readAt: 60` checkpoints or explicitly amend/supercede them in `setupEligibility.js` when switching `t1_level`.
   - **Unblock `GLOBEX_VWAP_FADE_LONG` (RTH):** Compute real RTH-only stop calibration, verify `getStopCalibrationConfidence()` and `computeRigor()`, and review `CAPITAL_EXPOSURE_OVERRIDE` per its documented `revisitWhen` contract (`setupEligibility.js#L196`).
2. **Enforce Regime Discipline & `wider_target_mult` Guard:**
   - Apply the dynamic target (`t1_level`) **only** when `is_rth = true`, setup type matches one of the 5 Core Fades, and its qualifying causal filter passes (if checked as target-gate). Disable `wider_target_mult` (`null`) on rows using the dynamic target.
3. **Update Invariants & Scheduled Reviews:**
   - Update `scripts/test_invariants.mjs` check `[8]` to validate dynamic-target rows against logged dynamic target rules rather than static `OPTIMAL_STOP`.
   - Add a recurring panel/readout to the existing weekly backtest / monitoring cadence (`scripts/run_weekly_backtests.sh` / monitor telemetry) comparing `ACTUAL` vs `OPT_20261113` vs `DYNAMIC_CORE_FADE` across rolling 60-day and YTD windows, flagging early if portfolio `Mean` or `WR` drifts toward `2023–2024` regime behavior (`-$18.92/trade`, `N=57`).
