# Statistical Edge Model v3 — NQ Diagnostic Arms, T5A Alpha Decomposition & Feature-Bug Impact

- **Date:** 2026-12-01 (~16:02 ET)
- **Scope:** Spent NQ development data (`tests = 0`, `2019-12-14..2026-11-30`) + synthetic HTF power simulations. **ZERO ES outcomes touched. ZERO repo code files modified.**
- **Reproducible scripts & outputs:**
  - `train_v3.py --root NQ --phase describe --arm <arm>` → `scratch/stat_model/v3/v3_NQ_describe_<arm>.json`
  - `t5a_size.py --root NQ` → `scratch/stat_model/v3/t5a_size_NQ.json` (`look 699`, `tests = 0`)
  - `scratch/v3_review_20261201/nq_t5a_and_bug_impact.py` → `scratch/v3_review_20261201/nq_t5a_and_bug_impact.json`
  - `scratch/v3_review_20261201/htf_prereg_power_sim.py` → `scratch/v3_review_20261201/htf_prereg_power_sim.json`

---

## 1. NQ v3 Describe Arms (Prereg Section 7 I — Diagnostic Only, Never Selects for ES)

All arms run under `fire_rule.json` (`rule = "demean"`), plus two test-only diagnostics re-firing saved undemeaned `s_raw` from `full`:

| Arm | Features | `PASS_v3` | `ic_hour` (`pA`) | `ic_fresh` | `gain_fwd` (`pB`) | `gain_fresh` | STRESS R | REALISTIC R | Trades | `between_var` |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`full`** | 149 | `False` | +0.0113 (0.1166) | +0.0115 | +0.0163 (0.0367) | +0.0171 | -0.0004 | +0.0022 | 4,182 | 0.325 |
| **`no_htf`** | 124 | **`True`** | **+0.0233 (0.0051)** | **+0.0229** | **+0.0222 (0.0128)** | **+0.0310** | **+0.0049** | **+0.0089** | 4,078 | 0.341 |
| **`no_htf_v2md`** | 120 | **`True`** | **+0.0201 (0.0134)** | **+0.0232** | **+0.0245 (0.0059)** | **+0.0229** | **+0.0072** | **+0.0080** | 4,091 | 0.336 |
| **`rolling_only`** | 109 | **`True`** | **+0.0195 (0.0167)** | **+0.0234** | **+0.0154 (0.0377)** | **+0.0273** | -0.0012 | +0.0021 | 4,516 | 0.273 |
| **`no_clock`** | 145 | `False` | +0.0099 (0.1590) | +0.0094 | +0.0158 (0.0442) | +0.0221 | -0.0021 | +0.0020 | 4,195 | 0.348 |
| **`raw_s`** (demeaned) | 149 | `False` | +0.0113 (0.1166) | +0.0115 | +0.0216 (0.0385) | +0.0250 | +0.0048 | +0.0099 | 3,160 | 0.325 |
| *[diag] `s_raw` + `ms_z`* | 149 | — | +0.0189 (0.0282) | +0.0112 | +0.0180 (0.0334) | +0.0146 | +0.0074 | — | — | 0.497 |
| *[diag] `s_raw` + `raw_thr`* | 149 | — | +0.0189 (0.0282) | +0.0112 | +0.0236 (0.0486) | +0.0190 | +0.0088 | — | — | 0.497 |

