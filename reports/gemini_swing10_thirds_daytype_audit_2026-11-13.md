# Swing10 Full 3-Year Thirds Rigor, Day-Type & Failure Audit

**Date:** 2026-11-13  
**Script:** [gemini_swing10_full3yr_thirds_audit.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_swing10_full3yr_thirds_audit.mjs)  
**Scope:**
- **Real-Only (`ACTIVE`/`SHADOW`):** `2026-07-09` to `2026-11-13` (`11,746` clean non-roll trades across **270** distinct `setup_type`s; **147** cleared $N \ge 20$ non-overlapping).
- **Full 3-Year (`BACKFILL` + `ACTIVE`/`SHADOW`):** `2023-11-16` to `2026-11-13` (`23,280` clean non-roll trades across **283** distinct `setup_type`s and `1,066,489` 1-min NQ bars).

---

## 1. Chronological Thirds Rigor (`T1 / T2 / T3`)

### Real-Only Thirds (`T1: Jul 9–Aug 20`, `T2: Aug 21–Oct 5`, `T3: Oct 6–Nov 13, 2026`)
- **Passed 3/3:**
  - `PD_CLOSE_FADE_SHORT` (`TIGHT_WALL`): `T1 +$74 (N=2)`, `T2 +$36 (N=18)`, `T3 +$14 (N=15)` — **3/3** (`+$28.8` overall)
  - `OR5_MID_FADE_LONG` (`TIGHT_WALL`): `T1 +$39 (N=14)`, `T2 +$40 (N=27)`, `T3 $0 (N=29)` — **3/3** (`+$23.1` overall; T3 flat/breakeven)
  - `OR5_MID_FADE_LONG` (`ALIGNED`): `T1 +$13 (N=9)`, `T2 +$23 (N=28)`, `T3 +$8 (N=26)` — **3/3** (`+$15.4` overall)
  - **Pooled Fade Tight-Wall vs Wide-Wall Spread:** `+$16.23` (T1) / `+$7.33` (T2) / `+$10.64` (T3) — **3/3**
- **Failed 3/3 (2/3, hurt by `T2 Aug 21–Oct 5`):**
  - `FLOOR_R1_FADE_LONG` (`RUNNER`): `+$100` / `-$22` / `+$133` (**2/3**)
  - `WPP_FADE_LONG` (`TRAIL`): `-$120 (N=1)` / `+$24` / `+$58` (**2/3**)
  - `PD_OR_MID_FADE_SHORT` (`TRAIL`): `+$89` / `-$39` / `+$135` (**2/3**)

### Full 3-Year Thirds (`Y1: Nov 23–Nov 24`, `Y2: Nov 24–Nov 25`, `Y3: Nov 25–Nov 26`)
- **Passed 3/3 Years:**
  - `WPP_FADE_LONG` (`TRAIL`, `N=75`): `Y1 +$71 (N=9)`, `Y2 +$64 (N=7)`, `Y3 +$33 (N=59)` — **3/3** (`+$40.4` overall; Y1/Y2 thin backfill)
  - `OR5_MID_FADE_LONG` (`TIGHT_WALL`, `N=98`): `Y1 +$60 (N=5)`, `Y2 +$60 (N=1)`, `Y3 +$17 (N=92)` — **3/3** (`+$19.2` overall; Y2 `N=1`)
  - `OR5_HIGH_FADE_SHORT` (`TIGHT_WALL`, `N=179`): `Y1 $0 (N=30)`, `Y2 +$9 (N=25)`, `Y3 +$12 (N=124)` — **3/3** (`+$9.6` overall)
- **Notable 3-Year Failures:**
  - `PD_OR_MID_FADE_SHORT` (`TRAIL`, `N=100`): `Y1 -$16`, `Y2 -$124`, `Y3 +$1` (**-$21.1 overall — do NOT trail**)
  - `PD_CLOSE_FADE_SHORT` (`TIGHT_WALL`, `N=67`): `Y1 -$98`, `Y2 -$15`, `Y3 +$19` (**1/3**)
  - Pooled Fade Tight vs Wide Wall: passed **Y2 (`+$12.42`)** and **Y3 (`+$8.35`)**, inverted in **Y1 (`-$7.66`)**.

---

## 2. Day-Type Performance (`acd_daily_log.day_type`)

| Dataset | Day Type | N (Base) | Base EV | Swing10 Trail EV | T1-Runner EV | Break Aligned EV | Break Counter EV | Fade Tight Wall EV | Fade Wide Wall EV |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Real-Only (4mo)** | `BALANCE` | 5,355 | -$2.44 | **-$9.75** | **-$10.23** | -$4.76 | -$0.26 | **+$2.79** | -$4.92 |
| **Real-Only (4mo)** | `TREND` | 1,546 | +$0.03 | **+$2.03** | **+$4.12** | **+$3.01** | -$2.37 | +$0.24 | -$8.79 |
| **Real-Only (4mo)** | `TURBULENT` | 893 | -$3.49 | **+$1.80** | **+$3.36** | -$1.26 | -$5.39 | **+$10.50** | -$14.71 |
| **Full 3-Year** | `BALANCE` | 10,401 | +$1.34 | +$2.44 | +$3.44 | **-$5.81** | **+$6.57** | +$1.97 | +$6.50 |
| **Full 3-Year** | `TREND` | 4,849 | -$9.42 | **+$38.63** | **+$37.37** | -$1.12 | -$14.81 | -$3.22 | -$26.35 |
| **Full 3-Year** | `TURBULENT` | 4,062 | -$3.59 | **+$73.46** | **+$65.54** | **+$4.00** | -$8.54 | **+$10.22** | -$19.61 |

---

## 3. Worst Setups Under Swing10 Trailing (Real-Only, `N ≥ 20`)

| Setup | N | Base WR | Base EV | Trail WR | Trail EV | Delta |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `OR30_LOW_FADE_SHORT` | 23 | 39.1% | -$10.93 | 21.7% | **-$59.93** | **-$48.99** |
| `STOP_SWEEP_SHORT` | 43 | **67.4%** | **+$14.97** | 27.9% | **-$29.77** | **-$44.74** |
| `PD_SESSION_MID_FADE_SHORT_OVERNIGHT` | 21 | 47.6% | **+$37.71** | 33.3% | **-$4.20** | **-$41.91** |
| `OR10_LOW_FADE_SHORT` | 37 | 43.2% | -$0.50 | 21.6% | **-$40.30** | **-$39.80** |
| `OR15_LOW_FADE_SHORT` | 23 | 39.1% | -$5.17 | 17.4% | **-$44.96** | **-$39.78** |
| `CAM_S1_FADE_LONG` | 39 | **59.0%** | **+$24.10** | 28.2% | **-$10.76** | **-$34.86** |
| `5D_OR_MID_FADE_SHORT` | 37 | 40.5% | +$1.96 | 10.8% | **-$31.94** | **-$33.90** |
| `FLOOR_PIVOT_FADE_LONG` | 53 | 37.7% | -$4.68 | 13.2% | **-$36.21** | **-$31.53** |
| `OR10_HIGH_FADE_SHORT` | 71 | 40.8% | -$1.04 | 14.1% | **-$31.91** | **-$30.87** |
| `PD_POC_FADE_LONG_TRAIL` | 35 | 54.3% | -$1.17 | 20.0% | **-$31.21** | **-$30.04** |
