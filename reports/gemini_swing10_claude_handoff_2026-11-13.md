# Swing High And Low (Length = 10) — Complete Research Summary & Claude Handoff

**Date:** 2026-11-13  
**Artifacts Created (all `gemini`-prefixed; zero existing files modified):**
- Main 4-month report: [gemini_swing10_setup_report_2026-11-13.md](file:///home/mmoniz/trading-journal/reports/gemini_swing10_setup_report_2026-11-13.md)
- Full 161-setup non-overlapping CSV (`N >= 20`): [gemini_swing10_nonoverlapping_2026-11-13.csv](file:///home/mmoniz/trading-journal/reports/gemini_swing10_nonoverlapping_2026-11-13.csv)
- 3-Year Thirds, Day-Type & Failure Audit: [gemini_swing10_thirds_daytype_audit_2026-11-13.md](file:///home/mmoniz/trading-journal/reports/gemini_swing10_thirds_daytype_audit_2026-11-13.md)
- Scripts:
  - [gemini_swing10_setup_backtest.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_swing10_setup_backtest.mjs)
  - [gemini_swing10_deep_check.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_swing10_deep_check.mjs)
  - [gemini_swing10_full3yr_thirds_audit.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_swing10_full3yr_thirds_audit.mjs)
  - [gemini_flush_pivot_defended_check.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_flush_pivot_defended_check.mjs)
  - [gemini_rth_vs_globex_check.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_rth_vs_globex_check.mjs)
  - [gemini_vacuum_swing10_check.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_vacuum_swing10_check.mjs)

---

## 1. How Everything Was Tested (Methodology, Parameters & Rigor)

### Study Reconstruction & Exact Parameters (Zero-Lookahead)
Reconstructed Sierra Chart **`Swing High And Low`** (`SierraChartStudies_64`, `ID:50` from user's live chart screenshot) on **1-minute `NQ` bars (`price_bars_primary`, naive ET timestamps)**:
- **Inputs Replicated:**
  - `Arrow Offset as Percentage (In:1) = 3` (visual only)
  - `Length (In:2) = 10` (10 bars left AND 10 bars right)
  - `Allow Equal High/Low Bars (In:3) = No` (strict `>` / `<` inequality vs all 20 surrounding bars)
  - `Extend Swings Until Future Intersection (In:4) = Yes` (horizontal line persists until `high >= swingHigh` or `low <= swingLow`)
- **Zero-Lookahead Rules:**
  - A pivot at bar `p` confirms **only after bar `p + 10` closes** (active from bar `p + 11` onward).
  - Active horizontal Swing10 lines remain live until a subsequent 1-min bar touches/crosses them (`high >= swingHigh` or `low <= swingLow`), which terminates the line and sets `breakDir` (`+1` Bull on high break, `-1` Bear on low break; `BOTH` tracked separately in `gemini_swing10_setup_backtest.mjs` and last-assigned `-1` in fast array scripts).
  - Active Swing10 lines, `breakDir`, and 1-min Wilder `ATR(14)` reset across NQ roll-week dates (`buildRollWeekDateSet`); roll-week trades are excluded.
- **Timeframe Note for Claude:** All DB backtests ran on **1-minute NQ bars** (`price_bars_primary`) because sub-minute / volume-bar series for 3 years are not stored in `price_bars_primary`. Live chart `Length = 10` will behave differently if applied to a different chart aggregation (e.g., 500V / range).

### Datasets, Simulation Order & Clean Basis Filters
- **Real-Only (`ACTIVE`/`SHADOW`):** `2026-07-09` to `2026-11-13` (`12,102` clean rows; `11,746` non-roll simulated across **270** `setup_type`s; `147–161` had $N \ge 20$ non-overlapping).
- **Full 3-Year (`BACKFILL` + `ACTIVE`/`SHADOW`):** `2023-11-16` to `2026-11-13` (`24,344` clean rows; `23,280` non-roll simulated across **283** `setup_type`s and `1,066,489` 1-min NQ bars from `2023-11-01`). *(Note: `BACKFILL` is 99%+ RTH + `VWAP_MAGNET` / `GLOBEX_VWAP_MAGNET`; Flush, Defended-Level, Vacuum, and Overnight Floor Pivot setups only exist in `ACTIVE`/`SHADOW`.)*
- **Clean Filter:** Canonical `MTM_CLAUSE_V2` (excluding `RECOVERY_MTM`, late `MARK_TO_MARKET`, and all 5 stale/bad-bar basis flags), resolutions `TARGET_HIT`, `STOP_HIT`, `TIME_EXPIRED`, valid `entry = entry_zone_high ?? entry_zone_low ?? price_at_detection`, valid `stop_level` and `t1_level`.
- **Execution & Caps:** In the initial Hydrogen scripts, `fireIdx = binarySearchLastLe(tcArr, fired_str)` matched the current minute's start timestamp (`floor(fired_at)`). **Argon Verification Fix (`cv-118`):** Because `price_bars_primary` 1-minute bars are stamped at their START (`close` at `ts + 59s`), `scratch/gemini_argon_verification_audit.mjs` enforces strict prior-minute feature lookup (`featIdx = floor(fired_at) - 1 min`), excludes the `2026-07-09..2026-09-16` `16:00–18:00 ET` post-close flood (`cv-051`), enforces `is_cluster_primary IS NOT FALSE` (`hr-007`), and computes 95% CIs via `server/services/rigorDiagnostics.js` (`collapseClusterSiblings()` + `dayBlockedBootstrapCI()`). See Section 4 below for the exact side-by-side verification table.
- **Non-Overlapping Dedup:** Strictly 1 active trade at a time per `setup_type` (under `BASE` `resolved_at`, `TRAIL` exit bar, and `RUNNER` exit bar); pooled totals also enforce `is_cluster_primary IS NOT FALSE`.

### Conditions & Exits Evaluated (No Static Cutoffs)
1. **Fire-Time `ALIGNED` vs `COUNTER` (Entry Filter Only — Uses Original `actual_pnl`):** Whether most recent Swing10 intersection matches setup direction. Keeps the setup's fixed target/stop.
2. **Fire-Time `TIGHT_WALL` vs `WIDE_WALL` (Entry Filter Only — Uses Original `actual_pnl`):** Distance from close to nearest unbroken opposing Swing10 line normalized by 1m Wilder `ATR(14)`, split at the data-derived median (**`4.40–4.41× 1m ATR`** Real-Only; **`4.52×`** 3-Year; session medians **`4.43×` RTH** vs **`4.93×` Globex**). Keeps the setup's fixed target/stop.
3. **`S10Trail` (`pure` `buf=0` & buffered `±0.25 × 1m ATR(14)`):**
   - **Starts on the setup's original `stop_level`.**
   - **Ratchets ONLY behind *newly confirmed* Swing10 lines after entry** (`confirmedLowOnBar[k] - buf` for Long when `cand > curStop && cand < close[k]`; `confirmedHighOnBar[k] + buf` for Short when `cand < curStop && cand > close[k]`).
   - **Does NOT tighten on bar 1 to older pre-entry Swing10 lines.** *(Early invalidation off pre-existing Swing10 lines was NOT tested yet.)*
   - Both exact line cross (`trail_pure_ev`, `buf = 0`) and `0.25 × ATR` buffered (`trail_buf_ev`) are recorded in `gemini_swing10_nonoverlapping_2026-11-13.csv`; audit scripts report the `0.25 × ATR` variant.
4. **`T1Runner`:** Keeps `stop_level` untouched until `t1_level` is reached (`H[k] >= t1` / `L[k] <= t1`), moves stop to breakeven (`entry`), and **then** ratchets behind newly confirmed Swing10 `± 0.25 × 1m ATR(14)` lines (`c > curStop && c < close`).
5. **Validation Splits:** Day-blocked bootstrap 90% CI (`1,000` resamples), `Top5Pct` concentration, H1/H2 (`< Sep 11` / `>= Sep 11`), Real-Only Thirds (`T1 < 08-21`, `T2 08-21..10-05`, `T3 >= 10-06`), Full 3-Year Thirds (`Y1 < 2024-11-16`, `Y2 24-11-16..25-11-16`, `Y3 >= 25-11-16`), `acd_daily_log.day_type`, and `RTH` vs `GLOBEX`.

---

## 2. Macro Results Summary

| Slice | Key Finding | Numbers |
| :--- | :--- | :--- |
| **Pooled `VALUE_FADE` Trailing (Real-Only)** | Blindly trailing loses money | Base `-$2.34` (`N=4,751`) → Trail **`-$7.97`** / Runner **`-$6.96`** |
| **Pooled Fade Tight vs Wide Wall (Real-Only)** | Unbroken opposing Swing10 magnet works **3/3 thirds** | Tight `< 4.41 ATR` **`+$2.88`** (`46.2% WR, N=2,871`) vs Wide **`-$7.12`** (`40.5% WR, N=3,058`) → **`+$10.00/trade`** spread (`T1 +$16.23 / T2 +$7.33 / T3 +$10.64`) |
| **Pooled Fade Tight vs Wide Wall (3-Year)** | Passed Y2 & Y3, failed Y1 | `Y1 -$7.66` (`-$11.39 vs -$3.73`), **`Y2 +$12.42`**, **`Y3 +$8.35`** |
| **RTH vs Globex (Real-Only)** | Tight-wall magnet is mostly **RTH**; Globex `1m ATR` is ~half (`10.6` vs `20.6` pts) | **RTH** Tight `+$3.67` vs Wide `-$7.44` (`+$11.10`, **3/3**); **Globex** Tight `-$1.54` vs Wide `-$4.98` (`+$3.45`). Counter-break hurts Globex (`-$5.73` vs `-$0.50` Align) |
| **Day Types (`acd_daily_log.day_type`)** | `TREND` & `TURBULENT` love trailing; `BALANCE` hates trailing & breakouts | **Real-Only:** `BALANCE` Base `-$2.44` → Trail **`-$9.75`** / Align `-$4.76`; `TREND` Trail `+$2.03` / Runner `+$4.12`; `TURBULENT` Runner `+$3.36` / Tight-Wall Fade `+$10.50`. **3-Year:** `TREND` Trail **`+$38.63`**; `TURBULENT` Trail **`+$73.46`**; `BALANCE` Align **`-$5.81`** vs Counter **`+$6.57`** |

---

## 3. Individual Setup Results

### A. Strongest Fade Filter Setups (`TIGHT_WALL` < ~4.41 ATR / `ALIGNED`)
| Setup | Condition | Real-Only Result | Thirds Consistency | Notes / 3-Year Check |
| :--- | :--- | :--- | :--- | :--- |
| **`OR5_MID_FADE_LONG`** | `TIGHT_WALL` | `+$21.68` vs `-$7.28` Wide (`N=71`, 41d, 90% CI `[+$7.2, +$36.4]`) | Real **3/3** (`+$39/+$40/$0`, `N=70`); 3Y **3/3** (`+$60(N=5)/+$60(N=1)/+$17(N=92)`) | Also `ALIGNED` **3/3** Real (`+$15.4`, `N=63`) |
| **`OR5_HIGH_FADE_SHORT`** | `TIGHT_WALL` | `+$18.37` vs `-$38.44` Wide (`N=70`, 37d, CI `[-$1.1, +$41.1]`) | 3Y **3/3** (`$0(N=30)/+$9(N=25)/+$12(N=124)`, `+$9.6` overall) | Wide-wall shorts lose badly (`-$38.44`) |
| **`OR15_HIGH_FADE_SHORT`** | `TIGHT_WALL` | `+$21.44` vs `-$10.97` Wide (`N=34`, 22d, CI `[+$1.6, +$42.9]`) | Real H1 `+$74 (N=1)` / H2 `+$19.8 (N=33)` | Skewed to H2 |
| **`PD_VAL_FADE_LONG`** | `TIGHT_WALL` | `+$19.72` vs `-$7.40` Wide (`N=61`, 28d, CI `[+$4.1, +$33.8]`) | Real H1 `+$14.7 (N=30)` / H2 `+$24.6 (N=31)` | `ALIGNED` also `+$11.58` (`N=65`) |
| **`PD_CLOSE_FADE_SHORT`** | `TIGHT_WALL` | `+$28.83` vs `-$33.60` Wide (`N=35`, 14d, CI `[+$11.2, +$50.9]`) | Real **3/3** (`+$74(N=2)/+$36/+$14`); **3Y Failed 1/3** (`-$98/-$15/+$19`) | Recent-regime edge only |
| **`PD_OR_MID_FADE_SHORT`** | `ALIGNED` | `+$31.02` (65% WR) vs `-$1.29` Counter (`N=20`, 15d, CI `[+$2.5, +$57.0]`) | Real `2/3` (`+$55(N=4)/-$30(N=7)/+$68(N=9)`) | **Better than trailing this setup** |
| **`OR30_HIGH_FADE_SHORT`** | `ALIGNED` | `+$28.29` (76.2% WR) vs `-$3.30` Counter (`N=21`, 10d, CI `[-$2.3, +$50.1]`) | Real H1 `-$8.7 (N=3)` / H2 `+$34.4 (N=18)` | 10 days only |
| **`IB_HIGH_FADE_SHORT`** | `ALIGNED` / `TIGHT` | `+$19.50` Align (`N=25`); `+$19.27` Tight vs `+$3.94` Wide (`N=50`) | CI `[-$7.0, ...]` Align / `[+$0.1, ...]` Tight | Moderate lift |

### B. Best Trailing / Runner Setups (`S10Trail` & `T1Runner`)
| Setup | Best Mode | Real-Only Result (Base → S10) | Thirds & 3-Year Reality Check | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **`WPP_FADE_LONG`** | `S10Trail` | `+$0.62` → **`+$35.79`** (`N=34`, 16d, P90 `$294`, CI `[-$0.1, +$78.5]`) | Real `2/3` (`-$120(N=1)/+$24/+$58`); **3Y 3/3** (`+$71(N=9)/+$64(N=7)/+$33(N=59)`, `+$40.4` overall) | **Best 3-year trail candidate** (Y1/Y2 thin backfill) |
| **`FLOOR_R1_FADE_LONG`** | `T1Runner` | `+$4.52` → **`+$35.21`** (`N=47`, 27d, P90 `$467`, CI `[+$0.8, +$84.6]`) | Real `2/3` (`+$100/-$22/+$133`); 3Y `2/3` (`-$14(N=6)/+$24(N=7)/+$38(N=60)`, `+$32.3` overall) | **Strong runner**, hurts in balance/chop (`T2`) |
| **`PD_OR_MID_FADE_SHORT`** | `S10Trail` | `+$5.41` → **`+$42.96`** (`N=38`, 19d, P90 `$690`, CI `[-$12.2, +$115.5]`) | Real `2/3` (`+$89/-$39/+$135`); **3Y Failed 1/3 (`-$21.1` overall: `-$16/-$124/+$1`, `N=100`)** | **Reject trail** (3-year failure); use `ALIGNED` fire filter only |
| **`FLOOR_PIVOT_FADE_SHORT_OVERNIGHT`** | `S10Trail` | `+$63.74` → **`+$67.50`** (`N=31`, 11d, P90 `$333`, CI `[+$11.2, +$134.5]`) | H2-only (`0` in H1, `31` in H2; no 3Y backfill) | Strong base (`+$56.9`) + modest trail lift; monitor |
| **`PW_LOW_FADE_SHORT_OVERNIGHT`** | `S10Trail` | `+$10.68` → **`+$40.24`** (`N=36`, 10d, P90 `$322`, CI `[+$3.0, +$95.6]`) | H1 `-$15.2 (N=6)` / H2 `+$51.3 (N=30)`; 10 days only | Monitor; H2-skewed |
| **`STACK_VOL_BREAK_LIVE_LONG`** | `T1Runner` | `+$18.42` → **`+$34.57`** (`N=45`, 34d, P90 `$460`, CI `[-$9.2, +$85.9]`) | H1 `-$9.7 (N=11)` / H2 `+$48.9 (N=34)` | Promising H2 runner, negative H1 |
| **`POC_ROTATION_JOIN_SHORT`** | `T1Runner` | `-$0.72` → **`+$20.99`** (`N=120`, 46d, P90 `$1,081`, CI `[-$14.9, ...]`) | Driven by Globex (`+$54.0` on `N=93`); `Top5Pct 204%` | High tail variance |
| **`PM_LOW_FADE_SHORT_OVERNIGHT`** | `S10Trail` | `+$11.26` → **`+$120.82`** (`N=25`, **7 days only**, CI `[+$19.5, ...]`) | Only 7 distinct days | Fail day-count floor (`< 10d`) |

### C. Worst Setups Under Swing10 Trailing (Real-Only, `N >= 20` — Do NOT Trail)
| Setup | N | Base WR → Trail WR | Base EV → Trail EV | Delta |
| :--- | :---: | :---: | :---: | :---: |
| **`OR30_LOW_FADE_SHORT`** | 23 | 39.1% → 21.7% | `-$10.93` → **`-$59.93`** | **-$48.99** |
| **`STOP_SWEEP_SHORT`** | 43 | **67.4%** → 27.9% | **`+$14.97`** → **`-$29.77`** | **-$44.74** |
| **`PD_SESSION_MID_FADE_SHORT_OVERNIGHT`** | 21 | 47.6% → 33.3% | **`+$37.71`** → **`-$4.20`** | **-$41.91** |
| **`OR10_LOW_FADE_SHORT`** | 37 | 43.2% → 21.6% | `-$0.50` → **`-$40.30`** | **-$39.80** |
| **`OR15_LOW_FADE_SHORT`** | 23 | 39.1% → 17.4% | `-$5.17` → **`-$44.96`** | **-$39.78** |
| **`CAM_S1_FADE_LONG`** | 39 | **59.0%** → 28.2% | **`+$24.10`** → **`-$10.76`** | **-$34.86** |
| **`5D_OR_MID_FADE_SHORT`** | 37 | 40.5% → 10.8% | `+$1.96` → **`-$31.94`** | **-$33.90** |
| **`FLOOR_PIVOT_FADE_LONG`** | 53 | 37.7% → 13.2% | `-$4.68` → **`-$36.21`** | **-$31.53** |
| **`OR10_HIGH_FADE_SHORT`** | 71 | 40.8% → 14.1% | `-$1.04` → **`-$31.91`** | **-$30.87** |
| **`PD_POC_FADE_LONG_TRAIL`** | 35 | 54.3% → 20.0% | `-$1.17` → **`-$31.21`** | **-$30.04** |
*(Also worst absolute Trail EVs: `AMT_TELL_LONG -$54.38 (N=25)`, `CAM_S2_FADE_LONG_OVERNIGHT -$51.92 (N=27)`, `10D_IB_MID_FADE_SHORT -$45.20 (N=22)`, `CAM_S1_FADE_SHORT -$41.23 (N=37)`, `PD_POC_FADE_SHORT -$40.55 (N=75)`.)*

### D. Flush, Major/Minor Pivot & Defended-Level Setups (Mostly `N < 20`, Zero Backfill)
- **`FLUSH_CONT` Pooled (`RTH/GLOBEX_FLUSH_LONG/SHORT`, `N=69`):** Base **`+$15.2` (55% WR)**; Swing10 Trail **`+$1.1`** / Runner **`-$3.7`** (do not trail). Short flushes drove the edge (`RTH_FLUSH_SHORT +$68.7, 71% WR, N=17` thin; `GLOBEX_FLUSH_SHORT +$25.8, N=12` thin) while `RTH_FLUSH_LONG` lost `-$21.5` Base (`N=23`; Trail `+$2.5` from 1 outlier `+$572`).
- **`GLOBEX_FLUSH_REVERSAL_*` (`N=16` thin):** Base **`-$37.8`** (`SHORT +$172.3, N=8`; `LONG -$247.9, N=8`); Trail `-$30.6` / Runner `-$58.5`.
- **`MAJOR_PIVOT_DEFENDED_BREAK_*` (`N=16` Base / `N=17` Trail, thin):** Base **`+$48.3`** (`SHORT +$148.2, N=7` vs `LONG -$29.4, N=9`); Trail **`+$3.1`** / Runner **`+$5.5`** gave back EV.
- **`MINOR_DEFENDED_LEVEL_*` & `STALL_DEFENDED_LEVEL_SHORT` (`N=11` thin):** Base `-$26.3`, Trail `+$15.9` (`MINOR_LONG` `-$58.0` → `+$60.4` on `N=5` only).
- **Early Defended-Level Clue (`N=27` pooled):** Tight Wall (`N=9` thin) `+$227.1` vs Wide Wall (`N=18` thin) `-$86.7`; Align (`N=16` thin) `+$52.8` vs Counter (`N=11` thin) `-$32.9`.
- **Intraday `FLOOR_PIVOT_FADE_LONG/SHORT`:** Negative Base (`-$9.0`/`-$7.9` Real; `-$6.2`/`-$2.1` 3Y) and crushed by Swing10 trailing (`-$36.2`/`-$17.3` Real; `-$20.4`/`-$15.2` 3Y).

### E. Vacuum / Liquidity Pull Setups (`Nov 9–13, 2026` — `5 Days Only`, `Days < 10`)
*(Fails the 10-day / thirds floor; early 1-week observational read only via [gemini_vacuum_swing10_check.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_vacuum_swing10_check.mjs).)*
- **`active_setups` `VACUUM_EXP_*` (`N=68`, 30-bar / `2.5×ETR` stop baseline, 1 MNQ USD):**
  - `VACUUM_EXP_LONG` (`N=35`): Base `+$2.5 (49% WR)` → `S10Trail` **`+$35.4 (31% WR)`**; Base `TIGHT_WALL` (`< 4.40 ATR`) **`+$29.3 (57% N=21)`** vs `WIDE_WALL` **`-$37.6 (36% N=14)`**.
  - `VACUUM_EXP_SHORT` (`N=32`): Base `+$8.3 (56% WR)` → `S10Trail` **`+$33.1 (31% WR)`**; Base `Counter` `+$34.5 (N=17)` vs `Align` `-$21.3 (N=15)`.
  - Combined (`N=68`): Base `+$4.0` → `S10Trail` `+$32.6`; Tight Wall `+$17.9 (N=42)` vs Wide `-$18.6 (N=26)` *(heavily concentrated on `2026-11-12`; `2026-11-13` Longs lost `-$65.0`, `N=8`)*.
- **`vacuum_live_events` (`N=187` ROC10 events, points net of 2.5×ETR stop & cost):**
  - Overall `-6.7p (42% WR)` at 30m, `-1.7p (25% WR)` under `S10Trail`.
  - **RTH (`N=133`):** `+0.1p (47% WR)` at 30m → **`+9.9p (28% WR)`** under `S10Trail`; **RTH `Align` (`N=54`) `+10.5p (59% WR)`** (`RTH LONG Align +17.7p, 67% WR, N=36`) vs `Counter` `-7.1p (39% WR, N=79)`; **RTH `TightWall` `+6.4p (N=64)`** vs `WideWall` `-5.8p (N=69)`.
  - **GBX (`N=54`):** `-23.4p (28% WR)` at 30m (`GBX SHORT -37.3p`, `GBX LONG -8.5p`), `-30.3p` trailed.
- **`argon_vacuum_shadow` (`arm = 'FFC'`, `N=107`, raw forward points; `init_risk_pts` is `NULL` so only forward points are valid):**
  - `FFC ALL` `+0.2p` (30m) / `+2.7p` (60m): **`FFC LONG` `+13.9p` (30m) / `+22.0p` (60m, `N=54`)** vs **`FFC SHORT` `-13.7p` / `-17.0p` (`N=53`)**; `TightWall` `+5.4p (N=55)` vs `WideWall` `-5.4p (N=52)` (`FFC LONG TightWall +19.2p, N=33`).

---

## 4. Argon Verification Addendum (Strict `cv-118` + `cv-051` + `hr-007` + 95% CI & Live Gate Audit)

To ensure zero pushback during Claude's review, [gemini_argon_verification_audit.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_argon_verification_audit.mjs) re-audited the headline Swing10 rules after fixing three methodological issues in the initial Hydrogen scripts:
1. **Strict Prior-Minute Bar Lookup (`cv-118`):** Replaced `fireIdx = floor(fired_at)` (which leaked up to 59 seconds of intra-minute price action into `breakDirCode` and `nearestHighDistAtr`/`nearestLowDistAtr`) with strictly completed 1-minute bars (`featIdx <= floor(fired_at) - 1 min`).
2. **Post-Close Flood (`cv-051`) & Cluster Siblings (`hr-007` / `cv-025`):** Excluded `328` post-close flood rows (`16:00–18:00 ET` on `2026-07-09..2026-09-16`) and `3,067` non-primary cluster sibling rows (`is_cluster_primary = false`), and evaluated CIs using `server/services/rigorDiagnostics.js` (`collapseClusterSiblings()` + `dayBlockedBootstrapCI()` **95% CI**, not 90% CI).
3. **Live Roster & Gate Reality (`calibrate_live_roster.mjs` line 25):** As of `2026-11-09`, `MONITOR_ONLY_BET_CLASSES = new Set(['VALUE_FADE', 'GLOBEX_LEVEL'])` intentionally keeps all level fades and Globex VWAP fades in `SHADOW` mode so they serve as confluence inputs (`OPEN_LEVEL_SQL` in `vacuumLiveOrders.js`) without firing direct limit orders. Re-enabling any level fade for direct live execution requires an explicit exemption from `MONITOR_ONLY_BET_CLASSES`.

| Swing10 Rule (`RTH` / `GBX` Separated) | Hydrogen (`fireIdx`) | Strict Causal (`cv-118`+`cv-051`+`hr-007`) | Strict 95% CI (`rigorDiagnostics`) | `computeRigor` `clean` | Pure Real/Shadow (`Jul–Nov 2026`) | Verification Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`RTH \| OR5_MID_FADE_LONG \| TIGHT_WALL`** | `N=91`, `+$20.37` | **`N=79`, `+$19.35` (`+$1,528.50`)** | **`[+$3.19, +$35.12]`** | **`true`** | **`N=52` (`34d`), `+$23.34` (`[+$4.42, +$41.52]`)** | **CONFIRMED (Passes Full & Real 95% CI)** |
| **`RTH \| CAM_R1_FADE_SHORT \| ALIGNED`** | `N=45`, `+$16.80` | **`N=36`, `+$23.53` (`+$847.10`)** | **`[+$2.24, +$48.91]`** | **`true`** | `N=18` (`7d`), `+$18.50` (`[-$0.21, +$50.50]`) | **CONFIRMED Full 95% CI (Real `N=18` thin)** |
| **`RTH \| OPEN_DRIVE_LONG \| S10_TRAIL`** | `N=48`, `+$80.24` | **`N=46`, `+$75.25` (`+$3,461.37`)** | **`[+$8.73, +$143.89]`** | **`true`** | `N=10` (`9d`), `+$282.93` (`[+$176.01, +$390.27]`) | **CONFIRMED Full 95% CI (Real `N=10` pilot)** |
| **`RTH \| OR5_HIGH_FADE_SHORT \| TIGHT+NOT_ACTIVE`** | `N=122`, `+$14.15` | `N=110`, `+$13.61` (`+$1,497.50`) | `[-$7.17, +$32.32]` | `true` | `N=28` (`16d`), `+$33.36` (`[-$2.06, +$75.40]`) | **DOWNGRADED (95% CI straddles `$0`)** |
| **`RTH \| PD_VAH_FADE_SHORT \| TIGHT_WALL`** | `N=49`, `+$17.23` | `N=43`, `+$23.13` (`+$994.50`) | `[-$0.48, +$46.84]` | `true` | `N=14` (`10d`), `+$5.43` (`[-$40.91, +$44.93]`) | **DOWNGRADED (95% CI straddles `$0`, Real `N=14`)** |
| **`RTH \| PD_IB_MID_FADE_SHORT \| TIGHT+<1400`** | `N=53`, `+$18.26` | `N=54`, `+$10.59` (`+$572.00`) | `[-$10.27, +$30.37]` | `true` | `N=26` (`12d`), `+$22.23` (`[-$3.50, +$50.67]`) | **DOWNGRADED (`cv-118` cuts EV to `+$10.59`, 95% CI `< 0`)** |
| **`RTH \| ONL_FADE_LONG \| ALIGNED`** | `N=24`, `+$15.80` | `N=34`, `+$28.09` (`+$955.22`) | `[-$12.38, +$65.34]` | `true` | `N=13` (`8d`), `+$7.69` (`[-$53.25, +$56.00]`) | **DOWNGRADED (95% CI straddles `$0`, Real `N=13`)** |
| **`GBX \| GLOBEX_VWAP_FADE_SHORT \| ALIGNED`** | `N=73`, `+$20.99` | `N=69`, `+$19.69` (`+$1,358.50`) | `[-$0.59, +$38.86]` | **`false`** | `N=68` (`38d`), `+$19.11` (`[-$0.40, +$37.66]`) | **DOWNGRADED (Fails `clean` & 95% CI lo `-$0.59`)** |

