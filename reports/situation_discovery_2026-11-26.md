# Data-Driven Market-Mechanics Situation Discovery (J125)

**Date:** 2026-11-26  
**Look / Prereg / Claim:** Look `#576` (`situation_discovery_20261126`, `44` market-target tests) · [SITUATION_DISCOVERY_PREREG_20261126.md](../docs/SITUATION_DISCOVERY_PREREG_20261126.md) · Claim `situation_discovery_20261126` · [situation_discovery_2026-11-26.json](./situation_discovery_2026-11-26.json)  
**Scope & Hygiene:** Explore only (`implemented: false` on every surfaced lead; zero live order-path changes). Non-sealed history `2023-04-04..2025-05-16` + `2026-07-09..2026-11-25` (`625` trading days, `820,150` per-minute states; `2023-03-07..2023-04-03` & `2026-06-15..2026-07-08` strictly warmup). Sealed window `2025-05-17..2026-06-14` never read; nothing on/after `2026-11-26`; `12` `SIM_FORWARD_TEST` streams & `ODTE_ORB_* >= 2026-11-25` blind-masked. Does not duplicate J123 (`reports/setup_priority_conflicts_latest.json` univariate map): J125 clusters the joint 8-feature per-minute state space (adding `ES/NQ` 15s relative move intensity from Look `#568`, `range_so_far_z`, `vix1d_vix_pct_v2`, and `tod_frac`).

---

## Plain-English Summary: What Recurring Situations Exist & Where Setups Thrive

1. **Eleven stable, out-of-sample-replicated market-mechanics situations emerge without ever touching outcomes (`6` in RTH, `5` in Globex):**
   - **RTH (`KMeans K=6`, 5-fold day-block ARI `0.6886`, `243,416` minutes):**
     - `RTH_C0` (`18.5%` CONFIRM): Late morning (~`11:04 ET`), slow (`+0.50σ`) & decelerating (`+0.48σ`) 500V bars, mildly elevated velocity (`+0.33σ`).
     - `RTH_C1` (`19.4%` CONFIRM): Dead/quiet midday (~`12:00 ET`), very slow bars (`+0.98σ`), low 30m velocity (`-0.79σ`), low participation (`-1.05σ`), narrow range (`-0.88σ`), low 0DTE IV (`0.32`).
     - `RTH_C2` (`10.8%` CONFIRM): Midday acceleration burst (~`12:32 ET`), fast (`-0.86σ`) & speeding-up (`-1.10σ`) 500V bars.
     - `RTH_C3` (`12.0%` CONFIRM): Synchronized midday (~`12:45 ET`), slow bars (`+0.51σ`) with **ultra-tight ES/NQ 15s alignment (`es_nq_div15_z = -1.78σ`)**.
     - `RTH_C4` (`18.6%` CONFIRM): High-energy expansion (~`13:14 ET`), extreme 30m velocity (`+2.02σ`), wide range (`+1.78σ`), heavy participation (`+1.55σ`), high 0DTE IV (`0.76`).
     - `RTH_C5` (`20.8%` CONFIRM): Afternoon/close (~`14:39 ET`), slow bars (`+0.61σ`), normal range/participation.
   - **Globex (`KMeans K=5`, 5-fold day-block ARI `0.9418`, `576,734` minutes):**
     - `GLX_C0` (`13.3%` CONFIRM): Tight ES/NQ 15s alignment (`-1.79σ`), slow bars (`+0.67σ`), light participation (`-0.31σ`).
     - `GLX_C1` (`28.8%` CONFIRM): Slow (`+0.66σ`) & decelerating (`+0.36σ`) bars on **high-0DTE-IV (`0.75`)** nights with normal/narrow range (`-0.11σ`).
     - `GLX_C2` (`13.5%` CONFIRM): Fast (`-0.94σ`) & accelerating (`-1.16σ`) 500V burst with elevated 30m velocity (`+0.53σ`).
     - `GLX_C3` (`17.2%` CONFIRM): Stretched overnight expansion: fast bars (`-0.48σ`), extreme 30m velocity (`+2.14σ`), wide range (`+2.20σ`), extreme participation (`+2.08σ`), high 0DTE IV (`0.76`).
     - `GLX_C4` (`27.2%` CONFIRM): Quiet low-IV night: slow bars (`+0.83σ`), low participation (`-0.54σ`), narrow range (`-0.62σ`), low 0DTE IV (`0.23`).

