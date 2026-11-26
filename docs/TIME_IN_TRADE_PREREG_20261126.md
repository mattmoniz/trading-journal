# Pre-Registration: Time-in-Trade Deep Dive — Causal Landmark Analysis (J113)

**Date:** 2026-11-26  
**Branch:** `hydrogen/J113-time-in-trade`  
**Family:** `time_in_trade_20261126`  
**Register:** row 193 (`docs/IMPROVEMENT_REGISTER_20261104.md`)  
**Claim Slug:** `time_in_trade_20261126`  
**Primary Tests Count (`tests`):** `14` (`12` candidate `(L, trigger)` landmark exit rules evaluated on H2 + `2` session-specific H1-frozen picks `RTH_H1_PICK`, `GLX_H1_PICK`)  
**Status:** Pre-registered **BEFORE** reading any outcome labels (`dollars_LIVE`, `outcome_LIVE`, etc.) on `2026-07-09..2026-11-25`.  
**Scope:** Offline history-only explore study (`reports/time_in_trade_2026-11-26.json` + `.md` + unit tests). Zero live order-path changes, zero production writes, zero restarts, zero merge. Any rule achieving `WORKS` is a **LEAD only** (described precisely for Claude to consider as a shadow exit book in `tournament.py` after audit).

---

## 1. Motivation & Context (Cited, Not Redone)

- **J110 (`reports/flip_stale_exit_2026-11-26.md`, Look `#561`, Register row `192`):** Causal per-unit 75th-percentile stale-time exit (`T1_q75`) gained `+$2,107.45` vs `B0` and halved max trailing drawdown (`-$5,611.05`, `93.5th` pct vs placebo), saving `$22,799` on later losers while cutting `$20,940.55` of later winners, but failed frozen `H2` (`-$1,313.20`) and `ALL_ELIGIBLE` (`-$2,658.95`) — verdict `CAN'T TELL YET`.
- **Survivorship bias in raw hold-time tables:** Grouping closed `B0` trades by realized hold duration (`<15m -$4,890`, `>4h +$2,988`) mixes stop-outs (short by construction) with survivors. Proper evaluation requires a **landmark design** comparing `'close now at L'` vs `'hold'` on the **exact same population** of trades still open at landmark `L`.
- **User rule (2026-10-20):** No profit-lock / trailing-stop research; this study evaluates **time in trade** and **causal state at landmark `L`**.

---

## 2. Population, Data Window, Fills & Causal Boundaries (`hr-002`, `hr-005`, `hr-008`, `hr-022`, `hr-039`, `cv-025`, `cv-030`, `cv-118`)

- **Date Window:** `2026-07-09..2026-11-25` (`eff_session_date`). Assert zero dates in sealed window `2025-05-17..2026-06-14` (`assert_no_sealed_dates`).
- **Blind Masking (`hr-022`):** `tournament.compute_blind_mask(df)` masks all `13` `SIM_FORWARD_TEST` streams `>= addedDate` and `ODTE_ORB_* >= 2026-11-25`. Tell bar-speed forward tags (`>= 2026-11-27`) and Head 2 forward outcomes are never read.
- **Primary Population:** `B0` book (`tournament.simulate_book(DEFAULT_CHAMPION_SPEC)` on `fire_sim` `LIVE` fills, `1 MNQ`, `$2/pt`, `$2.00` RT commission), verified with `0` parity mismatches via `scripts/fire_sim/flip_stale_engine.py`.
- **`AMT_TELL` Isolation:** `AMT_TELL_*` stays strictly on its frozen rules; never modified in Q3 and never mixed into pooled verdicts; reported separately in Q1/Q2 (where `N >= 20`).
- **Sessions & Walk-Forward Halves:** `RTH` and `GLX` reported separately and pooled (`hr-002`, `hr-039`). Walk-forward halves split at the `hr-061` confound boundary: `H1 <= 2026-10-10`, `H2 >= 2026-10-13`. Chronological thirds (`T1`, `T2`, `T3`) split by `eff_session_date`.
- **Causal MTM & State (`cv-118`) and Exit Fills (`cv-030`):**
  - At landmark time `t_L = t_entry_LIVE + L * 60s`, all 1-minute NQ bar features use ONLY bars stamped at bar start with `bar.ts <= floor_min(t_L) - 1 min`.
  - MFE so far at `t_L` uses ONLY 1-minute NQ bars whose full span lies after entry and before `floor_min(t_L)`: `et_entry_ns <= bar.ts <= floor_min(t_L) - 1 min`.
  - `close_now_pnl` reuses `TickSessionCache.resim_exit(rec, next_bar_open_ns(t_L))` (`exit_bar.ts = floor_min(t_L) + 1 min`, `simulate_fire_by_model`, 1-tick LIVE slip, `$2/pt`, `$2.00` RT).
  - `hold_pnl = rec['orig_y']`. `value_of_holding = hold_pnl - close_now_pnl` (`> 0` means holding won; `< 0` means closing at `L` saved money).

