# Pre-Registration: Focused Review of `OVERNIGHT_ORDERFLOW` (J119)

**Date:** 2026-11-26  
**Branch:** `hydrogen/J119-ovn-orderflow`  
**Worktree:** `/home/mmoniz/tj-hydrogen-J119`  
**Family:** `ovn_orderflow_review_20261126`  
**Register:** row 196 (`docs/IMPROVEMENT_REGISTER_20261104.md`)  
**Claim Slug:** `ovn_orderflow_review_20261126`  
**Counted Primary Tests (`tests`):** `8` (`5` causal condition splits in Q2 + `3` candidate rules R1–R3 in Q4, Holm-adjusted at `alpha = 0.10`)  
**Status:** Pre-registered **BEFORE** reading any outcome labels (`dollars_LIVE`, `dollars_R`, `actual_pnl`, etc.) or running any outcome script.  
**Scope:** Offline history-only explore review (`reports/ovn_orderflow_review_2026-11-26.json` + `.md` + unit tests). Zero live order-path changes, zero production table writes, zero restarts, zero merge. Any candidate rule is a **LEAD only** for the shadow tournament queue (`implemented: false`), never live.

---

## 1. Motivation & Prior Context (Cited, Never Redone)

- **J102 (`reports/ovn_orderflow_200pt_stop_2026-11-25.json`, Look `#552`):** Tested a `200`-pt (`$400`) stop vs the calibrated `400`-pt (`$800`) stop across `N=64` non-sealed qualifying nights (`exit 14:30 ET`, 1 MNQ, `$2/pt`, `$2.00` RT commission). The `400`-pt stop earned `+$12,564` (`+$196.31/tr`, max DD `$2,035.50`, `17.2%` stopped) vs `+$6,881` (`+$107.52/tr`, max DD `$2,082.50`, `50.0%` stopped) for `200`-pt; `400`-pt was kept and `OVERNIGHT_ORDERFLOW` stays Tier 2 (`sim1_only`). J102 is **cited, not redone**.
- **J108 / J111 (`setup_priority_conflicts.py`, Look `#558`, `#562`):** `B0` lost heavily on high `VIX1D/VIX` (`v2`) days; `5` `OVERNIGHT_ORDERFLOW_LONG` trades lost `-$2,814.50` on those days (`J120` independent recheck).
- **J112 (`recheck_j110_t1_q75.py`):** The `T1_q75` November reversal (`-$3,367` Fixed) included `T1_q75` cutting two `OVERNIGHT_ORDERFLOW` winners (`+$2,704 -> -$60` and `+$2,054 -> +$107`), with `12` `OVERNIGHT_ORDERFLOW` exits accounting for `-$2,500.00` (`74.3%`) of Fixed Nov loss.
- **J115 / J116 (`sigma_time_exit_analysis.py`, `recheck_j116_vol_clock.py`, Look `#565`):** The top `5` `OVERNIGHT_ORDERFLOW` exits accounted for `+$3,040.00` (`~74.2%`) of `B_K20_M010`'s Fixed `+$4,099.00` gain (and `3` other exits lost `-$883.50`, leaving `+$2,156.50` / `52.6%–54.0%` net family share, `J120`).
- **Standing Rules:** User rule `2026-10-20` (no profit-lock / trailing-stop research); `hr-003` (no static thresholds — causal rolling distributions / R units only); `hr-008` (`N >= 20` before decisive stats; flag `N < 20` explicitly); `cv-033` (never hide asymmetric long/short performance behind pooled averages); `cv-019` (overnight fade gap-through caution).

---

## 2. Data Windows, Causality & Blind Masking (`hr-002`, `hr-005`, `hr-022`, `cv-118`)

