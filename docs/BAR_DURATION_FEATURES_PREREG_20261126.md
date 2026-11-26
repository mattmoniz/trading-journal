# Pre-Registration: 500V Bar-Duration & Large-Trade Features + Tournament Stress Gate (J107)

**Date:** 2026-11-26  
**Branch:** `hydrogen/J107-bar-duration`  
**Family:** `bar_duration_20261126`  
**Register:** row 189 (`docs/IMPROVEMENT_REGISTER_20261104.md`)  
**Claim Slug:** `bar_duration_large_trade_20261126`  
**Status:** Pre-registered **BEFORE** reading any outcome labels in `2026-07-09..2026-11-25` or `2023-04..2025-05`. Sealed window `2025-05-17..2026-06-14` and blind forward tests (`SIM_FORWARD_TEST` after `addedDate`, `ODTE_ORB_* >= 2026-11-25`, H60 watch log, U1) are strictly excluded and never read.  
**Scope:** Offline causal feature builder, 500V missing-day bar build + parity verification, explore gate evaluation, tournament challenger plug-in (`scripts/fire_sim/tournament_queue.json`, `replaces_layer: "signal_skip"`), and non-fatal nightly incremental build in `scripts/msm/nightly.sh`. Zero live order-path changes, zero restarts, zero production DB writes.

---

## 1. Motivation & User Question

User (2026-11-26): *"can we add bartime duration and how quickly it changes and how low it gets to try and identify larger investors"*.  
Hypothesis: Sudden acceleration of 500-contract volume bars (very short bar duration relative to same-time-of-day norms, speeding up over recent bars) accompanied by an elevated share of volume in large single trades marks institutional aggression / tape stress where fading setups (`VALUE_FADE`, `GLOBEX_LEVEL`) are more likely to get run over.  
Rule (`hr-003`, user constraint): **No direction** (no signed return / ROC direction) is derived from bar duration or trade size; these features gate **WHEN** only.

---

## 2. 500-Contract Bar Data & Missing-Day Builder (`hr-022`)

- **Bar rule (single source of truth):** `scripts/amt_tell_live/barbuilder.py` (`SessionBars('split')`, `VB = 500`): session spans `18:00 ET` previous calendar day through `17:00 ET` trade date; overflowing trades split across bars preserving aggressor side; columns `idx, start_s, end_s, O, H, L, C, vol, bid_vol, ask_vol, n_trades, complete`.
- **Sources by era:**
  1. Explore (`2023-03-07..2025-05-16`): `scratch/volbars500_full_20261028/<date>.bars.tsv`.
  2. Gap (`2026-06-15..2026-10-27`): built from `scratch/msm/ticks/NQ/<date>.parquet` via `scripts/msm/store.load_session(d)` + `SessionBars('split')` and written to `scratch/volbars500_20260615/<date>.bars.tsv` (complete bars + partial end bar, exact `.bars.tsv` format).
  3. Live/recent (`>= 2026-10-28`): `scratch/amt_tell_live/<date>.split.bars.tsv` (falling back to `SessionBars('split')` from `scratch/msm/ticks/NQ/<date>.parquet` if a session file is not yet present).
- **Parity check:** Reconstruct `>= 3` dates in `scratch/volbars500_full_20261028` and `>= 3` dates in `scratch/amt_tell_live` from `scratch/msm/ticks/NQ/<date>.parquet` using `SessionBars('split')` and verify exact bar count, `start_s`/`end_s` (`< 0.01 s`), OHLCV, and `bid_vol`/`ask_vol`.

---

## 3. Strictly Causal Per-Fire Features (`cv-118`, `cv-028`, `hr-002`, `hr-003`, `hr-039`)

- **Decision time cutoff (`t_dec`):**
  - For `active_setups` / `fire_sim` fires: `t_dec = floor_minute(fired_ts)` converted to session seconds `sec` since `18:00 ET` (`eff_session_date - 1d`). Only completed 500V bars with `end_s < t_dec_sec` (`complete == 1`) and ticks with `sec < t_dec_sec` are visible. This guarantees zero sub-minute lookahead even when `fired_at` is stamped at 1-minute bar start (`cv-118`, `cv-121`).
  - For 2-year explore `AMT_TELL` (`scripts/amt_vbars/trades_V1_explore.csv`): entry occurs at open of bar `ei` after signal bar `sig = ei - 1` closes, so `t_dec_sec = bar_end_s[sig] + 1e-6` (closed bars `0..sig` and ticks `sec <= bar_end_s[sig]`).