2. **Market behavior on CONFIRM (`313` days, `44` tests, `BH q = 0.10`):**
   - **Volatility/range expansion is strongly predictable beyond time-of-day (`17/22` range tests pass BH `q = 0.10`), whereas naked 15m/60m directional continuation is NOT (`0/22` persistence tests pass BH):**
     - `RTH_C4` delivers **`+37.09 pts`** next-15m range (`99.2` vs `~62.1` TOD placebo, `BH q=0.0031`, Era 1 `+32.32` / Era 2 `+45.60`) and **`+64.73 pts`** next-60m range (`185.9` vs `~121.2`, `BH q=0.0031`, both eras positive).
     - `GLX_C3` delivers **`+17.51 pts`** next-15m range (`50.4` vs `~32.9`, `BH q=0.0031`, Era 1 `+12.46` / Era 2 `+28.68`) and **`+32.55 pts`** next-60m range (`99.0` vs `~66.4`, `BH q=0.0031`, both eras positive).
     - `RTH_C1` compresses next-15m range by **`-20.49 pts`** and next-60m range by **`-36.86 pts`** (`BH q=0.0031`, both eras negative).

3. **Which situations the system's setups thrive in (`fire_sim` LIVE `2026-07-09..2026-11-25`, `9,711 / 9,759` primaries matched, `N >= 20` only, LEADS ONLY):**
   - **BH-surviving positive lead (`q = 0.071`, `3 / 71` `unit_dir × cluster` tests pass BH):**
     - **`LEVEL|GLOBEX_LEVEL|LONG|RTH` in `RTH_C3` (`slow bars + tight ES/NQ 15s sync -1.78σ`):** **`N=25` (`14` days), `+$34.98/trade` (`72.0%` WR, `+$874.50` net, `CI80 [+$23.00, +$48.88]`, `p=0.0010`, `BH q=0.071`, `thirds_same_sign=True`, `top5=0.580`)** — beating its own RTH baseline (`+$6.24/tr`) by **`+$28.74/trade`** (`paired in-minus-out = +$37.57/day, p=0.003`).
   - **Strongest regime-contrast leads (`CI80 > 0` & `thirds_same_sign=True`, exploratory — did not survive 71-test BH):**
     - **`POC_ROTATION_JOIN|SHORT|GLX` thrives in `GLX_C2` (`fresh fast/accelerating bars`):** `N=22`, **`+$90.23/tr`** (`45.5%` WR, `CI80 [+$7.84, +$189.63]`, `3rds=True`, `top5=0.761`, `q=0.448`), whereas in **`GLX_C3` (`already-stretched wide-range/decelerating`)** it loses **`-$49.43/tr`** (`N=27`, `18.5%` WR, `p=0.0060`, `q=0.106`, `in-out=-$49.76 p=0.026`).
     - **`LEVEL|VALUE_FADE|LONG|GLX` thrives in `GLX_C1` (`slow, high 0DTE IV`):** `N=143`, **`+$13.62/tr`** (`43.4%` WR, `CI80 [+$0.67, +$24.43]`, `3rds=True`, `top5=0.352`, `q=0.543`) vs losing **`-$20.75/tr`** in **`GLX_C4` (`quiet low-IV night`)** (`N=69`, `31.9%` WR, `3rds=True`, `q=0.355`).
     - **`LEVEL|VALUE_FADE|SHORT|GLX` thrives in `GLX_C4` (`N=98, +$14.97/tr, 51.0% WR, 3rds=True, top5=0.421`) and `GLX_C3` (`N=143, +$12.91/tr, 42.7% WR, 3rds=True, top5=0.342`).**
   - **BH-surviving avoidance leads:** `AMT_TELL|LONG|RTH` in `RTH_C4` (`N=37`, `-$86.00/tr`, `5.4%` WR, `q=0.071`, heavily day-clustered `top5=0.968`) and `VWAP_RECLAIM|SHORT|RTH` in `RTH_C0` (`N=24`, `-$30.44/tr`, `25.0%` WR, `q=0.095`, `top5=0.767`).

---

## 1. Outcome-Blind Clustering & Discovery-to-Confirm Stability

| Track | Selected Model | 5-Fold Day-Block ARI | Silhouette | Min Cluster Share | DISCOVERY Days | CONFIRM Days |
|---|---|---:|---:|---:|---:|---:|
| `RTH` (`243,416` min) | `KMeans (K=6)` | `0.6886` (`min 0.4448`) | `0.1180` | `10.94%` | `312` (`2023-04-04..2024-07-02`) | `313` (`2024-07-03..2025-05-16` + `2026-07-09..11-25`) |
| `GLX` (`576,734` min) | `KMeans (K=5)` | `0.9418` (`min 0.9141`) | `0.1459` | `13.60%` | `312` | `313` |

