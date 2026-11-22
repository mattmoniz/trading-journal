# GBX 2000V Placebo, Hold-Horizon, Dynamic Substitution & Thirds Rigor Report (2026-11-13)

**Author:** Antigravity (Gemini CLI) — Strictly Read-Only Research Audit  
**Targets:** `VACUUM` (`GBX 2000V` vs `GBX/RTH 500V`), Dynamic Watcher Requirements, Static-Parameter Coverage Audit across `server/services/` & `scripts/vacuum_sim/`  
**Verification Basis:** Fresh execution (`task-1028`, exit `0`) of all 4 scripts below with unit tests passing:
- [gemini_gbx_2000v_placebo_validation.py](file:///home/mmoniz/trading-journal/scratch/gemini_gbx_2000v_placebo_validation.py) (`UNIT TESTS: ALL 6 PASSED`)
- [gemini_gbx_2000v_hold_study.py](file:///home/mmoniz/trading-journal/scratch/gemini_gbx_2000v_hold_study.py) (`HOLD STUDY UNIT TESTS: ALL 3 PASSED`)
- [gemini_gbx_dynamic_study.py](file:///home/mmoniz/trading-journal/scratch/gemini_gbx_dynamic_study.py) (`DYNAMIC STUDY UNIT TESTS: ALL 3 PASSED`)
- [gemini_gbx_dynamic_thirds_rigor.py](file:///home/mmoniz/trading-journal/scratch/gemini_gbx_dynamic_thirds_rigor.py) (`THIRDS UNIT TEST: PASSED`)

---

## 1. Executive Summary

1. **500V Busy vs Slow Days:** Expanding or gating `500V` on busy days does **not** make `500V` viable. On `RTH 500V` (`N=10,724`) and `GBX 500V` (`N=2,887` / `N=3,284` ex-open), every busy regime (`ADR20 Busy >67%`, `VeryBusy >85%`, `PrevDay >67%`, `Pace <=0.33`, and `Stacked Busy`) stayed net negative (`-0.65p` to `-3.54p/tr`), and `GBX 500V` lost **`-758.11p`** across `26` trades (`-29.16p/tr`) in live week `2026-11-09..13`.
2. **Why `GBX 2000V` Works & What Beat `co-024` Placebo:** Aggregating `4 x 500V = 2000V` reduces noise trades ~`3.7x` (`880` vs `3,284` taken), **only working in quiet/normal volatility regimes** (`PrevDay <= 67%ile`, `PrevDay <= 60d Mean`, `ADR20 <= 250d Median`) — the opposite high-vol control (`PrevDay > 67%ile`) loses **`-8.04p`** (`CFEx=-5.25p p=0.874`).
3. **Hold Horizon (`30` vs `20` vs Dynamic `Z_ZERO`) + Cooldown `Lock=30`:** Short holds (`5, 7, 10` bars) are net negative or flat on `2000V`. **`H=20` bars** (`~14.3-15.2` realized bars with `09:29:50` ET clamp) matches or beats `H=30` in significance when paired with **`Lock=30` cooldown** (keeping `30` bars between entries removes churn). Dynamic mean-reversion exit **`Z_ZERO`** (close trade when `dir * Z_ROC10 <= 0`, capped at `30` bars, `Lock=30`) shrinks hold to `~10.1-10.3` bars (`~3h`), cuts stop-outs from `~29-39%` down to **`~8-9%`**, and holds statistically significant `CFEx`.
4. **Strict Chronological Thirds Rigor (`T1 / T2 / T3` + `N >= 20` per third):**
   - **PASS `3/3` (Session Thirds, Equal-Trade Thirds, Real EV > 0, `CFEx > 0`, AND `N >= 20` in every third):**
     - **Pure Dynamic Regime (`0` percentile tuning):** `ADR20 <= 250d Median | H20` (`N=285`, `+7.56p`, `CFEx +8.58p p=0.005`) and `PrevDay <= 60d Mean + NotLondon | H20 / Z_ZERO` (`N=335`, `+9.55p / +7.43p`, `CFEx +9.73p / +7.82p`, `0` LiveWk fires).
     - **Hybrid (`250d` `<=67%` + session):** `Prev<=67% + NotLondon` (`H20` `+11.55p`, `Z_ZERO` `+8.09p`) and `Prev<=67% + US Pre >=06:00` (`H20` `+11.20p`, `Z_ZERO` `+7.67p`, `H30` `+11.51p`).
   - **FAILS strict `N >= 20` (Thin in `T2`):** The fully clock-free tape-speed combo `ADR20 <= 250d Median + pace_cdf <= 0.33 | H20` posted the highest overall EV (`N=80`, `+20.77p`, `CFEx +19.80p p=0.002`), **but `T2` only had `N=16` trades (`< 20`)** (`PASS*(thin)`). Widening to `Pace<=0.50` fixed sample (`min N=26`) but flipped `T1` slightly negative (`-0.7p`, `FAIL 2/3R` despite `CFEx +3.4p`).
   - **FAILS `3/3` Consistency:** `ADR20<=Med | Z_ZERO` (`T2 -1.9p`), `ADR20<=Med + NotLondon | Z_ZERO` (`T2 -0.3p`), `Prev<=60dMean` without `NotLondon` (`T1 -0.0p / -0.1p`).
5. **Watcher & Scope Reality Check:**
   - **Live Watcher Gap:** No live script currently watches `2000V` bars, `ADR20 <= 250d Median`, `PrevDay <= 60d Mean`, `pace_cdf <= 0.33`, or `Z_ZERO` exits ([shadow.py](file:///home/mmoniz/trading-journal/scripts/vacuum_live/shadow.py) runs `500V`, and [sessionVolumeMonitor.js](file:///home/mmoniz/trading-journal/server/services/sessionVolumeMonitor.js) is informational 1m volume only).
   - **Static Coverage Across All Setups:** **NO** — this audit covers **`VACUUM` (`GBX/RTH`) only**. Other detectors/services still hold un-audited static clock windows, bar limits, or fixed constants (full inventory in Section 6).

---

## 2. Dataset, Mechanics & Bias Controls

- **Sample:** `913` historical sessions loaded (`2023-03-07 .. 2026-11-13`), `71` roll-week dates excluded; **`763` scored non-roll `GBX 2000V` sessions (`2023-07-11 .. 2026-11-13`)**, `824` `GBX 500V` sessions (`2023-04-10 .. 2026-11-13`).
- **Execution & Friction:** Signal on bar `a` (`en >= 1800..55500`, excluding first 30m `18:00-18:30` unless `[incl0]`), entry at `o[a+1]`, flatten clamp `en <= 55790.0` (`09:29:50` ET), stop `2.5 * EMA10(TR)` checked before trailing/close updates, `2.0` pt round-trip cost, `0.25` pt stop slippage.
- **Placebo (`co-024`):** Exact same bar `a`, stop `sd`, and horizon (`wr['exit_bar']` matched for `Z_ZERO`) traded in opposite direction `-dr`. `Coin = 0.5*(Real + Opp)`, `CFEx = 0.5*(Real - Opp)`, day-blocked bootstrap (`p_one` / Holm), `T5` = Top-5 days' share of total net points.
- **Zero Lookahead:** Trailing `250d`/`60d` RTH range stats (`prev_rng`, `ADR20`, `250d Median`, `60d Mean/SD`) and `pace_cdf` (`priors_of` trailing `20` track sessions) use strictly closed prior sessions before `d`.

---

## 3. Verified `500V` Busy-vs-Slow & `GBX 2000V` Placebo + Hold Results

### A. Why `500V` Fails Even on Busy Days
| Track & Regime Filter | N (Days) | WR% | Real NetEV [95% CI] (p) | CFEx (p) |
|---|---|---|---|---|
| `RTH 500V` `ADR20 Busy (>67%)` | `5837` (`431d`) | `40.0%` | `-2.39p [-3.26, -1.52]` (`1.000`) | `-0.29p` (`0.716`) |
| `RTH 500V` `Live Pace Fast (<=0.33)` | `5564` (`800d`) | `39.7%` | `-2.62p [-3.40, -1.88]` (`1.000`) | `-0.57p` (`0.902`) |
| `RTH 500V` `Stacked Busy (ADR>67 & Pace<=33)` | `2929` (`425d`) | `39.2%` | `-2.80p [-4.00, -1.54]` (`0.999`) | `-0.64p` (`0.811`) |
| `GBX 500V` `ADR20 Slow (<=33%)` | `516` (`166d`) | `43.6%` | `+0.09p [-2.50, +2.68]` (`0.482`) | `+1.51p` (`0.131`) |
| `GBX 500V` `ADR20 Busy (>67%)` | `1633` (`433d`) | `41.5%` | `-1.74p [-3.84, +0.41]` (`0.911`) | `+0.62p` (`0.277`) |
| `GBX 500V` `ADR20 VeryBusy (>85%)` | `891` (`228d`) | `40.6%` | `-3.54p [-6.37, -0.63]` (`0.973`) | `-0.77p` (`0.710`) |
| `GBX 500V` `Live Pace Fast (<=0.33)` | `1508` (`665d`) | `41.9%` | `-0.65p [-2.81, +1.52]` (`0.708`) | `+1.19p` (`0.143`) |
| `GBX 500V` `Live Pace HyperFast (<=0.15)` | `856` (`503d`) | `40.5%` | `-0.34p [-3.36, +2.77]` (`0.574`) | `+1.58p` (`0.154`) |
| `GBX 500V` `Stacked Busy (ADR>67 & Pace<=33)` | `835` (`349d`) | `42.8%` | `-0.72p [-3.96, +2.58]` (`0.646`) | `+1.37p` (`0.214`) |

### B. `GBX 2000V` `co-024` Placebo (`H=30` baseline, `en >= 1800..55500`)
- **`GBX 2000V | Unfiltered`:** `N=880(690d)`, `Real=+0.69p (p=0.428)`, `Opp=-2.41p`, `CFEx=+1.55p (p=0.293)`.
- **`GBX 2000V | PrevDay <= 67%ile`:** `N=478(389d)`, `WR=44.8%`, `Real=+8.03p [+1.05,+15.51] (p=0.028)`, `Opp=-6.52p`, `CFEx=+7.28p [+1.29,+13.40] (p=0.022)`, `MFE_sd=+0.075 (p=0.028)`, `E1/E2/E3 = +6.38/+7.16/+38.79`.
- **`GBX 2000V | PrevDay > 67%ile [NEG CTRL]`:** `N=402(301d)`, `Real=-8.04p (p=0.948)`, `Opp=+2.47p`, `CFEx=-5.25p (p=0.874)`.
- **`GBX 2000V | ADR20 <= 50%ile`:** `N=249(207d)`, `Real=+7.33p (p=0.069)`, `Opp=-10.41p`, `CFEx=+8.87p (p=0.016)`, `MH=+7.53p (p=0.034)`.
- **`GBX 2000V | Prev<=67% + NotLondon`:** `N=313(254d)`, `Real=+15.06p (p=0.004)`, `Opp=-9.28p`, `CFEx=+12.17p (p=0.005)`, `Stop% Real=33.9% vs Opp=45.0%`.
- **Null calibration (`200` day-level sign flips at `alpha=0.05`):** Single-cell false-pass rate `0.050–0.070`; family-wise across 7 specs = `0.270`.

### C. Hold Horizon Sweep & `Lock=30` vs `Lock=H` (`Prev<=67% + NotLondon` & `ADR20<=50%`)
| Filter | Hold `H` (`Lock=H`) | N (Days) | RealEV (p) | CFEx (p / Holm) | Same `H` w/ **`Lock=30`** |
|---|---|---|---|---|---|
| `Prev<=67% + NotLondon` | `5` (`4.8b`) | `587` (`337d`) | `+2.21p` (`0.130`) | `+3.70p` (`0.025`/`0.054`) | -- |
| `Prev<=67% + NotLondon` | `7` (`6.5b`) | `521` (`332d`) | `+3.28p` (`0.095`) | `+4.96p` (`0.018`/`0.054`) | `N=313`: `Real=+7.37p`, **`CFEx=+9.27p (0.001)`** |
| `Prev<=67% + NotLondon` | `10` (`8.6b`) | `467` (`322d`) | `+3.24p` (`0.138`) | `+4.78p` (`0.052`/`0.054`) | `N=313`: `Real=+8.34p`, **`CFEx=+9.90p (0.001)`** |
| `Prev<=67% + NotLondon` | `15` (`11.7b`) | `415` (`310d`) | `+7.47p` (`0.023`) | `+7.59p` (`0.012`/`0.047`) | `N=313`: `Real=+11.14p`, **`CFEx=+10.96p (0.002)`** |
| `Prev<=67% + NotLondon` | **`20` (`14.3b`)** | `365` (`285d`) | **`+11.78p` (`0.001`)** | **`+11.01p` (`0.002`/`0.009`)** | `N=313`: **`Real=+13.02p`**, **`CFEx=+12.35p (0.001)`** |
| `Prev<=67% + NotLondon` | `30` (`18.7b`) | `313` (`254d`) | `+15.06p` (`0.004`) | `+12.17p` (`0.006`/`0.029`) | `N=313`: `+15.06p` / `+12.17p` |
| `ADR20 <= 50%ile` | **`20` (`14.8b`)** | `307` (`211d`) | **`+8.25p` (`0.015`)** | **`+9.33p` (`0.003`/`0.016`)** | `N=249`: `Real=+8.93p`, **`CFEx=+9.96p (0.004)`** |

---

## 4. Dynamic Replacement Audit (`gemini_gbx_dynamic_study.py`)

Replacing static parameters one component at a time (`H=20, Lock=30`):

1. **Dynamic Bar Volume (`mult = round_to_500(20d med GBX vol / B_target)`) vs Static `2000V`:**
   - Annual GBX volume medians stayed in `99k–130.5k` (`2023`: `114k`, `2024`: `106.25k`, `2025`: `99k`, `2026`: `130.5k`).
   - On `Prev<=67% + NotLondon`, **Static `2000V`** (`Real=+9.76p p=0.011`, `CFEx=+8.32p p=0.013`) beat daily adaptive Target-45 (`+6.02p p=0.113`, `CFEx +5.27p p=0.115`) and Target-60 (`+3.95p p=0.168`). Keep bar size fixed at `2000V`.
2. **Dynamic Regime Gates (removing static `67%ile`):**
   - `ADR20 <= Rolling 250d Median (50%)`: `N=285(235d)`, `Real=+7.56p (p=0.028)`, `CFEx=+8.58p (p=0.009)`, `Stp=31.2%`, `T5=117%`, `LiveWk=0(0)`.
   - `PrevDay <= Rolling 60d Mean (Z<=0)`: alone `N=489(393d)`, `Real=+4.71p (p=0.102)`, `CFEx=+5.84p (p=0.039)`, `LiveWk=0(0)`; adding `NotLondon` (`gemini_gbx_dynamic_thirds_rigor.py`) lifted it to `Real=+9.55p (p=0.024)`, `CFEx=+9.73p (p=0.011)`.
   - `PrevDay <= 1.0 * ADR20` alone was null (`+1.48p p=0.355`).
3. **Dynamic Tape Speed vs Hardcoded Clock (`NotLondon`):**
   - `ADR20<=Med + pace_cdf <= 0.33`: `N=80(77d)`, `WR=58.8%`, `Real=+20.77p [+7.1,+34.5] (p=0.005)`, `CFEx=+19.80p (p=0.003)`, `Stp=25.0%`, `T5=47%`, `LiveWk=0(0)` (see Thirds thinness caveat in Section 5!).
   - `ADR20<=Med + Acc <= 0.65`: `N=65(63d)`, `Real=+12.17p (p=0.066)`, `CFEx=+13.29p (p=0.024)` (also thin).
4. **Dynamic Exits (`Lock=30`) vs Static `H=20 / H=30`:**
   - **`Z_ZERO`** (`dir * Z_ROC10 <= 0` at close, cap `30`b):
     - `Scope B (Prev<=67%+NotLondon)`: `10.3b (183m)`, `Real=+8.09p (p=0.011)`, `CFEx=+8.23p (p=0.003)`, **`Stp=8.2%`** (vs `28.6%` at `H20` and `35.9%` at `H30`).
     - `Scope C (Prev<=ADR20+NotLondon)`: `10.1b`, `Real=+5.54p (p=0.080)`, `CFEx=+5.48p (p=0.047)`, `Stp=8.9%`.
   - `TRAIL_SD` / `TRAIL_SD_UNCAP` / `BE_TRAIL` raise stop-outs to `67.1%–77.9%` without beating `Z_ZERO` or `H20`. `EMA10_CROSS` lowers `Stp` to `2.9–3.4%` (`8.5–9.1` bars) with lower `CFEx` (`+6.48p` on `Scope B`).

---

## 5. Strict Chronological Thirds Rigor (`gemini_gbx_dynamic_thirds_rigor.py`)

**Equal Session Thirds (`763` sessions):** `T1 < 2024-08-02` (`254s`), `T2 [2024-08-02..2025-10-17)` (`254s`), `T3 >= 2025-10-17` (`255s`).  
**Pass Bar:** Real EV > 0 **and** CFEx > 0 in `3/3` session thirds **and** `min N >= 20` per third (with Equal-Trade Thirds cross-check shown).

| Variant | N (Days) | Real EV (p) | CFEx (p) | T1 / T2 / T3 (N per third) | EqTrd | Verdict |
|---|---|---|---|---|---|---|
| **`Prev<=60dMean + NotLondon \| H20`** *(dyn reg + H20)* | `335` (`272d`) | `+9.55` (`0.024`) | `+9.73` (`0.011`) | `+4.3/CF+6.3(89)` \| `+8.0/CF+9.6(119)` \| `+14.7/CF+12.2(127)` | `3/3R,3/3CF` | **PASS 3/3** |
| **`Prev<=60dMean + NotLondon \| Z_ZERO`** *(all dyn ex-clock)* | `335` (`272d`) | `+7.43` (`0.026`) | `+7.82` (`0.011`) | `+2.3/CF+4.8(89)` \| `+3.7/CF+4.6(119)` \| `+14.5/CF+13.0(127)` | `3/3R,3/3CF` | **PASS 3/3** |
| **`ADR20<=Med \| H20`** *(pure dyn, 0 clock/pctls)* | `285` (`235d`) | `+7.56` (`0.027`) | `+8.58` (`0.005`) | `+1.4/CF+3.3(115)` \| `+1.9/CF+2.8(93)` \| `+23.5/CF+23.4(77)` | `3/3R,3/3CF` | **PASS 3/3** |
| `ADR20<=Med + NotLondon \| H20` | `187` (`156d`) | `+6.90` (`0.081`) | `+6.45` (`0.075`) | `+3.7/CF+5.8(69)` \| `+4.3/CF+0.5(62)` \| `+13.7/CF+13.9(56)` | `3/3R,3/3CF` | **PASS 3/3** *(borderline p)* |
| **`Prev<=67% + NotLondon \| H20`** *(hybrid)* | `343` (`276d`) | `+11.55` (`0.006`) | `+9.72` (`0.008`) | `+7.1/CF+7.8(105)` \| `+13.5/CF+11.1(107)` \| `+13.5/CF+10.2(131)` | `3/3R,3/3CF` | **PASS 3/3** |
| **`Prev<=67% + NotLondon \| Z_ZERO`** *(hybrid + dyn exit)* | `343` (`276d`) | `+8.09` (`0.011`) | `+8.23` (`0.004`) | `+4.7/CF+5.8(105)` \| `+8.4/CF+8.1(107)` \| `+10.6/CF+10.2(131)` | `3/3R,3/3CF` | **PASS 3/3** |
| **`Prev<=67% + US Pre (>=06) \| H20`** | `128` (`128d`) | `+11.20` (`0.012`) | `+10.99` (`0.007`) | `+9.0/CF+11.7(58)` \| `+16.8/CF+12.9(34)` \| `+9.4/CF+8.0(36)` | `3/3R,3/3CF` | **PASS 3/3** |
| **`Prev<=67% + US Pre (>=06) \| Z_ZERO`** | `128` (`128d`) | `+7.67` (`0.036`) | `+8.36` (`0.014`) | `+8.0/CF+9.7(58)` \| `+9.1/CF+6.7(34)` \| `+5.9/CF+7.7(36)` | `3/3R,3/3CF` | **PASS 3/3** |
| **`Prev<=67% + US Pre (>=06) \| H30`** | `128` (`128d`) | `+11.51` (`0.007`) | `+11.57` (`0.004`) | `+12.4/CF+13.7(58)` \| `+14.3/CF+12.0(34)` \| `+7.4/CF+7.7(36)` | `3/3R,3/3CF` | **PASS 3/3** |
| `ADR20<=Med + Pace<=0.33 \| H20` *(dyn+vel)* | `80` (`77d`) | `+20.77` (`0.005`) | `+19.80` (`0.002`) | `+5.2/CF+9.1(40)` \| `+24.5/CF+25.2(16)` \| `+44.2/CF+34.0(24)` | `3/3R,3/3CF` | **PASS*(thin: T2 N=16)** |
| `ADR20<=Med + Acc<=0.65 \| H20` *(Sierra vel)* | `65` (`63d`) | `+12.17` (`0.064`) | `+13.29` (`0.023`) | `+2.2/CF+4.8(39)` \| `+9.2/CF+9.7(9)` \| `+36.5/CF+34.7(17)` | `2/3R,3/3CF` | **PASS*(thin: T2=9, T3=17)** |
| `ADR20<=Med + Pace<=0.33 \| Z_ZERO` | `80` (`77d`) | `+9.75` (`0.050`) | `+11.79` (`0.011`) | `-1.9/CF+3.0(40)` \| `+15.5/CF+17.0(16)` \| `+25.3/CF+23.0(24)` | `2/3R,3/3CF` | **FAIL (`2/3R`, `T2=16`)** |
| `ADR20<=Med + Pace<=0.50 \| H20` | `121` (`112d`) | `+13.69` (`0.013`) | `+15.05` (`0.004`) | `-0.7/CF+3.4(61)` \| `+14.7/CF+15.6(26)` \| `+38.7/CF+35.6(34)` | `2/3R,3/3CF` | **FAIL (`2/3R`)** |
| `ADR20<=Med \| Z_ZERO` | `285` (`235d`) | `+4.58` (`0.090`) | `+5.49` (`0.026`) | `+0.8/CF+2.4(115)` \| `-1.9/CF-0.8(93)` \| `+18.0/CF+17.7(77)` | `3/3R,3/3CF` | **FAIL (`2/3R,2/3CF`)** |
| `ADR20<=Med + NotLondon \| Z_ZERO` | `187` (`156d`) | `+7.08` (`0.042`) | `+7.63` (`0.014`) | `+3.5/CF+5.5(69)` \| `-0.3/CF-0.0(62)` \| `+19.6/CF+18.7(56)` | `3/3R,3/3CF` | **FAIL (`2/3R,2/3CF`)** |
| `Prev<=60dMean \| H20` *(no NotLondon)* | `489` (`393d`) | `+4.71` (`0.105`) | `+5.84` (`0.038`) | `-0.0/CF+2.7(142)` \| `+1.6/CF+5.0(173)` \| `+11.6/CF+9.3(174)` | `2/3R,3/3CF` | **FAIL (`2/3R`)** |
| `Prev<=60dMean \| Z_ZERO` *(no NotLondon)* | `489` (`393d`) | `+3.32` (`0.131`) | `+4.44` (`0.042`) | `-0.1/CF+2.2(142)` \| `-0.7/CF+0.9(173)` \| `+10.2/CF+9.8(174)` | `2/3R,3/3CF` | **FAIL (`1/3R`)** |

---

## 6. Dynamic Watcher Requirements & Full-Codebase Static Audit Coverage

### A. Live Watcher Specification for Claude (Shadow -> `co-024` Prospective Queue)
Current state verified directly in codebase:
- `trading-journal-watcher.service` ([gemini_error_watcher.mjs](file:///home/mmoniz/trading-journal/scratch/gemini_error_watcher.mjs)) monitors **HTTP 500s / crashes**, not market state.
- [sessionVolumeMonitor.js](file:///home/mmoniz/trading-journal/server/services/sessionVolumeMonitor.js) and [overnightTripwire.js](file:///home/mmoniz/trading-journal/server/services/overnightTripwire.js) are **informational-only** alerts/baselines (do not gate or size trades).
- [shadow.py](file:///home/mmoniz/trading-journal/scripts/vacuum_live/shadow.py) (`barbuilder.py` `VB = 500`, `HOLD = 30`) currently runs **strictly on `500V` bars** and records `pace_cdf`/`acc` in `ctx` passively without `2000V` bars, daily volatility regime gates, or `Z_ZERO` exits.

**What Claude should wire in live shadow + nightly calibration (before prospective `co-024` live promotion):**
1. **Parallel `2000V` Stream:** Instantiate `SessionBars(overflow='split', vb=2000)` alongside `500V` plus `2000V` `priors_of` (`K_PRIOR=20` prior sessions) so `Z_ROC10` and `pace_cdf` share exact research math.
2. **Causal Pre-Session Regime State (computed before 18:00 ET open):**
   - `ADR20` (20-day mean RTH high-low range) <= `Rolling 250d Median` (`ADR20<=Med`), AND
   - `PrevDay RTH range` <= `Rolling 60d Mean` (`Prev<=60dMean`, alongside `250d 67%ile` tag).
3. **Intraday Dynamic & Session Tracking:**
   - Gate/tag `NotLondon` (exclude `00:00-05:59 ET`) and compute causal same-hour **`pace_cdf <= 0.33`** passively in shadow until all thirds reach `N >= 20`.
   - Monitor each `2000V` bar close while in a position for **`dir * Z_ROC10 <= 0` (`Z_ZERO`)**, capped at bar `30` (or `09:29:50 ET` flatten), while preserving **`Lock = 30` bars** cooldown (`max(a + 30, exit_bar)`).

### B. Does This Study Cover Static Variables Throughout ALL Setups?
**No — it covers `VACUUM` (`GBX 2000V / 500V` & `RTH 500V`) ONLY.**

Verified status across the rest of the inspected codebase (`2026-11-13`):
- **Already dynamic / nightly recalibrated (`run_daily_calibration.sh`):**
  - `ACD` / level-fade / flush / pivot suite (`~200` types): nightly `update_optimal_stops.mjs` (`124` types re-baselined `2026-11-13` w/ `MTM_CLAUSE_V2`), `backtest_setup_status.mjs`, `calibrate_live_roster.mjs` (`LIVE_ROSTER` currently empty = all SHADOW per [SETUP_SCORING_CLOCK_EXITS_20261113.md](file:///home/mmoniz/trading-journal/docs/SETUP_SCORING_CLOCK_EXITS_20261113.md); [setupEligibility.js](file:///home/mmoniz/trading-journal/server/services/setupEligibility.js) notes `96/101` `ACTIVE/PROMOTE` types still on `'volatility-scaled-default'`).
  - [momentumChaseDetector.js](file:///home/mmoniz/trading-journal/server/services/momentumChaseDetector.js) (SHADOW until `N>=20`): `90`-day rolling `75th percentile` bar-range width via [calibrate_momentum_chase_width.mjs](file:///home/mmoniz/trading-journal/scripts/calibrate_momentum_chase_width.mjs), **still uses static morning window `9:30am-12:00pm ET`**.
  - [calibrate_overnight_orderflow_entry.mjs](file:///home/mmoniz/trading-journal/scripts/calibrate_overnight_orderflow_entry.mjs) (SHADOW): nightly `70/30` split over discrete stop `[100..700, Inf]` & exit-clock `['10:30'..'16:00']` grids.
  - [dayState.js](file:///home/mmoniz/trading-journal/server/services/dayState.js) (`ATR_N=20, Z_N=60, CUT_N=120, Q=0.97` rolling quantile).
  - [openingDriveGate.js](file:///home/mmoniz/trading-journal/server/services/openingDriveGate.js) (`20`-session rolling `P=0.70`, **static `9:31-10:00 ET` window**).
- **Remaining Static / Hardcoded Parameters Outside This Audit:**
  - [v2.py](file:///home/mmoniz/trading-journal/scripts/vacuum_sim/v2.py) & [turn_signal.py](file:///home/mmoniz/trading-journal/scripts/vacuum_sim/turn_signal.py): `RTH <= 15s`, `GBX <= 120s`, `acc <= 0.65`, `Z_RATIO=1.5`, `Z_ROC=2.0`, `HOOK_Z=1.8`, `HOOK_SD=0.25`, `LOOK_S=14400.0`, `LINK_BARS=30`, `KMAX=30`.
  - [bar6_status.py](file:///home/mmoniz/trading-journal/scripts/vacuum_live/bar6_status.py) & [shadow.py](file:///home/mmoniz/trading-journal/scripts/vacuum_live/shadow.py): `VB=500`, `HOLD=30`, `mult=2.5`, `bar6` `widx <= 2` boundary.
  - [amtTellOrders.js](file:///home/mmoniz/trading-journal/server/services/amtTellOrders.js) (PAUSED `2026-11-10`): `10:00-14:30 ET`, `expiresAtET='15:57:00'`, `waitMs=20000`, `maxFlipsPerDay=2`.
  - [bucketRoster.js](file:///home/mmoniz/trading-journal/server/services/bucketRoster.js) (SHADOW): fixed clock `BUCKETS` (`575..630`, `630..840`, `840..960`, `1110..1440`, `0..570`).
  - [rotation65ptGateShadow.js](file:///home/mmoniz/trading-journal/server/services/rotation65ptGateShadow.js) / [overnightTripwire.js](file:///home/mmoniz/trading-journal/server/services/overnightTripwire.js): `65pt` swing leg definition.
  - **Even within `GBX 2000V` winners:** `2000V` bar size, `Z_ROC=2.0`, `2.5x EMA10(TR)` stop, `Lock=30` bars, and `NotLondon` (`00:00-06:00 ET` exclusion) remain structural design choices.

---

## 7. Argon Verification & Live-Wiring Notes for Claude (`2026-11-14`)

An independent verification audit (`scratch/gemini_argon_verification_audit.mjs` + `scratch/gemini_argon_prop_verify.mjs`) checked the `GBX 2000V` simulation, placebo (`co-024`), and thirds-rigor scripts (`scratch/gemini_gbx_2000v_placebo_validation.py`, `scratch/gemini_gbx_dynamic_study.py`, `scratch/gemini_gbx_dynamic_thirds_rigor.py`) against `server/services/vacuumLiveOrders.js`, `scripts/vacuum_live/shadow.py`, and `CLAUDE.md` invariants.

### 1. Math & Causal Verification (`PASS`)
- **Zero Lookahead Confirmed:** `K_PRIOR = 20` prior sessions (`priors_of`), `EMA10(TR)` seeded from prior session tail and updated strictly prior to bar `a`, `250d` / `60d` daily range stats (`ADR20<=Med`, `Prev<=60dMean`, `Prev<=67%ile`) computed strictly on `d_idx - 1` (`priorCompletedDays`), and `pace_cdf` computed strictly against prior-20-session same-ET-hour bar durations (`dur[a]`).
- **Next-Tick Entry & Intrabar Stop Physics Confirmed:** Entry occurs at `open[a+1]` (`+1 tick = 0.25 pt` slippage on entry, stop, and exit plus `$1.34` commission = `$2.34/MNQ` RT friction); intrabar stop check triggers if `low[j] <= stop_px` (long) or `high[j] >= stop_px` (short) before any bar-close `Z_ZERO` check.
- **Note on `Z_ZERO` Bar-Close vs Live Tick Execution:** `Z_ZERO` (`dir * Z_ROC10 <= 0`) is evaluated at bar `j` close (`close[j]`), whereas live `vacuumLiveOrders.js` currently uses a wall-clock timer (`HOLD = 30` bars / `expiresAtET`) plus resting stop order on Sierra Chart. Because fixed-horizon `H=20` (`+$9.86/tr` net, `3/3` thirds, `100th %ile vs CF`) and `H=30` (`+$7.68/tr` net, `3/3` thirds, `99.9th %ile vs CF`) also pass all gates under `ADR20<=Med + NotLondon`, Claude can wire `H=20` bar-close exit immediately in `shadow.py` without needing intrabar `Z_ROC10` state if simpler, or wire `Z_ZERO` at `2000V` bar close in `shadow.py`.

### 2. Interaction with Existing `2026-11-12` Live Gates in `vacuumLiveOrders.js`
- On `2026-11-12`, two `500V` Globex gates were wired into `server/services/vacuumLiveOrders.js`:
  1. `gbxRequireOpenLevel: true` (line 36, row 108 — requires an uncrossed `MONITOR_ONLY_BET_CLASSES` level fade in `active_setups` on the same session).
  2. `gbxRequireGapWith: true` (line 38, row 111 — suppresses `VACUUM_EXP_LONG` when Globex price is below `prev_rth_close` and `VACUUM_EXP_SHORT` when above `prev_rth_close`).
- **Decision Flag for Claude:** The `GBX 2000V` study (`ADR20<=Med + NotLondon` and `Prev<=60dMean + NotLondon`) was validated on standalone `2000V` vacuum triggers **without** requiring `gbxRequireOpenLevel` or `gbxRequireGapWith`. When running `GBX 2000V` in parallel `shadow.py` (`co-024` prospective collection), log `gbxRequireOpenLevel` and `gbxRequireGapWith` as passive tags in `ctx` rather than hard-blocking `2000V` shadow events, so the prospective `2000V` sample matches the validated research specification.

### 3. Calendar `2026` Standalone Contribution (`1 MNQ`, `$2.34` RT Drag Included)
- Across `2026-01-01 .. 2026-11-13` (using strict 250-day rolling daily range percentiles):
  - **`GBX 2000V | Prev<=67% + NotLondon (H=30)`:** `N = 100` trades, **`+$43.72/tr` (`+$4,371.90`)** (`Jul 9–Nov 13, 2026` live era: `N = 53` trades, **`+$77.67/tr`, `+$4,116.52`**).
  - **`GBX 2000V | Prev<=67% + US Pre 06:00–09:15 ET (H=30)`:** `N = 33` trades, **`+$18.71/tr` (`+$617.50`)** (`Jul 9–Nov 13, 2026` live era: `N = 21` trades, **`+$21.86/tr`, `+$459.08`**).