- **Session & Time-of-Day Buckets:**
  - `sess` in `{'RTH', 'GLX'}` kept strictly separate (`RTH` = `[09:30, 16:00) ET`, `sec in [55800, 79200)`; `GLX` = outside RTH).
  - `tod_bucket` = 15-minute ET clock bucket `(minute_of_day // 15) * 15`.
- **Trailing 20-Session TOD Normalizer:**
  - Computed strictly from prior non-sealed sessions (`d_prev < eff_session_date`, last `20` sessions with valid samples for `(sess, tod_bucket)`, requiring `>= 10` prior sessions; `NaN` otherwise). Never crosses `2025-05-17..2026-06-14`.
  - Per `cv-028`, rolling-window metrics (`dur_min10`, `dur_min30`, `big_share5`, `big_share15`) are sampled in each prior session at the **same** 1-minute rolling grid frequency inside `(sess, tod_bucket)` so the denominator SD matches the live reading frequency.
- **Four Feature Groups:**
  1. **`dur_z`:** `z`-score of `log(max(end_s[k] - start_s[k], 1e-3))` for the last closed 500V bar `k` vs trailing 20 sessions' closed bars in `(sess, tod_bucket)`. (`dur_z < 0` = faster/shorter bar; `fast_z = -dur_z > +1.5` means `> 1.5 sigma` fast.)
  2. **`dur_accel_3`, `dur_accel_6` (and `dur_accel_3_z`, `dur_accel_6_z`):** `log(dur[k]) - log(dur[k - w])` for `w in {3, 6}` closed bars (`< 0` means speeding up).
  3. **`dur_min10_z`, `dur_min30_z`:** `z`-score of `log(min(dur_j))` over closed 500V bars in `[t_dec_sec - W, t_dec_sec)` for `W in {600, 1800}` seconds (`10 / 30` minutes), vs trailing 20 sessions' 1-minute grid samples of the same `W`-second window in `(sess, tod_bucket)`. (`dur_min*_z < 0` = faster extreme.)
  4. **`big_print_share5_z`, `big_print_share15_z`:** Volume share in single trades with `size >= p99_size(d, sess)` over `[t_dec_sec - W, t_dec_sec)` for `W in {300, 900}` seconds (`5 / 15` minutes), `z`-scored vs trailing 20 sessions' 1-minute grid samples of the same `W`-second window in `(sess, tod_bucket)`. `p99_size(d, sess)` is the 99th percentile of trade `size` in session track `sess` across the trailing 20 prior sessions strictly `< d` (min `10` prior sessions).

---

## 4. Explore Populations & Stress Gate Protocol

- **P1 (Primary — Unified Candidate Pool / Tournament Replay):**
  - `engine_b_ml.prepare_all_fires(window_end='2026-11-26')` over `2026-07-09..2026-11-25` (1 MNQ, `dollars_LIVE`, `$2.00` RT commission included), evaluated on Champion `B0` (`tournament.DEFAULT_CHAMPION_SPEC`: S2 day switch + Off-for-the-day + `$1,000` DLL + `AMT_TELL_*` `EXEMPT_FROZEN` + `VACUUM_EXP_*` `DEMOTED` + blind masking).
  - Stress gate applies to **FADE** fires (`bet_class in ('VALUE_FADE', 'GLOBEX_LEVEL')`) eligible under `B0` (non-exempt, non-demoted, non-masked).
  - Halves (`hr-061`): `H1 <= 2026-10-10`, `H2 >= 2026-10-13` (excluding `2026-10-11/12` confound boundary from half summaries).
  - Warm-up for bar/tick normalizers: `2026-06-15..2026-07-08` (bars & ticks only; zero outcome reads).
- **P2 (2-Year Explore AMT Tell):**
  - `scripts/amt_vbars/trades_V1_explore.csv` (`2023-04-04..2025-05-16`, `1,760` entries, `488` dates, RTH, 1 MNQ, `$2` RT). Chronological halves split at median session date.