### Cluster Centroids (DISCOVERY -> CONFIRM Replication)
| Cluster | Disc Share | Conf Share | `dur_z` | `accel_3_z` | `vel_30m_z` | `range_z` | `vix1d_pct` | `vol_rel_z` | `tod_frac` | `es_nq_div15_z` | Plain-Words Situation |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `RTH_C0` | 20.8% | 18.5% | +0.52 | +0.48 | +0.35 | +0.27 | 0.58 | +0.30 | 0.24 | +0.35 | Late morning (11:04), slow/decelerating |
| `RTH_C1` | 18.3% | 19.4% | +0.97 | +0.30 | -0.83 | -1.00 | 0.28 | -1.21 | 0.39 | +0.01 | Dead midday (12:00), slow, low vel/vol/range/IV |
| `RTH_C2` | 10.9% | 10.8% | -0.87 | -1.07 | +0.22 | -0.11 | 0.44 | +0.10 | 0.47 | +0.28 | Midday burst (12:32), fast & accelerating |
| `RTH_C3` | 12.8% | 12.0% | +0.50 | +0.20 | +0.08 | -0.04 | 0.47 | +0.04 | 0.50 | -1.77 | Midday (12:45), slow, tight ES/NQ 15s sync |
| `RTH_C4` | 14.7% | 18.6% | -0.13 | +0.19 | +1.92 | +1.34 | 0.69 | +1.60 | 0.58 | +0.18 | Expansion (13:14), high vel/vol/range/IV |
| `RTH_C5` | 22.5% | 20.8% | +0.59 | +0.27 | -0.02 | -0.17 | 0.44 | -0.07 | 0.80 | +0.31 | Afternoon/close (14:39), slow bars |
| `GLX_C0` | 13.6% | 13.3% | +0.63 | +0.22 | -0.19 | -0.35 | 0.46 | -0.37 | 0.47 | -1.89 | Overnight slow, tight ES/NQ 15s sync |
| `GLX_C1` | 28.3% | 28.8% | +0.65 | +0.35 | -0.07 | -0.25 | 0.75 | -0.25 | 0.49 | +0.33 | Overnight slow/decelerating, high 0DTE IV |
| `GLX_C2` | 13.9% | 13.5% | -1.05 | -1.16 | +0.62 | +0.09 | 0.46 | +0.11 | 0.51 | +0.23 | Overnight fast & accelerating, elevated vel |
| `GLX_C3` | 15.4% | 17.2% | -0.43 | +0.32 | +1.80 | +1.97 | 0.59 | +2.04 | 0.51 | +0.18 | Stretched overnight expansion, high vel/vol/range |
| `GLX_C4` | 28.8% | 27.2% | +0.77 | +0.30 | -0.37 | -0.54 | 0.18 | -0.58 | 0.52 | +0.28 | Quiet low-IV night, slow, low participation |

---

## 2. Part (a) — CONFIRM Market Targets vs TOD-Matched Random Minutes (`17 / 44` BH Survivors at `q = 0.10`)

### Range Targets (`range_15m`, `range_60m` in points)
| Cluster | `15m` Raw | `15m` Excess vs TOD (`CI80`) | `15m` Era1 / Era2 | `15m` BH `q` | `60m` Raw | `60m` Excess vs TOD (`CI80`) | `60m` Era1 / Era2 | `60m` BH `q` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `RTH_C0` | 82.66 | +2.75 [-0.30, +5.66] | -5.26 / +19.40 | 0.509 | 156.35 | +8.34 [+1.62, +15.49] | -5.78 / +37.67 | 0.268 |
| `RTH_C1` | 49.15 | **-20.49** [-21.95, -18.99] | -23.10 / -13.58 | **0.003** | 95.36 | **-36.86** [-40.09, -33.63] | -40.59 / -26.97 | **0.003** |
| `RTH_C2` | 60.62 | **-4.26** [-5.92, -2.55] | -9.25 / +5.92 | **0.011** | 116.55 | **-8.76** [-12.35, -5.21] | -17.97 / +10.02 | **0.006** |
| `RTH_C3` | 56.96 | **-7.48** [-8.98, -5.99] | -11.02 / +0.47 | **0.003** | 111.74 | **-13.11** [-16.36, -9.91] | -19.91 / +2.29 | **0.003** |
| `RTH_C4` | 99.19 | **+37.09** [+29.21, +44.97] | +32.32 / +45.60 | **0.003** | 185.90 | **+64.73** [+51.29, +79.56] | +54.42 / +82.98 | **0.003** |
| `RTH_C5` | 44.25 | **-9.98** [-11.47, -8.51] | -11.02 / -7.68 | **0.003** | 85.98 | **-19.41** [-22.31, -16.37] | -21.18 / -15.55 | **0.003** |
| `GLX_C0` | 26.78 | **-6.08** [-7.01, -5.13] | -11.56 / +6.77 | **0.003** | 55.09 | **-11.34** [-13.19, -9.36] | -22.29 / +14.32 | **0.003** |
| `GLX_C1` | 32.95 | +0.04 [-1.59, +1.68] | -6.97 / +14.75 | 0.975 | 68.29 | +1.69 [-1.64, +5.14] | -12.21 / +30.88 | 0.766 |
| `GLX_C2` | 35.10 | **+2.45** [+1.12, +3.73] | -5.65 / +15.70 | **0.029** | 68.77 | +2.37 [-0.34, +5.17] | -13.81 / +28.79 | 0.509 |
| `GLX_C3` | 50.36 | **+17.51** [+13.58, +21.51] | +12.46 / +28.68 | **0.003** | 98.95 | **+32.55** [+23.85, +41.38] | +23.13 / +53.46 | **0.003** |
| `GLX_C4` | 23.81 | **-9.34** [-10.48, -8.20] | -14.48 / +2.77 | **0.003** | 48.96 | **-18.11** [-20.52, -15.75] | -28.97 / +7.45 | **0.003** |

