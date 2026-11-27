# Pre-Registration: Can the Volatility Clock Replace or Widen the Stop? (J126)

**Date:** 2026-11-26  
**Branch:** `hydrogen/J126-clock-vs-stop`  
**Family:** `sigma_time_exit_20261126`  
**Register:** row 197 (`docs/IMPROVEMENT_REGISTER_20261104.md`)  
**Claim Slug:** `vol_clock_vs_stop_20261126`  
**Primary Tests Count (`tests`):** `7` candidate arms (`A1`, `A2`, `A2b`, `A3_15X`, `A3_20X`, `A4_K10`, `A4_K20`) compared against baseline `A0`  
**Status:** Pre-registered **BEFORE** running `scripts/fire_sim/vol_clock_vs_stop_20261126.py` or reading any J126 arm outcomes.  
**Scope:** Offline history-only explore study (`reports/vol_clock_vs_stop_2026-11-26.json` + `.md` + unit tests). Zero live order-path changes, zero production table writes, zero restarts, zero merge.  
**User Rule (2026-10-20):** **NOT trailing-stop or profit-lock research.** Stops remain fixed at entry; only their presence (`A2`/`A2b`/`A4`) or fixed distance (`A3`) changes.

---

## 1. Motivation & User Question

User 2026-11-26: *"Can we use it instead of stops and targets? Why are we using it as the third option? Did you test?"*  
- So far, J115 (`docs/SIGMA_TIME_EXIT_PREREG_20261126.md`, Look `#565`) and J116 (`scripts/fire_sim/recheck_j116_vol_clock.py`) only tested the volatility clock (`B_K20_M010`: `sigma_elapsed >= 2.0 AND R_mfe < 0.10`) as an **add-on** to the existing stop + target + expiry.
- Because the clock only triggers on stagnant trades (`R_mfe < 0.10` or underwater in `A4`), it never closes winners and therefore cannot replace the target.
- Whether the volatility clock can **replace the stop** (or allow a wider stop) is untested. J126 tests this directly.

---

## 2. Population, Window, Fills & Causality (`hr-002`, `hr-003`, `hr-005`, `hr-022`, `hr-039`, `cv-030`, `cv-118`)

- **Date Window:** `2026-07-09..2026-11-25` (`eff_session_date`). Assert zero dates in sealed window `2025-05-17..2026-06-14` (`assert_no_sealed_dates`). **Zero fires on/after `2026-11-27`** (`docs/TIME60_NO_PROGRESS_FORWARD_PREREG_20261126.md` owns that window).
- **Blind Masking (`hr-022`):** `tournament.compute_blind_mask(df)` masks all `SIM_FORWARD_TEST` streams `>= addedDate` and `ODTE_ORB_* >= 2026-11-25`.
- **Population (`B0`):** `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)` on `fire_sim` `LIVE` fills (`1 MNQ`, `$2/pt`, `$2.00` RT commission, `1-tick` LIVE slip).
- **`AMT_TELL` Isolation:** `AMT_TELL_*` is excluded from all modified arms and pooled verdicts, kept frozen, and reported separately (`N < 20` flagged).
- **Same Population vs Book Cascade:**
  - **Primary (`Fixed-B0`):** Every arm is scored on the **exact same `A0` `b0_taken` trade set** (non-`AMT_TELL` B0 trades), eliminating any confound from `$1k DLL` or `OFF_FOR_DAY` skipping later trades differently across arms.
  - **Secondary (`Cascade-B0`):** Re-run `time_in_trade_engine.simulate_book_landmark` per arm so `A1` has an exact parity check against J115 (`+$4,280.00`, `45` exits, `DD -$3,611.00`) and we observe whether B0's `$1k DLL` / `OFF_FOR_DAY` alters tail outcomes.
- **Sessions & Walk-Forward Halves:** `RTH` and `GLX` reported separately and pooled. Walk-forward halves split at `hr-061`: `H1 <= 2026-10-10`, `H2 >= 2026-10-13`. Any H1 parameter selection uses `H1` only (`WF_POOLED_H1_PICK`, `WF_A3_H1_PICK`, `WF_A4_H1_PICK`).
- **Path Simulation (`hr-022`, `cv-030`, `cv-118`):**
  - Every non-baseline stop distance is re-simulated tick-by-tick with `scripts/fire_sim/simulate_fires.py` (`simulate_fire_by_model`) on `TickSessionCache` session ticks (`1-tick` LIVE slip, `$2/pt`, `$2.00` RT).
  - Designed risk per filled trade is `risk_pts = side * (entry_px - orig_stop_level)` (`side in {+1, -1}`). For stop multiplier `m`, `new_stop = entry_px - side * (m * risk_pts)` (`±1e9` when stop is removed).
  - Clock denominator `D(u, d)` uses the strictly causal Option-1 baseline (`sigma_time_engine.compute_causal_vol_clock_denom_by_day` on bars `< decision_time(d, sess)`).
  - For each arm's pre-clock stop regime `(new_stop, t1_level, t_close_orig)`, bars are walked causally from `et_entry_ns` up to the pre-clock exit `et_exit_nostop_ns`: at each completed bar `b_ts` (`t_trig = b_ts + 1 min`, `cv-118`), if the arm's clock condition holds and `next_bar_open_ns(t_trig) < et_exit_nostop_ns`, exit is re-simulated via `simulate_fire_by_model` with `t_close = min(t_close_orig, next_bar_open_ns(t_trig))` and `stop = new_stop` (`cv-030`).

