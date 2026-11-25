# Pre-registration (2026-11-25, FROZEN before any `2026-11-18+` outcome read): MSM Head 2 Forward Shadow — Self-Retraining Order-Book Tape Signal (`2026-11-18+` RTH)

**User request (2026-11-25):** *"I know it failed before but i want to see if it improves on its own ... forward shadow."*
**Predecessor:** `docs/MSM_HEAD2_STAGE1A_PREREG_20261118.md` and `docs/MSM_HEAD2_STAGE1A_RESULT_20261117.md` (look **415**, register row **130**, claim `msm_head2_stage1a_book_ic_20261118`).
**Status:** Written and locked **before** any `2026-11-18+` outcome is joined or read.

---

## 0. Prior-null context & `co-025` second-test status

1. **Stage 1a (`2026-07-10..2026-11-16`, `87` clean RTH sessions) = NOT PASSED (powered null #1):**
   All `6` registered cells (`{OFI_30s, mp_mid_30s, mp_last_30s} x {T=60s, T=300s}`, `delay = 15 s`) had $|\bar{\rho}_{\text{day}}| \le 0.0076$, every 1-day and 5-day CI spanned `0`, and realized decile gross-move MDEs were `0.46–1.29` pts (far below `0.015 * ADR20 ~ 7` pts). The depth-era window `2026-06-15..2026-11-17` is permanently **spent** for Head 2 direction.
2. **Why this forward test exists:**
   Per `co-025`, retiring the touch-book OFI / micro-price divergence family requires a **second independent pre-registered powered null**. This prospective `2026-11-18+` self-retraining forward shadow run IS that second pre-registered test.
   - If it **PASSES** the Section 7 rule below (positive day-blocked IC CI AND positive cost-aware net paper P&L in BOTH halves), it earns a frozen-parameter follow-up review (never places live orders automatically).
   - Otherwise, if realized MDE satisfies the `co-025` power bound (`MDE <= 0.015 * ADR20`), it counts as **powered null #2** and **RETIRES** the Head 2 touch-book OFI / micro-price divergence family (only the user may revive).

---

## 1. Ledger, claim & registration (`co-023`)

- **Ledger family:** `msm_head2_forward_20261125`
- **Window kind:** `FORWARD` (logged **once** via `scripts/msm/log_look.mjs` at `--read`, NEVER before)
- **Holm test count (`tests`):** `8` (`6` Stage 1a single-feature cells + `2` self-retraining model cells)
- **Claim slug (`scripts/record_claim.mjs`, recorded at the read):** `msm_head2_forward_shadow_20261125`
- **Register row:** `docs/IMPROVEMENT_REGISTER_20261104.md` (linked to row `130`)
- **Implementation:** `scripts/msm/head2_forward.py` (reusing `scripts/msm/eval_head2_stage1a.py`, `scripts/msm/features_s1.py`, `scripts/msm/fills.py`, `scripts/msm/cv.py`, `scripts/msm/eval_head1.py`, `scripts/depth_absorption/depth_reader.py`, `scratch/msm/head2/stage0/reconstruct_stage0.py`, per `hr-022`).
- **Orders:** ZERO. Strictly shadow-only; `orderSweep.js`, `sim1SwitchGate.js`, and production tables are untouched.

---

## 2. Sample & clean-date selection (`2026-11-18+`, RTH only)

- **Forward start:** `2026-11-18` (strictly excluding `<= 2026-11-17` spent depth era and `2025-05-17..2026-06-14` sealed window; asserted mechanically via `assert_no_sealed_or_spent`).
- **Clean-date eligibility (outcome-blind, identical to Stage 1a §2):**
  A weekday RTH session `d >= 2026-11-18` enters the forward sample iff ALL hold:
  1. Valid NQ `.depth` file selected deterministically across `SierraChart` and `SierraChart-DTC` (`n_records >= 1000`, `error == ""`, `has_rth == True`, contract matches `scratch/msm/ticks/NQ/<d>.meta.json`).
  2. Full RTH coverage: `rth_gaps_gt_60s <= 0`, `rth_missing_open_s <= 60.0`, `rth_missing_close_s <= 60.0`.
  3. Build & contract parity (`build_<d>.json`): `has_rth == True` and `scale_check == "OK"` (`depth_code == tick_code` and `0.98 <= book_mid_median / tick_median <= 1.02` using `depth_reader.detect_price_scale()`).
  4. Upstream MSM exclusions: `d` is NOT in `eval_head1.exclusions(NQ_minutes)` (`bad | unsafe | roll | thin`).
  5. Downstream 1 s features & ticks: `scratch/msm/ticks/NQ/<d>.parquet` exists, `feat_<d>.parquet` has `23,400` rows, `stats_<d>.json` has `no_valid_state_secs == 0`, and `>= 100` jointly feature-valid grid points exist for `T = 60 s` and `T = 300 s`.

---

## 3. Grid, features, controls & strict nightly separation (`cv-118`, `hr-070`)

- **Decision grid:** Identical to Stage 1a (`eval_head2_stage1a.full_grid()`): regular 5-second RTH grid `i_k in [305, 23025]` (`09:35:05..15:53:45 ET` for `T = 60 s`, `4,545` pts/day; `[305, 22785]` for `T = 300 s`, `4,497` pts/day).
- **Execution delay:** `delay = 15 s` (`eval_head2_stage1a.CONFIG['registered_delay_s']`).
- **Features (all strictly `< t = rth_start_s + i`, fixed prior sign `+1`, mirror class `NEGATED`):**
  1. `OFI_30s` (causal 20-prior-session same-clock MAD over `2026-11-18+` clean sessions only, falling back to trailing 60-min within-session MAD when `< 5` prior forward sessions or `< 60` reference points exist, floor `1.0`).
  2. `mp_mid_30s` (30 s mean of `tw_mp_mid`, requiring `>= 25` finite seconds).
  3. `mp_last_30s` (30 s mean of `mp_div_last_end` with `-1 ms` trade jitter margin, requiring `>= 25` finite seconds).
  *(Stall-free 30 s mask from `features_s1.py`; uses tick/event counts and `num_trades`, never bar volume per `hr-070`.)*
- **Causal controls (stored for partial IC at the read):** `r_mid_30s`, `r_mid_300s`, `tr_imb_30s`.
- **Prediction-before-outcome invariant (enforced in nightly & unit-tested):**
  - `--score` loads ONLY outcome-blind feature columns (`sec_utc`, `ofi_1s`, `stall_flag`, `tw_mp_mid`, `mp_mid_end`, `mp_div_last_end`, `tw_spread_ticks`) and ticks (`ts_us`, `size`, `side`), NEVER `bid_px`/`ask_px`, and writes `scratch/msm/head2_forward/pred_<d>.parquet` **BEFORE** any outcomes for `d` exist.
  - `--join-outcomes` runs as a **separate step on the next night** (`d < current_session_date`) and writes `scratch/msm/head2_forward/outcomes_<d>.parquet` ONLY for dates whose `pred_<d>.parquet` already exists.
  - `pred_<d>.parquet` is immutable once written; `--score` never overwrites an existing prediction file and refuses any model trained on `trained_through >= d`.

---

## 4. Self-retraining expanding-window model (`H2_MODEL_60s`, `H2_MODEL_300s`)

Two horizon-matched linear models (`T = 60 s` and `T = 300 s`) predict `Delta_mid(i; 15, T)` from `X = [OFI_30s, mp_mid_30s, mp_last_30s]` on clean `2026-11-18+` sessions ONLY:
- **Zero-intercept / exact mirror symmetry:** Every feature is scaled by its causal RMS about `0` (`sqrt(mean(X_j^2))`, computed on training days for `gen >= 1`, or causal prior feature days / `(1.0, 0.35, 0.50)` fallback on day 0), and Ridge uses `fit_intercept=False` (equivalent to mirror-augmented `(X, y) U (-X, -y)`). Therefore `f(-X) = -f(X)` identically and the model cannot learn constant market-drift bias.
- **Generation 0 (`n_joined_days < 5`):** Cold-start equal-weight fixed-sign prior `w = [1/3, 1/3, 1/3]` on RMS-scaled features (zero outcome fitting).
- **Weekly expanding refit (`gen = 1, 2, ...`):** Triggered whenever `n_joined_days >= 5` AND `(n_joined_days - last_refit_n_days) >= 5` (i.e., after `5, 10, 15, 20, ...` joined sessions). Fits `Ridge(fit_intercept=False)` on the **expanding window of all joined `2026-11-18+` sessions** up to `last_joined_date`, selecting `alpha in (10.0, 100.0, 1000.0, 10000.0)` by contiguous date-grouped inner CV (`k = min(3, n_days)` if `n_days < 10` else `5`, with 1-session embargo as in `scripts/msm/cv.py`).
- Refit checkpoints (`models/model_gen_<k>.pkl`) and `models/history.json` record `gen`, `trained_through`, `n_train_days`, `alpha`, and `coef` (weights on scaled features).

---

## 5. Forward scoring, cost-aware paper P&L & learning curve

- **8 Registered cells (`Holm m = 8`, `alpha = 0.05`):**
  - 6 single-feature cells: `{OFI_30s, mp_mid_30s, mp_last_30s} x {T = 60 s, T = 300 s}`
  - 2 self-retraining model cells: `{H2_MODEL_60s (T = 60 s), H2_MODEL_300s (T = 300 s)}` (using the out-of-sample `score_60` / `score_300` logged in `pred_<d>.parquet` before outcomes existed).
- **IC & Inference (reusing `eval_head2_stage1a.py`):**
  - Equal-weight daily-mean Spearman `rho_day` (primary), pooled `rho_pool`, daily-mean partial Spearman `rho_partial_day` over `[r_mid_30s, r_mid_300s, tr_imb_30s]`, 1-day circular block bootstrap (`B = 10,000`, `seed = 20261118`) and 5-day sensitivity (`seed = 20261119`), `M = 200` circular within-day shift placebo (`seed = 20261120`).
- **Cost-aware paper P&L (`1 MNQ`, `$2` RT + `fire_sim LIVE` slippage band):**
  - Signal selection (causal, top/bottom decile): from `pred_<d>.parquet` on the trailing up to `20` prior scored forward sessions (`min_prior_days = 3`), take causal `P10_prior` and `P90_prior` thresholds; on day `d`, `side = +1` if `score >= P90_prior`, `-1` if `score <= P10_prior`, else `0`. *(Within-day top/bottom decile `eval_head2_stage1a.compute_decile_spread` is co-reported for exact continuity with Stage 1a and MDE power calculation.)*
  - Execution cost via `scripts/msm/fills.py` (`fills.live_band(15.0)`, `fills.dollars`): `1 MNQ` (`$2.00/pt`), `$2.00` RT commission + `1 tick (0.25 pt = $0.50)` entry slippage + `1 tick (0.25 pt = $0.50)` exit slippage = **`$3.00` total friction per round-trip trade**:
    $$\text{pnl\_net\_usd}_{d,i} = \text{side}_{d,i} \cdot \Delta\text{mid}(i; 15, T) \cdot \$2.00 - \$3.00$$
  - Reported alongside: non-overlapping 1-position-at-a-time trade replay (`dt >= 15 + T` s) and NQ BBO-crossing spread sensitivity (`ask_px` / `bid_px` + `$2.00` RT).
- **Learning curve:**
  - `rho_day` (with 1-day block SE / CI) and causal cost-aware `pnl_net_usd` computed **separately by refit generation `gen = 0, 1, 2, ...`** so the user can see directly at the read whether expanding self-retraining improves OOS IC and paper P&L as data grows.

---

## 6. Blindness & UI Card (`cv-112`)

- Until `--read`, NO OOS IC or P&L from `2026-11-18+` is computed or displayed.
- `--blind-count` writes ONLY outcome-blind counts + learning-curve generation status (`sessions`, `targetSessions = 60`, `predictions`, `refitGen`, `trainedDays`, `nextRefitAt`, `learningCurveStatus`, `lastSession`, `since`, `capDate`) to `scratch/msm/head2_forward/blind_counts.json` and `public/forward_shadow_counts.json` (`msmHead2Forward`).
- The Models tab (`server/public/quick-check.html`) + Model Lineup (`scripts/lib/modelLineup.mjs`) show counts + learning-curve status only, zero P&L/IC until the read, and tolerate absence (`cv-112`).

---

## 7. Read trigger, Six-Week Cap & PASS / RETIRE verdict (`co-025`)

- **Read trigger:** First run `--read` when clean forward sessions `D >= 60` (`2026-11-18+`, ~mid-February 2027).
- **Six-week cap (`2027-01-06`, 6 weeks from `2026-11-25`):** Per `docs/FORWARD_TEST_SIX_WEEK_CAP_AMENDMENT_20261123.md`, if `D < 60` on `2027-01-06`:
  - If `D < 20`: status `TOO FEW SESSIONS TO JUDGE IN SIX WEEKS` (continue to `60` if recording stays active; do not retire).
  - If `20 <= D < 60`: run blind futility check (`--futility-check`, Lan-Wittes `CP_obs < 0.10`, `z_final = 1.960`, no P&L/IC unblinded). If `CONTINUE`, continue to `D = 60`. If `STOPPED FOR FUTILITY`, run `--read --allow-early` (logs the ONE `FORWARD` look), check `MDE <= 0.015 * ADR20`, and retire under `co-025` if powered.
- **PASS rule (applied mechanically by `evaluate_read()`):**
  A registered cell `c` among the `8` cells **PASSES** iff ALL hold:
  1. `p_holm < 0.05` AND 1-day block 95% CI lower bound of `rho_day > 0`;
  2. Causal decile cost-aware net paper P&L (`1 MNQ`, `$2` RT + `LIVE` 1-tick/side slippage) `> 0` overall AND **`> 0` in BOTH chronological halves (`H1` and `H2`)**;
  3. `rho_day > 0` in BOTH chronological halves (`H1` and `H2`), 1-day block 95% CI lower bound of `rho_partial_day > 0`, and `rho_day` clears `M = 200` circular-shift placebo (`rho_day > max(q95_circ, mean_circ + 2 * sd_circ)`).
- **Verdict:**
  - `PASS` if at least 1 of the 8 registered cells passes all gates.
  - Otherwise: compute realized 80%-power decile gross-move MDE (`2.49 * SE_boot` in pts and MNQ USD) vs `0.015 * ADR20` (where `ADR20` is median 20-day RTH range over the forward sessions). If `MDE <= 0.015 * ADR20`: **Powered null #2 -> RETIRES the Head 2 touch-book OFI / micro-price divergence family per `co-025`** (only the user revives). Otherwise: **PARKED (UNDERPOWERED)**.

---

## 8. Synthetic Harness (must pass before deployment)

Before deployment, `scripts/msm/head2_forward.py --synthetic noise` and `--synthetic planted` must pass using real outcome-blind `feat1s` + ticks from `DATA_ROOT` (`2026-07-10..2026-11-16`, zero `2026-11-18+` outcomes touched) across multi-week expanding refit generations (`gen 0 -> gen 1 -> ...`):
1. **Noise (`>= 30` seeds):** raw cell `p_one < 0.05` rejection rate `<= 9%`, `SD(z_day)` in `[0.75, 1.35]`, and `PASS == False` at false-positive rate `<= 5%` (`<= 3 / 30` seeds).
2. **Planted:**
   - **Strength A** (realistic NQ vol `sigma_base = 2.5 pt/s`, `rho = 0.12`): `H2_MODEL_60s` passes ALL gates (IC CI > 0 AND cost-aware net P&L > 0 in both halves) and shows positive OOS learning across refit generations.
   - **Strength B** (low vol `sigma_base = 0.5 pt/s`, `rho = 0.06` — positive IC but below `$3.00` RT friction): IC CI > 0, cost-aware net P&L `<= 0`, so `PASS == False` (verifies cost gate).
