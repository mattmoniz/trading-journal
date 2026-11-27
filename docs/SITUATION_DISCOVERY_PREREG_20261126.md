# Pre-Registration: Data-Driven Market-Mechanics Situation Discovery (Explore, User-Directed Search — J125)

**Date:** 2026-11-26  
**Branch:** `hydrogen/J125-situations`  
**Family:** `situation_discovery_20261126`  
**Origin:** User-directed search (2026-11-26: *"Looking in spaces where people don't think to look. Finding small or large patterns"*) — user path of `docs/CANDIDATE_QUEUE_PROTOCOL_20261108.md`.  
**Ledger:** ONE `EXPLORE` look logged via `scripts/msm/log_look.mjs` BEFORE reading any CONFIRM outcome targets or `fire_sim` P&L (`tests = (K_RTH + K_GLX) * 4` cluster × market-target tests; setup cells also BH-controlled at `q = 0.10`).  
**Prior Art (Do Not Duplicate):** J123 (`docs/SETUP_PRIORITY_CONFLICTS_PREREG_20261126.md` §8, `reports/setup_priority_conflicts_latest.json`, Look `#573`) already built the univariate 1-dimensional mechanics map (`bar_speed`, `bar_accel`, `velocity_30m_z`, `volume_rel_z`) on `fire_sim` fires. J125 instead discovers **joint multi-dimensional market-mechanics situations** per minute across the entire non-sealed 2023–2026 history (adding `ES/NQ` 15s relative move from Look `#568`, `range_so_far_z`, `vix1d_vix_pct_v2`, and `tod_frac`), chooses `K` strictly outcome-blind on DISCOVERY, tests future 15m/60m market expansion & direction persistence vs matched random minutes on CONFIRM, and maps `fire_sim` setups onto those discovered situations.

---

## 1. Strict Data Hygiene, Non-Sealed Windows & Discovery / Confirm Split

- **Hard Refusals (mechanically asserted via `assert_no_sealed_dates`):**
  - **Sealed window NEVER read:** `2025-05-17..2026-06-14`.
  - **Post-cutoff NEVER read:** nothing on/after `2026-11-27` (and `2026-11-26` excluded; window ends `2026-11-25`).
  - **Blind forward tests NEVER unmasked:** all `12` `SIM_FORWARD_TEST` streams (`>= addedDate`) and `ODTE_ORB_* >= 2026-11-25` masked via `tournament.compute_blind_mask`; H60 watch log P&L and U1 untouched.
- **Non-Sealed History Windows:**
  - **Block 1 (2023–25 explore):** `2023-03-07..2025-05-16` (`552` NYSE trading days). First `20` trading days (`2023-03-07..2023-04-03`) are used strictly as causal trailing-20-session warmup; valid state days = `2023-04-04..2025-05-16`.
  - **Block 2 (2026 explore/recent):** `2026-06-15..2026-11-25` (`115` NYSE trading days). First `16` trading days (`2026-06-15..2026-07-08`) are used strictly as Block 2 causal trailing warmup (minimum `10` prior sessions required, `hr-023` zero sealed dates touched); valid state days = `2026-07-09..2026-11-25`.
  - Days missing either NQ or ES tick files in `scratch/msm/ticks/` are skipped and logged.
- **Chronological 50/50 Split by Date (Outcome-Blind):**
  - Sort all valid post-warmup non-sealed trading dates (`2023-04-04..2025-05-16` + `2026-07-09..2026-11-25`) chronologically and split at the median date index (`n // 2`):
  - **DISCOVERY half (first 50% of dates, `~2023-04-04..2024-07-10`):** Exclusively used to fit standardization (`SimpleImputer` + `StandardScaler`), compare clustering algorithms (`KMeans` vs `GaussianMixture` diagonal), and choose `K` strictly by outcome-blind stability + silhouette criteria. Zero outcome targets or setup P&Ls are computed on DISCOVERY.
  - **CONFIRM half (second 50% of dates, `~2024-07-11..2025-05-16` + `2026-07-09..2026-11-25`):** Strictly held out from clustering. Evaluates (a) next 15m/60m range and direction persistence across both CONFIRM sub-eras (`2024-07..2025-05` and `2026-07..2026-11`) and (b) all `fire_sim` LIVE primary fires in `2026-07-09..2026-11-25` (100% out-of-sample relative to DISCOVERY clustering).
