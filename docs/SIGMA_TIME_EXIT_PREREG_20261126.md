# Pre-Registration: Triggered Standard-Deviation Time Exits (`sigma` of Hold Time & Volatility Clock) (J115)

**Date:** 2026-11-26  
**Branch:** `hydrogen/J115-sigma-time`  
**Family:** `sigma_time_exit_20261126`  
**Register:** row 194 (`docs/IMPROVEMENT_REGISTER_20261104.md`)  
**Claim Slug:** `sigma_time_exit_20261126`  
**Primary Tests Count (`tests`):** `14` (`6` Interpretation A rules + `6` Interpretation B rules + `2` session-specific H1-frozen picks `RTH_H1_PICK`, `GLX_H1_PICK`)  
**Status:** Pre-registered **BEFORE** reading any outcome labels (`dollars_LIVE`, `outcome_LIVE`, etc.) or running any outcome script.  
**Scope:** Offline history-only explore study (`reports/sigma_time_exit_2026-11-26.json` + `.md` + unit tests). Zero live order-path changes, zero production table writes, zero restarts, zero merge. Any rule achieving `WORKS` is a **LEAD only** (described precisely for Claude to write a separate forward preregistration like `docs/TIME60_NO_PROGRESS_FORWARD_PREREG_20261126.md` after audit).

---

## 1. Motivation & Prior Context (Cited, Not Redone)

- **J110 (`reports/flip_stale_exit_2026-11-26.md`, Look `#561`, Register row `192`):** Causal per-unit `75th`-percentile time exit (`T1_q75`) gained `+$2,107.45` vs `B0` and cut max trailing DD by `-$5,611.05` (`93.5th` pct vs placebo), but failed frozen `H2` (`-$1,313.20`) and `ALL_ELIGIBLE` (`-$2,658.95`). J112 showed `68%–82%` of the DD drop comes from generic hold shortening under random exits on a losing book, November reversed `-$3,367`, and `T2_q75` (`MTM <= 0`) lost `-$238.70` (`35th` pct) — `T1_q75` was parked.
- **J113 (`reports/time_in_trade_2026-11-26.md`, Look `#563`, Register row `193`):** Causal landmark analysis (`5m..120m`) found `0/14` rules passing `WORKS` on H2, while surfacing two thin leads: daytime (`RTH`) holding past `120m` lost `-$36.47/tr` (`N=46`, `CI80 [-$61.45, -$9.46]`), and `L60_NO_FAV_010` (close at `60m` if `R_mfe < 0.10`) had `+$1,158.50` H1 (`17` exits) and `+$1,347.90` H2 (`14 < 20` exits, `77.5th` pct, `p_holm = 1.0`). A separate single-read forward prereg (`docs/TIME60_NO_PROGRESS_FORWARD_PREREG_20261126.md`) owns `>= 2026-11-27`.
- **User Idea (2026-11-26):** *"The time thing is very interesting but it might need to be a triggered standard deviation time."*
- **User Rule (2026-10-20):** No profit-lock / trailing-stop research. Both interpretations below measure **elapsed time** (statistical log-hold sigma or market-movement volatility clock) combined with a **lack-of-progress (`R_mfe < m`)** condition, never trailing profit locks.

---

## 2. Population, Data Window, Fills & Causal Boundaries (`hr-002`, `hr-003`, `hr-005`, `hr-022`, `hr-039`, `cv-030`, `cv-118`)

- **Date Window:** `2026-07-09..2026-11-25` (`eff_session_date`). Assert zero dates in sealed window `2025-05-17..2026-06-14` (`assert_no_sealed_dates`). **Zero fires on/after `2026-11-27`** (`docs/TIME60_NO_PROGRESS_FORWARD_PREREG_20261126.md` owns that window).
- **Blind Masking (`hr-022`):** `tournament.compute_blind_mask(df)` masks all `13` `SIM_FORWARD_TEST` streams `>= addedDate` and `ODTE_ORB_* >= 2026-11-25`. Tell bar-speed tags (`>= 2026-11-27`) and Head 2 forward outcomes are never read.
- **Primary Population:** `B0` book (`tournament.simulate_book(DEFAULT_CHAMPION_SPEC)` on `fire_sim` `LIVE` fills, `1 MNQ`, `$2/pt`, `$2.00` RT commission), verified with `0` parity mismatches via `scripts/fire_sim/time_in_trade_engine.py` (`simulate_book_landmark`).
- **`AMT_TELL` Isolation:** `AMT_TELL_*` stays strictly on its frozen rules; never modified in any rule arm, never mixed into pooled verdicts, and reported separately (flagging `N < 20`).
- **Sessions & Walk-Forward Halves:** `RTH` and `GLX` reported separately (`hr-002`, `hr-039`) and pooled. Walk-forward halves split at `hr-061`: `H1 <= 2026-10-10`, `H2 >= 2026-10-13`.
- **Causal Thresholds (`hr-003`):** Every threshold is a `z` / `sigma` or risk-normalized fraction derived from causal trailing distributions — never fixed minutes or fixed points.
- **Causal MTM/MFE (`cv-118`) & Exits (`cv-030`):** At any trigger instant `t`, 1-minute NQ bar features use ONLY bars with `bar.ts <= floor_min(t) - 1 min`, MFE uses ONLY bars with `et_entry_ns <= bar.ts <= floor_min(t) - 1 min`, and exits execute at the next 1-minute bar's open (`next_bar_open_ns(t) = floor_min(t) + 1 min`) via `TickSessionCache` + `simulate_fire_by_model` (1-tick LIVE slip, `$2/pt`, `$2.00` RT).