---

## 3. Pre-Registered Questions

### Q1 — Descriptive Landmark Curve (`L in {5, 15, 30, 60, 120}` minutes)
At each landmark `L`, select the exact population of filled non-`AMT_TELL` B0 trades still open at `L` (`et_entry_ns <= t_L_ns < et_exit_ns`). Report:
- `N` open trades, `%` of B0 filled trades still open, mean `value_of_holding` (`sum(vh)/N`, `hr-062`), total `$` `sum(vh)`, day-blocked ratio bootstrap `CI80` (`2,000` draws, seed `20261126`), jackknife (`drop best day` and `drop worst day`), and `%` of open trades where holding beat closing.
- Report Pooled, `RTH`, `GLX`, and `AMT_TELL` separately. Identify whether holding is negative on average after any landmark `L`.

### Q2 — Causal State Splits at Landmark `L` (`N >= 20` only)
Split `value_of_holding` at each landmark `L` by strictly causal state variables:
- **(a) Open P&L sign & risk-normalized size (`R_open = open_pts / risk_pts`, `risk_pts = side * (entry_px - stop_level)`):**
  - Sign: `UNDERWATER` (`open_mtm < 0`), `FLAT_OR_PROFIT` (`open_mtm >= 0`).
  - Risk buckets: `DEEP_LOSS` (`<= -0.50R`), `MOD_LOSS` (`(-0.50R, -0.10R)`), `FLAT` (`[-0.10R, +0.10R]`), `MOD_PROFIT` (`(+0.10R, +0.50R)`), `STRONG_PROFIT` (`>= +0.50R`).
- **(b) Progress toward target vs stop:** For `STOP_TARGET_EXPIRY` with `reward_pts = side * (t1_level - entry_px) > 0`, `prog = open_pts / reward_pts` if `open_pts >= 0` else `open_pts / risk_pts`; else `NO_TARGET`.
  - Buckets: `NEAR_STOP` (`<= -0.50`), `TOWARD_STOP` (`(-0.50, 0)`), `TOWARD_TARGET_EARLY` (`[0, +0.50)`), `NEAR_TARGET` (`>= +0.50`), `NO_TARGET`.
- **(c) Max favourable excursion so far (`R_mfe = mfe_pts_so_far / risk_pts`):**
  - Coarse: `NO_FAV_0` (`R_mfe <= 0`) vs `ANY_FAV_GT0` (`R_mfe > 0`).
  - Risk buckets: `NO_FAV_LT010` (`< 0.10R`), `SMALL_FAV` (`[0.10R, 0.25R)`), `MOD_FAV` (`[0.25R, 0.50R)`), `STRONG_FAV` (`>= 0.50R`).
- **(d) Family, session, time of day (`tod_bucket` at `t_L`):**
  - `sess` (`RTH`, `GLX`), `style_group` (`FADE`, `CONT`), `switching_family` (by `sess`), `tod_bucket` (`RTH_OPEN_IB`, `RTH_MID_AM`, `RTH_MIDDAY`, `RTH_PM`, `GLX_ASIA`, `GLX_EUROPE`, `GLX_PRE_RTH`).