- **Primary Replay Window:** `2026-07-09..2026-11-25` (`eff_session_date`) from `fire_sim_outcomes.parquet` / `fires.parquet` + `active_setups` (read-only SELECT).
- **Earlier Non-Sealed History:** Check any `OVERNIGHT_ORDERFLOW` rows in `active_setups` / `fire_sim` prior to `2026-07-09` (specifically `2026-06-15..2026-07-08` and `< 2025-05-17`). Additionally, for Q2/Q4 thin-sample cross-checking, run a causal bar-history detector reconstruction across non-sealed `price_bars_primary` dates (`< 2025-05-17` and `2026-06-15..2026-11-25`, using the exact `overnightOrderflowEntryDetector.js` rule: `>= 6` `65`-pt rotation legs by `12:00 ET` + `18:00–21:00 ET` order-flow sign, `400`-pt stop, `14:30 ET` exit), strictly labeled separately from live/fire_sim fires.
- **Hard Exclusions:**
  - **Zero dates in sealed window `2025-05-17..2026-06-14`** (explicit `assert_no_sealed_dates` on every dataframe and SQL query).
  - **Zero dates on/after `2026-11-27`** (forward test window).
  - **Blind forward streams strictly excluded/masked:** `tournament.compute_blind_mask(df)` (`12` `SIM_FORWARD_TEST` streams `>= addedDate`, `ODTE_ORB_* >= 2026-11-25`), `H60`, `U1`, and `bar_speed_shadow_tag` (`>= 2026-11-27`).
- **P&L & Fills:** `fire_sim` `LIVE` (`dollars_LIVE`) and realistic (`dollars_R`) fills (`1 MNQ`, `$2/pt`, `$2.00` RT commission), plus `active_setups.actual_pnl` (detector P&L) where present. Note `trades` TAL CumPL-diff is not applicable to SHADOW `active_setups` rows, which have zero broker fills; if any real broker fills exist in `trades` for `OVERNIGHT_ORDERFLOW`, note them separately via CumPL-diff.
- **Halves & Sessions:** `H1 <= 2026-10-10`, `H2 >= 2026-10-13` (`hr-061`). `LONG` and `SHORT` reported separately (`cv-033`) as well as pooled.

---

## 3. Pre-Registered Questions & Tests

### Q1 — Complete Profile (`2026-07-09..2026-11-25` + earlier non-sealed)
Describe every `OVERNIGHT_ORDERFLOW_LONG` and `OVERNIGHT_ORDERFLOW_SHORT` fire:
- Counts by `origin_status` (`ACTIVE` vs `SHADOW`), `status`, `suppression_reason`, `B0`-taken vs `B0`-blocked (with exact block reasons: `DAY_BENCHED`, `OFF_FOR_DAY`, `DLL_1K`), and `filled_R` / `filled_LIVE`.
- Per-trade P&L distribution (`sum`, `mean`, `median`, `std`, `p10`, `p25`, `p75`, `p90`, `min`, `max`, `win%`, `payoff ratio`, `p95_loss`, `max_drawdown`) on `fire_sim` `dollars_R`, `dollars_LIVE`, and detector `active_setups.actual_pnl` — split `ALL`, `LONG`, `SHORT`, `B0-taken`, and `B0-blocked`.
- Stop size in points (`|price_at_detection - stop_level|`) and dollars (`* $2`), checking whether `capStopToDailyLimit` ever capped the stop, and comparing actual realized stop-out rate vs expiry rate.
- Hold time distribution (`minutes` from `entry` to `exit`, and expiry clock time into RTH afternoon).
- Concentration: top-5 trades' dollar share of total absolute/net P&L, leave-top-3-out and leave-top-5-out net P&L.
- Prop-account fit (`$2,000` EOD trailing DD / `$3,000` target): stop-out as `%` of `$2k` cushion (`~40%`), single-trade `MAE >= $800`, and overlap with other open RTH/GLX positions.