- **Session Separation (`hr-002`, `hr-039`):**
  - **RTH:** minutes `m in [930, 1319]` (`09:30..15:59 ET`, `390` min/session).
  - **GLX (Globex):** minutes `m in [0, 929]` (`18:00 prior day..09:29 ET`, `930` min/session; minutes on `evening_missing` roll nights prior to `00:00 ET` have no ticks and are omitted).
  - Scalers, clustering models, `K`, market targets, and setup scorecards are built separately for `RTH` and `GLX`.

---

## 2. Causal Per-Minute Market-Mechanics State (`cv-118`, Zero Lookahead)

At each minute `m` with decision cutoff `t_cut = m * 60` seconds since `18:00 ET` session open, ONLY information strictly prior to `t_cut` is visible (`1-min` bars `<= m - 1`, `500V` bars with `end_s < t_cut`, `1-sec` ticks with `sec < t_cut`, `iv_daily_history` closes with `trade_date < eff_session_date`). All rolling normalizations use strictly prior non-sealed sessions in the same block (`>= 10` valid prior sessions out of trailing `20`, `hr-003` zero static thresholds):

1. **`speed_dur_z` (500V Bar Speed, J107):** `log(dur)` of latest completed split `500V` bar (`end_s < t_cut`), z-scored vs trailing `20` prior sessions in the same `(sess, 15-min tod_bucket)`, clipped `[-5, +5]`. Negative = fast bars; positive = slow bars.
2. **`accel_3_z` (500V Bar Acceleration, J107):** `log(dur[k]) - log(dur[k - 3])`, z-scored vs trailing `20` prior sessions in the same `(sess, 15-min tod_bucket)`, clipped `[-5, +5]`. Negative = speeding up; positive = slowing down.
3. **`velocity_30m_z` (30m Path Length, `sigma_time_engine` `S`):** Sum of consecutive 1-min `|close[j] - close[j-1]|` (`dt == 60s`) over `[m - 30, m - 1]`, standardized as `(S_30 - median_20d) / std_20d` at the exact same `sess_min` across trailing `20` prior sessions, clipped `[-5, +5]`.
4. **`range_so_far_z` (Intraday Volatility Regime):** Session cumulative `high - low` from `18:00 ET` through `m - 1` (from single-contract `store.load_session` 1-min bars so contract rolls never spike range), `(range - mean_20d) / std_20d` at exact `sess_min` across trailing `20` prior sessions, clipped `[-5, +5]`.
5. **`vix1d_vix_pct_v2` (0DTE Implied Volatility Regime, J111):** Prior-close `VIX1D / VIX` (`trade_date < eff_session_date`) strict-less percentile over trailing `60` trading days (`[0, 1]`).
6. **`volume_rel_z` (Session Participation, `hr-070`):** Cumulative 1-min trade count (`n` from `store.minute_bars`, `r = 0.9999` vs `price_bars_primary.num_trades`) from track start (`09:30 ET` for RTH, `18:00 ET` for GLX) through `m - 1`, `(cum_n - mean_20d) / std_20d` at exact `sess_min` across trailing `20` prior sessions, clipped `[-5, +5]`.
7. **`tod_frac` (Track Clock):** `(m - 930) / 389.0` for RTH; `m / 929.0` for GLX (monotone `[0, 1]` so open and close never wrap together).
8. **`es_nq_div15_z` (ES/NQ 15s Relative Move Intensity, Look #568):** Over `[t_cut - 15s, t_cut)`, compute 15s moves `d_es = P_es(t_cut - 1) - P_es(t_cut - 16)` (ES ticks `0.25`) and `d_nq = P_nq(t_cut - 1) - P_nq(t_cut - 16)` (NQ ticks `0.25`), causal trailing-20-session `(sess, 15m tod)` volatility ratio `beta = sd_20d(d_nq) / max(sd_20d(d_es), 1e-6)`, and residual `gap_15 = d_es * beta - d_nq`. Feature = `(log(|gap_15| + 0.25) - mu_20d) / sd_20d` vs trailing `20` prior sessions at `(sess, 15m tod)`, clipped `[-5, +5]`.

Minutes with `>= 7/8` finite features enter clustering (single missing feature imputed by DISCOVERY median; minutes with `< 7/8` finite features are dropped).

---

## 3. Outcome-Blind Clustering & `K` Selection (DISCOVERY Half Only)

- **Pipeline (fit separately per track `RTH`, `GLX` on DISCOVERY minutes only):** `SimpleImputer(strategy='median')` -> `StandardScaler()`.
- **Candidate Models:** `KMeans(n_clusters=K, n_init=20, random_state=20261126)` and `GaussianMixture(n_components=K, covariance_type='diag', n_init=5, max_iter=300, random_state=20261126)` for `K in {4, 5, 6, 7, 8}`.
- **Admissibility:** Every cluster must have `>= 3.0%` (`0.03`) of DISCOVERY minutes in its track.
- **Outcome-Blind Selection Criterion:** For every admissible `(method, K)`:
  1. **Day-Block Stability (`ARI`):** Partition DISCOVERY session dates into `5` chronological day-blocks; refit pipeline on each `4/5` leave-one-block-out subset, predict cluster labels on all DISCOVERY minutes, and compute mean pairwise Adjusted Rand Index across all `10` pairs.
  2. **Geometric Separation (`Silhouette`):** Mean Silhouette score across `5` deterministic `10,000`-minute stratified subsamples (`seed = 20261126 + j`) of DISCOVERY.
  3. **BIC** (for GMM models, logged as diagnostic).
  Select `(method, K)` maximizing `0.5 * z(ARI) + 0.5 * z(Silhouette)` across admissible candidates in that track (tie-break: higher `ARI`, then smaller `K`).
- **Plain-Words Reporting:** Each chosen cluster is named and described by its centroid deviations in physical/sigma units (`speed`, `accel`, `velocity_30m`, `range_so_far`, `vix1d_vix`, `participation`, `tod_ET`, `es_nq_div15`).

---

## 4. CONFIRM Half Evaluation & Multiplicity Control (`BH q = 0.10`)

### Part (a): Forward 15m / 60m Range & Direction Persistence vs Matched Random Minutes (CONFIRM Half Only)
For each cluster `c` in `RTH` and `GLX`, evaluate on CONFIRM minutes `m` whose horizon `[m, m + H)` stays strictly inside the same session track:
1. **`range_15m`:** `max(high[m..m+14]) - min(low[m..m+14])` (points)
2. **`range_60m`:** `max(high[m..m+59]) - min(low[m..m+59])` (points)
3. **`persist_15m`:** `sign(close[m-1] - close[m-16]) * (close[m+14] - close[m-1])` (points, where `close[m-1] != close[m-16]`)
4. **`persist_60m`:** `sign(close[m-1] - close[m-31]) * (close[m+59] - close[m-1])` (points, where `close[m-1] != close[m-31]`)

- **Matched-Random-Minute Placebos:**
  - **Primary (TOD-matched across CONFIRM):** Compare each minute `(d, m)` in cluster `c` against the leave-one-day-out CONFIRM baseline in the **exact same `(track, 30-min TOD bucket)`** to test whether the mechanics state predicts expansion/persistence beyond clock time alone; aggregate daily excess to one value per CONFIRM day `d` and run day-blocked bootstrap (`2,000` draws, seed `20261126`) for `CI80`, `CI95`, and two-sided `p_boot`, PLUS `200`-seed day-preserving TOD-matched random draws for placebo percentile rank.
  - **Secondary (Same-day random baseline):** Also report raw cluster mean vs same-day track average (`P1`) and split across CONFIRM sub-eras (`2024-07..2025-05` vs `2026-07..2026-11`).
- **Multiplicity:** Benjamini-Hochberg FDR (`q = 0.10`, `docs/FORWARD_TEST_PORTFOLIO_POLICY_20261126.md`) across all `(K_RTH + K_GLX) * 4` cluster × target tests.

### Part (b): System Setups by Cluster (`fire_sim` LIVE, `2026-07-09..2026-11-25`)
- **Population:** Clean simulable `ACTIVE + SHADOW` cluster-primary fires (`dollars_LIVE`, 1 MNQ, `$2/pt`, `$2.00` RT commission), blind-masked (`tournament.compute_blind_mask`), `cv-051` excluded. Mapped to the frozen DISCOVERY cluster at `m = floor_min(fired_ts)`.
- **Reported Cells (`N >= 20` ONLY, `hr-008`):**
  - Overall per cluster (`RTH` and `GLX` separately), per `(unit_dir x cluster)`, and per `(setup_type x cluster)`.
  - Metrics: `N`, `days`, `$/trade`, `win %`, `net $`, `delta_vs_unit_baseline`, day-blocked `CI80` / `CI95`, two-sided `p_boot`, `top5_abs_day_share`, and chronological thirds (`T1/T2/T3` & `thirds_same_sign`).
  - BH FDR (`q = 0.10`) applied across all `N >= 20` `(unit_dir x cluster)` cells (and separately across `(setup_type x cluster)` cells).
  - **Rule:** Every `setup X thrives in situation Y` survivor is strictly a **LEAD (`implemented: false`)** for a future frozen forward test or tournament challenger — zero live order-path changes.

---

## 5. RESULT (Look `#576`, `reports/situation_discovery_2026-11-26.json`, `reports/situation_discovery_2026-11-26.md`)

- **Dataset & Split:** `820,150` strictly causal per-minute states across `625` non-sealed NYSE trading days (`243,416` RTH, `576,734` GLX; `DISCOVERY = 312` days `2023-04-04..2024-07-02`, `CONFIRM = 313` days `2024-07-03..2025-05-16` + `2026-07-09..2026-11-25`; `2023-03-07..2023-04-03` & `2026-06-15..2026-07-08` warmup only; `0` sealed dates; nothing `>= 2026-11-26`).
- **Outcome-Blind Clustering (DISCOVERY only):** `RTH` selected `KMeans K=6` (`5`-fold ARI `0.6886`, Silhouette `0.1180`, min share `10.94%`); `GLX` selected `KMeans K=5` (`5`-fold ARI `0.9418`, Silhouette `0.1459`, min share `13.60%`). Cluster shares and centroids replicated closely on `CONFIRM`.
- **Part (a) CONFIRM Market Targets (`44` tests = `11` clusters × `4` targets, BH `q = 0.10`):**
  - `17 / 22` future range tests passed BH `q = 0.10` beyond 30-min TOD: `RTH_C4` (`+37.09` pts `15m` / `+64.73` pts `60m`, `q=0.0031`, both eras positive), `GLX_C3` (`+17.51` pts `15m` / `+32.55` pts `60m`, `q=0.0031`, both eras positive), and `RTH_C1` (`-20.49` pts `15m` / `-36.86` pts `60m`, `q=0.0031`, both eras negative).
  - `0 / 22` directional persistence tests passed BH `q = 0.10` (largest non-BH leans: `GLX_C2` `persist_60m = -1.16` pts `q=0.225`; `RTH_C5` `persist_60m = -2.11` pts `q=0.343`).
- **Part (b) `fire_sim` LIVE Setups (`2026-07-09..2026-11-25`, `9,711 / 9,759` clean primaries matched, `N >= 20` only):**
  - `3 / 71` `unit_dir × cluster` tests passed BH `q = 0.10`: **`LEVEL|GLOBEX_LEVEL|LONG|RTH` in `RTH_C3` (`midday slow bars + tight ES/NQ 15s sync`: `N=25`, `14d`, `+$34.98/tr`, `72.0%` WR, `CI80 [+$23.00, +$48.88]`, `p=0.0010`, `q=0.071`, `3rds=True`, `top5=0.580`)**, `AMT_TELL|LONG|RTH` in `RTH_C4` (`N=37`, `-$86.00/tr`, `q=0.071`, `top5=0.968`), and `VWAP_RECLAIM|SHORT|RTH` in `RTH_C0` (`N=24`, `-$30.44/tr`, `q=0.095`).
  - Exploratory regime-contrast leads (`CI80 > 0` & `thirds_same_sign=True`, non-BH): `POC_ROTATION_JOIN|SHORT|GLX` in `GLX_C2` (`N=22`, `+$90.23/tr`) vs `GLX_C3` (`N=27`, `-$49.43/tr`); `LEVEL|VALUE_FADE|LONG|GLX` in `GLX_C1` (`N=143`, `+$13.62/tr`) vs `GLX_C4` (`N=69`, `-$20.75/tr`); `LEVEL|VALUE_FADE|SHORT|GLX` in `GLX_C4` (`N=98`, `+$14.97/tr`) and `GLX_C3` (`N=143`, `+$12.91/tr`). All findings are **LEADS (`implemented: false`)**, never live.

