# Pre-Registration: The Missed-Fill Gap & Implementation Shortfall on Sim1 (J122)

**Date:** 2026-11-26  
**Branch:** `hydrogen/J122-missed-fills`  
**Worktree:** `/home/mmoniz/tj-hydrogen-J122`  
**Family:** `missed_fill_gap_20261126`  
**Register:** row 198 (`docs/IMPROVEMENT_REGISTER_20261104.md`)  
**Claim Slug:** `missed_fill_gap_20261126`  
**Kind:** `EXPLORE` (`1` look row, `5` counted primary tests)  
**Status:** Pre-registered **BEFORE** reading any outcome labels (`dollars_R`, `dollars_LIVE`, `actual_pnl`, `broker_pnl`, `outcome_*`, `resolution`) or running any outcome script.  
**Scope:** Read-only offline diagnostic (`scripts/fire_sim/missed_fill_gap.py` + unit/invariant tests + `reports/missed_fill_gap_2026-11-26.json` & `.md`). Zero live order-path changes, zero production table writes, zero restarts, zero crontab changes, zero merges. Any fixable lever identified in Q4 is a **LEAD only** (`implemented: false`); any future order-path edit requires `hr-031` three-phase review and `scripts/test_order_path_harness.mjs` (`cv-115`).

---

## 1. Motivation & Prior Context (Cited, Never Redone)

- **`scratch/fire_sim/live_gap.json` (cited from J120 / prompt):** Across `914` `ACTIVE` Sim1 fires since `2026-10-12` (`hr-061` boundary), `fire_sim` realistic fill rate was `97.5%` vs real broker fill rate `66.3%`, while on the `n=602` paired filled trades, real broker P&L averaged `+$13.14/trade` better than `sim_dollars_R` (`$0.00` median).
- **Order-path architecture (`orderSweep.js`, `reconciliation.js`, `protection.js`, `docs/SIERRA_CHART_NOTES.md`):**
  - Fresh entries are submitted by `sweepEntries()` within `ENTRY_LOOKBACK_MINUTES = 3` min of `fired_at`, subject to `isOrderEligible` (kill switch, suppression/roster/stepdown), `evaluateDailyLossLimit` (fail-closed on missing `broker_pnl`), `eventBlackoutNow`, `entryFeedGate` (`FEED_BLOCK_MINUTES = 15` for market entries), `checkEntryGates` (opposite-direction block, `MAX_CONCURRENT_POSITIONS = 10`), `entry_zone_low != null`, and `entryDriftGuard` (`LOG_ONLY` by default).
  - Non-level market-mechanics/tell/vacuum/ORB setups submit `MARKET` (`wantsMarketEntry(row)`); level setups submit `LIMIT` at `entry_zone_low` and escalate to `MARKET` (`E<id>M`) via `escalateUnfilledEntriesToMarket()` after `ENTRY_FILL_TIMEOUT_SECONDS = 90` s if `chaseDistance <= MAX_CHASE_DISTANCE_POINTS = 8` pts.
  - Known operational failure modes documented in `docs/SIERRA_CHART_NOTES.md`: silent external cancels under 2 min (`autoResolveDeadCanceledEntries`), fail-closed DLL blocks when `broker_pnl` is missing (`dllGate.js`), and `ENTRY_LOOKBACK_MINUTES = 3` missed rows (`autoResolveMissingOrders`).

---

## 2. Data Window, Blind Masking & Guardrails (`hr-023`, `hr-005`, `hr-008`)

- **Analysis Window:** `2026-10-12` through `2026-11-26` (all Sim1 sessions since the `hr-061` pairing boundary `2026-10-12`, strictly `< 2026-11-27`).
- **Sealed Window Guard:** Zero dates in `2025-05-17..2026-06-14` (`assert_no_sealed_dates`).
- **Blind Forward Stream Masking (STRICT):**
  - The `13` `SIM_FORWARD_TEST` streams in `server/services/setupEligibility.js` on/after each stream's `addedDate`, plus `ODTE_ORB_*` on/after `2026-11-25`, plus `H60` / `U1`:
    - **Q1 (Funnel / Fill Rates):** Counts and fill/miss rates ONLY may be reported (no P&L, no dollar outcomes, no win/loss resolution).
    - **Q2, Q3, Q4 (Outcomes, Adverse Selection, Implementation Shortfall, Levers):** Strictly **MASKED / EXCLUDED** from every dollar, P&L, win-rate, and adverse-selection calculation. Every report table states the exact non-blind `N` and masked blind `N`.