---

## 3. Two Pre-Registered Interpretations

### Interpretation A — Sigma of Log Hold Time (`6` Primary Rules)
For each `(unit_dir, eff_session_date)` on session `d` (with session type `sess`), gather filled trades of the **same `unit_dir`** from the trailing `60` prior active days (`d_prev < d`) whose `exit_abs < decision_time(d, sess)`.
- Minimum sample scales to the unit's fire rate via `switch_day_replay.causal_scaled_floor(hist_counts, 10, k_scale=0.75, cap_val=20)` (`hr-072`), matching J110 (`FSE.compute_causal_stale_x_by_day`). If unit sample `< unit_floor`, fall back causally (`exit_abs < decision_time(d, sess)`) to `(style_group, sess)` (`>= 10`) then `(sess)` (`>= 5`), requiring `>= 2` trades with finite `sd > 0`.
- Compute `log_hold_j = ln(max(hold_min_j, 1.0 / 60.0))` (minutes floored at 1 second).
- Causal threshold in minutes for `k in {1.0, 1.5, 2.0}`:
  $$X_A(u, d, k) = \exp\left(\overline{\log\_hold} + k \cdot s_{\log\_hold}\right)$$
  where $s_{\log\_hold}$ is sample standard deviation (`ddof=1`).
- Trigger time: `t_cut = et_entry_ns + round(X_A * 60s)` (require `t_cut < et_exit_ns` and `next_bar_open_ns(t_cut) < et_exit_ns`):
  - **`A1_K10`, `A1_K15`, `A1_K20` (unconditional):** exit at `next_bar_open_ns(t_cut)`.
  - **`A2_K10`, `A2_K15`, `A2_K20` (no-progress filter):** exit at `next_bar_open_ns(t_cut)` ONLY IF `R_mfe(t_cut) = mfe_pts_so_far / risk_pts < 0.10` (`risk_pts = dir_sign * (entry_px - stop_level) > 0`).
- **Comparison with J110:** Run J110's percentile rules (`T1_q75`, `T1_q90`, `T2_q75`) through the identical `simulate_book_landmark` pipeline and state whether Interpretation A adds anything new.

### Interpretation B — Volatility Clock / Sigma-Time (`6` Primary Rules)
Measure elapsed time in market movement (`|1-min close-to-close moves|`) rather than clock minutes:
- **Numerator $S(t)$:** Cumulative sum of consecutive 1-minute `|close[i] - close[i-1]|` (`bar[i].ts - bar[i-1].ts == 1 min`, skipping maintenance/weekend gaps) over bars with `et_entry_ns <= bar.ts <= floor_min(t) - 1 min`.
- **Denominator $D(u, d)$ — Chosen Definition (Option 1) & Justification:**  
  We pick **Option 1**: *the typical (median) sum of `|1-min close-to-close moves|` for the same `unit_dir` over its own historical median hold*, computed strictly before `decision_time(d, sess)`.  
  **Justification over Option 2 (`sigma_per_min * sqrt(minutes)`):**
  1. *Dimensional & scaling consistency:* The numerator $S(t) = \sum |\Delta C|$ is an $L_1$ path length that grows **linearly** with time ($\propto N$), whereas $\sigma_{\text{min}} \sqrt{N}$ scales as $\sqrt{N}$. Dividing a linear sum by $\sqrt{N}$ introduces a $\sqrt{N}$ mismatch causing $\sigma_{\text{elapsed}} \ge k \in \{1.0, 1.5, 2.0\}$ to trigger in ~2–5 minutes regardless of setup horizon. Option 1 gives exact matching units (NQ path-length points per normal trade lifetime), so $\sigma_{\text{elapsed}} = k$ literally measures *$k$ normal trade lifetimes of market movement*.
  2. *Unit & time-of-day specificity:* Evaluating each prior closed trade's `M_{u,d}`-minute path sum (`M_{u,d} = max(1, round(median(hold_min)))`) from its own entry window (strictly capped at `bar.ts < decision_time(d, sess)`) adapts simultaneously to the unit's natural horizon and typical intraday 1-min volatility at that unit's active times of day. Uses the exact same trailing-60-day causal pool and `hr-072` rate-scaled floor + fallback as Interpretation A (requiring `D(u, d) > 0`).
