# Proposed Revision — HTF Direction Prereg (Row 238, `stat_htf_direction_20261201`)

- **Status:** PROPOSED REVISION for Opus xhigh + user review (does NOT overwrite Claude's original `docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md`).
- **Evidence basis:** Reproducible synthetic simulation & NQ bar-structure analysis in `scratch/v3_review_20261201/htf_prereg_power_sim.py` → `scratch/v3_review_20261201/htf_prereg_power_sim.json` (**ZERO ES data read, ZERO real NQ model tuning**).

---

## Why the Original Draft Needed Tightening (Measured Before Building)

1. **Draft `v2` LightGBM (`400` trees, `num_leaves=15`, unweighted) massively overfits 240-min blocks:**
   - On synthetic 10-year zero-edge random walks (`14,375` blocks, `~1,750` test days, 25 correlated slow features), `v2_lgb_400` got **`train R² = +0.3106` vs `test R² = -0.0673`**.
   - Switching to regularized shallow trees (`100` trees, `num_leaves=7`, `min_child_samples=400`, `reg_lambda=25`, uniqueness weight `1/6`) cut overfitting 5× (`train R² = +0.0603`, `test R² = -0.0097`) and **doubled OOS IC** on every planted signal (`+0.0641` vs `+0.0300` at `ret5d +0.10`; `+0.0776` vs `+0.0380` at `vwap20 +0.10`).
2. **Draft DRY (`+0.05 ADR20` plants) is severely underpowered (`0/5` pass) AND `z_vwap20d` collides with baseline (a) `mom20`:**
   - NQ's realized next-day (`1,380`-bar) daily return has **`mean = +0.0314 ADR20`**, **`SD = 0.5871`**, **`AC(1) = +0.1871`**, and **`SE_HAC20 = 0.0161 ADR20`** (`1,799` test days).
   - At `+0.05 ADR20`, `v2_lgb_400` passed **`0/5`** on both `ret5d` and `vwap20` plants (`reg_lgb_100` also passed **`0/5`** combined).
   - Even at **`+0.10 ADR20`**, planting on `sign(z_vwap20d)` passed Gate A **`4/5`** (`IC +0.0776`) yet passed Gate B **`0/5`** — because `sign(z_vwap20d)` correlates strongly with baseline `(a) sign(htf_ret_20d)`, giving baseline `(a)` almost the entire planted edge!
3. **Positive equity drift (`+0.0314 ADR20/day`) lets Always-Long beat `(a)` & `(b)` without skill:**
   - On drifted random walks (`+0.032 ADR20/day`, zero edge), `always_long` averaged `+0.0262/day` (vs `mom20` `+0.0015`, `mr5` `-0.0066`) and beat `mom20` `6/20` (`30%`) and `mr5` `7/20` (`35%`) of the time. Always-Long (`+1`) must be a Gate B baseline.
4. **Raw `bar_index % 240` breaks parity on any missing bar:**
   - Deleting 1 bar in 2017 caused **`0.0%`** timestamp match on all later blocks (`raw_grid`). Anchoring the 240-bar counter at each **Sunday 18:00 ET weekly reopen** (`W-SUN`) recovers automatically every week while keeping all 23 ET hours populated (`353–644` blocks/hour over test years).

---

## Proposed Revised Specification (Drop-In Replacements for Sections 1–6)

### 1. Decision points (market-driven, resilient to gaps)
- Every **240 traded 1-minute bars**, reset at each **Sunday 18:00 ET weekly reopen** (`W-SUN` trade-week boundary; halts and weekends skipped). About `5.7` blocks/day, `~10,350` test blocks across all 23 ET hours (`353–644` blocks/hour). No session filter.

### 2. Targets (strictly causal normalization)
- **Primary target (gating):** `y_1d = (adj_c[i + 1380] - adj_c[i]) / adr20[i]` (next `1,380` traded minutes = 1 trading day), using `features_htf.adjusted(st, offs)` (asserting all `roll_offsets` non-None) and **decision-time `adr20[i]`** (never `i + 1380`).
- **Secondary target (reported only, never gates):** `y_4h = (adj_c[i + 240] - adj_c[i]) / adr20[i]`.

### 3. Inputs (frozen on the 240-min grid before any outcome)
- Rebuilt directly from `stitched_1m_<ROOT>.parquet` at block-end `bar_ts` (NOT joined to CUSUM events):
  - `19` `htf_*` + `6` `roll_*` inputs from `features_htf.py`
  - `5` multi-day `features_bars.py` inputs (`d_week_open`, `d_month_open`, `d_pw_high`, `d_pw_low`, `adr_regime`), contract-roll masked
  - `VIX` family (`f_vix_daily`, prior close) and `COT` (`f_cot`, `as_of + 7d 18:00 ET`, masking 2018-12 shutdown, 2023-02 ION cyberattack, and 2025-10 shutdown).
- No intraday order-flow/tick inputs (those are v3's job).

### 4. Models, weighting, purge & baselines
- **Primary model:** Regularized shallow LightGBM regression (`num_leaves=7`, `min_child_samples=400`, `reg_lambda=25.0`, `learning_rate=0.03`, `n_estimators=100`, `colsample_bytree=0.7`, `subsample=0.7`, `subsample_freq=1`), with **overlap uniqueness weights** (`w = 1 / 5.7` or exact label-overlap uniqueness) so 5.7 overlapping blocks/day count as 1 day.
- **Linear comparator (reported alongside, never selects):** Standardized Ridge regression (`alpha = 2000`).
- **Walk-forward & purge:** Same Dec 14–Dec 13 folds (first test `2019-12-14`, 3-year burn-in). Strict UTC timestamp purge: drop every training block whose `target_end_ts >= fold_start_open_ts`, plus 1-session embargo (`trade_date < emb`).
- **Baselines (same pass, `hr-041`):**
  - `(a)` 20-day momentum: `+sign(htf_ret_20d)`
  - `(b)` 5-day mean reversion: `-sign(htf_ret_5d)`
  - `(c)` **Always Long (`+1`)** — mandatory equity-drift control
  - `(d)` Zero (flat / no lean)
- **Direction & selectivity:** To distinguish genuine two-sided directional lean from a constant bull-market intercept, compute both:
  - Raw directional lean: `s_raw = pred` (report `% long` vs `% short`, and test against `(a)`, `(b)`, `(c)`).
  - **Primary lean score (drift-centered):** `s_lean = pred - trailing_60d_mean(pred)` (causal, excluding current block), firing directionally when `|s_lean|` is in the top 50% (or continuous `sign(s_lean)` on all blocks — freeze ONE choice before the RW check). *Rationale:* removes constant positive drift intercept so `sign(s_lean)` is ~50/50 long/short and directly answers *"is the market leaning up or down relative to normal drift?"*

### 5. Pre-registered tests, RW check & DRY
- **Random-walk check (synthetic, before DRY):** Run `always_long`, `mostly_long_90`, `mom20`, `mr5`, `fade20`, and `noise` through Gate A and Gate B under both `mu = 0` and `mu = +0.032 ADR20/day` (`20` seeds); accept iff false-positive rate on Gate A + Gate B is calibrated (`<= 10%`).
- **Unit & bootstrap:** Daily mean over blocks of each trade date; one-sided **20-day moving-block bootstrap**.
- **Gate A (ranking skill):** ET-hour-of-block rank IC of `s_lean` vs `y_1d`, 20-day blocks, `p < 0.05`.
- **Gate B (beats all baselines):** Daily directional return of `sign(pred) * y_1d` beats `(a) mom20`, `(b) mr5`, AND `(c) always_long` (paired, 20-day blocks, `p < 0.10` each) — OR, if using drift-centered `s_lean`, daily `sign(s_lean) * (y_1d - trailing_mean)` beats `0` and beats `(a)`/`(b)` centered at `p < 0.10`. *(Opus + user to pick ONE variant and freeze before DRY.)*
- **DRY on NQ (spent) before ES:**
  - `10` **20-day-block** label shuffles (`<= 2` pass).
  - `5` planted day-level leans at **`+0.10 ADR20`** (calibrated to `SE_HAC20 = 0.0161` and measured LightGBM efficiency; `+0.05` is unpowered at `0/5`) on an **orthogonal slow signal** (e.g., `sign(htf_ret_5d - 0.25 * htf_ret_20d)` — uncorrelated with `mom20` and `always_long` — AND/OR `sign(htf_z_vwap20d)` tested on Gate A + demeaned Gate B), requiring `>= 4/5` to pass. At most 2 DRY rounds.
- **ES look (`EXPLORE`, `tests = 2`):** Freshness explicitly stated (ES paths overlap v1/v2/v3); PASS earns a watch-only forward shadow only, never "confirmed".
- **Tradable translation (reported only):** 1 MNQ position entered at 18:00 ET (or block close), exited 24h later, with `$2.00` MNQ RT commission (`hr-005`) + STRESS/REALISTIC slippage; note explicitly that Sim1 does not hold across the 17:00–18:00 halt without separate risk approval.

### 6. Forward shadow & next-step tree
- **PASS:** Watch-only NQ + ES forward shadow (no orders), kill check at `100` trading days if cumulative directional return `< -0.10 ADR20/day`, one formal read at 2 years (`Gate A p < 0.05` on each root + positive net return vs Always-Long/baselines). Candidate filter/context input for v3 only after forward validation.
- **FAIL:** Park with measured DRY detectable size (`co-025` applies only if DRY was accepted).

---

## Synthetic DRY Verification of This Revised Specification (`htf_revised_dry_and_patched_v3_dry.py`)

Verified on `reg_lgb_100` (`leaves=7`, `min_child=400`, `reg_lambda=25`, `w=1/6`) matching NQ's realized daily moments (`mean = +0.032 ADR20/day`, `SD = 0.59 ADR20/day`, `1,750` test days):
- **Null (`10` drifted random walks):** **`0 / 10` PASS** on both raw-3-baseline and drift-centered Gate B (`long%`: raw `64.9%` vs centered **`50.7%`**).
- **Orthogonal slow plant `sign(ret_5d - 0.25 * ret_20d)` (`5` seeds each):**
  - `+0.08 ADR20`: **`4 / 5` PASS** under drift-centered Gate B (`ic = +0.0507`, `ret_cen = +0.0333`, `long% = 49.6%`; `0/5` under raw-3-baseline).
  - `+0.10 ADR20`: **`5 / 5` PASS** under drift-centered Gate B (`ic = +0.1078`, `ret_cen = +0.0644`; `3/5` under raw-3-baseline).
  - `+0.12 ADR20`: **`5 / 5` PASS** under BOTH drift-centered and raw-3-baseline (`ic = +0.1279`).
- **Recommendation:** Adopt the **drift-centered `s_lean` + drift-centered Gate B** variant (`MDE ≈ +0.08 ADR20`, `0/10` false positives, balanced ~50/50 long/short) with `+0.10 ADR20` orthogonal plant for the DRY.