*(Direction persistence `persist_15m` and `persist_60m`: `0 / 22` tests passed BH `q = 0.10`; largest non-BH leans were `GLX_C2` `persist_60m = -1.16 pts` [`q=0.225`, Era1 `-0.79` / Era2 `-1.75`] and `RTH_C5` `persist_60m = -2.11 pts` [`q=0.343`, Era1 `-2.24` / Era2 `-1.83`].)*

---

## 3. Part (b) — `fire_sim` LIVE Setup Scorecard by Cluster (`2026-07-09..2026-11-25`, `N >= 20` Only)

### Cluster-Level Aggregate (`9,711 / 9,759` Clean Primaries Matched)
| Cluster | N | Days | `$/trade` | WR % | Net $ | `CI80` | `top5` | 3rds Same | BH `q` |
|---|---:|---:|---:|---:|---:|---|---:|---|---:|
| `GLX_C2` | 587 | 80 | +$3.58 | 41.7% | +$2,098.75 | [-$3.52, +$11.17] | 0.256 | False | 0.962 |
| `GLX_C0` | 203 | 63 | +$2.85 | 35.5% | +$579.00 | [-$9.93, +$16.13] | 0.309 | False | 0.974 |
| `GLX_C4` | 325 | 37 | -$0.28 | 44.9% | -$90.45 | [-$6.55, +$6.39] | 0.398 | False | 0.974 |
| `GLX_C3` | 435 | 49 | -$0.42 | 39.8% | -$184.20 | [-$9.51, +$8.64] | 0.395 | False | 0.974 |
| `RTH_C5` | 887 | 73 | -$0.86 | 44.1% | -$766.50 | [-$3.35, +$1.56] | 0.252 | False | 0.962 |
| `RTH_C1` | 812 | 46 | -$1.03 | 43.0% | -$832.75 | [-$4.88, +$2.71] | 0.329 | False | 0.962 |
| `RTH_C3` | 772 | 88 | -$1.51 | 41.5% | -$1,168.00 | [-$5.58, +$2.99] | 0.199 | False | 0.962 |
| `RTH_C0` | 1,920 | 80 | -$2.87 | 37.6% | -$5,519.60 | [-$5.57, -$0.15] | 0.204 | False | 0.495 |
| `RTH_C4` | 2,097 | 49 | -$2.97 | 38.1% | -$6,224.70 | [-$5.55, -$0.22] | 0.416 | True | 0.495 |
| `RTH_C2` | 1,082 | 93 | -$3.81 | 39.6% | -$4,125.30 | [-$7.48, -$0.30] | 0.185 | True | 0.495 |
| `GLX_C1` | 591 | 55 | -$10.88 | 39.8% | -$6,428.40 | [-$18.96, -$1.74] | 0.321 | True | 0.495 |