### Q2 — Causal Pre-Decision Conditions (`5` Dimension Tests, `N >= 20` Rule)
All features strictly causal at `fired_at` (`bar.ts < floor_min(fired_ts)` and `trade_date < eff_session_date`):
1. **Direction × Prior-close `VIX1D/VIX` tercile (`v2` alignment, J111):** `iv_daily_history` `trade_date < eff_session_date`, strict-less trailing-60-session percentile (`LOW_LT33` `< 1/3`, `MID_33_67` `[1/3, 2/3)`, `HIGH_GT67` `>= 2/3`), crossed with `LONG` vs `SHORT`.
2. **Globex range so far vs usual:** Intraday `max(high) - min(low)` from `18:00 ET` up to `floor_min(fired_ts) - 1 min`, z-scored against trailing `20` sessions at the exact same minute-of-session (`LOW_LT_N05` `z < -0.5`, `NORMAL` `[-0.5, +0.5]`, `HIGH_GT_P05` `z > +0.5`, or rolling terciles).
3. **Prior RTH day type:** `acd_daily_log.day_type` for most recent `trade_date < eff_session_date`.
4. **Weekday:** Day-of-week (`Mon..Fri`) of `eff_session_date`.
5. **Time of fire:** ET clock bucket (`00:00..00:05` normal midnight fire vs later restart/poller fires).

For every cell: report `N`, `N_days`, `net`, `mean`, `win%`, `p95_loss`, `H1/H2`, day-blocked `CI80`/`CI95`, and `p_boot`. Enforce `hr-008`: mark any cell with `N < 20` as **`THIN N < 20 — directional only`**; only cells with `N >= 20` are eligible for decisive claims. Cross-check on the non-sealed bar-history reconstruction (`< 2025-05-17` + `2026-06-15..2026-11-25`) clearly separated from `fire_sim`.

### Q3 — Exact Attribution in Today's Four Results (WITH vs WITHOUT `OVERNIGHT_ORDERFLOW`)
Re-derive from raw data and recompute each result with all `OVERNIGHT_ORDERFLOW_*` removed from the candidate pool:
- **(a) `B0` High-VIX-Day Loss (`vix1d_high_latest_v2 == 1`):** `B0` net/trades on high-VIX vs non-high-VIX days WITH and WITHOUT `OVERNIGHT_ORDERFLOW` (split `LONG` vs `SHORT`).
- **(b) `T1_q75` November Reversal (`recheck_j110_t1_q75.py`):** Exact `OVERNIGHT_ORDERFLOW` contribution in Fixed & Cascade (`ALL`, `H1`, `H2`, `Nov`), and full re-run WITHOUT `OVERNIGHT_ORDERFLOW` in the pool.
- **(c) `B_K20_M010` Volatility-Clock Gain (`recheck_j116_vol_clock.py`):** Exact `OVERNIGHT_ORDERFLOW` contribution (top-5 vs remaining exits, net family share) in Fixed & Cascade (`ALL`, `H1`, `H2`, `GLX`), and full re-run WITHOUT `OVERNIGHT_ORDERFLOW` in the pool.
- **(d) `B5` (`vix1d_regime_standdown`) Replay Gain (`tournament.py`):** Exact `B5 - B0` disagreed-fire share from `OVERNIGHT_ORDERFLOW`, and full `B5` vs `B0` re-run WITHOUT `OVERNIGHT_ORDERFLOW` (delta, `CI80`, jackknife, `dd_diff`, thirds).

### Q4 — Risk Sizing & Candidate Rules (`3` Pre-Registered Rules, Lead-Only)
1. **Prop-Eval Simulation (`tournament.simulate_prop_eval`, `$2k` EOD trailing DD / `$3k` target / `$1k` locked floor):**
   - Run `B0` WITH vs WITHOUT `OVERNIGHT_ORDERFLOW` (`busts`, `passes`, `avg_days_to_bust`, `avg_days_to_pass`, `net`, `max_trailing_dd`, `prop_score`), plus `B2` prop core context and `OVERNIGHT_ORDERFLOW` standalone.
   - Run a 1,000-seed day-block bootstrap prop-eval `P(bust before $3k target)` comparison (`B0` WITH vs WITHOUT `OVERNIGHT_ORDERFLOW`, and `OVERNIGHT_ORDERFLOW` excluded vs included).
