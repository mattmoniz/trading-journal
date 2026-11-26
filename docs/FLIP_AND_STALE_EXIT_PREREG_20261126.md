# Pre-Registration: Flip-on-Opposite-Fire & Stale-Trade Time-Stop Exits (J110)

**Date:** 2026-11-26  
**Branch:** `hydrogen/J110-flip-stale-exit`  
**Family:** `flip_stale_exit_20261126`  
**Register:** row 192 (`docs/IMPROVEMENT_REGISTER_20261104.md`)  
**Claim Slug:** `flip_stale_exit_20261126`  
**Primary Tests Count (`tests`):** `9` (`3` Flip rules in Test 1 + `6` Stale-Exit `(variant, q)` cells in Test 2)  
**Status:** Pre-registered **BEFORE** reading any outcome labels (`dollars_LIVE`, `outcome_LIVE`, etc.) on `2026-07-09..2026-11-25`.  
**Scope:** Offline history-only explore study (`reports/flip_stale_exit_2026-11-26.json` + `.md` + unit tests). Zero live order-path changes, zero restarts, zero production writes, zero merge. Any rule achieving `WORKS` is queued as a **LEAD only** in `scripts/fire_sim/tournament_queue.json` with `implemented: false`.

---

## 1. Motivation & Prior Related Results (Cited, Not Redone)

J108 Part B (`reports/setup_priority_conflicts_2026-11-26.md`, Look `#558`, Register row `191`) found that preempting open trades in a 1-position simulator by causal `$/min` priority (`+$5,304`) lost to random preemption (`+$10,976` median, `8.5th` pct), meaning the gain came from **cutting open trades short (an exit effect)** rather than ranking. Separately, `28` `SIERRA_ENTRY_SKIP_OPPOSITE` blocks would have earned `+$2,170` while the open trades lost `-$2,714` more.

Prior related results cited directly and **not** re-run:
- **Register row 2:** `AMT_TELL` flip override (`AGAINST` fires) ~`0` pooled (explore `-11.6`, hold-out `+13.9`; TPO + 5-flip check showed nothing).
- **Register row 13:** Flip-as-exit failed for `AMT_TELL` (first adverse leg exited too early while trade ran `+329.5` pts).
- **Register row 24:** Time-stop idea for wide-box flush entries (candidate, not yet shown).
- **J20/J21 & Register rows 167/170/171:** Exit-width/routing/target-widening variants (`NOT SHOWN`, closed/parked).

**`AMT_TELL` Isolation Rule:** `AMT_TELL_*` stays strictly on its frozen rules. In all pooled B0 and secondary books, `AMT_TELL_*` trades are **never** closed early by Test 1 or Test 2 and are **never** mixed into the pooled verdict. Any `AMT_TELL` counts/outcomes are reported separately only if inspected (and tell bar-speed forward tags / Head 2 forward outcomes are never read).

---

## 2. Population, Data Window, Fills & Causal MTM (`hr-002`, `hr-005`, `hr-008`, `hr-022`, `hr-039`, `cv-025`, `cv-030`, `cv-118`)

- **Date Window:** `2026-07-09..2026-11-25` (`eff_session_date` via `intraday_brakes.effective_session_date`). Assert zero dates in sealed window `2025-05-17..2026-06-14` (`assert_no_sealed_dates`).
- **Blind Masking (`hr-022`):** `tournament.compute_blind_mask(df)` masks `ODTE_ORB_* >= 2026-11-25` and the 13 `SIM_FORWARD_TEST` streams `>= addedDate` (incl. `PD_LOW_FADE_SHORT`, `ODTE_ORB_*`).
- **Primary Population:** The **B0 book** (`tournament.simulate_book` with `DEFAULT_CHAMPION_SPEC`: S2 rate-scaled day switch `k=0.75`, off-for-the-day, `$1,000` DLL, `VACUUM_EXP_*` demoted, `AMT_TELL_*` exempt/frozen) on `fire_sim` `LIVE` fills (`REALISTIC` 1-tick slip/through + live submit delay `delay_s_LIVE`, `1 MNQ`, `$2/pt`, `$2.00` round-trip commission).
- **Secondary Population:** **All eligible fires** (clean simulable cluster-primary non-blind non-demoted fires, `$1,000` DLL, without S2 day switch or off-for-the-day; `AMT_TELL_*` kept frozen and excluded from pooled exit modifications).
- **Session & Half Splits:** `RTH` and `GLX` (Globex) reported separately as well as pooled (`hr-002`, `hr-039`). Walk-forward / chronological halves split cleanly across the `hr-061` boundary: `H1 <= 2026-10-10`, `H2 >= 2026-10-13`.
- **Sample Floor & Uncertainty:** `N >= 20` modified/disagreed trades required to make any decisive call (`hr-008`). Day-blocked bootstrap (`2,000` draws, seed `20261126`) for `CI80` and `p_boot` (`cv-025`), plus jackknife (`drop best day`).
- **Causal MTM (`cv-118`):** At decision time `t`, open trade mark-to-market uses ONLY 1-minute NQ bars (`price_bars_primary`) stamped at bar start with **`bar.ts <= floor_minute(t) - 1 min`** (`open_mtm_dollars = side * (bar.close - entry_LIVE) * 2.0`).
- **Next-Bar-Open Market Exit (`cv-030`, `hr-022`):** A market exit decided at `t` targets the **next 1-minute bar's open** (`exit_bar.ts >= floor_minute(t) + 1 min`). Re-simulation reuses `scripts/fire_sim/simulate_fires.py` `simulate_fire_by_model(..., t_close=min(orig_t_close, exit_bar_sec))` on session ticks (`store.load_session`) with the trade's exact `fills.live_band(delay_s_LIVE)` (1-tick LIVE slippage, `$2/pt`, `$2.00` RT commission). If the open trade already hit its stop/target/expiry strictly before `exit_bar_sec`, its original `fire_sim` outcome stands untouched. Only filled trades (`filled_LIVE == True` and `t_entry_LIVE <= t < t_exit_LIVE`) are eligible for an early exit (`cv-042`).