### Selected `unit_dir × Cluster` Highlights (`71` `N >= 20` Cells Evaluated; `3` BH Survivors at `q = 0.10`)
| `unit_dir` | Cluster | N | Days | `$/trade` | Base EV | WR % | `CI80` | `top5` | 3rds Same | BH `q` | Status |
|---|---|---:|---:|---:|---:|---:|---|---:|---|---|---|
| `LEVEL\|GLOBEX_LEVEL\|LONG\|RTH` | `RTH_C3` | 25 | 14 | **+$34.98** | +$6.24 | 72.0% | [+$23.00, +$48.88] | 0.580 | True | **0.071** | **BH LEAD (`implemented: false`)** |
| `POC_ROTATION_JOIN\|SHORT\|GLX` | `GLX_C2` | 22 | 19 | +$90.23 | +$20.02 | 45.5% | [+$7.84, +$189.63] | 0.761 | True | 0.448 | Regime contrast lead |
| `LEVEL\|VALUE_FADE\|SHORT\|GLX` | `GLX_C4` | 98 | 31 | +$14.97 | +$4.54 | 51.0% | [+$3.38, +$29.12] | 0.421 | True | 0.371 | Exploratory lead |
| `LEVEL\|VALUE_FADE\|LONG\|GLX` | `GLX_C1` | 143 | 39 | +$13.62 | +$1.92 | 43.4% | [+$0.67, +$24.43] | 0.352 | True | 0.543 | Regime contrast lead |
| `LEVEL\|VALUE_FADE\|SHORT\|GLX` | `GLX_C3` | 143 | 34 | +$12.91 | +$4.54 | 42.7% | [+$2.29, +$23.77] | 0.342 | True | 0.448 | Exploratory lead |
| `LEVEL\|VALUE_FADE\|LONG\|GLX` | `GLX_C4` | 69 | 26 | -$20.75 | +$1.92 | 31.9% | [-$34.59, -$7.56] | 0.397 | True | 0.355 | Regime contrast bleed |
| `LEVEL\|GLOBEX_LEVEL\|SHORT\|GLX` | `GLX_C0` | 45 | 29 | -$26.40 | -$4.05 | 22.2% | [-$43.21, -$9.64] | 0.293 | True | 0.355 | Exploratory bleed |
| `VWAP_RECLAIM\|SHORT\|RTH` | `RTH_C0` | 24 | 11 | **-$30.44** | -$9.64 | 25.0% | [-$47.84, -$16.03] | 0.767 | False | **0.095** | BH avoidance lead |
| `STRUCTURE\|CONTINUATION_LEGACY\|NA\|RTH` | `RTH_C0` | 54 | 23 | -$38.44 | +$1.91 | 38.9% | [-$69.70, -$14.65] | 0.479 | True | 0.335 | Exploratory bleed |
| `POC_ROTATION_JOIN\|SHORT\|GLX` | `GLX_C3` | 27 | 17 | -$49.43 | +$20.02 | 18.5% | [-$79.70, -$22.09] | 0.639 | False | 0.106 | Regime contrast bleed |
| `AMT_TELL\|LONG\|RTH` | `RTH_C4` | 37 | 7 | **-$86.00** | -$84.12 | 5.4% | [-$105.05, -$56.07] | 0.968 | False | **0.071** | BH bleed (7d clustered) |

*(At individual `setup_type × cluster` granularity, `99` `N >= 20` cells were evaluated and `0 / 99` passed BH `q = 0.10`; top unadjusted cell: `POC_ROTATION_JOIN_SHORT` in `GLX_C2` `+$90.23/tr` `N=22`, `PD_POC_FADE_LONG` in `GLX_C1` `+$15.83/tr` `N=41`.)*

---

## 4. Candidate Leads (`implemented: false`, Never Live)

1. **`LEVEL|GLOBEX_LEVEL|LONG|RTH` gated to / weighted toward `RTH_C3` (`slow bars + tight ES/NQ 15s sync`):** Top BH-surviving positive lead (`N=25`, `+$34.98/tr`, `72.0%` WR, `BH q=0.071`, `thirds_same_sign=True`). Worth a frozen forward shadow tag checking whether `es_nq_div15_z` tight-sync adds incremental edge beyond J123's `SLOWING_DOWN` / `SLOW_GE_P1` alone.
2. **`POC_ROTATION_JOIN|SHORT|GLX` in `GLX_C2` (`fast/accelerating`) vs skip in `GLX_C3` (`already-stretched wide-range/decelerating`):** `+139.66/tr` spread (`+$90.23` vs `-$49.43`), candidate for a separate frozen Globex challenger prereg (`implemented: false`).
3. **`LEVEL|VALUE_FADE|LONG|GLX` avoid `GLX_C4` (`quiet low-IV nights`, `-$20.75/tr`) / favor `GLX_C1` (`+$13.62/tr`)**; **`VWAP_RECLAIM|SHORT|RTH` avoid `RTH_C0` (`BH q=0.095`)**.