2. **Candidate Rules (tested on `B0` replay `2026-07-09..2026-11-25`, evaluated with day-blocked `CI80`, jackknife, `dd_diff`, `H1`/`H2`, and 200-seed matched-count random-skip placebo, Holm-adjusted across `R1..R3`):**
   - **Rule R1 (`EXCLUDE_OVN_OF_PROP`):** Exclude all `OVERNIGHT_ORDERFLOW_*` (verifying whether Tier 2 `sim1_only` belongs in prop books vs `B0`).
   - **Rule R2 (`SKIP_OVN_OF_HIGH_VIX`):** Skip `OVERNIGHT_ORDERFLOW_*` on `vix1d_high_latest_v2 == 1` days.
   - **Rule R3 (`SKIP_OVN_OF_LONG_HIGH_VIX`):** Skip `OVERNIGHT_ORDERFLOW_LONG` on `vix1d_high_latest_v2 == 1` days.
3. **Verdict Criteria per Rule:**
   - **`WORKS`:** `N_disagreed >= 20`, `delta > 0`, `CI80[0] > 0`, `p_holm <= 0.10`, `jackknife_delta > 0`, `H1 > 0` & `H2 > 0`, and `>= 90th` pct vs matched random-skip placebo (or clear `simulate_prop_eval` bust reduction for R1).
   - **`CAN'T TELL YET`:** `delta > 0` (or prop bust reduction) with `N < 20` or `CI80` / `p_holm` / `placebo` missing a `WORKS` gate (`placebo >= 50th` pct).
   - **`DOESN'T WORK`:** `delta <= 0` or `placebo < 50th` pct.
   - Any passing/promising rule is documented as a **LEAD only** (`implemented: false`) for Claude's audit, never live.

---

## 4. Required Verification Tests
1. Sealed-window guard (`2025-05-17..2026-06-14` strictly absent) & forward-cutoff guard (`>= 2026-11-27` strictly absent).
2. `B0` parity (`0` mismatches vs `tournament.simulate_book(DEFAULT_CHAMPION_SPEC)`).
3. Causality poison test on Q2 features (`vix1d_vix_pct_v2`, `range_so_far_z`, `prior_day_type`): mutating same-day/future rows cannot change pre-decision labels.
4. Exact Q3 reconciliation (`B0`, `B5`, `T1_q75`, `B_K20_M010` baselines match `tournament.py`, `recheck_j110_t1_q75.py`, `recheck_j116_vol_clock.py`).
5. `scripts/check_research_organized.mjs` passes.


## Execution note (2026-11-26, Claude)
Hydrogen ran out of quota after writing this prereg (J119 exit 3). Claude ran the core of it directly (co-010): look 567, script scripts/fire_sim/review_ovn_orderflow_20261126.py, claim ovn_orderflow_review_20261126; attribution questions (Q3) were answered by J120. Result: only 15 fires since 2026-07-09, so every cell is far below N=20; see OPEN_THREADS 2026-11-26 ~19:00.

---

## 5. Appended Full Review Results (2026-11-26, Hydrogen J119 Completion — Look `#569`)

*(Register note: row `196` was assigned to NQ/ES Lead-Lag; J119 is logged at Register row `197`.)*

