# Pre-registration FROZEN 2026-11-17 22:23 ET (v3 + Amendment H1; harness PASS on 87 dates after the job 28 fixes: noise rej 3.3 percent, SD(z) 0.998 / 0.991 / 0.969, 3/50 stage passes <= 5; planted A and B all 5 gates; sha in scratch/msm/head2/stage1/stage1a_freeze.json; history: drafted by Hydrogen High job 23, audited and edited by Claude 2026-11-17: 87 dates through 11-16, +-150 s clock window for the OFI scale, co-025 verbatim, NQ spread wording; v3 20:55 ET: Hydrogen High job 26 critique scratch/hydrogen_msm_stage1a_prereg_critique_job26_20261117.md audited (claims re-checked: row -1 wrap, section 7 vs 10 contradiction, build_*.json keys depth_code/tick_code, 15/87 dates with a >= 5 s gap, chi-square false-fail ~18%) and all 5 MUSTs applied, with Claude pins: noise B = 2,000, planted injection into Delta_mid, stall-flag lookahead accepted; next: job 27 evaluator audit + harness, then freeze): MSM Head 2 STAGE 1a — order-book direction primary (CKS OFI + Micro-Price Divergence) on depth-era explore (RTH)

Blueprint and staged plan: `docs/MSM_NEXT_PHASE_DIRECTION_BLUEPRINT_20261117.md` (with user's Micro-Price Divergence addendum), `docs/MSM_HEAD2_STAGE1_DESIGN_MAP_20261117.md` (Hydrogen High job 17 critique `scratch/hydrogen_msm_head2_stage1_design_critique_20261117.md` audited and adopted, contract check, job 18 `features_s1.py` audited and adopted, job 19 KDE Phase 2 parked), and `docs/MSM_HEAD2_STAGE2_PREREG_20261117.md` (house format and Amendment A1 lessons). Stage 2 (tick-only direction on 2023–2025 explore) did NOT pass (`docs/MSM_HEAD2_STAGE2_RESULT_20261117.md`, look 412). Stage 1 tests whether order-book queue sizes (`.depth`, available from 2026-06+ only) carry directional information beyond trade-side flow and momentum after our ~15 s execution delay.

**Stage 1 is split into Stage 1a (this prereg: training-free fixed-sign IC test) and Stage 1b (learned walk-forward Ridge model + MNQ cost floor, licensed ONLY if Stage 1a passes).** Per Amendment A1, Stage 1a fits zero cross-day parameters, avoiding K-fold OOF fold covariance entirely on the ~87-session depth sample.

---

## 0. Prior-look disclosure (depth-era EXPLORE status)

This window (`2026-06-15..2026-11-17`) is **depth-era EXPLORE**, NOT an unlooked first read. All prior outcome reads touching `.depth` or `2026-06-15+` are disclosed below:

1. **Look 52 (`event_snapshot_allmoments_depth_tiny_untradable_20261102`, `scripts/event_snapshots/run_allmoments.py`):** Read `2026-06-15..2026-10-20` (77 RTH dates, 24,573 1-minute points, 0 s delay) against `1m / 5m / 15m / 30m` mid-price moves for static single-second depth ratios (`imb_best` = instantaneous `mp_div_mid`, `imb10`, `imb40`, `d_imb10_60`, `d_imb40_300`). `imb_best` was null everywhere (`r = +0.007 [-0.005, +0.020]` at 1 m; `-0.009..+0.004` at 5–30 m); `imb40` and `d_imb40_300` survived BH at 1 m (`+0.017 / +0.023`, top-decile gross `+$1.33 / +$1.37 < $2.50` cost) and were null at 5–30 m.
   - *Contract-check caveat:* `2026-06-15..06-18` `.depth` files were `NQM6` (back month after roll) while ticks were `NQU6`.
   - *What is NEW in Stage 1a:* Look 52 did NOT test event-by-event **CKS OFI**, **30 s time-weighted `mp_mid_30s`**, **`mp_last_30s`**, or the **`{0, 1, 5, 15, 60 s}` delay decay curve**.
2. **Looks 54, 87, 92, 93 (`bookmap_stage_b_raw_depth_null_20261102` and `bookmap_stage_b_bursts_causal_null_20261102`, `scripts/depth_stageb/`):** Read 51–52 RTH dates inside `2026-06-15..2026-10-30` for 5 discrete Bookmap detectors (`B1_WALL..B5_SWEEP`), 30 s / 300 s pull/stack flips, and 7 book features conditioned on 95th-percentile 60 s price bursts at 1 / 5 / 15 m. All were null or tiny (`B4_PULL` `-0.24 / -0.27` pts). Did NOT test CKS OFI on unselected 5 s timestamps or post-15 s decay.
3. **`fable_book_imbalance_divr_20261112`:** Read 68 RTH dates on 500V bars (`bid/ask depth imbalance / RTR` z-score -> next 10 bars `rho = -0.014 [-0.043, +0.015]`).
4. **Head 1 R1 (`look 405`, `2026-06-15..2026-11-16`):** Read unsigned activity/range labels (`y60`, `to60`) only; zero direction labels read.
5. **Sample hygiene:** Spending `2026-07-10..2026-11-16` (or `11-17`) here permanently closes `2026-06-15..2026-11-17` for Head 2 direction exploration (including standalone `H60_k3`). Any passing result in Stage 1a -> Stage 1b still requires a **fresh prospective `2026-11-18+` forward read** (`60` clean RTH sessions) before any live promotion. Pre- vs post-`2026-10-20` splits (`<= 2026-10-20` vs `> 2026-10-20`) are reported and gated.

---

## 1. Question

On NQ RTH regular 5-second timestamps after a **15-second execution delay**, do three fixed-sign causal order-book features — **CKS Order-Flow Imbalance (`OFI_30s`)**, **time-weighted Micro-Price Mid Divergence (`mp_mid_30s`)**, and **Micro-Price vs Last-Trade Divergence (`mp_last_30s`)** — predict the signed mid-price move over `T = 60 s` and `T = 300 s (5 min)` positively, incrementally over trailing momentum (`30 s`, `5 min`) and trailing `30 s` trade-side aggressor imbalance, and above circular within-day and other-day shifted placebos?

A **PASS** on at least one of the 6 registered `(feature, T)` cells licenses **Stage 1b** (walk-forward learned model on the same dates under Stage 1b's own prereg and MNQ cost floor). Stage 1a does **NOT** evaluate or gate dollars and does **NOT** license live trading. A **NOT PASSED** parks the depth-book direction family with realized MDEs and the descriptive `{0, 1, 5, 15, 60 s}` delay decay curve (`co-025`).

---

## 2. Sample & clean-date rule (RTH only)

Globex is excluded from Stage 1a (needs two-UTC-file session stitching and separate coverage checks; deferred to its own prereg per `hr-002`).

A trade date `d` in `2026-06-15..2026-11-17` enters the Stage 1a sample iff ALL of the following **outcome-blind** checks pass:
1. **Selected depth file:** `d` appears in `scratch/hydrogen_msm/head2/depth_selected.csv` with `error == ""` and `has_rth == True`.
2. **Build & contract parity:** `scratch/msm/head2/stage1/bbo/build_<d>.json` exists with `has_rth == True` and `scale_check == "OK"` — meaning `depth_code == tick_code` AND `0.98 <= book_mid_median / tick_median <= 1.02` (`depth_reader.detect_price_scale()` threshold `1e5`).
3. **Full RTH coverage:** `rth_gaps_gt_60s == 0`, `rth_missing_open_s <= 60.0`, and `rth_missing_close_s <= 60.0` in `depth_selected.csv`.
4. **Upstream MSM exclusions:** `d` is NOT in `eval_head1.exclusions(NQ_minutes)` (`bad` tick-vs-DB validation != `OK`, `unsafe` roll stitches in `scripts/lib/data/nq_roll_stitches.json`, `roll` transition dates, or `thin` RTH < 380 minutes).
5. **Downstream 1 s features & ticks present:** `scratch/msm/ticks/NQ/<d>.parquet` exists and `scratch/msm/head2/stage1/feat1s/feat_<d>.parquet` (`scripts/msm/features_s1.py`) exists with `23,400` rows and `stats_<d>.json` has `no_valid_state_secs == 0`.

**Expected clean sample (verified outcome-blind from `depth_selected.csv` + `eval_head1.exclusions`):**
- `104` `has_rth` dates -> minus `12` failing full RTH coverage (`2026-06-14, 06-18, 07-29, 08-02, 08-19, 09-07, 09-26, 09-27, 10-03, 10-04, 10-11, 11-17`) = `92` -> minus `3` in `eval_head1.exclusions` (`2026-06-15` unsafe_stitch+roll, `2026-09-14` unsafe_stitch+roll, `2026-09-15` unsafe_stitch) = `89` -> minus `2` `CONTRACT_MISMATCH` (`2026-06-16, 2026-06-17` `NQM6` vs `NQU6` tick store) = **87 clean full-RTH dates (`2026-07-10..2026-11-16`)**. DECIDED (Claude 2026-11-17): the sample ENDS at 2026-11-16; 2026-11-17 is excluded (its file was still being written when the inventory ran, and it is the design day).
- *(Note vs design map: `docs/MSM_HEAD2_STAGE1_DESIGN_MAP_20261117.md` wrote `86` by subtracting `06-18` a second time; `06-18` was already excluded under coverage with `rth_gaps_gt_60s = 9` and `rth_missing_close_s = 19,988.9 s`, so the exact clean count through `2026-11-16` is **87**.)*

**Reported sample splits (descriptive diagnostics and gate checks; not separate Holm tests):**
- **Pre- vs post-`2026-10-20`:** `d <= "2026-10-20"` (`68` clean dates, overlapping look 52) vs `d > "2026-10-20"` (`19` clean dates `2026-10-21..2026-11-16`).
- **Scale halves (`price_scale`):** `price_scale == 100.0` (`SierraChart` legacy x100 files, `59` clean dates) vs `price_scale == 1.0` (`SierraChart-DTC` real-points files, `28` clean dates: `2026-10-06, 10-08, 10-09, 10-13..11-16`).
- **Chronological halves:** first `floor(D / 2)` clean dates (`43`) vs remaining `ceil(D / 2)` clean dates (`44`).

---

## 3. Decision grid & causality (`features_s1.py` convention)

Base table: `scratch/msm/head2/stage1/feat1s/feat_<date>.parquet` (`scripts/msm/features_s1.py`), `23,400` rows per date covering `09:30:00..15:59:59 ET` (`i = 0..23399`, `sec_utc = rth_start_s + i`).

**Causality invariant (unit-tested in `scripts/msm/test_features_s1.py`):**
- Row `s` (`sec_utc = s`) aggregates events in the half-open interval `[s, s + 1)` and is **usable from `s + 1` onward**.
- End-of-second BBO columns (`bid_px`, `ask_px`, `bid_qty`, `ask_qty`, `micro_end`, `mp_mid_end`, `spread_ticks_end`) use the last valid BBO state (`bid_qty > 0`, `ask_qty > 0`, `bid_px < ask_px`, finite) with `ts_us < (s + 1) * 1_000_000`.
- `mp_div_last_end` uses the last trade with `ts_us < (s + 1) * 1_000_000 - 1_000` (respecting Job 14's 1 ms `.depth`-vs-`.scid` jitter margin).
- `ofi_1s` computes CKS `e_n` only across consecutive valid (`bid_px < ask_px`), non-snapshot (`~in_snapshot`) BBO updates with `dt_us < 5_000_000`, after clamping backwards timestamps (`np.maximum.accumulate`). `stall_flag` marks `[gap_start, gap_end + 60 s)` for any `dt_us >= 5 s`.

**Decision grid:**
- Regular **5-second RTH grid**, indexed by seconds since `09:30:00 ET`:
  $$i_k \in \{305, 310, 315, \dots, i_{\max}(\text{delay}, T)\}$$
  corresponding to ET wall-clock `09:35:05 ET` through `15:55:00 ET - (delay + T)`:
  - `delay = 15 s, T = 60 s`: `i_k in [305, 23025]` (`09:35:05` to `15:53:45 ET`, `4,545` grid points/day).
  - `delay = 15 s, T = 300 s`: `i_k in [305, 22785]` (`09:35:05` to `15:49:45 ET`, `4,497` grid points/day).
  - `delay = 15 s, T = 900 s` (descriptive): `i_k in [305, 22185]` (`09:35:05` to `15:39:45 ET`, `4,377` grid points/day).
  - Descriptive delay decay curve `delay in {0, 1, 5, 15, 60 s}` at `T = 60 s`: common grid `i_k in [305, 22980]` (`09:35:05` to `15:53:00 ET`, `4,536` grid points/day) so all 5 delays compare identical timestamps.
- Rationale for `09:35:05` start (job 26 MUST 1) and `15:55:00 - (delay + T)` end: `mid(i - 300)` reads row `i - 301`; at `i = 300` that is row `-1`, which unguarded NumPy indexing wraps to `15:59:59 ET` (end-of-day lookahead). `i >= 305` keeps `i - 301 >= 4`; the evaluator asserts `i - 301 >= 0`. `15:55:00` stops clear of the final 5-minute MOC closing imbalance window.
- **Valid-point mask at decision index `i` (decision time `t = rth_start_s + i`):** keep `i` iff:
  1. `stall_flag` is `False` on every row in `[i - 30, i)` (past 30 s feature window; outcome rows `[i, i + delay + T]` are NOT masked on future `stall_flag` in the primary run, to avoid conditioning on post-decision feed events);
  2. `OFI_30s`, `mp_mid_30s`, `mp_last_30s`, all 3 controls (`r_mid_30s`, `r_mid_300s`, `tr_imb_30s`), and the outcome `Delta_mid` are all finite (`not NaN`).
- **Outcome-stall sensitivity (reported, not gated):** `rho_bar_day` and `rho_pool` also reported after excluding `i` where `stall_flag` is `True` at either outcome endpoint row (`i + delay - 1` or `i + delay + T - 1`). 15 of the 87 clean dates have an RTH BBO gap `>= 5 s` (max `59.1 s`, 2026-09-21); `features_s1.py` forward-fills BBO across a gap.
- **Accepted deviation (Claude, hr-035):** `stall_flag` marks `[gap_start, gap_end + 60 s)` once a gap is `>= 5 s`, so its first up to 5 s are flagged with up to 5 s of feed-gap lookahead (job 26 note 2). It is a data-quality mask on a direction-symmetric feed event, touches at most ~1 grid point per gap on 15 dates, and is kept; the evaluator prints the number of grid points it drops.

---

## 4. Registered features (3 fixed-sign, training-free inputs)

At decision time `t = rth_start_s + i`, all three features read ONLY rows `s in [i - 30, i)` (strictly `< t`). All three have **prior fixed sign `+1`** (positive = bullish / upward mid-price pressure) and **mirror class `NEGATED`** under price reflection (`P -> 2*p0 - P`, bid `<->` ask).

1. **`OFI_30s` — normalized 30 s CKS Order-Flow Imbalance:**
   - Raw 30 s sum (defined for every second index $u \in [30, 23400]$):
     $$\text{ofi\_30s\_raw}_{d,u} = \sum_{s = u - 30}^{u - 1} \text{ofi\_1s}_{d,s}$$
     flagged feature-valid at `(d, u)` iff `stall_flag[d, s] == False` for all $s \in [u - 30, u)$ (independent of `Delta_mid` and `T`, so `OFI_30s` is identical across horizons).
   - **Causal normalization** (Design Map MUST 5: eliminates the ~3x cross-regime SD drift and diurnal volume curvature):
     - Let $\mathcal{D}_{20}(d)$ be the up to `20` most recent clean sample dates strictly before `d` (`d' < d`, sorted by ISO date string, excluded dates skipped). The same-clock reference set $R_{d,i}$ = all feature-valid values `ofi_30s_raw[d', j]` with $d' \in \mathcal{D}_{20}(d)$ and **1-second** index $j \in [\max(30, i - 150), \min(23399, i + 150)]$ (a +-150 s clock window on PRIOR dates only, ~301 seconds per day, so a value at a later clock on an earlier day is still causal; Claude edit 2026-11-17: one same-second value per day gave only 20 points per scale).
     - If $|\mathcal{D}_{20}(d)| \ge 5$ and $|R_{d,i}| \ge 60$, compute the raw trailing same-clock median absolute deviation (no `1.4826` factor):
       $$m_{d,i} = \text{median}(R_{d,i}), \quad \text{scale}_{d,i} = \text{median}(|R_{d,i} - m_{d,i}|)$$
     - **Stated fallback** (when $|\mathcal{D}_{20}(d)| < 5$, i.e. the first 5 clean dates `2026-07-10..2026-07-16`, or $|R_{d,i}| < 60$, or $\text{scale}_{d,i} \le 0$): the raw **trailing 60-minute within-session MAD** of feature-valid 1-second `ofi_30s_raw` over $s \in [\max(30, i - 3600), i)$ (at `i >= 305`, at least `275` seconds are available; requiring $\ge 60$ feature-valid seconds; if fewer or still $\le 0$, floor at `1.0`).
     - Normalized feature:
       $$\text{OFI\_30s}_{d,i} = \frac{\text{ofi\_30s\_raw}_{d,i}}{\max(\text{scale}_{d,i}, 10^{-6})}$$

2. **`mp_mid_30s` — 30 s time-weighted Micro-Price Mid Divergence:**
   $$\text{mp\_mid\_30s}_{d,i} = \text{nanmean}_{s \in [i-30, i)} \left(\text{tw\_mp\_mid}_{d,s}\right)$$
   (requires at least `25` finite seconds out of `30`, else `NaN`; where `tw_mp_mid` is the microsecond-time-weighted average of $(Q_b - Q_a)/(Q_b + Q_a) = (\text{micro} - \text{mid}) / (\text{spread}/2) \in (-1, +1)$ over valid BBO intervals in `[s, s+1)`).

3. **`mp_last_30s` — 30 s mean Micro-Price vs Last-Trade Divergence:**
   $$\text{mp\_last\_30s}_{d,i} = \text{nanmean}_{s \in [i-30, i)} \left(\text{mp\_div\_last\_end}_{d,s}\right)$$
   (requires at least `25` finite seconds out of `30`, else `NaN`; where `mp_div_last_end` at second `s` is $\text{clip}((\text{micro\_end}_s - \text{last\_px}_s) / (0.5 \cdot \text{spread\_end}_s), -1, +1)$ with 1 ms trade jitter margin).

**Uncounted descriptive variants (reported for mechanism diagnosis, never gated; all use the 30 s stall mask, job 28 SHOULD 2):**
- `OFI_5s`, `OFI_60s` (same causal clock-MAD rule), `mp_mid_inst` (`mp_mid_end[i-1]`), `mp_mid_5s`, `mp_last_inst` (`mp_div_last_end[i-1]`), `mp_last_5s`, `d_mp_mid_30s` (`mp_mid_end[i-1] - mp_mid_end[i-31]`).

---

## 5. Outcome, delay, horizons, and decay curve

At decision index `i` (decision time `t = rth_start_s + i`), the observable mid-price at exact epoch second `rth_start_s + u` (last valid BBO state strictly before `rth_start_s + u`, stored in row `u - 1`) is:
$$\text{mid}(u) = \frac{1}{2}\left(\text{bid\_px}_{u-1} + \text{ask\_px}_{u-1}\right)$$
Outcome for execution delay `delay` (seconds) and holding horizon `T` (seconds):
$$\Delta\text{mid}(i; \text{delay}, T) = \text{mid}(i + \text{delay} + T) - \text{mid}(i + \text{delay})$$
(measured in NQ points; `Delta_mid * $2.00` gives descriptive 1-MNQ gross USD).

- **Registered cells (Holm family of `6`, gated):** `delay = 15 s` ONLY $\times$ `{OFI_30s, mp_mid_30s, mp_last_30s}` $\times$ `T in {60 s, 300 s (5 min)}`.
- **Descriptive longer horizon (uncounted):** `delay = 15 s`, `T = 900 s (15 min)` for all 3 features.
- **Descriptive decay curve (uncounted except `delay = 15 s`):** `delay in {0, 1, 5, 15, 60 s}` at `T = 60 s` on the common grid `i_k in [305, 22980]` for `OFI_30s`, `mp_mid_30s`, `mp_last_30s`, plus `mp_mid_inst` and `mp_last_inst` (diagnoses whether a real fast signal is killed by the 15 s Node/DTC order path).
- **Anti-leakage boundary for descriptive cells (job 26 MUST 5a):** no descriptive cell (`delay in {0, 1, 5, 60 s}`, `T = 900 s`, `OFI_5s`, `OFI_60s`, `mp_mid_inst`, `mp_last_inst`, `mp_mid_5s`, `mp_last_5s`, `d_mp_mid_30s`) can pass Stage 1a, license Stage 1b, or be re-tested on `2026-06-15..2026-11-17` (closed by this run, section 0 item 5); a descriptive lead can only become a NEW prereg on `2026-11-18+` sessions. The decay curve's `delay = 15 s` column (`[305, 22980]`, `4,536` points/day) omits the last `9` grid points/day of the registered `(f, T = 60 s)` cell (`[305, 23025]`, `4,545`); both are printed and labelled.

---

## 6. Controls, partial IC, inference, and placebos

### 6.1 Causal controls (same 5 s grid `i`, strictly `< t`)
1. **Trailing 30 s mid return:** `r_mid_30s(i) = (mid(i) - mid(i - 30)) / mid(i - 30)` (uses `bid_px/ask_px` at rows `i - 1` and `i - 31`).
2. **Trailing 5 min mid return:** `r_mid_300s(i) = (mid(i) - mid(i - 300)) / mid(i - 300)` (uses rows `i - 1` and `i - 301`; in-session with `i - 301 >= 4` since `i >= 305`; the evaluator asserts `i - 301 >= 0`).
3. **Trailing 30 s trade-side aggressor imbalance** from `scratch/msm/ticks/NQ/<date>.parquet` (`ts_us`, `size`, `side` in `{+1, -1, 0}`):
   $$\text{tr\_imb\_30s}(i) = \frac{\sum_{\tau \in [t - 30, \, t - 0.001)} \text{side}_\tau \cdot \text{size}_\tau}{\sum_{\tau \in [t - 30, \, t - 0.001)} \text{size}_\tau} \quad (\text{0 if denominator} = 0)$$
   matching the `- 1 ms` `.depth`-vs-`.scid` jitter margin (`features_s1.py#L40`); trade timestamps clamped with `np.maximum.accumulate(ts_us)` as in `features_s1.py`, and `side == 0` trades stay in the denominator (job 26 SHOULD 2). Standalone ICs of these 3 controls against `Delta_mid` are reported descriptively.

### 6.2 Primary IC & Partial IC statistics
For each cell `(f, T)`:
- **Equal-weight daily-mean Spearman ($\bar{\rho}_{\text{day}}$, PRIMARY inferential metric):** compute Spearman rank correlation $\rho_d(f, \Delta\text{mid})$ within each clean date $d$, then take the unweighted mean $\bar{\rho}_{\text{day}} = \frac{1}{D}\sum_{d=1}^D \rho_d$.
- **Pooled Spearman ($\rho_{\text{pool}}$, co-primary consistency):** Spearman rank correlation across all valid `(d, i)` pairs pooled over the $D$ clean dates.
- **Exact Partial Spearman ($\bar{\rho}_{\text{partial, day}}$ and $\rho_{\text{partial, pool}}$):**
  - *Daily-mean partial Spearman:* within each clean date $d$, convert $f_d$, $y_d = \Delta\text{mid}_d$, and $Z_d = [r_{\text{mid,30s}}, r_{\text{mid,300s}}, \text{tr\_imb\_30s}]_d$ separately to average fractional ranks (scaled to `(0, 1)` via `rank / (n_d + 1)`), fit OLS residuals (with intercept) $\tilde{f}_d = f_d^{\text{rank}} - Z_d^{\text{rank}} \hat{\beta}_{f,d}$ and $\tilde{y}_d = y_d^{\text{rank}} - Z_d^{\text{rank}} \hat{\beta}_{y,d}$, and take $\rho_{\text{partial}, d} = \text{corr}(\tilde{f}_d, \tilde{y}_d)$. Average across $d = 1 \dots D$.
  - *Pooled partial Spearman:* perform the same rank transformation and OLS residualization on the pooled `(d, i)` table and take $\text{corr}(\tilde{f}_{\text{pool}}, \tilde{y}_{\text{pool}})$.

### 6.3 Block bootstrap (`B = 10,000`, matching `eval_head2.boot_mean`)
- **Primary:** **1-day circular block bootstrap** (`block_days = 1`, `B = 10,000`, deterministic seed `20261118`): resample $D$ clean dates with replacement; on each bootstrap sample recompute $\bar{\rho}_{\text{day}}$, $\rho_{\text{pool}}$, $\bar{\rho}_{\text{partial, day}}$, and $\rho_{\text{partial, pool}}$ (pooled statistics: implemented via per-day sufficient statistics of the observed pooled fractional ranks and observed pooled OLS residuals, recombined under the bootstrap day weights; exact for the point estimates and within 1e-4 of full re-ranking in SE in test_exact_vs_fast_bootstrap; job 28 MUST 2).
  - Two-sided 95% percentile CI: `[percentile(bs, 2.5), percentile(bs, 97.5)]`.
  - One-sided $p$-value ($H_1: \rho > 0$): `((bs <= 0).sum() + 1) / (B + 1)`.
- **Sensitivity (reported only, NOT gated in `pass_check()`):** **5-day circular contiguous block bootstrap** (`block_days = 5`, `B = 10,000`, `seed = 20261119`), implemented as `eval_head2.boot_mean` (`nblk = ceil(D / 5)` blocks of 5 consecutive chronologically sorted dates wrapping modulo `D`, truncated to length `D`), reported for every registered cell.
- **Holm family (`m = 6`):** Holm step-down adjustment applied to the 6 one-sided 1-day block bootstrap $p$-values of $\bar{\rho}_{\text{day}}$.

### 6.4 Placebos (preserving intra-day autocorrelation and diurnal structure)
1. **Circular within-day shift placebo (primary null):** on each clean date $d$ independently, represent $f_d$ and $\Delta\text{mid}_d$ on the **full daily 5 s grid** `[305, i_max]` of length $N_d$ (`4,545` for `T = 60`, `4,497` for `T = 300`; masked rows set to `NaN`), draw a uniform integer shift $k_d \in \{360, \dots, N_d - 360\}$ inclusive (offset $\ge 30\,\text{min}$), circularly roll $f_d \mapsto \text{roll}(f_d, k_d)$, and correlate over rows where both the rolled $f_d$ and $\Delta\text{mid}_d$ are finite. Run **$M = 200$ Monte Carlo draws** (`seed = 20261120`) to obtain the null mean, SD, and 95th percentile of $\bar{\rho}_{\text{day}}$ and $\rho_{\text{pool}}$, plus **1 fixed-seed draw** (draw `0`, descriptive only, not gated) passed through the 1-day block bootstrap.
2. **Random-other-day shift placebo:** draw a random derangement $\pi$ of clean dates ($\pi(d) \ne d$) and pair $f_{d, i}$ with $\Delta\text{mid}_{\pi(d), i}$ at the identical RTH clock index $i$, keeping rows where both are finite. Run **$M = 200$ Monte Carlo draws** (`seed = 20261121`) + **1 fixed-seed draw** (draw `0`, descriptive only, not gated) through the 1-day block bootstrap.

### 6.5 Additional diagnostics (reported, not all gated)
- Chronological halves, `<= 2026-10-20` vs `> 2026-10-20` split, `price_scale = 100` vs `price_scale = 1` split, top-5-day share of $\sum_d \rho_d$, leave-top-5-days-out $\bar{\rho}_{\text{day}}$.
- Top-5-day share of $\sum_d \rho_d$ is `None` when $\sum_d \rho_d \le 0$.
- Descriptive gross move & `co-025` MDE: on each clean date $d$, exact within-day rank deciles `bin = floor(10 * (rankdata(f_d, method='ordinal') - 1) / n_d)` (scipy 'ordinal' = ties broken by order of occurrence, pandas 'first') in `{0..9}` (tie-safe when `mp_last` saturates at +-1), daily spread `g_d = mean(Delta_mid_d | bin = 9) - mean(Delta_mid_d | bin = 0)`, unweighted mean $\bar{g}$ over the `D = 87` dates in points and MNQ USD (`x $2.00`), 1-day block bootstrap (`B = 10,000`, `seed = 20261118`) for `SE_boot(g_bar)`, realized gross-move MDEs `2.49 * SE_boot` (80% power, one-sided `alpha = 0.05`, the one used for `co-025`) and `3.24 * SE_boot` (worst Holm step), reported with the observed NQ RTH median `tw_spread_ticks`.
- Outcome-blind feature collinearity (job 26 SHOULD 1): the rank-correlation matrix of the 3 features and 3 controls, and each feature's partial-IC `R^2 = 1 - Var(f_tilde) / Var(f_rank)`.
- Event-time consistency check on `CUSUM` and `RANDOM` timestamps from `events_rth_live.parquet` (descriptive only, not gated).

---

## 7. PASS rule for Stage 1a and licensing

A registered cell `(f, T)` **PASSES** iff ALL of the following hold (applied mechanically by `pass_check()`):
1. **Holm primary IC:** Holm-adjusted one-sided 1-day block $p(\bar{\rho}_{\text{day}}) < 0.05$ AND 1-day block 95% CI lower bound of $\bar{\rho}_{\text{day}} > 0$.
2. **Pooled consistency:** $\rho_{\text{pool}} > 0$ AND 1-day block 95% CI lower bound of $\rho_{\text{pool}} > 0$.
3. **Partial IC incremental over flow & momentum:** 1-day block 95% CI lower bound of $\bar{\rho}_{\text{partial, day}} > 0$ AND point $\rho_{\text{partial, pool}} > 0$.
4. **Placebo clearance:** observed $\bar{\rho}_{\text{day}} > \max(q_{95,\text{circ}}, \mu_{\text{circ}} + 2\sigma_{\text{circ}})$ across the $M = 200$ circular within-day shift draws AND observed $\bar{\rho}_{\text{day}} > \max(q_{95,\text{other}}, \mu_{\text{other}} + 2\sigma_{\text{other}})$ across the $M = 200$ other-day shift draws.
5. **Sub-sample stability:** $\bar{\rho}_{\text{day}} > 0$ in BOTH chronological halves (`43` / `44` dates), BOTH `price_scale` halves (`100` vs `1`), BOTH `<= 2026-10-20` (`68`) and `> 2026-10-20` (`19`) splits, and positive after leave-top-5-days-out. *(Top-5-day share is reported, not gated (job 26 MUST 2): on `D = 87`, 5 days are 5.7% of the sample and the share gate would reject an MDE-sized real effect about half the time; leave-top-5-days-out already blocks a 5-day fluke.)*
- **Minimum data per day (job 26 SHOULD 4, wording fixed per job 28 SHOULD 1):** BEFORE the look the evaluator refuses to run if any clean date has < 100 feature-valid grid points per registered grid; after the look the realized minimum per cell (`min_day_pts`) is reported; a zero-variance day contributes a correlation of 0.0 (not NaN).

**Stage 1a PASS** = at least 1 of the 6 registered cells satisfies all 5 gates.

**What a PASS DOES and DOES NOT license:**
- **Does NOT** license live trading, order placement, or any dollar claim (Stage 1a tests direction IC only; no dollars are gated).
- **DOES** license **Stage 1b** (a frozen-prereg walk-forward Ridge model comparing `OFI-only`, `mp_div-only`, `trade-flow-only`, and `combined` on the depth-era explore dates, evaluated in net MNQ USD against the Stage 1b cost floor).
- Any promotion beyond Stage 1b requires a **fresh prospective forward read on `>= 2026-11-18`** (60 clean RTH sessions).

---

## 8. Cost floor rule for Stage 1b (MNQ options & recommendation)

Per `server/config/instruments.js`, live trading is strictly `1 MNQ` (`$2.00/pt`, `$2.00` round-trip commission). No local MNQ quote history (`.scid` / `.depth`) exists for `2026-06..2026-11` in either Sierra install, so `C_cost = $2.00 + median(MNQ spread * $2.00)` cannot be directly measured on history. Options from the Design Map:
- **(a) Realized Sim1 MNQ market-order slippage** from the execution/order ledger (`$2.00` commission + `2 * median_entry_slippage_pts * $2.00`, execution truth, smaller $N$).
- **(b) Observed NQ RTH book spread** (`$2.00 + median(tw_spread_ticks) * $0.50`, where 1 MNQ tick = `$0.50`, giving ~`$3.00–$4.00` at 2–4 ticks; note NQ spread is an UNVERIFIED proxy for MNQ: MNQ's quoted spread has not been measured here, it may be tighter or wider).
- **(c) Prospective MNQ recording:** user enables MNQ tick/depth recording in Sierra Chart so a measured MNQ spread distribution exists for the `2026-11-18+` forward read.

**Recommended Stage 1b rule (to lock before Stage 1b freeze):** use the **causal conservative hybrid of (b) + (a)** on `2026-07..2026-11-16`:
$$C_{\text{cost, 1b}} = \max\!\Big(\,\$2.00 + \text{median}(\text{NQ RTH tw\_spread\_ticks}) \times \$0.50, \;\; \$2.00 + \text{Sim1 MNQ standing/realized 2-sided slippage USD}\Big)$$
while simultaneously asking the user to enable **(c) MNQ BBO/tick recording in Sierra Chart** so Stage 1F (`2026-11-18+`) uses measured MNQ spreads. Moves clearing `$2.00` commission but below `C_cost` are classified as **passive/maker-only (fails taker spread)** rather than taker-tradable.

---

## 9. Blind MDE per cell (analytical GUESSES — zero outcome reads)

Before any outcome is read, 80%-power MDEs for $\bar{\rho}_{\text{day}}$ across `D = 87` clean RTH dates are anchored to Critique Q2 (adjusted from 89 to 87 dates, <1.2% shift; `2.49 * SE` at one-sided $\alpha = 0.05$, `3.24 * SE` at the worst Holm step $\alpha = 0.05/6 = 0.00833$):

| Cell (`delay = 15 s`) | $N_{\text{raw}}$ (approx.) | $N_{\text{eff}}$ (GUESS) | SE($\bar{\rho}_{\text{day}}$) GUESS | 80% MDE ($\alpha=0.05$) | 80% MDE (worst Holm $\alpha=0.0083$) |
|---|---:|---:|---:|---:|---:|
| `OFI_30s`, `T = 60 s` | ~395k | ~33,000 | `0.0055–0.0070` | `0.014–0.017` | `0.018–0.023` |
| `mp_mid_30s`, `T = 60 s` | ~395k | ~31,000 | `0.0055–0.0070` | `0.014–0.017` | `0.018–0.023` |
| `mp_last_30s`, `T = 60 s` | ~395k | ~35,000 | `0.0050–0.0065` | `0.012–0.016` | `0.016–0.021` |
| `OFI_30s`, `T = 300 s` | ~391k | ~8,000 | `0.010–0.013` | `0.025–0.032` | `0.032–0.042` |
| `mp_mid_30s`, `T = 300 s` | ~391k | ~7,500 | `0.010–0.013` | `0.025–0.032` | `0.032–0.042` |
| `mp_last_30s`, `T = 300 s` | ~391k | ~8,500 | `0.010–0.012` | `0.025–0.030` | `0.032–0.039` |
| *Descriptive `T = 900 s`* | ~381k | ~2,500 | `0.018–0.022` | `0.045–0.055` | *(not in Holm)* |

Realized SEs and MDEs from the real outcome run (plus descriptive top-vs-bottom decile gross-move MDE in points and MNQ USD) will be printed in the Stage 1a result doc.

---

## 10. Synthetic noise + planted harness spec (MUST PASS BEFORE FREEZE)

Before this prereg is frozen and before ANY real future price (`bid_px`, `ask_px` after `t`) is read, the exact Stage 1a evaluator script must pass both synthetic modes using the **real** clean-date `feat1s` feature columns and **real** tick-store `tr_imb_30s`, paired with **synthetic 1-second mid-price paths** (`mid_synth` built by integrating independent synthetic 1-second innovations $\epsilon_{d,s}$, so zero real price outcomes are touched):

1. **Noise mode (`--synthetic noise`, 50 independent seeds; job 26 MUST 4: 20 seeds give ~18% false harness failure on the SD(z) band, chi-square 19 df):**
   - $\epsilon_{d,s} \sim \mathcal{N}(0, \sigma_{d,s}^2)$ independent of all features, U-shaped 1 s volatility $\sigma_{d,s} = 0.5 \cdot (1 + 2((s / 23400) - 0.5)^2)$; `mid_synth[0] = 25000.0`, `mid_synth[u] = mid_synth[0] + sum_{s<u} eps_{d,s}`; `Delta_mid_synth(i; 15, T)`, `r_mid_30s_synth`, `r_mid_300s_synth` from `mid_synth` with the exact `u - 1` indexing.
   - Bootstrap `B = 2,000` per noise seed (Claude, runtime: SE Monte-Carlo error ~1.6%, enough to calibrate SD(z); the real run uses `B = 10,000`); full $M = 200$ placebos on seeds `0` and `1` only.
   - **Pass criteria:**
     - Across $50 \times 6 = 300$ cell-draws, raw one-sided rejection rate (`p_raw < 0.05`) $\le 9\%$ ($\le 27/300$); SD of $z = \bar{\rho}_{\text{day}} / \text{SE}_{\text{boot}}$ in $[0.80, 1.25]$; SD(z) of $\bar{\rho}_{\text{partial, day}}$ and $\rho_{\text{pool}}$ reported and in $[0.75, 1.35]$.
     - Stage 1a `PASS == False` on `50 / 50` noise seeds (Gates 1-3 + 5 on all 50; full Gates 1-5 on seeds `0` and `1`).
2. **Planted mode (`--synthetic planted`, 2 strengths):**
   - Target `OFI_30s_resid_{d,i}`: `OFI_30s` rank-residualized within day on `tr_imb_30s`, standardized. PINNED method (Claude): $\kappa \cdot \text{OFI\_30s\_resid}_{d,i}$ is added directly to `Delta_mid_synth(i; 15, 60)` AFTER the controls are computed from the pure-noise `mid_synth`, so nothing leaks into any `< t` control; `T = 300 s` cells stay pure noise.
   - **Strength A (plumbing, $\bar{\rho}_{\text{day}} \approx +0.06$ at `T = 60 s`):** target cell `(OFI_30s, T = 60 s)` passes ALL 5 `pass_check()` gates (Holm `p < 0.05` and 1-day block CI `> 0`, pooled CI `> 0`, partial IC CI `> 0` and pooled point `> 0`, both placebos cleared, all sub-sample splits positive, leave-top-5-days-out positive; the 5-day CI is reported only); both placebos centered near `0` (mean within $\pm 0.005$) and do not clear.
   - **Strength B (MDE realism, $\bar{\rho}_{\text{day}} \approx +0.022$ at `T = 60 s`, the worst-Holm MDE of section 9):** realized $\text{SE}_{\text{boot}}(\bar{\rho}_{\text{day}})$ within `0.0045-0.0080`, Gate 1 passes, and whether Gates 2-5 pass at MDE strength is recorded (reported, not a harness gate).

---

## 11. Process (`co-023`), retire/park rule (`co-025`), and freeze checklist

### 11.1 `co-023` registration items (completed at Stage 1a start, before the counted look)
- **Prereg:** `docs/MSM_HEAD2_STAGE1A_PREREG_20261118.md` (status flipped `DRAFT` -> `FROZEN` after Claude audit + harness pass; SHA-256 + commit recorded in `scratch/msm/head2/stage1/stage1a_freeze.json`).
- **Ledger look (`scripts/msm/log_look.mjs`):**
  - `family`: `'msm_head2_stage1a_20261118'`
  - `dataWindow`: `'depth_explore 2026-07-10..2026-11-16 (87 clean RTH sessions; NQ .depth + ticks)'`
  - `kind`: `'EXPLORE'`
  - `tests`: `6`
  - `prereg`: `'docs/MSM_HEAD2_STAGE1A_PREREG_20261118.md'`
  - `script`: `'scripts/msm/eval_head2_stage1a.py'`
  - `claimSlug`: `'msm_head2_stage1a_book_ic_20261118'`
- **Claim (`scripts/record_claim.mjs`):** `msm_head2_stage1a_book_ic_20261118` recorded in `performance_audit` (`signal_type = 'RESEARCH_CLAIM'`) after the counted run, citing `docs/MSM_HEAD2_STAGE1A_PREREG_20261118.md` and `docs/MSM_HEAD2_STAGE1A_RESULT_20261118.md`.
- **Register row (`docs/IMPROVEMENT_REGISTER_20261104.md`):** new row `130` opened at Stage 1a start with explicit `cheapest next test` and `retire rule` (`co-025`).
- **Research board (`scripts/lib/researchBoard.mjs`):** new `yellow` item tied to row `130` (`MSM Head 2 Stage 1a: NQ depth OFI + Micro-Price Divergence IC`), updated via `node scripts/learning_monitor_build.mjs`.
- **Index rebuild:** `node scripts/build_research_index.mjs` and `node scripts/check_research_organized.mjs` (must exit 0).

### 11.2 Retire / park rule (`co-025`)
- **Never retire on a single estimate or prior.**
- If Stage 1a is **NOT PASSED**:
  - **Park** the depth-book direction family with exact observed ICs, partial ICs, 1-day / 5-day block CIs, realized MDEs (both IC and descriptive MNQ gross USD/trade), and the `{0, 1, 5, 15, 60 s}` decay curve.
  - **Retire threshold (`co-025`, verbatim rule, no new IC threshold):** retirement requires **2 pre-registered nulls, each with MDE $\le 0.015 \times \text{ADR20}$** (~7 pt $\approx \$14$ on 1 MNQ). For Stage 1a the MDE that counts is `2.49 * SE_boot` of the realized within-day top-minus-bottom rank-decile gross move in points (section 6.5) at the registered horizon; the IC MDE and `3.24 * SE_boot` are reported, not used for retirement.
  - Stage 1a counts as **null #1** (if powered) for `OFI_30s`, `mp_mid_30s`, and `mp_last_30s` at `delay = 15 s` (note look 52 was an earlier instantaneous `imb_best` null, distinct from 30 s time-weighted `mp_mid_30s` and `OFI_30s`).
  - **Next-step tree on NOT PASSED:**
    - If `delay in {0, 1, 5 s}` shows strong raw/partial IC that decays to 0 by `15 s`: log as **execution-latency bottleneck** (signal exists below 15 s, killed by current DTC path; parked until sub-15 s execution exists).
    - If `delay in {0, 1, 5 s}` is also null: parked; a second powered pre-registered null (e.g. on prospective `2026-11-18+` depth sessions) retires the touch-book OFI / Micro-Price Divergence family under `co-025` (user revives only).

---

## Amendment H1 (harness criteria only, 21:51 ET 2026-11-17, BEFORE the freeze and before any real outcome read; Claude, pending Hydrogen High review)

Harness run on all 87 clean dates (evaluator commit eac390b + staircase test 1f30c60; logs scratch/msm/head2/stage1/harness_noise_87.log, harness_planted_87.log; JSON scratch/msm/head2/stage1/eval1a/harness_noise.json, harness_planted.json):
- **Noise (50 seeds, 300 cell-draws):** raw rejections 10/300 = 3.3 percent (criterion <= 9 percent: PASS); SD(z) rho_day 0.998, partial 0.991, pooled 0.969 (bands: PASS). Per cell SD(z) 0.72-1.17 (OFI_30s T=300 the narrowest = conservative). **Stage passes 3/50** (seed 1 with all 5 gates incl. placebos; seeds 34 and 47 with Gates 1-3 + 5, placebos not run) -> the section 10 criterion "PASS == False on 50/50" FAILS.
- **Planted A (rho 0.06):** target cell passes all 5 gates; placebo means -0.0004 / within +-0.005: PASS. **Planted B (rho 0.022, the worst-Holm MDE):** target passes all 5 gates (rho_day +0.0212, z 6.3), but realized SE 0.0034 is below the section 9 guess band 0.0045-0.0080 -> criterion FAILS.

Why both failed criteria are mis-specified (not evaluator defects):
1. The test is DESIGNED with a family-wise false-positive rate <= 5 percent (Holm over 6 one-sided cells at alpha 0.05; Gates 2-5 can only lower it). Under a calibrated test the expected count of false stage passes in 50 noise seeds is up to ~2.5, and P(0 of 50) at a 4 percent rate is only ~13 percent; "0/50" demanded a false-positive rate the design never claimed. The observed 3/50 = 6 percent (exact 95 percent CI 1.3-16.5 percent; 2 of the 3 without the placebo gate) is consistent with the nominal rate, and the calibration statistics that test the bootstrap directly (rejection rate, SD(z)) pass.
2. The section 9 SE band was an analytical GUESS for REAL data; synthetic noise is homogeneous across days (no day-to-day variation in the true IC), so its SE is a lower bound on the real one. The real check of the SE is SD(z) on noise, which passes.

Amended harness criteria (replacing only the two failed items; everything else in section 10 unchanged):
- Noise: false stage-pass count over 50 seeds <= 5 (Gates 1-3 + 5 on seeds 2-49; full Gates 1-5 on seeds 0-1; upper end of a binomial at the ~3.8-5.0 percent null pass rate; Hydrogen High job 28 re-derived p_null ~0.038, P(X <= 5) = 0.988), with the rejection-rate and SD(z) criteria as written.
- Planted B: all 5 gates pass for the target cell (achieved), and the realized SE is reported next to the section 9 guess (not gated).

No change to the registered cells, features, outcome, gates, alpha, Holm family, placebos, or sample. The real-data result will be read against the same 5-gate rule.

**H1 review:** Hydrogen High job 28 (scratch/hydrogen_msm_stage1a_harness_review_job28_20261117.md), verdict FREEZE AFTER FIXES: Amendment H1 legitimate (null stage-pass rate ~3.8 percent re-derived from the empirical cell correlations; 3/50 has P(X >= 3) = 0.30; per-cell SD(z) 0.72 / 1.17 reverted to 1.16 / 0.91 on 100 further seeds = finite-sample variance); both MUSTs (code criteria synced to H1; section 6.3 pooled-bootstrap wording) and SHOULDs 1-4 (wording, 30 s descriptive stall mask, claimSlug on the look, 5-day CI printed) applied by Claude.