---

## 3. Test 1 — The Flip (3 Primary Rules)

When an open non-`AMT_TELL` B0 trade `i` is live (`t_entry_i <= t < t_exit_i`) and an opposite-direction candidate fire `j` (non-`AMT_TELL`, non-blind, non-demoted, clean cluster-primary from the tournament candidate pool) arrives at `t = j.fired_ts`:
- **`F1` (`FLIP_IF_UNDERWATER`):** If open trade `i`'s causal MTM at `t` is `< 0`, exit `i` at market (next bar's open via `simulate_fire_by_model`) and enter `j` with its own `fire_sim` `LIVE` entry/stop/target (subject to session `$1,000` DLL).
- **`F2` (`FLIP_ALWAYS`):** Same as `F1` without the `MTM < 0` condition.
- **`F3` (`CLOSE_ONLY_IF_UNDERWATER`):** Exit underwater open trade `i` at market (`MTM < 0`), and do **not** take `j` as a flip-entry (B0's own gating on `j` stays unchanged; isolates exit value from new-entry value).
- **Auxiliary Diagnostic (Non-Stacking Opposite Context):** Also report `F1`/`F2`/`F3` vs `B0_NO_OPP` (a B0 variant matching live Sierra `SIERRA_ENTRY_SKIP_OPPOSITE` where opposite-direction fires are blocked while an opposite trade is open unless flipped).
- **Placebos (`200` seeds, `seed = 20261126 + s`):**
  - **`P-F1`:** Close open B0 non-`AMT_TELL` trades at a random elapsed minute drawn with replacement from `F1`'s empirical distribution of elapsed-time-at-flip (on trades still open at that elapsed time, or matching count per session), and enter a random opposite-direction candidate fire from the same session when one exists.
  - **`P-F2`:** Same structure matched to `F2`'s elapsed-time-at-flip distribution + random opposite-direction fire from the same session.
  - **`P-F3`:** Close open B0 non-`AMT_TELL` trades at a random minute drawn from `F3`'s empirical elapsed-time-at-flip distribution only (no new entry).
- **Reporting:** Counts (`flips`, `entries_added`, `closed_trades`), `$` delta vs `B0`, per-flip `$` split (`exit_part` vs `new_entry_part`), `CI80`, jackknife (`drop best day`), `H1` / `H2` chronological halves, `RTH` vs `GLX`, placebo percentile, and breakdown by `switching_family` of the CLOSED trade (`N >= 20` flagged vs `< 20` directional).

---

## 4. Test 2 — The Stale-Trade Time-Stop Exit (6 Primary Cells)

For each filled non-`AMT_TELL` B0 trade not yet at its stop, target, or expiry at minute `X` after `t_entry_LIVE`:
- **Causal Data-Derived `X` (`hr-003`, `hr-072`):** Computed strictly from filled trades of the same `unit_dir` (`switching_family|DIR|SESS`) closed before the session's decision time `dec_t(d, sess)` (`exit_abs < dec_t`, trailing 60 active days). Minimum sample is rate-scaled via `SD.causal_scaled_floor(hist_counts, window_len=10, k_scale=0.75, cap_val=20)` (minimum `10`, scaling up to `20` for active units); if below floor, fall back causally to `(style_group, sess)` then `(sess)` closed filled trades `< dec_t`.
- **Quantile Grid:** `q in {0.50, 0.75, 0.90}`, so `X = quantile_q(prior_hold_min)`.
- **Variants:**
  - **`T1` (`STALE_UNCONDITIONAL`):** Exit unconditionally at next bar's open after `t_entry + X min`.
  - **`T2` (`STALE_NOT_IN_PROFIT`):** Exit at next bar's open after `t_entry + X min` ONLY if causal 1-min MTM at `t_entry + X min` is `<= 0`.
- **Placebos (`200` seeds, `seed = 20261226 + s`):** Draw a random `X_rand` per trade from the empirical distribution of `X` values in the same session (`RTH` / `GLX`, `cv-029`), and apply the same exit (`T1`: unconditional at `X_rand`; `T2`: `MTM(X_rand) <= 0` at `X_rand`).
- **Walk-Forward & Holm:** Select the best `(variant, q)` (and best `q` per variant) strictly on `H1` (`<= 2026-10-10`), apply frozen to `H2` (`>= 2026-10-13`). Apply Holm-Bonferroni (`alpha = 0.10`) across the 6 `(variant, q)` cells (and also across all 9 primary tests).
- **Reporting:** Same metrics as Test 1 (`N`, `$` delta vs `B0`, `CI80`, jackknife, `H1` / `H2`, `RTH` vs `GLX`, placebo percentile, per-family breakdown) PLUS **average hold minutes saved** and **how many later winners were cut** (count and `$` opportunity cost).

---

## 5. Combined Test (Conditional Gate)

- **Gate:** Only run and evaluate `Flip + Stale-Exit` together if **at least one Test 1 rule AND at least one Test 2 rule** individually achieve `WORKS`.

---

## 6. Verdict Rules (`WORKS` / `DOESN'T WORK` / `CAN'T TELL YET`)

- **`WORKS`:** `N >= 20` modified trades, net `$` delta `> 0` vs `B0`, day-blocked `CI80[0] > 0`, `jackknife_delta > 0`, positive in both `H1` and `H2` (and for Test 2, `H1`-selected `q` positive in frozen `H2`), `p_holm <= 0.10`, AND beats its 200-seed placebo (`>= 90th` percentile; must beat BOTH `B0` and its placebo).
- **`CAN'T TELL YET`:** Net `$` delta `> 0` vs `B0` and `>= 50th` pct vs placebo, OR promising single-session lead (`RTH` or `GLX` `CI80[0] > 0`), with `N < 20`, `CI80` straddling `0`, `jackknife_delta <= 0`, `p_holm > 0.10`, or placebo percentile in `[50th, 90th)`.
- **`DOESN'T WORK`:** Net `$` delta `<= 0` vs `B0`, OR `< 50th` percentile vs 200-seed placebo, OR `H2` negative sign flip with `CI80 <= 0`.

---

## 7. RESULT (Look `561`, `reports/flip_stale_exit_2026-11-26.json`, `reports/flip_stale_exit_2026-11-26.md`)

- **Population & Parity:** `9,759` clean simulable primary non-blind fires across `100` sessions (`2026-07-09..2026-11-25`, `0` sealed dates). Exact B0 parity: `0` mismatches vs `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)` (`1,221` trades, `-$5,153.70`). `AMT_TELL` (`65` B0 RTH trades, `-$321.50`) stayed strictly on frozen rules (`0` modified, excluded from pooled verdict).
- **Test 1 (The Flip):** All 3 rules **DO NOT WORK**:
  - `F1` (`FLIP_IF_UNDERWATER`): `-$3,396.90` vs B0 (`402` exits / `370` flips, `299` added; exit `-$4.51`, new entry vs B0 `-$2.32`; `CI80 [-$11,083.50, +$4,158.33]`, `jk -$4,741.40`, `RTH +$58.50` / `GLX -$3,455.40`, `H1 +$926.00` / `H2 -$2,780.40`, **`1.0th` pct** vs 200-seed placebo `+$4,013.45` median; `vs B0_NO_OPP -$4,447.90`; `vs ALL_ELIGIBLE -$5,439.10`).
  - `F2` (`FLIP_ALWAYS`): `-$1,494.20` vs B0 (`846` exits / `755` flips; **`4.5th` pct** vs placebo `+$3,253.87`).
  - `F3` (`CLOSE_ONLY_IF_UNDERWATER`): `-$1,506.90` vs B0 (`309` exits; `RTH +$1,020.50` / `GLX -$2,527.40`; **`5.0th` pct** vs placebo `+$3,081.05`).
- **Test 2 (Causal Stale-Trade Exit):**
  - `T1_q75` (`327` exits): **CAN'T TELL YET** — `+$2,107.45` vs B0 (`DD -$5,611.05`, `jk +$552.95`, `RTH +$1,309.50` / `GLX +$797.95`, `93.5th` pct vs placebo `+$661.87`, avg hold saved `111.21m`, cut `149` winners `-$20,940.55`), **but** `CI80 [-$4,689.66, +$9,196.92]`, `p_holm = 1.0`, WF `H1 +$4,619.65 -> H2 -$1,313.20`, and `ALL_ELIGIBLE -$2,658.95`.
  - Other 5 cells (`T1_q50` `+$1,811.65` 47.5th pct; `T1_q90` `+$185.50` 36.0th pct; `T2_q50` `+$2,136.95` 45.0th pct; `T2_q75` `-$238.70` 35.0th pct; `T2_q90` `-$1,806.00` 59.0th pct): **DO NOT WORK**.
- **Combined & Queue:** Combined gate not met; nothing queued to `tournament_queue.json`.