- **(e) Day volatility so far (`range_so_far_z` at `t_L`):**
  - Cumulative session high-low range up to `floor_min(t_L) - 1 min` z-scored against trailing `20` sessions at the exact same minute-of-session (min `10` sessions), matching J108 Part C: `LOW_LT_N05` (`z < -0.5`), `NORMAL` (`-0.5 <= z <= 0.5`), `HIGH_GT_P05` (`z > 0.5`).
- Report ONLY cells with `N >= 20` (`hr-008`), including `sum(vh)/N`, day-blocked `CI80`, day-clustering shares (`top5_abs_day_share`, `top1_day_share`), and chronological thirds (`T1`, `T2`, `T3`, `thirds_same_sign`).

### Q3 — Walk-Forward Landmark Rule vs Matched-Count Placebo (`14` primary tests)
- **Candidate Grid (`12` rules):** Landmarks `L in {15, 30, 60, 120}` x causal triggers:
  1. `NO_FAV_010`: `R_mfe < 0.10`
  2. `NO_FAV_025`: `R_mfe < 0.25`
  3. `UNDERWATER`: `R_open < 0.0`
- All thresholds are purely dimensionless fractions of each trade's own stop distance (`hr-003`), zero fixed-point thresholds.
- **Walk-Forward Selection on H1 (`<= 2026-10-10`, requiring `N_exits_H1 >= 20`):**
  - `POOLED_H1_PICK`: best `(L, trigger)` on H1 pooled net `$` delta vs B0.
  - `RTH_H1_PICK`: best `(L, trigger)` on H1 RTH net `$` delta vs B0 (applied to RTH only).
  - `GLX_H1_PICK`: best `(L, trigger)` on H1 GLX net `$` delta vs B0 (applied to GLX only).
- **Frozen Evaluation on H2 (`>= 2026-10-13`) via full book simulation (`simulate_book_with_exits`):**
  - Score all `12` candidate rules plus the `2` session-specific H1-frozen picks (`14` tests total) on H2.
  - **Placebo (`200` seeds, `seed = 20261126 + s`, `cv-029`):** Within each `(half, sess)` stratum, close the exact same NUMBER `K_{half,sess}` of B0 non-`AMT_TELL` trades still open at landmark `L`, chosen uniformly at random without replacement, and simulate the full session book (`DLL_1K` + `off_for_day`).
  - **Holm-Bonferroni (`alpha = 0.10`):** Applied across the `12` candidate rules on H2 (and across all `14` primary tests) using H2 day-blocked `p_boot`.
  - **Verdict Rules (evaluated on frozen H2):**
    - **`WORKS`:** `N_exits_H2 >= 20`, H2 `$` delta `> 0` vs B0, H2 `CI80[0] > 0` (`p_holm <= 0.10`), H2 `jackknife_delta > 0` (survives dropping best day in H2), AND H2 delta `>= 90th` pct of 200-seed H2 placebo.
    - **`CAN'T TELL YET`:** H2 `$` delta `> 0` vs B0 and `>= 50th` pct vs placebo (or promising single-session lead with `CI80[0] > 0`), failing one or more `WORKS` gates (`CI80` straddles 0, `p_holm > 0.10`, `jackknife_delta <= 0`, `50 <= pct < 90`, or `N_H2 < 20`).
    - **`DOESN'T WORK`:** H2 `$` delta `<= 0` vs B0, OR `< 50th` pct vs placebo.

### Q4 — Cost Side & Prop Eval View (`tournament.simulate_prop_eval`)
- Reported for any `WORKS` rule (and diagnostically for the H1-selected picks):
  - Later winners cut (count & `$`), later losers saved (count & `$`), avg hold minutes saved, max trailing drawdown diff (`dd_diff`), and `$2k trailing DD / $3k target` prop eval metrics (`passes`, `busts`, `avg_days_to_pass`, `avg_days_to_bust`, `prop_score`, `max_trailing_dd`) via `tournament.simulate_prop_eval` with early-exit updated `y`, `exit_abs`, and `mae_pts_LIVE`.

---

## 4. RESULT (Look `#563`, `reports/time_in_trade_2026-11-26.json`, `reports/time_in_trade_2026-11-26.md`)