---

## 3. Pre-Registered Arms (`A0` Baseline + `7` Candidate Arms)

1. **`A0` (Baseline — Current):** designed `1.0x` stop + target + designed expiry (`B0` baseline).
2. **`A1` (Current + Clock):** designed `1.0x` stop + target + designed expiry + clock `B_K20_M010` (`sigma_elapsed >= 2.0 AND R_mfe < 0.10`). Parity check vs J115 (`+$4,280.00`, `45` exits) and J116 (`+$3,996` / `+$4,099`, `44` exits).
3. **`A2` (No Stop):** NO stop (`±1e9`) + target + designed expiry + clock `B_K20_M010` (`sigma_elapsed >= 2.0 AND R_mfe < 0.10`, using designed `risk_pts` for `R_mfe`).
4. **`A2b` (No Stop + 3x Backstop):** catastrophic `3.0x` stop + target + designed expiry + clock `B_K20_M010`.
5. **`A3_15X` (Wider Stop 1.5x):** `1.5x` designed stop + target + designed expiry + clock `B_K20_M010`.
6. **`A3_20X` (Wider Stop 2.0x):** `2.0x` designed stop + target + designed expiry + clock `B_K20_M010`.
7. **`A4_K10` (Clock as Stop, `k=1.0`):** `3.0x` backstop + target + designed expiry + clock relaxed to `sigma_elapsed >= 1.0 AND r_open <= -0.50` (`open P&L <= -0.5 x designed risk`), checked at **every** completed 1-min bar after entry (accounting for non-monotonic `r_open`).
8. **`A4_K20` (Clock as Stop, `k=2.0`):** `3.0x` backstop + target + designed expiry + clock relaxed to `sigma_elapsed >= 2.0 AND r_open <= -0.50`, checked at **every** completed 1-min bar after entry.

---

## 4. Reporting, Placebo, Holm & Verdict Criteria

- **Per-Arm Metrics:** Net (`$` and `delta vs A0`, `delta vs A1`), max trailing drawdown (`$` and `dd_diff vs A0`), worst single trade (`$`), `p95` loss (among losing trades per `tournament.py`, plus all-trade `p95`/`p99` loss), `tournament.simulate_prop_eval` (`$2k` trailing DD / `$3k` target: `net`, `max_trailing_dd`, `prop_score`, `busts`, `passes`, using updated `y`, `exit_abs`, and re-simulated `mae_pts`), winners cut / losers saved vs `A0` (both overall across all modified trades and clock-exit-only), `H1` / `H2`, `RTH` / `GLX`, and per `switching_family` where `N >= 20` (flagging `N < 20`).
- **200-Seed Matched Random-Exit Placebo:** For every clock arm (`A1`..`A4_K20`), within that arm's own pre-clock stop regime and `(half, sess)` stratum, close the exact same count `K_{half,sess}` of open non-TELL trades reaching the arm's `sigma_elapsed >= k` landmark at random without replacement (`seed_base = 20261126`, `200` seeds), reporting net-delta and max-DD-diff percentiles.
- **Holm-Bonferroni:** Across the `7` candidate arms vs `A0` (`p_holm_7`, `alpha = 0.10`) using day-blocked bootstrap `p_boot` on frozen `H2`.
- **Verdict Criteria (on frozen `H2` vs `A0`):**
  - **`WORKS`:** `N_changed_H2 >= 20` AND `H2 delta vs A0 > 0` AND `H2 CI80[0] > 0` (`p_holm_7 <= 0.10`) AND `H2 jackknife_delta > 0` AND `H2 placebo pct >= 90.0%` AND max trailing DD not worse than `A0` (`dd_diff <= 0`).
  - **`CAN'T TELL YET`:** `H2 delta vs A0 > 0` AND `H2 placebo pct >= 50.0%` (missing one or more `WORKS` gates).
  - **`DOESN'T WORK`:** `H2 delta vs A0 <= 0` OR `H2 placebo pct < 50.0%`.

---

## 5. Required Unit & Causality Tests (`scripts/fire_sim/test_vol_clock_vs_stop_20261126.py`)

1. `A2` (`NO_STOP`) removes the `1.0x` stop so a trade crossing `orig_stop` stays open to hit target, clock, or expiry.
2. `A2b` (`3.0x` backstop) and `A3` (`1.5x`/`2.0x`) fill at `new_stop` (with 1-tick LIVE slip) when hit before target/clock/expiry.
3. `A4` checks `sigma_elapsed >= k AND r_open <= -0.50` bar-by-bar so a trade that is flat at `sigma_elapsed == k` and later drops to `r_open <= -0.50` IS caught by the clock.
4. Lookahead poison (`cv-118`): bars at/after `floor_min(t)` cannot change `sigma_elapsed(t)`, `r_mfe(t)`, `r_open(t)`, or trigger timing.
5. `A1` matches `J115` `B_K20_M010` on `B0` (`0` parity mismatches) and placebo is deterministic with exact matched exit counts.