- **Causal Bar-by-Bar Trigger:** At the completion of each 1-minute bar $b_j$ (`b_j.ts >= et_entry_ns`, decision time `t_j = b_j.ts + 1 min` so `floor_min(t_j) - 1 min = b_j.ts`), check:
  $$\sigma_{\text{elapsed}}(t_j) = \frac{S(t_j)}{D(u, d)} \ge k \quad (k \in \{1.0, 1.5, 2.0\}) \qquad \text{AND} \qquad R_{\text{mfe}}(t_j) < m \quad (m \in \{0.10, 0.25\}).$$
  (Note: because both $\sigma_{\text{elapsed}}(t)$ and $R_{\text{mfe}}(t)$ are monotonically non-decreasing in $t$, the earliest bar satisfying both conditions is identical to checking `R_mfe < m` at the exact first-crossing moment of `sigma_elapsed >= k`.) Exit at `next_bar_open_ns(t_j)` (`b_j.ts + 2 min`, `cv-030`).
- **Primary B Rules (`6`):** `B_K10_M010`, `B_K10_M025`, `B_K15_M010`, `B_K15_M025`, `B_K20_M010`, `B_K20_M025`.
- **Head-to-Head vs `L60_NO_FAV_010`:** Compare every B rule head-to-head against J113's `L60_NO_FAV_010` across the full book, the union of exits, the shared/overlapping exit set, and each arm's unique exits.

---

## 4. Walk-Forward Selection, Placebo, Holm & Verdict Criteria

- **Walk-Forward (`H1 <= 2026-10-10`, `H2 >= 2026-10-13`):**
  - Pick best `POOLED_H1_PICK`, `RTH_H1_PICK`, and `GLX_H1_PICK` on `H1` (requiring `N_exits_H1 >= 20`) across the `12` A/B rules, then score on frozen `H2` via `TITE.simulate_book_landmark`.
  - Apply Holm-Bonferroni (`alpha = 0.10`) across the `12` grid rules (`p_holm_12`) and all `14` primary tests (`12` A/B + `RTH_H1_PICK`, `GLX_H1_PICK`, `p_holm_14`).
- **200-Seed Matched-Count Placebo (`seed_base = 20261126`):**
  - Within each `(half, sess)` stratum, close the exact same NUMBER `K_{half,sess}` of B0 non-`AMT_TELL` filled trades that reached that rule's landmark (`t_cut(i, k)` for A; first-crossing `t_sigma(i, k)` for B) while still open, chosen uniformly at random without replacement. Report **both** net-delta percentile/median AND **max-drawdown-diff percentile/median** (J112 baseline warning).
- **Verdict Rules (on frozen `H2`):**
  - **`WORKS`:** `N_exits_H2 >= 20` AND `H2 delta > 0` vs B0 AND `H2 CI80[0] > 0` (`p_holm_14 <= 0.10`) AND `H2 jackknife_delta > 0` AND `H2 delta >= 90th` pct of 200-seed H2 placebo.
  - **`CAN'T TELL YET`:** `H2 delta > 0` vs B0 AND `H2 placebo pct >= 50.0%` (missing one or more `WORKS` gates).
  - **`DOESN'T WORK`:** `H2 delta <= 0` vs B0 OR `H2 placebo pct < 50.0%`.
- **Cost Side & Prop View:** Winners cut (count & `$`), losers saved (count & `$`), avg hold minutes saved, max DD diff vs random-exit DD baseline, and `$2k trailing DD / $3k target` prop eval via `tournament.simulate_prop_eval`.
- **Descriptive Landmark Curves & `AMT_TELL` Separate Check:** Report open-trade value-of-holding (`hold - close_now`) at landmarks `A_k in {1.0, 1.5, 2.0}` and `B_k in {1.0, 1.5, 2.0}` separately for Pooled, `RTH`, `GLX`, and frozen `AMT_TELL` (`N < 20` flagged).

---

## 5. Required Unit & Causality Tests

1. **Lookahead poison test on `sigma_elapsed` and `A`:** Bars at/after `floor_min(t) ` cannot change `sigma_elapsed(t)`, `R_mfe(t)`, or trigger decisions.
2. **Causal denominator test:** `X_A(u, d, k)` and `D(u, d)` use ONLY prior sessions / trades with `exit_abs < decision_time(d, sess)` and bars `< decision_time(d, sess)` (poisoning future trades/bars cannot alter `X_A` or `D`).
3. **Same-population landmark check:** Descriptive landmark evaluation uses the exact same open B0 trade set for `close_now` and `hold`.
4. **B0 parity:** `0` mismatches vs `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)`.
5. **Placebo reproducibility:** Exact deterministic repeatability across identical seeds and exact matched exit counts per `(half, sess)`.