- **Q1 (`2026-07-09..2026-11-25`, `fire_sim` `LIVE`):** Verified Claude's `15` fires (`0` `ACTIVE`, `15` `SHADOW`, `0` broker fills; `14` `B0`-taken `+$623.50`, `1` `DAY_BENCHED` `-$803.00` on `2026-11-24`). `LONG` (`N=7`): `-$3,193.00` (`B0` `6`: `-$2,390.00`); `SHORT` (`N=8`): `+$3,013.50`; `actual_pnl` `-$348.50` (`-$23.23/tr`), `dollars_R` `-$258.50`. Stop `400` pts (`$800` = `40%` of `$2k` prop DD; `2026-10-26` carried `700` pts = `$1,400` pre-cap); median hold `811m` overlapping median `7` (max `19`) `B0` trades; top-5 abs share `56.1%`; `2026-11-26` extra non-blind fire (`id=185499`, `LONG`): `-$354.50` `LIVE`.
- **Q2 Extended Non-Sealed History (`2023-03-01..2025-05-16` `N=17` + `2026-06-15..2026-11-25` `N=48`, total `N=65`):**
  - Pooled (`1`-tick slip): `+$11,598.50` (`+$178.44/tr`, `53.8%` WR, `p=0.032`; `J102` `+$12,335.00`). Concentrated in `2026` (`N=48 >= 20`: `+$11,171.50` = `+$232.74/tr`, `58.3%` WR, `p=0.018`) vs `pre-seal` (`N=17 < 20`: `+$427.00` = `+$25.12/tr`, `41.2%` WR).
  - `N >= 20` cells: **`NON_HIGH_VIX` (`N=23`, `+$8,040.00` = `+$349.57/tr`, `65.2%` WR, `CI80 [+$145.08, +$551.48]`, `p=0.007`)** vs `HIGH_VIX` (`N=42`, `+$3,558.50` = `+$84.73/tr`, `47.6%` WR, `p=0.237`); **`SHORT` (`N=34`, `+$8,302.50` = `+$244.19/tr`, `p=0.044`)** vs **`LONG` (`N=31`, `+$3,296.00` = `+$106.32/tr`, `p=0.212`)**; **`SHORT|HIGH_VIX` (`N=21`, `+$2,991.00` = `+$142.43/tr`)** vs **`LONG|HIGH_VIX` (`N=21`, `+$567.50` = `+$27.02/tr`, `pre +$1,504` / `post -$936.50`)**; **`BALANCE` prior day (`N=33`, `+$33.24/tr`)**; **`HIGH_GT_P05` range (`N=31`, `+$138.98/tr`)** vs **`NORMAL` (`N=20`, `+$55.88/tr`)**. Notable `THIN N < 20` leads: `TREND` prior day (`N=18`, `+$509.17/tr`, `77.8%` WR, `p=0.0035`), `MID_33_67` VIX (`N=18`, `+$434.42/tr`, `72.2%` WR, `p=0.0035`), `Wed` (`N=9`, `-$351.56/tr`).
- **Q3 Exact Attribution:** Fully reconciled with `J120` (`B0` `-$5,153.70` -> ex-OVN `-$5,817.20`, high-VIX loss `-$4,327.05 -> -$1,862.05`, `B5` delta `+$3,932.05 -> +$1,467.05`; `T1_q75` Cas Nov `-$3,457.80 -> -$1,202.30`; `B_K20_M010` OVN net `+$2,156.50` (`52.6%` Fixed / `54.0%` Cas), ex-OVN `H2` `+$78.50` / `+$280.50`).
- **Q4 Prop Sizing & Candidate Rules (`R1..R3`, Holm `alpha=0.10`, lead-only):**
  - `B0` `simulate_prop_eval`: `8` busts / `2` passes (`1,000`-seed bootstrap `first_attempt P(bust)=81.7%`).
  - `R1_EXCLUDE_OVN_OF_PROP`: **`DOESN'T WORK`** on `B0` EV (`delta -$663.50`, `17.5th` pct placebo, `p_holm=0.52`, `6b/0p`, bootstrap first-attempt `P(bust)=88.6%`). Tier 2 `sim1_only` already keeps `SHORT` out of `B2` (`p95_loss $804 > $400`), while `LONG` is already Tier 3 `quarantine`.
  - `R2_SKIP_OVN_OF_HIGH_VIX`: **`CAN'T TELL YET`** (`B0` replay `dis=37`, `delta +$2,465.00`, `CI80 [-$1,531, +$6,492]`, `p_holm=0.40`, `5b/1p`, `P(bust)=82.4%`; **failed on `N=65` reconstruction**: `-$3,558.50` slip / `-$4,317.50` J102).
  - `R3_SKIP_OVN_OF_LONG_HIGH_VIX`: **`CAN'T TELL YET`** (`B0` replay `dis=18 < 20`, `H1=0 / H2=+$2,868.50`, `CI80 [+$1,643, +$4,093]`, `p_holm=0.0225`, `96th` OVN placebo, `7b/2p`, `P(bust)=79.7%`; on `N=65` reconstruction `LONG|HIGH_VIX` was `+$567.50` `+$27/tr` — `pre +$1,504 / post -$936.50`).
  - **Bottom Line:** Keeping `OVERNIGHT_ORDERFLOW` as-is (`SHADOW` live, Tier 2 `sim1_only` / Tier 3 `quarantine`, `B5` forward stand-down on `HIGH` VIX1D/VIX) does NOT hurt the app; no live changes needed.