---

## 6. RESULT (Look `#571`, `reports/vol_clock_vs_stop_2026-11-26.json`, `reports/vol_clock_vs_stop_2026-11-26.md`)

- **Parity & Population (`2026-07-09..2026-11-25`, `100` sessions, `9,759` clean non-blind fires):** `0` B0 parity mismatches (`1,221` total B0 trades: `1,156` non-`AMT_TELL` + `65` frozen `AMT_TELL`). `A1` Cascade-B0 matches J115 (`45` exits, `+$4,280.00` delta, `DD -$3,611.00`); `A1` Fixed-B0 matches J115 union (`45` exits, `+$4,461.50`, `DD -$3,550.60`; vs J116 `44` exits / `+$4,099.00`).
- **Plain Answer — NO, the volatility clock CANNOT safely replace or widen the stop (`0/7` arms pass `WORKS`):**
  - **`A1` (`1x` stop + `B_K20_M010` clock, `CAN'T TELL YET`):** Net `-$370.70` (`+$4,461.50` vs `A0`, `H1 +$2,011.50` / `H2 +$2,450.00`, `H2 CI80 [+$562, +$4,185]`, `JK +$1,760.50`, `95.0th` H2 placebo, `p_holm_7 = 0.3605`), max DD `$6,697.15` (`-$3,550.60`), worst trade `-$788.50`, p95 loss `$192.50` (down from `$231.90`), prop `2P/5B` (`+$2,034` vs `A0` `0P/6B -$2,351`), all 5 months positive (`Jul +$710..Nov +$1,166`), `max MAE $786`.
  - **`A2` (`NO STOP`, `CAN'T TELL YET` / FAILS SAFETY):** Net `+$15,876.55` (`+$20,708.75` vs `A0`), BUT `+$17,952` (`87%`) comes from removing the stop in `H1` (`H1 +$18,156` / `H2 -$272` pre-clock; Nov `-$2,042`; `H2 CI80 [-$4,591, +$11,551]`, `p_holm_7 = 0.8022`), at catastrophic tail cost: worst single trade **`-$2,280.50`**, `max MAE $2,592` (`12` >`$1k`), `p95 loss $572.20` (`27` >`$500`, `6` >`$1k`), prop busts **`6 -> 8`** (`avg 6.9d`, `prop max DD $3,580.50`), `AMT_TELL` separately `-$9,914.50`.
  - **`A2b` (`NO STOP + 3x` backstop, `CAN'T TELL YET`):** Mandatory `3x` stop cuts `A2` more than in half to `+$3,385.35` (`+$8,217.55` vs `A0`, `H2 CI80 [-$489, +$10,365]`, `p_holm_7 = 0.6645`, Nov `-$103`), worst trade `-$1,492.50`, `p95 loss $398.50`, `max MAE $1,549`, prop busts **`8`**.
  - **`A3_15X` / `A3_20X` (`1.5x` / `2.0x` wider stops + clock, `CAN'T TELL YET`):** `A3_15X` `+$166.05` (`+$4,998.25` vs `A0`, `H1 +$35.75` because wider stop lost `-$3,051` in `H1`, `RTH -$486`, `85.0th` H2 placebo, worst `-$1,169.00`, prop `2P/8B`); `A3_20X` `+$2,078.45` (`+$6,910.65` vs `A0`, `H2 CI80 [-$791, +$10,191]`, `82.5th` H2 placebo, Nov `-$1,114`, worst `-$1,226.50`, prop `2P/8B`). Both lose on `LEVEL|VALUE_FADE` (`-$1,026` / `-$821`).
  - **`A4_K10` / `A4_K20` (`CLOCK AS STOP`: `sigma >= k & open <= -0.5R` + `3x` backstop, `DOESN'T WORK`):** `A4_K10` `-$8,416.20` (`-$3,584.00` vs `A0`, `H2 -$3,272.50`, `13.5th` placebo, `188` winners cut `-$13,451`, `0P/8B`); `A4_K20` `-$9,638.20` (`-$4,806.00` vs `A0`, `H2 -$3,852.50`, `22.0th` placebo, `151` winners cut `-$11,467`, `0P/9B`).
- **Walk-Forward (`H1` -> `H2`):** `WF_A3_H1_PICK` (`A3_20X`), `WF_STOP_MOD_H1_PICK` (`A2`), and `WF_ALL_H1_PICK` (`A2`) all fail `WORKS` on frozen `H2` (`CI80` straddles zero); `WF_A4_H1_PICK` (`A4_K10`) fails `H2` (`-$3,272.50`, `DOESN'T WORK`).
- **Conclusion:** Keep the volatility clock (`B_K20_M010`) strictly as the **third exit option** alongside the designed `1.0x` stop and target (queued in `docs/TIME60_NO_PROGRESS_FORWARD_PREREG_20261126.md`).