---

## 6. RESULT (Look `#565`, `reports/sigma_time_exit_2026-11-26.json`, `reports/sigma_time_exit_2026-11-26.md`)

- **Population & Parity:** `9,759` clean non-blind fires across `100` sessions (`2026-07-09..2026-11-25`, `0` sealed dates, `0` dates `>= 2026-11-27`). Exact B0 parity (`0` mismatches, `1,221` trades, `-$5,153.70`, max DD `$11,056.75`). Prop eval parity diff `$0.00`. `AMT_TELL` isolated (`0` modified) and reported separately (`B_K10` `N=25` `+$3.10/tr`, `B_K15` `N=24` `-$4.33/tr`, `B_K20` `N=24` `-$13.75/tr`; `A_K10` `N=4` thin).
- **Walk-Forward H1 Picks & Holm (`14` tests):** H1 selected `A1_K10` for Pooled, `RTH_H1_PICK`, and `GLX_H1_PICK`; all three failed frozen H2 (`DOESN'T WORK`: `A1_K10` `H2 -$930.90` `0.0%` pct; `RTH_H1_PICK` `H2 +$111.00` `0.0%` pct; `GLX_H1_PICK` `H2 -$1,438.40` `0.0%` pct). **`0/14` rules cleared the strict `WORKS` gate** (`N_H2 >= 20` and `p_holm_14 <= 0.10`).
- **Interpretation A (Sigma of Log Hold Time `A1_*`, `A2_*`):** **All 6 rules `DOESN'T WORK`** (`A1_K10` `+$656.00` all / `H1 +$2,923.40 -> H2 -$930.90`; `A1_K15` `-$1,175.90`; `A1_K20` `-$46.00`; `A2_K10/15/20` `22/6/1` exits `+$40.50/+$24.00/+$100.50`). Adds nothing new over J110's parked percentile version (`J110_T1_q75` `+$2,107.45`, `H2 -$1,313.20`).
- **Interpretation B (Volatility Clock `B_K*_M*`):**
  - `M025` (`R_mfe < 0.25`): `B_K15_M025` (`-$122.20`, `H2 -$698.50`) and `B_K20_M025` (`+$688.30`, `H2 -$286.00`) **`DOESN'T WORK`**; `B_K10_M025` (`+$1,688.30`, `H2 +$766.50`, `JK -$554.00`, `75.0th` pct) `CAN'T TELL YET`.
  - **`M010` (`R_mfe < 0.10`) — Three Strong `CAN'T TELL YET` Leads:** `B_K10_M010` (`78` exits, `18` H2, `ALL +$3,890.50`, `H1 +$1,600.00 / H2 +$2,252.50`, `H2 CI80 [+$278.85, +$4,299.75]`, `H2 JK +$1,517.50`, `95.0th` H2 pct, `DD -$3,163.00` `97.5th` pct, `RTH +$1,320.50 / GLX +$2,570.00`, `p_holm_14 = 0.884`), `B_K15_M010` (`57` exits, `16` H2, `ALL +$3,653.00`, `H2 +$1,984.50`, `90.5th` H2 pct, `DD -$3,286.00` `100.0th` pct), and **`B_K20_M010`** (`45` exits, `29` H1 / `16` H2, med `25.3m`, **`ALL +$4,280.00` `p_boot=0.0035`**, `H1 +$1,872.00 / H2 +$2,408.00`, `H2 CI80 [+$563.25, +$4,194.15]`, `H2 JK +$1,669.00`, **`93.5th` H2 pct**, **`DD -$3,611.00` `100.0th` pct**, `RTH +$1,494.00 / GLX +$2,786.00`, cuts `9` winners `-$1,753` / saves `36` losers `+$6,180.50`, prop net `+$3,640.70`, `p_holm_14 = 0.714`).
- **Head-to-Head vs `L60_NO_FAV_010` (`31` exits, `+$2,506.40`):** `B_K20_M010` overlaps `26/31` exits (`+$4,048.00` vs `+$2,684.50` = **`+$1,363.50` better on the same trades**) plus `+$413.50` on `19` extra exits (`+$4,461.50` vs `+$2,454.40` on union). `B_K10_M010` overlaps `29/31` (`+$968.50` better) plus `+$464.50` on `50` extra exits (`+$4,178.50` vs `+$2,454.40` on union). Both fail `WORKS` strictly due to `N_H2 < 20` (`16–18`) and `14`-test Holm multiplicity — strong leads for a frozen forward read (`>= 2026-11-27`).