- **Units & Sample Rule:** `1 MNQ` (`$2.00/pt`, `$2.00` RT commission, `hr-005`). Any subgroup with `N < 20` is explicitly flagged `THIN N < 20 — directional only` (`hr-008`).

---

## 3. Pre-Registered Questions & Counted Tests (`tests = 5`)

### Q1 — Where Do Intended Entries Go Missing? (Outcome-Blind Funnel)
For every Sim1 entry intent with `trade_date` in `2026-10-12..2026-11-26` (`origin_status = 'ACTIVE'` native + `SWITCH_PROMOTED` rows, plus any `SHADOW` rows converted by `GUARD_*` / `SKIPPED_*` in `active_setups`, and separately summarizing pre-insert skips in `amt_tell_trades`, `vacuum_live_events`, `turn_signal_events`):
- Classify each intent into mutually exclusive execution states:
  1. `FILLED`: `order_placements` (`purpose='ENTRY'`) with `filled_quantity > 0` (`MARKET_DIRECT`, `LIMIT_DIRECT`, `LIMIT_ESCALATED_MARKET` `%M`, or anomalous status).
  2. `PLACED_UNFILLED`: `order_placements` (`purpose='ENTRY'`) exists with `filled_quantity = 0` — further broken down by `order_type`, `status`, `order_placements_updates` messages, cancel/expire timing, and tick-level check of whether the limit price was ever touched vs never touched before cancel/expiry.
  3. `NOT_PLACED`: no `order_placements` (`purpose='ENTRY'`) row — attributed via `gated_candidates` (`SIERRA_ENTRY_SKIP`, `SIM1_SWITCH_GATE`), `entry_drift_guard_log`, `active_setups` lag (`create_lag_min > 3` min), and `suppression_reason` into exact root causes: `DLL_MISSING_PNL`, `DLL_LOSS_LIMIT`, `OPPOSITE_OR_BUSY`, `KILL_SWITCH_DISARMED`, `TOO_OLD_WINDOW`, `FEED_STALE`, `DRIFT_GUARD`, `PRE_INSERT_OR_DEMOTED`, `UNLOGGED_GAP`.
- Tabulate counts and fill/miss rates by: setup family, intended entry type (`LIMIT` vs `MARKET`), session (`RTH` vs `GLOBEX`), and ET time-of-day bucket.

### Q2 — Is the Miss Costly or Lucky? (Adverse Selection, Non-Blind Only) — *Tests 1 & 2*
On non-blind Sim1 entry intents matched to `fire_sim_outcomes.parquet` (`dollars_R`, realistic 15s / 1-tick slip; plus `dollars_LIVE` sensitivity check):
- **Test 1 (Pooled):** Compare `dollars_R` (conditional on `filled_R == True`, and unconditional across all intents) of `ALL_MISSED` (`NOT_PLACED` and `PLACED_UNFILLED` shown separately and combined) vs `FILLED` entries, reporting `$ per missed trade` (mean, median, 10% trimmed mean, WR%) with 2,000-rep day-blocked bootstrap 80% and 95% CIs and two-sided permutation/bootstrap p-value.
- **Test 2 (Setup-Matched / Within-Family & Within-Entry-Type):** Re-weight / stratify by `setup_type` (and by intended `MARKET` vs `LIMIT` and setup family) to eliminate composition bias, testing whether missed `LIMIT` orders ran away (costly) vs reversed before filling (lucky), and comparing `NOT_PLACED` sub-causes (`DLL_MISSING_PNL`, `DLL_LOSS_LIMIT`, `OPPOSITE_OR_BUSY`, `KILL_SWITCH`, `TOO_OLD`).

