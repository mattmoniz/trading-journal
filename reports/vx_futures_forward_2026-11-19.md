# 2026 Forward Test: Delayed `VX` Futures (`15-min` Lag + Term Structure + Roll Guard)

* **Pre-Registration:** `docs/VX_FUTURES_FORWARD_PREREG_20261119.md`
* **Script:** `scripts/backtest_vx_futures_forward_20261119.mjs` (`scratch/build_vx_1m_cache_20261119.py`)
* **Window:** `FORWARD` (`2026-06-15..2026-11-18`; `hr-023` sealed window untouched; replay scoring starts `2026-06-29` after 10-day rolling warmup)
* **Look Ledger:** `vx_futures_delayed_forward_20261119` (`FORWARD`, `5` counted tests, Holm-Bonferroni α = 0.10, 3,000 day-blocked bootstrap resamples)

---

## Executive Summary

Even with a strict **15-minute delay** and deterministic forward-only contract-roll guarding, **`VX` futures (`VX1` level and `VX2 - VX1` term structure)** reveal two clean, complementary effects across `2026` forward data:

1. **Delayed `VX1` predicts forward 30-min NQ turbulence (`T5`, PASSED `Holm p = 0.000`):** Across `2,147` checkpoints (`98` days), high delayed `VX1` precedes `+37.28 pts` (`[+21.54, +53.88]`) wider 30-minute NQ range overall, and holds inside matched `ATR15` buckets (`Mid ATR +19.57 pts`, `High ATR +30.67 pts`).
2. **`VX2 - VX1` term structure splits `AMT Tell` vs. `Liq Pull` in opposite directions:**
   * **`AMT Tell` (`T1`, `N=104`, `16` days — directional `<20` days):** Wins in **Steep Contango (`VX2 - VX1 >= P67`)** at **`+$18.56/trade`** vs loses in **Flat/Backwardated Stress (`<= P33`)** at **`-$31.74/trade`** (diff **`+$50.29/tr`**, 95% CI `[+$8.70, +$105.95]`, `Holm p = 0.059`).
   * **Bad-Refire Guard (`T2`):** Skipping `AMT Tell` refires after the 1st trade of the day when `VX2 - VX1 <= P33` AND `VX1 >= P67` cuts total loss from `-$2,002.50` (`104` trades) to `-$331.50` (`56` trades; `48` skipped), halving average daily give-back from peak (`$331.63 -> $160.25/day`; paired `+$104.44/day`, `[-$2.00, +$237.53]`, `p = 0.053`).
   * **`Liq Pull` RTH (`T3`, `N=629`, `96` days — PASSED `Holm p = 0.092`):** Opposite sign! Momentum burst continuation loses in **Steep Contango (`-7.71 pt/tr`)** and makes money in **Flat/Backwardated Stress (`+5.14 pt/tr`)** (diff **`-12.85 pt/tr`**, `[-24.72, -1.05]`). Real 9-day `vacuum_live_events` log shows the same RTH split (`-2.77 pt` contango vs `+8.40 pt` stress). Globex `Liq Pull` (`N=509`, `102` days) showed no separation (`-1.57 pt`, `p = 0.779`).
3. **`VaR` Drawdown Control alone (`T4`) cannot rescue an unfiltered negative-EV stream:** On raw unfiltered `Liq Pull` (`RTH+GBX`), both ATR-only and VX-floored VaR protected the `$2,000` limit (`0` breaches, `$1,933.50` max DD) only by hitting `VAR_VETO` permanently after trade #18 (`-$1,323.33` net). Strategy filtering (`T1–T3`) must come first before sizing.

---

## Detailed Results