- **P3 (2-Year Explore Level Fades):**
  - `active_setups` rows with `origin_status = 'BACKFILL'`, `is_cluster_primary = true`, `trade_date in 2023-11-16..2025-05-16`, `setup_type LIKE '%_FADE_%' OR setup_type LIKE '%_OVERNIGHT'`. Chronological halves split at median `trade_date`.
- **Pre-Specified Gate & Grid:**
  - **Primary fixed rule (brief example):** `G_FAST15_ACCEL3`: skip fade when `-dur_z >= 1.5` (`dur_z <= -1.5`) AND `dur_accel_3 < 0`.
  - **Full grid (all reported, no cherry-picking):**
    - Speed metric `S in {'dur_z', 'dur_min10_z', 'dur_min30_z'}`
    - Fast threshold `k in {1.0, 1.5, 2.0}` (`-S >= k`)
    - Accel condition `A in {'none', 'accel3_lt_0', 'accel6_lt_0'}`
    - Large-print condition `L in {'none', 'bp5_ge_1', 'bp15_ge_1'}` (`big_print_share*_z >= 1.0`)
  - **Walk-Forward Selection:**
    - `WF_H1_TO_H2`: select best grid rule on `H1` by `Prop Score` improvement over baseline (requiring `>= 15` disagreed fires in `H1`), freeze, and score OOS on `H2`.
    - `WF_WEEKLY` (on P1): after `40` warmup sessions, every Monday select best grid rule on strictly prior closed sessions (`>= 15` disagreed fires) and apply causally to that week (`B_WF`).
- **Metrics & Random-Skip Control:**
  - Report `net ($)`, `$/trade`, `max_trailing_dd ($)`, `prop_score = net - 1.5 * DD`, `n_disagreed`, `n_disagreed_sessions`, paired `delta` vs `B0` (or vs always-on in P2/P3), day-blocked bootstrap `CI80` and `CI95` (`2,000` draws, seed `20261126`), one-sided `p_boot`, jackknife (`delta` dropping best disagreed session), `RTH`/`GLX` split, `H1`/`H2` split, per-`unit_dir` breakdown, and **matched-rate random skip placebo** (`200` seeds matching exact per-`unit_dir` skip count among eligible fades).

---

## 5. Success Rule & Three Buckets

- **`WORKS`:** Walk-forward OOS (`WF_H1_TO_H2` on P1 `H2` or `WF_WEEKLY`, corroborated across P2/P3 if applicable) improves Champion `B0` on disagreed fires with `delta > 0`, day-blocked `CI80[0] > 0`, `DD <= B0`, `jackknife_delta > 0`, consistent `RTH` / `GLX` behavior (or clean track-specific documentation per `hr-002`/`hr-039`), and `>= 90th` percentile vs matched-rate random skip.
- **`CAN'T TELL YET`:** Positive directional delta or subset signal with `CI80` straddling `0`, `< 25` disagreed fires, or mixed `H1`/`H2` / placebo percentile `< 90th`.
- **`DOESN'T WORK`:** Walk-forward OOS `delta <= 0`, fails matched-rate random skip (`< 50th` pct), or flips sign across halves/datasets.

---

## 6. Tournament Plug-In & Nightly Pipeline

- Per-fire feature table written to `scratch/fire_sim/bar_duration_features.parquet`, keyed strictly by `id` (`active_setups.id`, `cv-023`), built incrementally by `scripts/fire_sim/bar_duration_features.py` (wired non-fatally into `scripts/msm/nightly.sh` after `extract_fires.mjs` and before `tournament.py`).
- `scripts/fire_sim/tournament.py` supports `signal_skip` model `"bar_duration_stress"` (replaces `signal_skip` layer; respects `EXEMPT_FROZEN` / `DEMOTED` / `MASKED_BLIND`; falls back cleanly to no-skip if feature is `NaN`).
- `scripts/fire_sim/tournament_queue.json` entry `bar_duration_large_trade` is updated with `implemented: true`, `replaces_layer: "signal_skip"`, `clock: "fast"`, and `params` pointing to the frozen walk-forward rule (or primary rule if WF selects no gate, flagged clearly in status/description and `MODEL_CHANGELOG.md`).

---

## 7. RESULT (Look `556`, `reports/bar_duration_eval_2026-11-26.json`)