### Q3 — What Is It Worth? (Implementation Shortfall Decomposition, Non-Blind Only) — *Test 3*
On non-blind Sim1 entry intents (`2026-10-12..2026-11-26`), construct an exact closed accounting identity between:
- **`Sim1 as filled`:** Total realized broker P&L across closed paired `LIVE_FILLS_SQL` trades (`tradeDollars(side, entry_px, exit_px)`), noting any unpaired/open fills separately.
- **`Sim1 if filled like fire_sim`:** Total `dollars_R` across non-blind `ACTIVE` intents where `filled_R == True`.
- Exact additive decomposition of `Actual_Broker_Total - Sim_Total`:
  - **(a) Never placed (`NOT_PLACED`):** `-sum(dollars_R)` on `NOT_PLACED` intents where `filled_R == True`.
  - **(b) Placed but unfilled (`PLACED_UNFILLED`):** `-sum(dollars_R)` on `PLACED_UNFILLED` intents where `filled_R == True`.
  - **(c) Fill & management difference on filled trades:** `sum(broker_dollars - dollars_R)` on paired broker-filled trades, decomposed further into:
    - **(c1) Entry-price gap:** `direction * (sim_entry_R - broker_entry_px) * $2`
    - **(c2) Exit / management gap:** `direction * (broker_exit_px - sim_exit_R) * $2`
  - **(d) Reconciliation / pairing residual:** `broker_only` fills (`filled_R == False` but broker filled) and unpaired/open broker fills, so the identity closes to `$0.00`.

### Q4 — Fixable Levers (Quantified LEADs Only, Non-Blind Only) — *Tests 4 & 5 + Diagnostics*
Without modifying any live order-path code, quantify expected `$`, trade count (`N >= 20` check), day-blocked `CI80`/`CI95`, and operational risk for candidate levers:
- **Lever L1 (*Test 4*):** Unblocking fail-closed `DLL_MISSING_PNL` (`trade(s) without broker P&L` / `EXIT_RETIRED_BROKER_FLAT`) vs keeping real loss-limit stops.
- **Lever L2:** Extending `ENTRY_LOOKBACK_MINUTES` (`3` min -> `4` or `5` min) or reducing `create_lag_min` on `TOO_OLD` intents.
- **Lever L3 (*Test 5*):** `LIMIT` entry mechanics — `PLACED_UNFILLED` limits + `%M` escalations (`90s` / `8pt` chase distance): quantify converting costly-miss limit setups to `MARKET` vs keeping `LIMIT`, and check sensitivity to escalation timer / chase cap.
- **Lever L4:** Gate-block levers (`checkEntryGates` opposite-direction / busy, `kill switch not armed`, `FEED_STALE`).
- **Lever L5:** `entry_drift_guard` counterfactual (`entry_drift_guard_log` `would_skip` vs realized broker P&L on `LOG_ONLY` trades).

---

## 4. Required Verification Tests
1. Sealed window (`2025-05-17..2026-06-14`) & post-cutoff (`>= 2026-11-27`) exclusion guard.
2. Blind stream mask invariant: zero P&L / outcome values emitted for `SIM_FORWARD_TEST >= addedDate` or `ODTE_ORB >= 2026-11-25`.
3. Accounting closure invariant: `Sim1_as_filled - Sim1_like_sim == (a) + (b) + (c1) + (c2) + (d)` to within `$0.01` (cent rounding).
4. Funnel completeness invariant: `FILLED + PLACED_UNFILLED + NOT_PLACED == total_active_intents`.
5. `node scripts/check_research_organized.mjs` passes.

---

## 5. Appended Explore Results (2026-11-26, Look `#572`, Non-Blind Only for `$` / Outcomes)

- **Q1 (Funnel, all `N=914` Sim1 `ACTIVE` intents `2026-10-12..11-26`, `831` non-blind + `83` blind):**
  - Overall: `607` `FILLED` (`66.4%`), `32` `PLACED_UNFILLED` (`3.5%`), `275` `NOT_PLACED` (`30.1%`). Placed fill rate = `95.0%` (`607/639`).
  - **Era split (crucial context):** `2026-10-12..10-18` (`N=263`) had `31` `FILLED` (`11.8%`), `20` `PLACED_UNFILLED`, `212` `NOT_PLACED` (pre-fix outage, missing-P&L DLL blocks `97`, unlogged `71`, pre-fix escalation bug). Since `2026-10-19..11-26` (`N=651`), broker fill rate is **`88.5%`** (`576/651`), `PLACED_UNFILLED` is `1.8%` (`12`), `NOT_PLACED` is `9.7%` (`63`, led by `25` real DLL on `11-20`, `16` `TOO_OLD`, `8` `EXIT_RETIRED` missing-P&L on `11-17`, `6` `KILL_SWITCH_DISARMED`, `5` `GATE_OPPOSITE_DIRECTION`), and placed fill rate is **`98.0%`** (`576/588`).
  - `PLACED_UNFILLED` ticks (`N=32`): `12/32` touched limit (`100%` on `2026-10-12..13` before `10-18/19` fixes); `20/32` (`100%` from `10-14` onward) **never touched** the limit (median closest miss `4.88` pts; `20/32` `chase_at_90s > 8` pts).