### Key Takeaways from NQ Arms
1. **All-hours intraday direction skill IS present on NQ — including fresh RTH:** `no_htf` reaches `ic_fresh = +0.0229`, `gain_fresh = +0.0310` (and `rolling_only` reaches `ic_fresh = +0.0234`, `gain_fresh = +0.0273`), with slightly positive STRESS & REALISTIC net R (`+0.0049` / `+0.0089` for `no_htf`, `+0.0072` / `+0.0080` for `no_htf_v2md`).
2. **Why `full` lost half of `no_htf`'s IC (`+0.0233 -> +0.0113`):** Training trees with 19 slow multi-day `htf_*` features lets LightGBM spend splits on slow day-level patterns that `demean_s` immediately strips out, injecting intraday variance while starving intraday splits.
3. **Top-5 features by gain expose our exact bug targets:**
   - `full`: `gap_adr` (**#1**, `252.5`), `min_since_rth_open` (`189.1`), `cot_es_lev_chg` (**#3**, `181.7`), `min_since_high` (`179.1`), `vix_vxn` (`168.9`).
   - `no_htf`: `gap_adr` (**#1**, `287.3`), `min_since_rth_open` (`235.3`), `min_since_high` (`223.7`), `cot_es_lev_chg` (`197.4`), `adr_regime` (`196.8`).
   - `rolling_only`: `min_since_high` (`302.1`), `min_to_halt` (**#2**, `261.3`), `htf_min_since_hi_5d` (`232.0`), `vix_chg1` (`201.5`), `cot_es_lev_chg` (`199.4`).
4. **Strict prereg discipline (Section 7 I):** ES MUST still run `full` only — never substitute `no_htf` on ES. If `full` struggles on ES, `no_htf` / `rolling_only` are documented candidates for a forward-tested v4.

---

## 2. Exact Impact of Fixing the 5 Feature/COT Bugs on NQ `v3 full`

In-memory patch (`gap_adr` + `open_vs_prior_value` roll masking: `1,168` rows; `vwap_sess_slope_15` `msess < 15`: `588` rows; `min_to_halt` pre-2021-06-28 early closes: `325` rows; `cot_*` 2023 ION delay: `2,027` rows):

- **Prediction & trade shift:** `s_corr = 0.9580`, `side_agree = 89.35%`, `max |Δs| = 0.2319`, **`trade_jaccard = 0.4008`** (`4,182` → `4,160` trades).
- **Metric shift (every single NQ metric improved):**
  - `ic_hour`: `+0.0113` (`p = 0.1166`) → **`+0.0146` (`p = 0.0654`)**
  - `gain_fwd`: `+0.0163` (`p = 0.0367`) → **`+0.0188` (`p = 0.0238`)**
  - `ic_fresh`: `+0.0115` → **`+0.0159`**
  - `gain_fresh`: `+0.0171` → **`+0.0259`**
  - `mean_R_STRESS`: `-0.0004` → **`+0.0015`**
  - `mean_R_REALISTIC`: `+0.0022` → **`+0.0078`**

**Conclusion for Opus:** Because `gap_adr` is #1 by gain, `cot_es_lev_chg` is #3, and `min_to_halt` is #2 in `rolling_only`, these bugs materially affect model splits (`trade_jaccard = 0.40`). Recommend patching before the ES look.

---

## 3. T5A NQ All-Hours Move-Size Forecast & Nonlinear-Baseline Decomposition

- **`t5a_size_NQ.json` (`look 699`, `PASS = True`):**
  - **Fresh-day RTH (`n = 42,993`, `1,749` days):** `rel_mse = +6.58%` (`2020–2022: +2.32%`, `2023–2026: +9.70%`), `ic = 0.691` vs `0.662` (`+0.029`, halves `+0.0143` / `+0.0412`), `DM z = 7.92`, `p = 0.0`.
  - **All-hours (`n = 74,300`):** `rel_mse = +10.11%`, `ic = 0.793` vs `0.769` (`+0.024`), `DM z = 11.85`, `p = 0.0`.

### Separating Baseline Nonlinearity (`LGB_XSTRONG_8`) from True New Feature Alpha (`LGB_ALL_149 vs LGB_XSTRONG_8`)

| Population | N | `LGB149 vs OLS` | `LGB8 vs OLS` (nonlinearity) | **`LGB149 vs LGB8` (pure new alpha)** |
|---|---:|---:|---:|---:|
| **`fresh_day_RTH`** | 42,993 | +6.58% (`z = 7.92`) | **-0.30%** (zero artifact) | **+6.86% (`z = 7.31`)** |
| **`globex_v2pop`** | 31,307 | +14.17% (`z = 13.52`) | +5.69% | **+8.99% (`z = 8.22`)** |
| **`all_hours`** | 74,300 | +10.11% (`z = 11.85`) | +2.49% | **+7.82% (`z = 8.29`)** |

- **Fresh RTH by ET hour (`LGB149 vs LGB8`):** Positive in **all 7 RTH hours** — `09 ET: +10.9%`, `10 ET: +5.7%`, `11 ET: +5.5%`, `12 ET: +4.5%`, `13 ET: +1.8%`, `14 ET: +11.4%`, `15 ET: +13.2%`.
- **Conclusion:** T5/T5A's move-size forecast is **100% genuine incremental feature alpha** in both RTH (`+6.86%`, `z = 7.31`) and Globex (`+8.99%`, `z = 8.22`).

---

## 4. Synthetic HTF Direction Power & Drift Audit (`htf_prereg_power_sim.py`)

Summary of key empirical findings supporting `reports/htf_prereg_proposed_revision_2026-12-01.md`:
- **NQ next-day (`1,380`-bar) return moments (`1,799` test days):** `mean = +0.0314 ADR20/day`, `SD = 0.5871`, `AC(1) = +0.1871`, `SE_HAC20 = 0.0161 ADR20`.
- **Grid fragility:** Deleting 1 single bar shifts `100%` of later timestamps under raw `bar_index % 240` (`0.0%` match); weekly Sunday-reopen anchor keeps all 23 ET hours well-populated (`353–644` blocks/hour) and self-heals weekly.
- **Drift bias on synthetic random walks (`mu = +0.032/day`, `20` seeds):** `always_long` averages `+0.0262/day` (vs `mom20` `+0.0015`, `mr5` `-0.0066`) and beats `mom20` `6/20` (`30%`) and `mr5` `7/20` (`35%`) with zero edge.
- **Overfitting & plant power (`5` seeds each):**
  - Draft `v2_lgb_400` (`null`): `train R² = +0.3106` vs `test R² = -0.0673`; passes **`0/5`** at `+0.05 ADR20` on both `ret5d` and `vwap20`.
  - Regularized `reg_lgb_100` (`leaves=7`, `min_child=400`, `reg_lambda=25`, weight `1/6`): `train R² = +0.0603` vs `test R² = -0.0097`; doubles OOS IC (`+0.0641` vs `+0.0300` at `ret5d +0.10`, Gate A `5/5`; `+0.0776` vs `+0.0380` at `vwap20 +0.10`, Gate A `4/5`).
  - **Baseline collision discovered:** Even at `+0.10 ADR20`, `vwap20` gets `0/5` on draft Gate B because `sign(z_vwap20d)` correlates strongly with baseline `(a) sign(htf_ret_20d)`, giving baseline `(a)` the planted edge.

---

## 5. T5A Feature Attribution & Anti-Leakage Verification (`v3_forward_parity_and_t5a_audit.py`)

- **Top 10 fresh-RTH features by mean `|TreeSHAP|` (100% legit volatility/structure/VIX inputs, zero leakage):**
  `rv_30` (`0.0991`), `rv_15` (`0.0745`), `x1` (`0.0564`), `rv_sess` (`0.0423`), `msess` (`0.0275`), `rv_60` (`0.0219`), `vix9d_vix` (`0.0171`), `d_sess_high` (`0.0170`), `adr_regime` (`0.0169`), `vix_chg5` (`0.0163`).
- **Single-group incremental MSE gain over nonlinear `LGB_XSTRONG_8`:**

| Feature Group | Columns | Fresh RTH Gain | Globex Gain | All-Hours Gain |
|---|---:|---:|---:|---:|
| **`V3_HTF_ROLL`** | 26 | +4.62% | **+9.49%** | **+6.81%** |
| **`LEVELS_STRUCTURE`** | 33 | **+5.42%** | +6.67% | +5.98% |
| **`FLOW_TICKS_PACE`** | 24 | +5.02% | +6.04% | +5.48% |
| **`VOL_RANGE`** | 12 | +3.97% | +4.34% | +4.14% |
| **`CLOCK`** | 4 | +1.67% | +5.21% | +3.26% |
| **`CROSS_MARKET`** | 10 | +1.43% | +2.83% | +2.06% |
| **`VIX_VX`** | 12 | +1.80% | +2.04% | +1.91% |
| **`CALENDAR`** | 13 | +2.38% | -0.21% | +1.21% |
| **`COT`** | 15 | -1.16% | -1.07% | -1.12% |

---

## 6. Sandboxed v3 Forward-Shadow Replay Parity (`NQ 2026-09-01..2026-11-27`, 62 sessions, 3,507 events)

- **Unmodified `forward_model_v3.py`:** **HARD FAIL** (`PARITY FAILED NQ 2026: s_corr = 0.794, side_agree = 71.6%`; compares raw `s` against demeaned `D.s`).
- **With Patch 6 (`D.s_raw`):** `s_corr = 1.000000`, `side_agree = 1.000000`, `max_abs_diff = 1.39e-17`.
- **Unmodified `forward_shadow_v3.py` (`60`-session lookback):** `s_max_diff = 0.0`, **`thr_max_diff = 0.0155`**, `139 / 175` trades matched (**`trade_jaccard = 0.6985`**).
- **With Patch 7 (`2 * V.TRAIL_SESSIONS + 1` = `121`-session lookback):** **`s_max_diff = 2.72e-15`, `thr_max_diff = 3.41e-15`, `crossing_agree = 1.00000`, `175 / 175` exact trades matched (`trade_jaccard = 1.00000`)**.

---

## 7. Patched-Features NQ v3 DRY Spot-Check & Revised HTF Synthetic DRY (`htf_revised_dry_and_patched_v3_dry.py`)

### Patched-Features NQ v3 DRY Spot-Check (5 shuffles + 5 `+0.03 R` plants in memory, ZERO v3 files touched)
- **Result:** **`0 / 5` shuffles passed** (`s351..s355`), **`5 / 5` `+0.03 R` `delta_15` plants passed** (`s356..s360`: every plant `pA = 0.0001`, `pB = 0.0003..0.0298`, `ic = +0.0438..+0.0535`, `gain = +0.0154..+0.0275`).
- Confirms Priority 1 feature/COT patches keep v3 DRY Round 2 calibration rock-solid.

### Synthetic DRY Verification of Proposed HTF Direction Revision (`reg_lgb_100` + `w=1/6` + drift-centered `s_lean`)
| Scenario (`mu = +0.032/day`, `SD = 0.59/day`) | `AB_raw3` (vs mom/mr5/long) | **`AB_centered` (Recommended)** | Gate A (`s_lean`) | `mean_ic` | `ret_centered` | `long%` (raw / cen) |
|---|---:|---:|---:|---:|---:|---:|
| `null_drift0032` (10) | **0 / 10** | **0 / 10** | 0 / 10 | -0.0012 | +0.0005 | 64.9% / **50.7%** |
| `orth_008` (`+0.08 ADR20`, 5) | 0 / 5 | **4 / 5** | 4 / 5 | +0.0507 | +0.0333 | 67.0% / **49.6%** |
| `orth_010` (`+0.10 ADR20`, 5) | 3 / 5 | **5 / 5** | 5 / 5 | +0.1078 | +0.0644 | 61.5% / **48.4%** |
| `orth_012` (`+0.12 ADR20`, 5) | **5 / 5** | **5 / 5** | 5 / 5 | +0.1279 | +0.0743 | 64.2% / **51.0%** |

- **Verified:** Drift-centered `s_lean = pred - trailing_60d_mean(pred)` with drift-centered Gate B achieves **`0/10` nulls** and detects orthogonal slow leans from **`+0.08 ADR20` (`4/5`)** and **`+0.10 ADR20` (`5/5`)**.

---

## 8. Exploratory NQ Hypothesis: Gating `v3` Directional Fires by `T5A` Range Forecast & Conviction (`nq_v3_plus_t5a_explore.py`)

**STRICTLY EXPLORATORY (NQ spent dev data only; ZERO ES outcomes touched; all cutoffs strictly causal trailing 60-session percentiles, no static thresholds).** Must be pre-registered before testing on ES or forward data (remember `T2` top-5% looked strong on NQ `+0.092 R` but failed on ES `-0.036 R`).

| Arm & Filter (NQ OOS `2019-12-14..2026-11-30`) | 7y Trades | 7y REAL R (`H1` / `H2`) | 7y STRESS R | 1y REAL (`$2k` start, 1 MNQ) | 1y Max DD | 1y Min Eq |
|---|---:|---:|---:|---:|---:|---:|
| `full` baseline `15%` | 4,182 | +0.0022 (-0.0087 / +0.0102) | -0.0004 | -$610 (n=667) | $12,462 | -$1,796 |
| `full` + **`t5a_HIGH_top25pct`** | 1,234 | **+0.0341 (+0.0130 / +0.0473)** | **+0.0280** | **$7,123** (n=194) | $2,723 | **$2,000** |
| `full` + `t5a_LOW_bot50pct` | 2,102 | -0.0112 (-0.0112 / -0.0113) | -0.0148 | -$4,484 (n=327) | $8,162 | -$4,484 |
| `no_htf` baseline `15%` | 4,078 | +0.0089 (-0.0018 / +0.0168) | +0.0049 | $652 (n=660) | $9,166 | -$1,270 |
| `no_htf` + **`conv_top5pct`** | 1,616 | **+0.0398 (+0.0276 / +0.0492)** | **+0.0233** | **$10,363** (n=248) | $2,372 | **$2,000** |
| `no_htf` + **`t5a_HIGH_top25pct`** | 1,245 | **+0.0437 (+0.0170 / +0.0604)** | **+0.0286** | **$9,570** (n=193) | $3,386 | **$2,000** |
| `no_htf` + **`top5pct & t5a_top50pct`** | 864 | **+0.0560 (+0.0290 / +0.0734)** | **+0.0341** | **$10,040** (n=143) | **$1,862** | **$1,468** |
| `no_htf` + `t5a_LOW_bot25pct` | 1,258 | -0.0149 (-0.0153 / -0.0145) | -0.0210 | -$848 (n=173) | $4,440 | -$1,856 |

- **Observation:** In both `full` and `no_htf`, **all of the drag came from firing during low-`T5A` (quiet) windows** (`-0.011 R` to `-0.015 R` in both halves), while high-`T5A` predicted-range windows (`top 25%`) were positive in **both calendar halves** under both REALISTIC (`+0.034` / `+0.044 R`) and STRESS (`+0.028` / `+0.029 R`). Note that `t5a_HIGH` reflects expected absolute 120-min range (concentrated in active hours where a `0.40 ADR` bracket can resolve cleanly), whereas `t5a_EXCESS (pred > base)` alone did not help (`-0.009` / `-0.004 R`). Candidate for a formal pre-registered ES/forward test after the main v3 ES look.