- **500V Bar Parity (`build_volbars_500.py`):** `6/6` dates matched bar-for-bar (`bad=0`: `2025-03-11`, `2025-03-12`, `2025-05-15` in `volbars500_full_20261028`; `2026-10-28`, `2026-11-10`, `2026-11-24` in `amt_tell_live`). Built all `97` gap-era weekday sessions (`2026-06-15..2026-10-27`).
- **Feature Table (`scratch/fire_sim/bar_duration_features.parquet`):** `15,638` fires (`2026-07-09..2026-11-25`), `< 0.9%` NA rates across all features (`dur_z` mean `-0.011`, SD `1.004`).
- **P1 (Primary — Unified Pool on `B0`, `2026-07-09..2026-11-25`, `9,759` fires / `100` sessions):**
  - `PRIMARY_G_FAST15_ACCEL3` (`dur_z <= -1.5 & dur_accel_3 < 0`): **DOESN'T WORK** (`-$1,233.85` on `57` disagreed / `24` days, `CI80 [-$2,326.49, -$186.15]`, `DD +$965.60`, `28.0th` pct vs 200-seed matched random skip; `H1 -$1,120.85`, `H2 -$113.00`, `RTH -$454.00`, `GLX -$779.85`; direct `-$439.85` + cascade `-$794.00`). Across all `8,143` flat non-exempt fades, the `435` flagged fires averaged `+$3.73/trade` (`+$1,622.95`), so skipping them loses money.
  - `PRIMARY_MIN10_ACCEL3` (`dur_min10_z <= -1.5 & dur_accel_3 < 0`): **DOESN'T WORK** (`-$2,274.35`, `CI80 [-$4,327.85, -$378.90]`, `2.0th` pct).
  - `WF_H1_TO_H2_FROZEN` (`dur_min30_z <= -1.5 & big_print_share5_z >= 1.0`): **CAN'T TELL YET** (`+$317.00` on `24` disagreed / `8` days, `CI80 [-$78.05, +$721.55]`, `jk +$51.50`, `dd_diff -$242.50`, `85.0th` pct, `H1 +$287.50` / `H2 +$29.50` on only `6` H2 disagreed fires, `RTH -$95.00` / `GLX +$412.00`; across all `8,143` flat fades it skipped `212` winners `+$1,234.50`).
  - `WF_WEEKLY_OOS` (after 40d warmup): `-$28.50` on `8` disagreed fires / `2` days (`25.5th` pct).
- **P2 (2-Year Explore `AMT_TELL`, `2023-04-04..2025-05-16`, `1,760` trades / `488` dates):**
  - `PRIMARY_G_FAST15_ACCEL3`: **WORKS ON EXPLORE (`AMT_TELL` only)** (`+$2,233.50` on `112` skipped / `93` days, `CI80 [+$1,146.00, +$3,261.55]`, `CI95 [+$516.19, +$3,719.09]`, `p = 0.0095`, `jk +$2,001.50`, `DD -$746.50`, `95.0th` pct vs matched random skip, `H1 +$333.00` / `H2 +$1,900.50`, `LONG +$838.00` / `SHORT +$1,395.50`).
  - `WF_H1_TO_H2_FROZEN` (`dur_z <= -1.0 & dur_accel_6 < 0`): `+$2,350.50` (`96.5th` pct, `H1 +$710.50` / `H2 +$1,640.00`, `DD -$1,617.50`). Note `big_print_share5_z` / `15_z` hurt on P2 (`-$665` to `-$1,874`).
- **P3 (2-Year Explore BACKFILL Level Fades, `2023-11-15..2025-03-20`, `2,317` trades / `156` dates):**
  - **CAN'T TELL YET / NOISE:** `PRIMARY` `+$491.86` (`CI80 [-$1,318, +$2,356]`, `45.5th` pct); `WF` `+$1,396.32` (`CI80 [-$937, +$3,871]`, `jk -$56.72`, `78.0th` pct).
- **Plug-in:** `bar_duration_large_trade` wired in `tournament_queue.json` (queued behind `phase2_signal_skip_gbm`, `replaces_layer: "signal_skip"`), `bar_duration_features.py --nightly` wired non-fatally in `scripts/msm/nightly.sh`.