- **Q2 (Adverse selection, non-blind `N=811` sim-filled `R`):**
  - Pooled: `ALL_MISSED` (`N=288`) mean `+$10.70` (`CI80 [-$3.25, +$23.78]`, `WR 42.4%`) vs `FILLED` (`N=523`) mean `-$1.38` (`CI80 [-$8.07, +$6.40]`, `WR 38.1%`); diff `+$12.08` (`CI80 [-$4.29, +$26.25]`, `p=0.362`).
  - Within-setup matched (`setup_type`): `+$70.32` (`N_missed=240`, `CI80 [-$23.52, +$106.45]`, `p=0.565`). `PLACED_UNFILLED` (`N=27`) mean `+$31.19` (`CI80 [-$25.69, +$67.10]`), `NOT_PLACED` (`N=261`) mean `+$8.58` (`CI80 [-$8.14, +$21.31]`). Directionally costly to miss, but all CIs straddle zero (`p > 0.20`).
- **Q3 (Implementation shortfall, non-blind `N=831`):**
  - `Sim1 as filled` (`N=534` closed paired): **`+$7,148.50`** vs `Sim1 like fire_sim R` (`N=811` filled): **`+$2,360.40`** -> Net gap **`+$4,788.10`** (`closure_error = $0.00`).
  - Decomposition: **(a) Never placed:** `-$2,239.54`; **(b) Placed unfilled:** `-$842.00`; **(c) Execution & management (`N=519`):** `+$5,378.64` (`c1` entry `-$3,056.89`, `c2` exit/mgmt `+$8,435.53`); **(d) Residual (`15` broker-only `+$2,502.00`, `4` unpaired `-$11.00`):** `+$2,491.00`.
  - **Era split of Q3:** `2026-10-12..10-18` `c2` exit diff was `+$6,364.50` (driven by stranded-exit outlier `setup_id=135660` `+$5,178.50`). In `2026-10-19..11-26` (`N=503` paired): `Sim1 as filled` `-$426.50` vs `Sim1 like sim` `-$3,136.64` (`+$2,710.14` net), with **`(a)` `+$1,391.00`** (misses *saved* money post-`10-19`, driven by `-$593.50` real DLL & `-$689.50` `TOO_OLD`), **`(b)` `-$120.50`**, **`(c1)` entry `-$3,122.39` (`-$6.40/trade`)**, **`(c2)` exit/mgmt `+$2,071.03` (`+$4.24/trade`)**, **`(d)` `+$2,491.00`**.
- **Q4 (Fixable LEADs only, `implemented: false`):**
  - **L1 (`DLL_MISSING_PNL`):** `N=98` (`+$2,286.41` sim R, `CI80 [-$27.73, +$87.17]`, `96` in `10-12..18`, `2` in `10-19+` plus `8` blind `EXIT_RETIRED_BROKER_FLAT` on `11-17` Globex). Genuine `DLL_DAILY_LOSS_LIMIT` (`N=23` on `11-20`) saved `+$593.50`.
  - **L2 (`TOO_OLD` 3m window):** `N=18` (`THIN`, `-$768.00`, `-$42.67/tr`, `CI80 [-$72.37, -$25.46]`) — waiting >3m was actually **lucky**, not costly.
  - **L3 (`LIMIT` entry mechanics):** `PLACED_UNFILLED` (`N=27`) `+$842.00` (`-$721.50` pre-`10-19`, only `-$120.50` post-`10-19`); `LIMIT_ESCALATED_MARKET` (`%M`, `N=24`) paid `-$20.04/tr` entry slippage vs sim R (`+$26.58/tr` exit recovery, net `-$25.00` broker vs `-$182.00` sim R).
  - **L4 (`GATE_OPPOSITE_DIRECTION`):** `N=27` (`+$2,187.74`, `6` days, `CI80 [-$136.57, +$122.43]`); `KILL_SWITCH_DISARMED` (`N=18`, `THIN`, `-$202.11`).
  - **L5 (`entry_drift_guard` `LOG_ONLY`):** `would_skip` (`N=7`, `THIN`) made `+$521.00` broker (`+$27.50` sim R).