- **Population & Parity:** `9,759` clean non-blind fires across `100` sessions (`2026-07-09..2026-11-25`, `0` sealed dates). Exact B0 parity (`0` mismatches, `1,221` trades, `-$5,153.70`; `1,114` non-`AMT_TELL` filled: `780` RTH, `334` GLX; `AMT_TELL` isolated `64` filled, `0` modified). Prop eval parity diff `$0.00`.
- **Q1 (Descriptive Landmark Curve `hold - close_now`):**
  - `5m`: `N=729` (`65.4%`), mean `-$2.85/tr` (`CI80 [-14.30, +8.35]`; RTH `448` `-$2.38`, GLX `281` `-$3.61`).
  - `15m`: `N=489` (`43.9%`), mean `-$2.43/tr` (`CI80 [-18.28, +13.74]`; RTH `270` `-$1.75`, GLX `219` `-$3.26`).
  - `30m`: `N=344` (`30.9%`), mean `+$0.78/tr` (`CI80 [-20.57, +22.85]`; RTH `169` `+$4.16`, GLX `175` `-$2.47`).
  - `60m`: `N=208` (`18.7%`), mean `-$1.78/tr` (`CI80 [-36.03, +32.47]`; RTH `92` `-$11.32`, GLX `116` `+$5.79`).
  - `120m`: `N=122` (`11.0%`), mean `-$15.10/tr` (`CI80 [-65.64, +41.46]`; **RTH `N=46` (`5.9%`) `-$36.47/tr`, `CI80 [-61.45, -9.46]`, drop-worst-day `-$1,192.50`**, `30.4%` hold > close; GLX `N=76` `-$2.16/tr`, `CI80 [-81.18, +83.50]`).
  - `AMT_TELL` isolated: `5m` `30` `+$14.27`, `15m` `23` `-$50.93`, `30m` `21` `-$88.98`, `60m` `18` `-$3.06` (thin), `120m` `0`.
- **Q2 (Causal State Splits, `N >= 20`):** Holding late (`60–120m`) hurts most on trades that already had strong favourable moves without reaching target (`120m` `STRONG_FAV_GE050` `N=56` `-$97.33/tr` `CI80 [-143.74, -52.34]`; RTH `120m` `FLAT_OR_PROFIT` `N=24` `-$80.48/tr` `CI80 [-115.00, -47.23]`) and on stalled zero-MFE trades at `60m` (`POOLED NO_FAV_LT010` `N=31` `-$79.17/tr` `CI80 [-146.12, -16.29]`, all 3rds negative) and quiet low-range RTH days (`15m` `-$14.42/tr`, `60m` `-$34.57/tr`, `CI80 < 0`). Conversely, `RTH DEEP_LOSS_LE_N050` at `15m` (`N=28`, `+$41.02/tr`) and `30m` (`N=21`, `+$66.24/tr`) recovered on average.
- **Q3 (Walk-Forward H1->H2 vs 200-Seed Placebo, `14` primary tests):** **Zero rules pass `WORKS` (`[]`).** All 3 H1 picks failed frozen H2 (`POOLED_H1_PICK = L15_NO_FAV_010` `H1 +$2,200 -> H2 -$1,042.10` `24.5th` pct; `RTH_H1_PICK = L60_UNDERWATER` `H1 +$1,201 -> H2 -$648.50` `42.0th` pct; `GLX_H1_PICK = L15_NO_FAV_025` `H1 +$1,847.80 -> H2 -$2,345.10` `16.5th` pct). `4/12` grid rules scored `CAN'T TELL YET` on H2 (`L60_NO_FAV_010` `N=31` `H1 +$1,158.50` / `H2 +$1,347.90`, `N_H2=14 < 20`, `77.5th` pct, `p_holm=1.0`, `DD -$2,082.90`); `8/12` plus both session picks scored `DOESN'T WORK`.
- **Q4 & Decision:** No shadow exit book queued; `L60_NO_FAV_010` and `RTH 120m` stay logged as descriptive leads only (`co-025`).