| Test | Sample / Window | Group A | Group B | Difference (95% Day-Blocked CI) | Raw p | Holm p | Status |
|---|---|---|---|---|---|---|---|
| **T1: `AMT Tell` (`VX2 - VX1`)** | Real V1/split (`N=104`, `16d`, 10/28–11/18) | Steep Contango (`n=35`): **`+$18.56/tr`** | Stress/Flat (`n=57`): **`-$31.74/tr`** | **`+$50.29/tr`** `[+$8.70, +$105.95]` | `0.015` | `0.059` | **Directional Pass** (`<20` days) |
| **T2: `AMT Tell` Refire Guard** | Real V1/split (`16d`, paired) | Guard (`n=56`): **`-$331.50`** (`$160.25/d` GB) | Baseline (`n=104`): **`-$2,002.50`** (`$331.63/d` GB) | **`+$104.44/day`** `[-$2.00, +$237.53]` | `0.053` | `0.107` | **Borderline / Directional** (`<20` days) |
| **T3a: `Liq Pull` RTH (`VX2 - VX1`)** | Replay (`N=629`, `96d`, 06/29–11/18) | Steep Contango (`n=210`): **`-7.71 pt`** | Stress/Flat (`n=313`): **`+5.14 pt`** | **`-12.85 pt`** `[-24.72, -1.05]` | `0.031` | `0.092` | **PASSED** (`Holm < 0.10`) |
| **T3b: `Liq Pull` GBX (`VX2 - VX1`)** | Replay (`N=509`, `102d`, 06/29–11/18) | Steep Contango (`n=148`): `+0.19 pt` | Stress/Flat (`n=289`): `+1.76 pt` | `-1.57 pt` `[-11.91, +9.18]` | `0.779` | `0.779` | **NOT SHOWN** |
| **T4: `$2,000` Trailing-DD Sim** | Unfiltered `Liq Pull` (`N=1,138`) | VX Floor: `18` taken, `$1,933.50` DD, `0` breach | ATR Only: `18` taken, `$1,933.50` DD, `0` breach | Identical freeze at trade 18 (`-$1,323.33`) | n/a | n/a | **Account froze via `VAR_VETO`** |
| **T5: Matched-ATR Turbulence** | RTH 15m (`N=2,147`, `98d`) | High `VX1` (`n=760`) | Low `VX1` (`n=929`) | **`+37.28 pt`** `[+21.54, +53.88]` | `0.000` | `0.000` | **PASSED** (`Holm < 0.10`) |

### `T5` Matched-ATR Bucket Breakdown (Next 30-Min NQ Range, `VX1 >= P67` vs `<= P33`)
* **Low ATR (`75` days, `n=176` vs `423`):** `+10.39 pt` `[-0.17, +21.67]` (`p = 0.053`)
* **Mid ATR (`87` days, `n=261` vs `289`):** **`+19.57 pt`** `[+9.16, +30.24]` (`p = 0.000`)
* **High ATR (`88` days, `n=323` vs `217`):** **`+30.67 pt`** `[+7.21, +55.63]` (`p = 0.011`)

### Real 9-Day `vacuum_live_events` Cross-Check (`N=310`, `2026-11-09..2026-11-18`)
* **RTH (`net_stop25`):** Steep Contango `-2.77 pt` vs Stress/Flat `+8.40 pt` (matches `T3a` replay sign).
* **GBX (`net_stop25`):** Steep Contango `-4.59 pt` vs Stress/Flat `-15.04 pt` (`9` days only — thin sample).

---

## Causal Roll Dates Observed (`VXN26 -> VXQ26 -> VXU26 -> VXV26 -> VXX26 -> VXZ26`)
* `2026-06-19 18:00`: `VXN26 -> VXQ26` (Juneteenth low-volume crossover; `VXQ26` + `VXU26` active cleanly prior to `2026-06-29` score start)
* `2026-08-10 18:00`: `VXQ26 -> VXU26`
* `2026-09-11 18:00`: `VXU26 -> VXV26`
* `2026-10-09 18:00`: `VXV26 -> VXX26`
* `2026-11-11 18:00`: `VXX26 -> VXZ26`

## Next Steps
1. **Monitor `AMT Tell` (`V1/split`) to `N >= 20`–`30` days** under the pre-registered `T1`/`T2` split before deciding on live gating.
2. **Test a coupled `T4` Prop Simulation** using **regime-routed streams** (`AMT Tell` active in Contango + `Liq Pull` RTH active in Stress/Flat) rather than raw unfiltered trades, with its own forward verification.
