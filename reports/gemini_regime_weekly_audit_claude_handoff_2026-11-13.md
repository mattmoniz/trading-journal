# Claude Handoff — Full Zero-Leak 3+ Year Audit Across All Setups, Regimes & Swing10 (2026-11-13)

**Status:** Complete, zero-leak empirical audit across **all 395 `(setup_type, session)` pairs** (`RTH` and `Globex`) and **all `VACUUM_EXP` variants**, tested **Without Swing10** and **With Swing10**, gated strictly by causal rolling percentiles and evaluated under chronological **Thirds Rigor** over **3+ years** and **Real-Only (`ACTIVE+SHADOW`, Jul–Nov 2026)**.

**Full CSV Dataset (1,520 evaluated buckets, `N >= 20`):** [gemini_all_setups_regime_audit_2026-11-13.csv](file:///home/mmoniz/trading-journal/reports/gemini_all_setups_regime_audit_2026-11-13.csv)  
**Timeless Testing Principles:** [gemini_audit_methodology_note.md](file:///home/mmoniz/trading-journal/reports/gemini_audit_methodology_note.md)  
**Prior Swing10 Reconstruction Reference:** [gemini_swing10_claude_handoff_2026-11-13.md](file:///home/mmoniz/trading-journal/reports/gemini_swing10_claude_handoff_2026-11-13.md)

---

## 1. Executive Summary (Plain English)

1. **Both Regime Gating AND Swing10 independently produce `6/6` winners (passing all 3 yearly thirds AND all 3 recent Real-Only thirds), and they excel on different setups:**
   - **Without Swing10 (Causal Regime Gates / Base)** produces the thickest, cleanest **`6/6` edges** overall — led by **`RTH | GLOBEX_VWAP_FADE_LONG`** (`BASE`: `N=231`, `minN=22`, `+$14.69`, `p=0.992`, `R:3/3` `+$17.93`; **`STRICT_NOT_ACTIVE`**: `N=149`, `+$22.01`, `p=0.999`, `Top5=17.5%`, `R:3/3` `+$14.53`; **`ON<=50(0930+)`**: `N=94`, `+$23.28`, `p=0.993`, `R:3/3` `+$35.61`), **`RTH | OR5_MID_FADE_LONG | WIDE_IB30(1000+)`** (`N=47`, `+$31.97`, `p=1.000`, `Top5=13.0%`, `R:3/3` `+$29.92`), **`RTH | CAM_R2_FADE_SHORT | BASE`** (`N=126`, `+$14.75`, `p=0.966`, `Top5=29.9%`), **`RTH | WEEKLY_OPEN_FADE_SHORT | ON<=50(0930+)`** (`N=39`, `+$27.18`, `p=0.953`, `Top5=11.3%`), **`RTH | VALUE_AREA_RESPONSIVE_SHORT | STRICT_NOT_ACTIVE`** (`N=66`, `+$31.31`, `p=0.986`), and in Globex **`GBX | VACUUM_EXP 2000V | PrevDay<=67% + US Pre (>=06:00)`** (`N=128`, `+11.51 pts`, `p=0.988`, `3.7Y 3/3` and `PrevDay<=67%` `R:3/3` `+24.93 pts`).
   - **With Swing10 (Trailing-Percentile `TIGHT_WALL` & `ALIGNED`)** adds **`6/6` edges** on structural fades where wall proximity matters: **`OR5_MID_FADE_LONG | TIGHT_WALL`** (`N=91`, `+$20.37`, `p=0.995`, `R:3/3` `+$21.27`), **`CAM_R1_FADE_SHORT | ALIGNED`** (`N=45`, `+$16.80`, `p=0.964`), **`PD_VAH_FADE_SHORT | TIGHT_WALL`** (`N=49`, `+$17.23`, `p=0.935`), **`OR5_HIGH_FADE_SHORT | TIGHT+NOT_ACTIVE`** (`N=122`, `+$14.15`, `p=0.934`, `R:3/3` `+$22.31`), **`PD_IB_MID_FADE_SHORT | TIGHT_WALL`** (`N=56`, `+$13.64`, `p=0.910`), **`VALUE_AREA_RESPONSIVE_SHORT | TIGHT_WALL`** (`N=35`, `+$21.01`, `p=0.929`), plus the combined **`OR5_HIGH_FADE_SHORT + OR5_MID_FADE_LONG | TIGHT+NOT_ACTIVE`** cluster (`N=166`, `+$16.1`, `p=0.98`, `R:3/3`).
2. **Critical Corrections From Zero-Leak Verification:**
   - **Sub-day `OR15` leak removed:** `219/687` (`31.9%`) of `OR5` trades fire during `09:35–09:44` BEFORE `09:45` when `OR15` finishes. Previously using `OR15` for the entire session leaked future information (`OR5` active-day EV dropped from `+$45.9` to `+$9.6` once fixed). Only **`09:30–09:34` -> ON only**, **`09:35–09:44` -> ON+OR5**, **`>=09:45` -> ON+OR15**, **`>=10:00` -> IB30** is strictly causal.
   - **Split setup directions, never bundle:** Under zero-leak gating, **`OR5_MID_FADE_LONG`** is `6/6` (`+$7.90` `BASE`, `+$31.97` `WIDE_IB30`, `+$20.37` `TIGHT_WALL`), whereas **`OR5_MID_FADE_SHORT`** fails live (`-$5.2`, `R:1/3`).
   - **Do NOT deploy `VWAP_MAGNET` trailing stops:** `24` of the `118` `3Y 3/3` rows in the CSV are `VWAP_MAGNET_*` / `GLOBEX_VWAP_MAGNET_*` with `S10_TRAIL` / `T1_RUNNER` showing `+$161 to +$494` in `BACKFILL` but collapsing to `R:0/3..2/3` (`$-65 to $+12.7`) in live `ACTIVE+SHADOW`. Zero-bar fill/path modeling on `BACKFILL` creates fake trailing runners on those setups.
   - **Honest `minN < 20` per-third caveat:** In `BACKFILL` Years 1–2 (`2023-11-16..2025-11-15`), overall signal density was lower, so very few filtered rows achieve `minN >= 20` inside **every single 1-year third**. The **only** rows with `y_pass == 3` AND `y_min_n >= 20` AND reasonable tail/live confirmation are **`RTH | GLOBEX_VWAP_FADE_LONG | BASE`** (`minN=22`, `R_minN=17`, `R:3/3`, `Top5=26.5%`), **`RTH | IB_HIGH_FADE_SHORT | BASE`** (`minN=31`, `R_minN=20`, `R:3/3`, note `Top5=91.0%`), **`RTH | OR5_HIGH_FADE_SHORT | TIGHT_WALL`** (`minN=24`, `R:2/3`), **`RTH | ONH_FADE_SHORT | STRICT_NOT_ACTIVE`** (`minN=22`, `R:2/3`), plus **`GBX | VACUUM_EXP 2000V`** (`minN=36..45` in 60d/180d windows). All narrower conditional gates with `minN < 20` must be tracked as **conditional candidates** rather than full `minN >= 20` standalone proofs.

---

## 2. Exact Data Scope, Hygiene & Causal Definitions

### 2.1 Data Windows & Clean Basis Filter
- **Bar History:** `1,097,310` non-roll 1m NQ bars (`2023-11-16..2026-11-13`, quarterly NQ roll weeks excluded).
- **Main DB Setups (`trade_signals`):**
  - `3Y Full Sample`: `2023-11-16 .. 2026-11-13` (Y1/Y2/Y3 = `[2023-11-16, 2024-11-15)`, `[2024-11-15, 2025-11-15)`, `[2025-11-15, 2026-11-14)`).
  - `Real-Only Sample`: `origin_status IN ('ACTIVE', 'SHADOW')` (`2026-07-09 .. 2026-11-13`), split into chronological thirds at `rc1 = 2026-08-21`, `rc2 = 2026-10-06`.
  - **Hygiene (`CLEAN_BASIS_FILTER`):** `MTM_CLAUSE_V2` (`COALESCE(audit_status,'') != 'INVALID_BASIS'`) + `ib_window_stale_basis IS NOT TRUE`, `stale_entry_price_basis IS NOT TRUE`, `late_fill_past_expiry_basis IS NOT TRUE`, `bad_bars_basis IS NOT TRUE`, `stale_levels_basis IS NOT TRUE`, `resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')`, non-null finite `actual_pnl`, `stop_level`, `t1_level`.
  - **Unit:** Main DB audit reports `EV` in **1-MNQ USD** (`actual_pnl`, `$2/pt` minus commissions/slippage already recorded in DB); `VACUUM_EXP` standalone study reports `EV` in **NQ points** (gross, `1 MNQ = $2/pt`, NQ `= $20/pt`).
- **`VACUUM_EXP` Study (`scratch/gemini_vacuum_exp_regime_gates.mjs`):**
  - Full bar replay over `2023-10-20 .. 2026-11-12` (**3.7+ years**) + cross-check on live `ACTIVE+SHADOW` (`Jul 9 – Nov 12, 2026`).

### 2.2 Causal Regime Gates (Zero Static Thresholds, Zero Lookahead)
All percentile ranks are computed strictly over **trailing prior sessions before the current session**, never full-sample or post-hoc thresholds:
- **RTH Causal Early Classifiers (minute-stamped):**
  - `hhmm < '09:35'`: Only `onPct` (`ON_range`, trailing 60 RTH days) is known. `ON<=50(0930+)` requires `onPct <= 0.50`.
  - `'09:35' <= hhmm < '09:45'`: `causalActiveAtFire` iff `onPct > 0.50 && or5Pct > 0.50`.
  - `hhmm >= '09:45'`: `causalActiveAtFire` iff `onPct > 0.50 && or15Pct > 0.50` (`BAL_945(ON&OR15<=50)` = `hhmm >= '09:45' && onPct <= 0.50 && or15Pct <= 0.50`).
  - `STRICT_NOT_ACTIVE` = `!causalActiveAtFire`.
  - `WIDE_IB30(1000+)` = `hhmm >= '10:00' && ib30Pct > 0.667` (strictly post-`10:00` IB completion).
- **Globex Causal Gates (`>= 18:00` ET):**
  - `PREV<=67%`: trailing 60d percentile of the just-completed **09:30–16:00 RTH range** `<= 0.667`.
  - `ADR<=50%` / `ADR<=33%`: trailing 60d percentile of prior completed daily ATR/ADR `<= 0.50` / `<= 0.33`.
  - `USPRE` (`>= 06:00` ET) & `NOT_LON` (skip `03:00–05:59` ET).
  - `LOW_CHOP(FLIPS<=1)`: `vwap_flips <= 1` at fire time.
- **Swing10 (`Length=10`, `Equal=No`, `Extend=Yes`, no bar-close future peek):**
  - Swings only become active after the **10th confirming bar closes** (`>= p.idx + 10`).
  - `TIGHT_WALL` / `WIDE_WALL`: opposing Swing10 wall distance normalized by `ATR(14)` falls below / above the **trailing 500-fire median (50%ile)**.
  - `ALIGNED`: entry direction agrees with causal Swing10 broken-pivot bias (bullish/bearish).
  - `T1_RUNNER` & `S10_TRAIL`: 1-MNQ bar-by-bar trailing exit simulations vs DB `BASE` exit (requires `live ACTIVE+SHADOW` agreement before trusting).

---

## 3. Tier 1 Winners (`6/6`: Pass 3Y `3/3` AND Real-Only `3/3`)

*Legend: `N(d)` = trades (unique trading days); `minN` = minimum N among `[Y1, Y2, Y3]`; `R_minN` = minimum N among Real thirds `[R1, R2, R3]`; `p` = block/trade bootstrap `P(EV > 0)`; `Top5` = % of total net PnL coming from top 5% trades (lower is healthier; `>80%` is tail-concentrated).*

### A. WITHOUT Swing10 (Regime Gates / Base Only)

| Session | Setup | Condition | 3Y `N (d)` | 3Y `EV` | `CI90` | `boot_p` | `Top5%` | `minN` | `Y1 / Y2 / Y3` EV | Real `N (d)` | Real `EV` | `R_minN` | Real `R1 / R2 / R3` EV |
|---|---|---|---|---:|---|---:|---:|---:|---|---:|---:|---:|---|
| **GBX** | **`VACUUM_EXP 2000V`** *(3.7Y, pts)* | **`PrevDay<=67% + US Pre (>=06:00)`** | 128 (128d) | **+11.51p** | `[+3.31, +20.07]` | **0.988** | 65% | 36 *(60d)* | `+12.6 / +9.4 / +2.6` *(60d thirds)* | 84 *(all Prev<=67%)* | **+24.93p** | *passes 3/3* | `3/3` Jul–Nov 2026 |
| **RTH** | **`OR5_MID_FADE_LONG`** | **`WIDE_IB30(1000+)`** | 47 (33d) | **$+31.97** | `[+17.43, +47.57]` | **1.000** | **13.0%** | 3 | `+28.8 / +59.5 / +30.3` | 24 (10d) | **$+29.92** | 2 | `+62.0 / +20.6 / +30.0` |
| **RTH** | **`GLOBEX_VWAP_FADE_LONG`** | **`STRICT_NOT_ACTIVE`** | 149 (111d) | **$+22.01** | `[+10.78, +33.49]` | **0.999** | **17.5%** | 13 | `+55.3 / +54.4 / +14.1` | 61 (23d) | **$+14.53** | 17 | `+12.8 / +7.0 / +22.7` |
| **RTH** | **`GLOBEX_VWAP_FADE_LONG`** | **`ON<=50(0930+)`** | 94 (72d) | **$+23.28** | `[+9.42, +38.71]` | **0.993** | **15.3%** | 9 | `+46.4 / +45.7 / +17.1` | 35 (13d) | **$+35.61** | 9 | `+25.3 / +40.8 / +42.3` |
| **RTH** | **`GLOBEX_VWAP_FADE_LONG`** | **`BASE` (Ungated)** | 231 (175d) | **$+14.69** | `[+4.14, +25.02]` | **0.992** | **26.5%** | **22** | `+10.7 / +17.2 / +15.2` | 90 (34d) | **$+17.93** | 17 | `+12.8 / +15.8 / +23.0` |
| **RTH** | **`VALUE_AREA_RESPONSIVE_SHORT`** | **`STRICT_NOT_ACTIVE`** | 66 (56d) | **$+31.31** | `[+6.64, +58.17]` | **0.986** | 74.1% | 8 | `+18.3 / +23.0 / +34.7` | 17 (7d) | **$+38.56** | 4 | `+75.0 / +28.8 / +25.0` |
| **RTH** | **`GLOBEX_VWAP_FADE_LONG`** | **`BAL_945(ON&OR15<=50)`** | 49 (41d) | **$+29.37** | `[+8.48, +48.20]` | **0.984** | **12.2%** | 4 | `+75.7 / +9.0 / +24.3` | 14 (6d) | **$+36.71** | 1 | `+30.0 / +48.0 / +37.6` |
| **RTH** | **`CAM_R2_FADE_SHORT`** | **`BASE` (Ungated)** | 126 (106d) | **$+14.75** | `[+1.55, +27.73]` | **0.966** | **29.9%** | 17 | `+10.6 / +36.2 / +11.6` | 40 (20d) | **$+7.60** | 3 | `+27.3 / +4.3 / +7.2` |
| **RTH** | **`VALUE_AREA_RESPONSIVE_SHORT`** | **`BASE` (Ungated)** | 75 (65d) | **$+24.18** | `[+2.13, +50.46]` | **0.959** | 84.4% | 8 | `+0.3 / +23.0 / +29.0` | 19 (9d) | **$+34.39** | 4 | `+75.0 / +22.9 / +25.0` |
| **RTH** | **`WEEKLY_OPEN_FADE_SHORT`** | **`ON<=50(0930+)`** | 39 (29d) | **$+27.18** | `[+0.54, +56.66]` | **0.953** | **11.3%** | 5 | `+29.1 / +11.7 / +29.5` | 17 (7d) | **$+17.59** | 4 | `+35.6 / +30.6 / +3.8` |
| **RTH** | **`OR5_MID_FADE_LONG`** | **`BASE` (Ungated)** | 174 (117d) | **$+7.90** | `[-1.26, +17.23]` | **0.925** | 70.7% | 15 | `+23.0 / +12.7 / +5.7` | 108 (51d) | **$+10.48** | 16 | `+9.0 / +17.5 / +4.3` |
| **RTH** | **`IB_HIGH_FADE_SHORT`** | **`BASE` (Ungated)** | 304 (218d) | **$+5.31** | `[-2.38, +12.31]` | 0.870 | 91.0% | **31** | `+6.1 / +15.9 / +3.8` | 133 (47d) | **$+10.39** | **20** | `+27.7 / +12.1 / +2.4` |

> **Important Note on `N>=20`:** Only `GLOBEX_VWAP_FADE_LONG BASE` (`minN=22`, `R_minN=17`, `p=0.992`) and `IB_HIGH_FADE_SHORT BASE` (`minN=31`, `R_minN=20`, `p=0.870`, tail-heavy `Top5=91.0%`) pass `minN >= 20` across all 3 yearly thirds. All narrower conditional gates have `minN = 3..17` in Years 1–2 due to sparse backfill fires and should be weighted accordingly.

### B. WITH Swing10 (Non-MAGNET `6/6` Winners)

| Session | Setup | Condition | 3Y `N (d)` | 3Y `EV` | `CI90` | `boot_p` | `Top5%` | `minN` | `Y1 / Y2 / Y3` EV | Real `N (d)` | Real `EV` | `R_minN` | Real `R1 / R2 / R3` EV |
|---|---|---|---|---:|---|---:|---:|---:|---|---:|---:|---:|---|
| **RTH** | **`OR5_MID_FADE_LONG`** | **`TIGHT_WALL`** | 91 (65d) | **$+20.37** | `[+7.64, +33.80]` | **0.995** | **27.7%** | 2 | `+59.5 / +59.5 / +17.1` | 69 (43d) | **$+21.27** | 13 | `+28.3 / +39.7 / +1.0` |
| **RTH** | **`CAM_R1_FADE_SHORT`** | **`ALIGNED`** | 45 (29d) | **$+16.80** | `[+1.15, +39.12]` | **0.964** | **29.2%** | 3 | `+1.9 / +73.3 / +13.9` | 29 (13d) | **$+9.69** | 2 | `+79.0 / +19.0 / +0.4` |
| **RTH** | **`OR5_MID_FADE_LONG`** | **`TIGHT+NOT_ACTIVE`** | 66 (44d) | **$+15.45** | `[-0.30, +30.21]` | **0.941** | 38.8% | 1 | `+59.5 / +59.5 / +12.6` | 51 (29d) | **$+16.97** | 11 | `+21.5 / +28.3 / +5.5` |
| **RTH** | **`PD_VAH_FADE_SHORT`** | **`TIGHT_WALL`** | 49 (40d) | **$+17.23** | `[-0.74, +34.43]` | **0.935** | **27.9%** | 6 | `+6.5 / +8.3 / +21.1` | 23 (14d) | **$+10.67** | 2 | `+3.0 / +11.3 / +11.7` |
| **RTH** | **`OR5_HIGH_FADE_SHORT`** | **`TIGHT+NOT_ACTIVE`** | 122 (103d) | **$+14.15** | `[-1.87, +29.08]` | **0.934** | 59.5% | 15 | `+19.1 / +23.7 / +10.8` | 42 (23d) | **$+22.31** | 7 | `+64.4 / +1.7 / +23.0` |
| **RTH** | **`VALUE_AREA_RESPONSIVE_SHORT`** | **`TIGHT_WALL`** | 35 (31d) | **$+21.01** | `[-2.21, +46.00]` | **0.929** | 44.5% | 3 | `+17.5 / +117.0 / +11.2` | 9 (5d) | **$+35.94** | 2 | `+72.0 / +16.1 / +38.3` |
| **RTH** | **`PD_IB_MID_FADE_SHORT`** | **`TIGHT_WALL`** | 56 (40d) | **$+13.64** | `[-4.24, +29.99]` | **0.910** | 31.3% | 7 | `+14.4 / +8.3 / +14.4` | 32 (16d) | **$+20.53** | 1 | `+121.0 / +25.2 / +7.7` |
| **RTH** | **`ONL_FADE_LONG`** | **`ALIGNED`** | 24 (18d) | **$+15.80** | `[-19.27, +49.82]` | 0.779 | 31.1% | 2 | `+75.1 / +8.5 / +3.4` | 14 (8d) | **$+5.00** | 3 | `+1.7 / +10.0 / +6.0` |
| **RTH** | **Combo: `OR5_HIGH_SHORT + OR5_MID_LONG`** | **`TIGHT+NOT_ACTIVE`** | 166 (118d) | **$+16.1** | `[+2.6, +28.1]` | **0.98** | 48% | 16 | `+23.2 / +25.9 / +13.1` | 71 | **+$24.9** | 16 | `+49.8(16) / +25.2(25) / +10.0(30)` |

---

## 4. Tier 2 Winners (`3Y 3/3`, `boot_p >= 0.90`, `Top5 < 100%`, `R:0-2/3`)

These passed all 3 yearly thirds with high bootstrap confidence, **without** passing all 3 Real-Only thirds (`R:2/3` = slipped in one recent 6-week slice; `R:1/3` or `R:0/3` = warning sign in recent live trading):

### A. Tier 2 WITHOUT Swing10
- **Live-Supporting (`R:2/3`):**
  - `RTH | PD_OR_MID_FADE_SHORT | WIDE_IB30(1000+)` — `N=20(11d) EV=$+56.8 p=1.00 Top5=8% minN=1 | R:2/3[N=13,EV=$+58.4]`
  - `RTH | CAM_R2_FADE_SHORT | WIDE_IB30(1000+)` — `N=20(16d) EV=$+55.7 p=1.00 Top5=7% minN=3 | R:2/3[N=8,EV=$+28.2]`
  - `RTH | CAM_S3_FADE_LONG | BAL_945(ON&OR15<=50)` — `N=22(21d) EV=$+42.2 p=0.99 Top5=9% minN=2 | R:2/3[N=5,EV=$+6.0]`
  - `RTH | WEEKLY_OPEN_FADE_SHORT | BAL_945(ON&OR15<=50)` — `N=22(15d) EV=$+35.4 p=0.97 Top5=15% minN=2 | R:2/3[N=12,EV=$+10.3]`
  - `RTH | PW_VAL_FADE_LONG | ON<=50(0930+)` — `N=28(17d) EV=$+37.7 p=0.95 Top5=13% minN=1 | R:2/3[N=15,EV=$+12.0]`
  - `RTH | ONH_FADE_SHORT | ON<=50(0930+)` — `N=106(84d) EV=$+16.6 p=0.94 Top5=33% minN=15 | R:2/3[N=33,EV=$+11.4]`
  - `RTH | PD_HIGH_FADE_SHORT | BAL_945(ON&OR15<=50)` — `N=28(25d) EV=$+27.7 p=0.93 Top5=11% minN=2 | R:2/3[N=7,EV=$+33.7]`
  - `RTH | OPEN_DRIVE_LONG | ON<=50(0930+)` — `N=24(21d) EV=$+36.7 p=0.92 Top5=26% minN=3 | R:2/3[N=6,EV=$+105.1]`
  - `RTH | OR5_MID_FADE_SHORT | BAL_945(ON&OR15<=50)` — `N=52(43d) EV=$+11.6 p=0.91 Top5=26% minN=3 | R:2/3[N=16,EV=$+20.0]`
  - `RTH | CAM_S1_FADE_LONG | WIDE_IB30(1000+)` — `N=23(12d) EV=$+20.0 p=0.90 Top5=26% minN=1 | R:2/3[N=16,EV=$+22.9]`
  - *(Standalone 3.7Y)* `GBX | VACUUM_EXP 2000V | ADR20<=33%` — `N=167(167d) EV=+13.76p p=0.983 Top5=89% minN=45 | 3.7Y 3/3`
- **Live-Weakening (`R:0/3` or `R:1/3` — watch / hold):**
  - `RTH | FLOOR_S3_FADE_LONG | BASE` — `N=58(42d) EV=$+31.2 p=0.98 Top5=17% minN=5 | R:1/3[N=25,EV=$-1.1]`
  - `GBX | GLOBEX_VWAP_MAGNET_SHORT | PREV<=67%` — `N=259(35d) EV=$+5.4 p=0.95 Top5=47% minN=1 | R:1/3[N=21,EV=$-9.9]`
  - `RTH | DAILY_OPEN_FADE_LONG | STRICT_NOT_ACTIVE` — `N=94(93d) EV=$+24.9 p=0.94 Top5=22% minN=17 | R:0/3[N=0]` *(setup not firing live now)*
  - `RTH | DAILY_OPEN_FADE_LONG | ON<=50(0930+)` — `N=58(58d) EV=$+25.7 p=0.92 Top5=17% minN=11 | R:0/3[N=0]` *(setup not firing live now)*

### B. Tier 2 WITH Swing10 (Non-MAGNET)
- **Live-Supporting (`R:2/3`):**
  - `RTH | WPP_FADE_LONG | T1_RUNNER` — `N=76(57d) EV=$+35.1 p=0.98 Top5=65% minN=7 | R:2/3[N=35,EV=$+32.3]`
  - `RTH | WPP_FADE_LONG | S10_TRAIL` — `N=74(57d) EV=$+41.1 p=0.97 Top5=61% minN=7 | R:2/3[N=33,EV=$+37.4]`
  - `RTH | GLOBEX_VWAP_FADE_LONG | S10_TRAIL` — `N=211(175d) EV=$+29.4 p=0.96 Top5=97% minN=22 | R:2/3[N=70,EV=$+38.9]`
  - `RTH | GLOBEX_VWAP_FADE_LONG | TIGHT+NOT_ACTIVE` — `N=95(76d) EV=$+16.6 p=0.96 Top5=20% minN=6 | R:2/3[N=38,EV=$+16.7]`
  - `RTH | VALUE_AREA_RESPONSIVE_SHORT | TIGHT+NOT_ACTIVE` — `N=33(29d) EV=$+21.8 p=0.92 Top5=46% minN=3 | R:2/3[N=8,EV=$+31.2]`
  - `RTH | OR5_HIGH_FADE_SHORT | TIGHT_WALL` — `N=183(152d) EV=$+10.1 p=0.91 Top5=89% minN=24 | R:2/3[N=69,EV=$+16.7]` *(passes `minN>=20` in 3Y)*
- **Live-Weakening (`R:0/3` or `R:1/3` — do NOT promote):**
  - `RTH | FLOOR_R2_FADE_SHORT | TIGHT_WALL` — `N=24(23d) EV=$+38.2 p=1.00 | R:1/3[N=11,EV=$-7.6]`
  - `RTH | OR5_LOW_FADE_LONG | T1_RUNNER+WIDE_WALL` — `N=142(125d) EV=$+39.6 p=1.00 | R:0/3[N=39,EV=$-27.4]`
  - `RTH | VALUE_AREA_RESPONSIVE_LONG | T1_RUNNER+WIDE_WALL` — `N=37(30d) EV=$+56.0 p=0.98 | R:1/3[N=15,EV=$-4.8]`
  - `RTH | FLOOR_S3_FADE_LONG | T1_RUNNER` — `N=55(42d) EV=$+47.0 p=0.95 | R:1/3[N=22,EV=$-28.4]`
  - `RTH | MONTHLY_OPEN_FADE_LONG | T1_RUNNER` — `N=42(36d) EV=$+36.1 p=0.91 Top5=60% | R:1/3[N=13,EV=$+11.1]`

*(Note: 10 additional `Y:3/3` rows with `Top5 >= 100%` — e.g., `OR5_MID_FADE_LONG T1_RUNNER` `Top5=107%`, `OR5_LOW_FADE_LONG T1_RUNNER/S10_TRAIL` `Top5=103-106%`, `IB_HIGH_FADE_SHORT T1_RUNNER` `Top5=526%` — are excluded from Tier 2 because profits come purely from rare outliers.)*

---

## 5. Real-Only (`Jul–Nov 2026`) Globex Setups (No 3Y Backfill Yet)

Many Globex setups were only enabled live/shadow starting July 2026 (`Y:1/3`). These passed `R:3/3` in `ACTIVE+SHADOW`:

| Session | Setup | Condition | Real `N (d)` | Real `EV` | Real `CI90_lo` | Real `boot_p` | `R_minN` | Real `R1 / R2 / R3` EV |
|---|---|---|---:|---:|---:|---:|---:|---|
| **GBX** | **`GLOBEX_VWAP_FADE_SHORT`** | **`ALIGNED` (Swing10)** | **72 (42d)** | **$+20.47** | **$+5.49** | **0.989** | 8 | `+17.0 / +13.4 / +27.1` |
| **GBX** | **`GLOBEX_VWAP_FADE_SHORT`** | **`ADR<=50%`** | **137 (41d)** | **$+9.78** | `$-1.34` | **0.921** | 9 | `+25.6 / +0.8 / +34.5` |
| **GBX** | `PD_VAH_FADE_SHORT` | `TIGHT_WALL` | 48 (23d) | $+10.27 | $-3.55 | 0.888 | 2 | `+81.5 / +8.1 / +5.2` |
| **GBX** | `PD_VAH_FADE_SHORT` | `ALIGNED` | 51 (23d) | $+8.58 | $-6.65 | 0.837 | 3 | `+10.3 / +5.8 / +12.9` |
| **GBX** | `PM_POC_FADE_SHORT_OVERNIGHT` | `S10_TRAIL` | 28 (15d) | $+11.11 | $-14.71 | 0.749 | 1 | `+8.3 / +20.0 / +0.3` |

**Actionable note:** **`GBX | GLOBEX_VWAP_FADE_SHORT | ALIGNED`** (`p=0.989`, `CI_lo=+$5.49`) is the strongest pure-Globex setup in `ACTIVE+SHADOW`, right alongside **`GBX | VACUUM_EXP 2000V | PrevDay<=67% + US Pre (>=06:00)`** (`3.7Y 3/3` + `R:3/3`). Notice how Swing10 flips the RTH/GBX bias cleanly: **`RTH | GLOBEX_VWAP_FADE_LONG`** is `6/6` over 3Y, whereas **`GBX | GLOBEX_VWAP_FADE_SHORT | ALIGNED`** is `R:3/3` in Globex.

---

## 6. Warning: The `VWAP_MAGNET` Backfill Artifact Trap

`24` of the `118` rows with `y_pass == 3` in the CSV are `VWAP_MAGNET_*` or `GLOBEX_VWAP_MAGNET_*` with `S10_TRAIL` or `T1_RUNNER` (`3Y EV = $+160.9 to $+494.3`, `p=1.00`). **Every single one fails `R:3/3` in `ACTIVE+SHADOW`** (e.g., `GBX | GLOBEX_VWAP_MAGNET_LONG | S10_TRAIL`: `3Y EV = $+385.6` vs `Real R:0/3 [N=63, EV=$-16.1]`; `GBX | VWAP_MAGNET_LONG | S10_TRAIL`: `3Y EV = $+494.3` vs `Real R:0/3 [N=7, EV=$-65.3]`).
- **Rule for Claude:** Never deploy a `BACKFILL`-driven exit simulation unless `ACTIVE+SHADOW` (`R`) confirms the same direction (`R >= 2/3`, positive live EV).

---

## 7. Nov 12–13, 2026 Replay Impact Check (`scratch/gemini_today_nov13_replay.mjs`)

- Yesterday's (`2026-11-12`) RTH session spanned **`607.8` pts** (**`90th percentile`**, well above the `67%ile` causal cutoff).
- Therefore, at `18:00` ET on `2026-11-12`, the causal `PrevDay<=67%` gate **armed OFF** for overnight Globex `VACUUM_EXP`.
- Replay of `2026-11-12 18:00 .. 2026-11-13 13:05`:
  - `ACTIVE` actual P&L: **`-$397.42`** (`N=18`, `4W/14L`).
  - Applying `GBX PrevDay<=67%` (skips 4 overnight `VACUUM_EXP`: **`+$195.76`** saved) + keeping `RTH VACUUM_EXP` OFF (skips 10 morning `VACUUM_EXP`: **`+$95.66`** saved) removes **`-$291.42`** of `ACTIVE` drawdown (`-$397.42` -> **`-$106.00`**, `4` non-`VACUUM_EXP` trades remaining).
  - `SHADOW` actual P&L (`-$879.04`, `N=131`) had zero `VACUUM_EXP` trades and stays unchanged.

---

## 8. Recommended Weekly Regime + Swing10 Audit Workflow

Run every **Saturday** against read-only PostgreSQL + trailing 60d/500-fire percentiles (zero static thresholds):
1. **Structural Gate Health (`6/6` + `Tier 2`):** Re-run [gemini_all_setups_corrected_audit.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_all_setups_corrected_audit.mjs) to refresh the trailing 3Y, 1Y, and 90d/Real thirds across all active & shadow setups.
2. **Shift Alerts (Promote / Hold / Demote):**
   - **Demote / Pause:** Any active Tier 1 setup whose trailing 90d third slips `< 2/3`, or whose `Top5%` exceeds `80%`, or whose live EV diverges sharply from historical `ACTIVE+SHADOW`.
   - **Promote Watch:** Real-Only winners (`GBX | GLOBEX_VWAP_FADE_SHORT | ALIGNED`) once trailing `R_minN >= 20` and multi-quarter consistency holds.
   - **Re-enable Check:** Gated setups (`OR5` active-day variants, `RTH VACUUM_EXP`) checked weekly against causal regime splits — only unlock if rolling thirds flip cleanly positive with `CI90_lo > 0`.
3. **Methodology Enforcement:** Always follow the checklist in [gemini_audit_methodology_note.md](file:///home/mmoniz/trading-journal/reports/gemini_audit_methodology_note.md) (no sub-day future windows, split directions, `minN` & `Top5%` transparent reporting, `ACTIVE+SHADOW` cross-check before trusting `BACKFILL`).

---

## 9. Week-to-Date (`Nov 9–13, 2026`) Performance & Verified Plan Upgrades

### 9.1 WTD Actual vs. Plan Replay (`active_setups`, `1 MNQ USD`, current through Fri `13:06` ET)
- **Actual `ACTIVE` (Mon–Fri, 0 excl.):** `88` trades (`43W/45L`, `48.9%` WR) -> **`+$674.44`** (`RTH: +$1,022.92` on `66` trades; `GBX: -$348.48` on `22` trades). `RTH VACUUM_EXP` (`52` trades, `+$1,141.96`) carried `ACTIVE` while `GBX VACUUM_EXP` (`18` trades, `-$484.48`) dragged it down.
- **Actual `SHADOW`:**
  - Mon Nov 9 – Fri Nov 13: `868` trades (`353W/515L`, `40.7%` WR) -> **`-$2,542.24`** (`RTH: +$923.30 [667]`; `GBX: -$3,465.54 [201]`).
  - Including Sun Nov 8 `21:23` Globex open (`id=158276 GLOBEX_FLUSH_REVERSAL_LONG -$887.00`): `869` trades -> **`-$3,429.24`** (`GBX: -$4,352.54`).
  - Biggest `SHADOW` drags: `OVERNIGHT_ORDERFLOW_LONG` (`4 trades, -$2,005.00`), `POC_ROTATION_JOIN_SHORT GBX` (`-$488.00`), `PD_IB_MID_FADE_SHORT RTH` (`-$468.00`), `PD_POC_FADE_SHORT GBX` (`-$374.30`). Top `SHADOW` earner: `GBX GLOBEX_VWAP_FADE_SHORT` (`27 trades, +$548.00`).
- **Baseline Plan Replay (`Tier 1 + GBX VWAP_SHORT ALIGNED`, deduplicated non-overlapping per setup):**
  - **All Tier 1 + `GBX VWAP_SHORT ALIGNED`:** `39` trades (`21W/18L`, `53.8%` WR) -> **`+$765.50`** (`RTH: +$253.50` on `27` trades; `GBX: +$512.00` on `12` trades).
  - **`p >= 0.91` Core (excluding `IB_HIGH_FADE_SHORT BASE` `p=0.87, Top5=91%`):** `30` trades (`19W/11L`, `63.3%` WR) -> **`+$986.00`** (`RTH: +$474.00` on `18` trades; `GBX: +$512.00` on `12` trades).
  - **Swing10 contribution this week:** `GBX GLOBEX_VWAP_FADE_SHORT | ALIGNED` turned `27` trades (`+$548.00`, `$+20.30`/trade) into `12` trades (`+$512.00`, `$+42.67`/trade); `OR5_HIGH_FADE_SHORT | TIGHT+NOT_ACTIVE` blocked all `7` ungated losers (`+$194.00` saved); `PD_IB_MID_FADE_SHORT | TIGHT_WALL` blocked `7/12` trades (`+$364.00` saved); `OR5_MID_FADE_LONG | TIGHT_WALL` caught Wednesday's `+$98.00` winner when `WIDE_IB30` was off (`36.7%`); `GBX VACUUM_EXP` `PrevDay<=67%` stayed OFF all week (`prevPct` `78.3%–98.3%`), avoiding `-$484.48`. *(Miss: `CAM_R1_FADE_SHORT | ALIGNED` skipped `7` winners `+$446.00`.)*

### 9.2 Four Verified Causal Plan Improvements (Tested Over Full `3Y + Real-Only + WTD`)
1. **Upgrade `IB_HIGH_FADE_SHORT` (`BASE -> PREV<=67% OR >=14:00 ET`):**
   - `BASE`: `N=304 (minN=31), EV=$+5.3, PF=1.16, p=0.87, Top5=91%, R:3/3 ($+10.4), WTD: 9 / -$220.50`.
   - **`(PREV<=67% OR >=14:00)`:** **`N=196 (minN=20), EV=$+13.0, PF=1.45, p=0.98, Top5=35%, Y:3/3 (+5/+13/+14) | R:3/3 [N=94, EV=$+22.1, p=1.00] | WTD: 4 / +$79.50`** (`+$300.00` WTD improvement while keeping `minN >= 20`).
   - *(Sub-components: `<14:00` ungated is `$+2.1, p=0.65, Top5=214%, -$300.0 WTD`; `>=14:00` alone is `N=47, $+22.7, PF=2.10, p=0.99, Top5=18%, R:3/3 $+25.3`; `PREV<=67%` alone is `N=173, $+12.9, PF=1.45, p=0.98, R:3/3 $+23.0`.)*
2. **Add `T1_RUNNER` (or `50% BASE / 50% T1_RUNNER`) on `OR5_MID_FADE_LONG | WIDE_IB30(1000+)`:**
   - `BASE`: `N=47, EV=$+32.0, PF=2.49, p=1.00, Top5=13%, R:3/3 [N=24, $+29.9] | WTD: 6 / +$248.00`.
   - **`T1_RUNNER`:** **`N=42, EV=$+55.3, PF=4.10, p=1.00, Top5=37%, Y:3/3 (63/152/45) | R:3/3 [N=19, $+51.0, p=0.99] | WTD: 5 / +$83.50`**.
   - **`50/50 Hybrid`:** **`N=42, EV=$+44.2, PF=3.42, p=1.00, Top5=28%, Y:3/3 (46/106/38) | R:3/3 [N=19, $+41.5, p=1.00] | WTD: 5 / +$116.80`**.
   - *Why:* Wide IB30 (`>67%ile`) signals range-expansion capacity where runners hold (`+73%` higher EV), whereas `TIGHT_WALL` lacks room and should keep `BASE` exits.
3. **Add `< 14:00` Cutoff on `PD_IB_MID_FADE_SHORT | TIGHT_WALL` & Optional `PREV<=67%` on `CAM_R2_FADE_SHORT`:**
   - Within the 17-setup comparison ([gemini_plan_improvements_v2.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_plan_improvements_v2.mjs)), `PD_IB_MID_FADE_SHORT | TIGHT_WALL + <14:00` lifted `3Y EV` from `$+11.8 (p=0.89, Top5=47%)` to **`$+15.9 (PF=1.51, p=0.94, Top5=37%, Y:3/3)`** and `Real EV` from `$+15.2` to **`$+23.6 (p=0.95, R:3/3)`** *(note: `TIGHT_WALL` trailing-500 median depends on the setup universe feeding `wallHist`, so re-verify `< 14:00` under the full 395-pair stream before hard-locking)*.
   - `CAM_R2_FADE_SHORT | PREV<=67%`: improves `BASE` (`EV=$+14.8, PF=1.44, Top5=30%, R:3/3 $+7.6`) to **`N=75 (min=10), EV=$+21.5, PF=1.71, p=0.99, Top5=17%, R:3/3 [N=20, $+21.2]`** (`0` WTD trades, skips `-$58.0` loss).
4. **Pilot Momentum Sleeve: `OPEN_DRIVE_LONG | S10_TRAIL` (`Y:2/3` Tier-2 / `Real 3/3` Candidate):**
   - `BASE`: `N=50, EV=$+12.7, p=0.75, Top5=85% | WTD: 2 / +$164.00`.
   - **`S10_TRAIL`:** **`N=48, EV=$+80.2, p=0.99, Top5=28%, Y:2/3 (Y1:+215, Y2:-32 [N=3], Y3:+90) | R:3/3 [N=12, EV=$+268.3, R1/R2/R3 = +365/+316/+232] | WTD: 2 / +$917.80`** (`11/11 +$454.4`, `11/12 +$463.4`).
   - *Caveat:* Only `3` trades in `Y2`; treat as a momentum pilot (`OPEN_DRIVE_SHORT | S10_TRAIL` fails at `-$29.4`, `R:0/3`, keep OFF).

### 9.3 Alternatives Tested That FAILED Over `3Y + Real-Only` (Do NOT Add)
- **Behind-entry Swing10 shelf (`backWall <= StopDist`):** degraded `IB_HIGH_FADE_SHORT` (`EV $5.3 -> $1.4, p=0.59`) and `OR5_MID_FADE_LONG` (`EV $7.9 -> -$4.4`).
- **Clear path before T1 (`oppWall >= T1Dist`):** reduced `IB_HIGH` (`$5.0`), hurt `OR5_MID_LONG` (`$3.5`), broke `GLOBEX_VWAP_FADE_LONG` (`Y:2/3`).
- **`S10_TRAIL` / `T1_RUNNER` on tight/standard Fades:** broke `OR5_MID_LONG | TIGHT_WALL` (`R:1/3–2/3, Top5=148–754%`), broke `GLOBEX_VWAP_LONG | STRICT_NOT_ACTIVE` (`p=0.71–0.75, Top5=192–251%` despite `+$1,223` this week), degraded `GBX GLOBEX_VWAP_SHORT | ALIGNED` (`+$20.5 -> +$11.1..+$15.6, Top5=110–168%`).
- **`ADR<=67%` on `IB_HIGH_FADE_SHORT`:** broke `Y:2/3` & `R:2/3` (`$1.8, p=0.60`), unlike `PREV<=67%`.
- **"Max 1 stop per day" on `IB_HIGH` / `PD_IB_MID`:** dropped both from `R:3/3 -> R:2/3`.

### 9.4 Upgraded WTD Comparison (`Mon Nov 9 – Fri Nov 13`, Non-Overlapping)
- **Baseline Plan (`Tier 1 + GBX VWAP_SHORT ALIGNED`):** `39` trades (`21W/18L`) -> **`+$765.50`** (`RTH: +$253.50`, `GBX: +$512.00`).
- **Upgraded Fades (`IB_HIGH` gated + `PD_IB_MID <14:00`):** `34` trades (`21W/13L`, `61.8%` WR) -> **`+$1,065.50`** (`RTH: +$553.50`, `GBX: +$512.00`).
- **Upgraded Fades + `OPEN_DRIVE_LONG S10_TRAIL` Pilot:** `36` trades (`23W/13L`, `63.9%` WR) -> **`+$1,983.31`** (`RTH: +$1,471.31`, `GBX: +$512.00`).

---

## 10. Artifacts & Scripts Index

| File | Purpose |
|---|---|
| [gemini_all_setups_regime_audit_2026-11-13.csv](file:///home/mmoniz/trading-journal/reports/gemini_all_setups_regime_audit_2026-11-13.csv) | Full `1,520`-row CSV across all `395` `(setup_type, session)` pairs (`BASE`, causal regime gates, Swing10 gates/exits) |
| [gemini_audit_methodology_note.md](file:///home/mmoniz/trading-journal/reports/gemini_audit_methodology_note.md) | Permanent research methodology & anti-leakage doctrine |
| [gemini_swing10_claude_handoff_2026-11-13.md](file:///home/mmoniz/trading-journal/reports/gemini_swing10_claude_handoff_2026-11-13.md) | Exact Swing10 pivot reconstruction rules (`Length=10, Equal=No, Extend=Yes`) |
| `scratch/gemini_all_setups_corrected_audit.mjs` | Zero-leak audit runner over all `395` pairs + Swing10 (`read-only DB`) |
| `scratch/gemini_regime_weekly_audit_no_leak.mjs` | Zero-leak deep dive on `OR5` sub-day causality + Swing10 wall/alignment combos |
| `scratch/gemini_vacuum_exp_regime_gates.mjs` | `3.7Y` (`2023-10-20..2026-11-12`) + `Jul-Nov 2026` `VACUUM_EXP` regime gate audit |
| `scratch/gemini_today_nov13_replay.mjs` | Nov 12–13 live replay verifying `+$291.42` `ACTIVE` savings under `GBX PrevDay<=67%` + `RTH VACUUM_EXP OFF` |
| `scratch/gemini_week_plan_replay.mjs` | WTD (`Nov 9–13`) replay comparing actual `ACTIVE`/`SHADOW` vs Baseline Plan (`RTH` vs `GBX`) |
| `scratch/gemini_plan_improvements_test.mjs` & `gemini_plan_improvements_v2.mjs` | Full `3Y + Real-Only + WTD` tests of `H1–H5` (accepted upgrades & rejected ideas) |
| `scratch/gemini_argon_verification_audit.mjs` & `scratch/gemini_argon_prop_verify.mjs` | **Argon Verification Audit (`cv-118`, `cv-051`, `hr-007`, `cv-015`, `cv-064`, `rigorDiagnostics` 95% CI)** |

---

## 11. Argon Verification & Live-Architecture Corrections (Mandatory Read for Claude Review)

A post-session verification audit ([gemini_argon_verification_audit.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_argon_verification_audit.mjs) and [gemini_argon_prop_verify.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_argon_prop_verify.mjs)) cross-checked all Hydrogen findings against `CLAUDE.md` (`hr-001..071`, `cv-001..118`, `co-001..025`) and the live `server/` codebase. The following corrections supersede any conflicting claims in earlier sections:

### 11.1 Live Codebase & Gate Realities Missed by Initial Hydrogen Draft
1. **`MONITOR_ONLY_BET_CLASSES` (`scripts/calibrate_live_roster.mjs` line 25):**
   - As of `2026-11-09` (user decision: *"continue to monitor these levels to trade off of them for extra confluence but lets not fire off them"*), `MONITOR_ONLY_BET_CLASSES = new Set(['VALUE_FADE', 'GLOBEX_LEVEL'])` intentionally keeps all `VALUE_FADE` and `GLOBEX_LEVEL` setups in `SHADOW` mode so `server/services/vacuumLiveOrders.js` (`OPEN_LEVEL_SQL`, `gbxRequireOpenLevel: true`, row 108) can read open SHADOW levels for confluence without firing direct limit orders.
   - Therefore, promoting any level-fade rule (`OR5_MID_FADE_LONG`, `IB_HIGH_FADE_SHORT`, `GLOBEX_VWAP_FADE_LONG`, etc.) to place live orders requires an explicit policy decision to remove or selectively exempt those rules from `MONITOR_ONLY_BET_CLASSES`.
2. **`GLOBEX_VWAP_FADE_LONG` Has Two Additional Blockers (`setupEligibility.js` line 196 & `cv-083`):**
   - `GLOBEX_VWAP_FADE_LONG` is currently on `CAPITAL_EXPOSURE_OVERRIDE` (`reason: 'STOP_NEVER_SWEPT'`) in `server/services/setupEligibility.js` line 196, which requires `getStopCalibrationConfidence()` to return `unvalidated: false` and `rigor.clustered !== true` before re-enabling.
   - Per `cv-083` (`orderSweep.js` lines 110–123), `GLOBEX_VWAP_FADE_LONG` is inserted by **two different code paths** under the same name: `detectGlobexSetup()` during Globex (`is_rth = false`, moving reference `vwap24`) and `shadowCandidates` (`globexVwapFadeRTH`, `acd.js ~3630`, `is_rth = true`, fixed snapshot, which also bypasses the 3 normal dedup gates per `cv-089`). Any promotion of `RTH | GLOBEX_VWAP_FADE_LONG` must scope strictly to `is_rth = true` after sweep calibration and dedup wiring.
3. **`AMT_TELL_ORDERS` Was Already Paused on `2026-11-10 ~11:40 ET` (`server/services/amtTellOrders.js` line 27):**
   - `AMT_TELL_ORDERS.enabled = false` (`OPEN_DECISION amt_tell_orders_paused_20261110`) has been paused since Tuesday `2026-11-10 11:40 ET`. Under `REAL_TRADE_FILTER` (`COALESCE(resolution_method, '') NOT IN ('MARK_TO_MARKET', 'RECOVERY_MTM')`, `cv-050`), there were only **5** clean `AMT_TELL` trades in Nov 9–13 (`4 AMT_TELL_SHORT = +$120.50`, `1 AMT_TELL_LONG = -$136.00`, net **`-$15.50`**), all prior to `2026-11-10 10:26 ET`. Any higher loss figure came from `MTM_CLAUSE_V2` including `MARK_TO_MARKET` generic-resolver misfires (which `amtTellOrders.js` explicitly flags as `AMT_GENERIC_RESOLUTION` alarms).
4. **`VACUUM_EXP_` Prefix Covers Two Services (`vacuumLiveOrders.js` & `turnSignalOrders.js`) + Existing Nov 12 Live Gates:**
   - In `active_setups` during Nov 9–13 (`STRICT_CLEAN_FILTER`), `VACUUM_EXP_LONG/SHORT` (`vacuumLiveOrders.js`) had `56` RTH trades (`+$1,240.56`) and `18` GBX trades (`-$484.48`), while `VACUUM_EXP_TURN_LONG` (`turnSignalOrders.js`) had `1` RTH trade (`-$86.54`).
   - On `2026-11-12` (~20:20 ET & ~21:45 ET), Claude already wired `gbxRequireOpenLevel: true` (row 108) and `gbxRequireGapWith: true` (row 111) into `vacuumLiveOrders.js` for `GBX`. Only `2` GBX trades (`-$236.50`) fired after `2026-11-12 21:45 ET`.
5. **Single-Contract Live Invariant (`cv-064` & `cv-087`):**
   - `server/services/sierraChart/orderSweep.js` line 330 hardcodes `quantity: 1` (`cv-064`: the app trades strictly `1 MNQ`), and `reconciliation.js` manages one position slot / one working stop per `setup_id` (`cv-115`). Therefore, the `50/50` 2-contract split runner on `OR5_MID_FADE_LONG | WIDE_IB30` (`halfPnl`) and `1 -> 5 MNQ` scaling cannot execute on the current 1-MNQ router without a multi-contract architecture change. For `1 MNQ` live execution, `OR5_MID_FADE_LONG | TIGHT_WALL` (`BASE` 1-contract exit) is the directly executable rule.

### 11.2 Strict `cv-118` + `cv-051` + `hr-007` + `rigorDiagnostics` (95% CI) Re-Verification of All 17 Candidate Rules
Replacing `fireIdx = floor(fired_at)` with strictly completed prior 1-minute bars (`featIdx <= floor(fired_at) - 1 min`, `cv-118`), excluding the `328` post-close flood rows (`16:00–18:00 ET` on `2026-07-09..2026-09-16`, `cv-051`), filtering `is_cluster_primary IS NOT FALSE` (`hr-007`), and applying `server/services/rigorDiagnostics.js` (`collapseClusterSiblings()` + `dayBlockedBootstrapCI()` **95% CI**, not 90% CI) separates the **True 95%-CI Survivors** from rules that straddle zero at 95% CI:

| Rule (`1 MNQ` Executable, Except Row 6) | Hydrogen (`fireIdx`, 90% CI) | Strict Causal `N` (`cv-118`+`cv-051`+`hr-007`) | Strict Causal EV (`Sum`) | Strict 95% CI (`dayBlockedBootstrapCI`) | `computeRigor` `clean` | Pure Real/Shadow (`Jul 9–Nov 13, 2026`) | Strict 95% CI Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`RTH \| GLOBEX_VWAP_FADE_LONG \| BASE`** | `N=233`, `+$14.67` | **228** | **`+$14.37` (`+$3,276.00`)** | **`[+$1.89, +$27.14]`** | **`true`** | **`N=87` (`34d`), `+$17.20` (`[+$2.28, +$32.72]`)** | **PASS (Full + Real 95% CI)** |
| **`RTH \| GLOBEX_VWAP_FADE_LONG \| STRICT_NOT_ACTIVE`** | `N=151`, `+$21.88` | **148** | **`+$21.08` (`+$3,119.50`)** | **`[+$7.35, +$35.42]`** | **`true`** | `N=60` (`23d`), `+$12.11` (`[-$6.53, +$30.22]`) | **PASS Full 95% CI** |
| **`RTH \| GLOBEX_VWAP_FADE_LONG \| ON<=50`** | `N=96`, `+$23.05` | **94** | **`+$22.20` (`+$2,086.50`)** | **`[+$3.24, +$39.75]`** | **`true`** | **`N=35` (`14d`), `+$32.70` (`[+$12.44, +$53.09]`)** | **PASS (Full + Real 95% CI)** |
| **`RTH \| OR5_MID_FADE_LONG \| TIGHT_WALL`** | `N=91`, `+$20.37` | **79** | **`+$19.35` (`+$1,528.50`)** | **`[+$3.19, +$35.12]`** | **`true`** | **`N=52` (`34d`), `+$23.34` (`[+$4.42, +$41.52]`)** | **PASS (Full + Real 95% CI)** |
| **`RTH \| IB_HIGH_FADE_SHORT \| PREV<=67_OR_1400+`** | `N=196`, `+$13.02` | **195** | **`+$13.39` (`+$2,611.86`)** | **`[+$1.91, +$23.51]`** | **`true`** | **`N=93` (`38d`), `+$23.02` (`[+$6.67, +$36.58]`)** | **PASS (Full + Real 95% CI)** |
| **`RTH \| IB_HIGH_FADE_SHORT \| PREV<=67%` *(100% Dynamic)*** | — | **174** | **`+$12.50` (`+$2,175.72`)** | **`[+$1.62, +$23.22]`** | **`true`** | **`N=76` (`30d`), `+$21.93` (`[+$5.64, +$37.43]`)** | **PASS (Zero Static Clock)** |
| **`RTH \| IB_HIGH_FADE_SHORT \| PREV<=67%_OR_TIGHT` *(100% Dynamic)*** | — | **202** | **`+$11.05` (`+$2,232.38`)** | **`[+$0.51, +$21.49]`** | **`true`** | **`N=90` (`38d`), `+$22.07` (`[+$4.66, +$37.24]`)** | **PASS (Zero Static Clock)** |
| **`RTH \| VALUE_AREA_RESP_SHORT \| STRICT_OR_TIGHT`** | `N=68`, `+$30.64` | **68** | **`+$29.01` (`+$1,972.50`)** | **`[+$2.92, +$60.69]`** | **`true`** | `N=17` (`8d`), `+$37.97` (`[+$7.28, +$62.97]`) | **PASS Full 95% CI (Real `N=17` thin)** |
| **`RTH \| CAM_R1_FADE_SHORT \| ALIGNED`** | `N=45`, `+$16.80` | **36** | **`+$23.53` (`+$847.10`)** | **`[+$2.24, +$48.91]`** | **`true`** | `N=18` (`7d`), `+$18.50` (`[-$0.21, +$50.50]`) | **PASS Full 95% CI (Real `N=18` thin)** |
| **`RTH \| OPEN_DRIVE_LONG \| S10_TRAIL`** | `N=48`, `+$80.24` | **46** | **`+$75.25` (`+$3,461.37`)** | **`[+$8.73, +$143.89]`** | **`true`** | `N=10` (`9d`), `+$282.93` (`[+$176.01, +$390.27]`) | **PASS Full 95% CI (Real `N=10` pilot)** |
| *`RTH \| OR5_MID_FADE_LONG \| WIDE_IB30_5050` (2-MNQ)* | `N=42`, `+$44.22` | 37 | `+$39.14` (`+$1,448.20`) | `[+$12.98, +$66.50]` | `true` | `N=14` (`8d`), `+$27.07` (`[-$5.85, +$71.20]`) | *Requires 2 MNQ (`cv-064`/`cv-087`)* |
| `RTH \| OR5_HIGH_FADE_SHORT \| TIGHT+NOT_ACTIVE` | `N=122`, `+$14.15` | 110 | `+$13.61` (`+$1,497.50`) | `[-$7.17, +$32.32]` | `true` | `N=28` (`16d`), `+$33.36` (`[-$2.06, +$75.40]`) | **95% CI straddles `$0`** |
| `RTH \| CAM_R2_FADE_SHORT \| PREV<=67%` | `N=75`, `+$21.47` | 62 | `+$20.81` (`+$1,290.50`) | `[-$0.90, +$40.85]` | `true` | `N=7` (`4d`), `+$14.86` (`thin`) | **95% CI straddles `$0`, Real `N=7`** |
| `RTH \| PD_VAH_FADE_SHORT \| TIGHT_WALL` | `N=49`, `+$17.23` | 43 | `+$23.13` (`+$994.50`) | `[-$0.48, +$46.84]` | `true` | `N=14` (`10d`), `+$5.43` (`[-$40.91, +$44.93]`) | **95% CI straddles `$0`, Real `N=14`** |
| `RTH \| PD_IB_MID_FADE_SHORT \| TIGHT+<1400` | `N=53`, `+$18.26` | 54 | `+$10.59` (`+$572.00`) | `[-$10.27, +$30.37]` | `true` | `N=26` (`12d`), `+$22.23` (`[-$3.50, +$50.67]`) | **95% CI straddles `$0` (`cv-118` drop)** |
| `RTH \| WEEKLY_OPEN_FADE_SHORT \| ON<=50` | `N=39`, `+$27.18` | 37 | `+$25.51` (`+$944.00`) | `[-$7.71, +$64.08]` | `true` | `N=15` (`7d`), `+$12.20` (`[-$14.13, +$55.05]`) | **95% CI straddles `$0`, Real `N=15`** |
| `RTH \| ONL_FADE_LONG \| ALIGNED` | `N=24`, `+$15.80` | 34 | `+$28.09` (`+$955.22`) | `[-$12.38, +$65.34]` | `true` | `N=13` (`8d`), `+$7.69` (`[-$53.25, +$56.00]`) | **95% CI straddles `$0`, Real `N=13`** |
| `GBX \| GLOBEX_VWAP_FADE_SHORT \| ALIGNED` | `N=73`, `+$20.99` | 69 | `+$19.69` (`+$1,358.50`) | `[-$0.59, +$38.86]` | **`false`** | `N=68` (`38d`), `+$19.11` (`[-$0.40, +$37.66]`) | **Fails `clean` & 95% CI (`-$0.59`)** |

### 11.3 Corrected 2026 Prop Simulation (Enforcing `cv-118`, `cv-051`, `hr-007`, `cv-015` Era Separation, and `cv-064` `1 MNQ`)
In `scratch/gemini_2026_eod_prop_sim.mjs`, Hydrogen mixed `66` post-July-9 `BACKFILL` rows into the `Jul 9–Nov 13, 2026` live era (`cv-015` violation), included fractional `0.5 MNQ` runner splits (`cv-064`/`cv-087`), and evaluated 15 rules pre-selected on the full 2023–2026 dataset. When we enforce **all** repo invariants simultaneously in [gemini_argon_prop_verify.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_argon_prop_verify.mjs) using only the **5 Strict 95%-CI RTH Core Rules** (`GLOBEX_VWAP_FADE_LONG | STRICT_NOT_ACTIVE`, `OR5_MID_FADE_LONG | TIGHT_WALL`, `IB_HIGH_FADE_SHORT | PREV<=67_OR_1400+`, `VALUE_AREA_RESP_SHORT | STRICT_OR_TIGHT`, `CAM_R1_FADE_SHORT | ALIGNED` — all 1-contract `BASE` exits) plus **`GBX 2000V`**:

| Portfolio (`100% 1-Contract Executable Rules`) | Window (`cv-015` Clean) | Sizing | Trades (`Days`) | WR | PF | Net P&L | Eval `+$3k` | Lock `+$2k` | Min Cushion | Max EOD DD | Worst Day | Status |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`5 RTH Core + GBX 2000V (Prev<=67% + NotLondon)`** | **`Jul 9–Nov 13, 2026` (Pure Real/Shadow)** | **`1 MNQ Fixed` (`cv-064`)** | **293 (`75d`)** | **58.4%** | **1.99** | **`+$9,447.12`** | **`2026-08-27` (`d28`)** | **`2026-08-18` (`d21`)** | **`+$1,719`** | **`-$954`** | `-$403.78` | **SURVIVED** |
| **`5 RTH Core + GBX 2000V (Prev<=67% + US Pre)`** | **`Jul 9–Nov 13, 2026` (Pure Real/Shadow)** | **`1 MNQ Fixed` (`cv-064`)** | **261 (`69d`)** | **59.8%** | **1.84** | **`+$5,789.68`** | **`2026-09-02` (`d30`)** | **`2026-08-26` (`d25`)** | **`+$1,584`** | **`-$544`** | `-$250.82` | **SURVIVED** |
| **`5 RTH Core + GBX 2000V (Prev<=67% + NotLondon)`** | `Jan 1–Nov 13, 2026` (`Backfill <Jul 9 + Real >=Jul 9`) | **`1 MNQ Fixed` (`cv-064`)** | **474 (`168d`)** | **57.0%** | **1.58** | **`+$10,672.45`** | `2026-08-17` (`d113`) | `2026-07-31` (`d105`) | `+$564` | `-$1,436` | `-$638.19` | **SURVIVED** |
| **`5 RTH Core + GBX 2000V (Prev<=67% + US Pre)`** | `Jan 1–Nov 13, 2026` (`Backfill <Jul 9 + Real >=Jul 9`) | **`1 MNQ Fixed` (`cv-064`)** | **407 (`156d`)** | **59.5%** | **1.57** | **`+$6,918.10`** | `2026-08-17` (`d105`) | `2026-08-05` (`d99`) | `+$707` | `-$1,293` | `-$495.92` | **SURVIVED** |
| *`5 RTH Core + GBX 2000V (NotLondon)` (Offline Sim)* | *`Jul 9–Nov 13, 2026` (Pure Real/Shadow)* | *`+1 MNQ / $2k` (cap 5)* | *293 (`75d`)* | *58.4%* | *2.03* | *`+$30,941.08`* | *`2026-08-26` (`d27`)* | *`2026-08-18` (`d21`)* | *`+$1,627`* | *`-$2,585`* | *`-$1,763.05`* | *SURVIVED* |

### 11.4 100% Zero-Static-Clock Portfolio & Hysteresis Weekly Self-Steering Verification (`scratch/gemini_argon_dynamic_governance_verify.mjs`)
To ensure **zero static point or clock thresholds** remain in the Core RTH rules and that **scheduled weekly/monthly reviews steer the portfolio without re-selection churn**:
1. **Eliminating the Static `14:00` Clock Exception in `IB_HIGH_FADE_SHORT`:**
   - Replacing `PREV<=67_OR_1400+` with **`100% Dynamic PREV<=67%`** (`df.prevPct <= 0.667`, `N=174`, `+$12.50/tr`, 95% CI `[+$1.62, +$23.22]`, `clean=true`; Real `N=76`, `+$21.93/tr`, 95% CI `[+$5.64, +$37.43]`) or **`100% Dynamic PREV<=67%_OR_TIGHT_WALL`** (`df.prevPct <= 0.667 || wPct < 0.50`, `N=202`, `+$11.05/tr`, 95% CI `[+$0.51, +$21.49]`, `clean=true`; Real `N=90`, `+$22.07/tr`, 95% CI `[+$4.66, +$37.24]`) removes the last static clock threshold from the Core RTH sleeve while passing `computeRigor().clean === true` and `95% CI > 0` on both Full and Real eras.
   - In the `Jul 9–Nov 13, 2026` Pure Real/Shadow Prop Simulation (`5 Dynamic RTH Core` [`GLOBEX_VWAP_FADE_LONG | BASE`, `OR5_MID_FADE_LONG | TIGHT_WALL`, `IB_HIGH_FADE_SHORT | PREV<=67%_OR_TIGHT_WALL`, `VALUE_AREA_RESP_SHORT | STRICT_OR_TIGHT`, `OPEN_DRIVE_LONG | S10_TRAIL`] + `GBX 2000V NotLondon`):
     - **`1 MNQ Fixed`:** **`+$8,170.82`** (`256` trades across `68` days, **`63.3%` WR**, **`+$31.92/tr`**, **`2.34` PF**, Max EOD DD **`-$294`**, Min Cushion **`+$1,932`**, locks `$50k` floor in **`15` days**).
     - **`1->5 MNQ Scaled`:** **`+$26,994.79`** (**`+$105.45/tr`**, **`2.23` PF**, Max EOD DD **`-$816`** vs `-$1,096` with static `14:00`).
     - **`100% Dynamic PREV<=67% + W1 Weekly Circuit Breaker` (`1 MNQ` / `1->5 MNQ`):** **`+$7,250.82` (`1 MNQ`, `2.38` PF, Max EOD DD `-$294`, locks in `13` days)** and **`+$22,405.98` (`1->5 MNQ`, `2.24` PF, Max EOD DD `-$720`)**.
2. **Why Scheduled Reviews Must Use Hysteresis (`W1` Brake + `M1` Graduation) Instead of Naive Weekly Re-Selection:**
   - Testing a naive weekly re-selector that re-runs `lo95 > 0` from scratch every Monday across all 15 rules caused rules to flicker in and out on 1-week noise (cutting `Jul 9–Nov 13` trades from `256` down to `73` and Net P&L from `+$8,171` down to `+$549.50` — the exact same multi-gate churn trap that left `calibrate_live_roster.mjs` at `rosterNow: []`).
   - Using **Hysteresis Governance** — keeping validated Core `95%-CI` rules active unless the **Weekly `W1` Circuit Breaker** triggers (trailing `20`-trade EV `<= -$5/tr` or trailing `90d` `<= 0`), while promoting `SHADOW_MONITOR` rules only at the **Monthly `M1` Graduation** once they reach `N >= 30` real trades, `clean === true`, and `95% CI > 0` — preserves **`+$7,251–$9,447` (`1 MNQ`)** while automatically protecting capital if any regime cell decays.

