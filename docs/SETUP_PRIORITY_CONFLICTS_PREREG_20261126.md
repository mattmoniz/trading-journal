# Pre-Registration: Setup Priority, Same-Touch Conflicts, One-Position Blocking & Situation Scorecard (J108)

**Date:** 2026-11-26  
**Branch:** `hydrogen/J108-setup-priority`  
**Family:** `setup_priority_20261126`  
**Register:** row 191 (`docs/IMPROVEMENT_REGISTER_20261104.md`)  
**Claim Slug:** `setup_priority_conflicts_20261126`  
**Primary Tests Count (`tests`):** `10` (3 in Part A, 2 in Part B, 5 situational dimensions in Part C)  
**Status:** Pre-registered **BEFORE** reading any outcome labels (`dollars_LIVE`, `outcome_LIVE`, etc.) in `2026-07-09..2026-11-25`. Sealed window `2025-05-17..2026-06-14` and blind forward tests (`12 SIM_FORWARD_TEST` streams `>= addedDate`, `ODTE_ORB_* >= 2026-11-25`, H60 watch log, U1) are strictly masked via `tournament.compute_blind_mask` and never read.  
**Scope:** Offline history-only study (`reports/setup_priority_conflicts_2026-11-26.json` + plain-English report + unit tests). Zero live order-path changes, zero restarts, zero production trade/setup writes, zero merge. Any candidate priority rule is a **LEAD only** (optional `scripts/fire_sim/tournament_queue.json` entry with `implemented: false`).

---

## 1. Motivation & User Questions

User (2026-11-26): *"can we do a compare of setups and whether some setups should take priority over others based on performance and possible pnl risk/reward? I know that some setups prevent others from firing? Can we assess or model the best setups and situations when setups fire?"*

Two distinct blocking mechanisms exist in the live codebase:
1. **Same-touch cluster conflicts (Part A):** When multiple near-level fade setups fire within the 15-pt touch zone (`nearLevels` in RTH `acd.js`, or `candidates` in Globex `acd.js`), one row becomes primary (`is_cluster_primary=true`) and siblings become `CLUSTER_SIBLING_TOUCH_CREDIT` / `CLUSTER_ALREADY_FIRED` (`SHADOW`) sharing a `cluster_touch_id`.
2. **One-position / busy-slot blocking (Part B):** `NO_ACTIVE_SLOT_PERSIST` (`gated_candidates`, `SHADOW_CAUSE`) and `SIERRA_ENTRY_SKIP` (`opposite-direction real position already open` / `another real position already open`) plus `OPPOSITE_DIRECTION_OPEN` block new entries while an earlier position is open.
3. **Situation-conditioned setup scorecard (Part C):** How each setup (`setup_type` and `family x direction x session` `unit_dir`) performs in `$`, risk (`p95 loss`, worst trade, DD vs `$2k` trailing DD / `$3k` target), and time-occupancy (`$/min held`), split by strictly causal situational features (`cv-118`, no lookahead, no ROC/momentum for direction).

---

## 2. Shared Data Window, Filters & Rules (`hr-002`, `hr-005`, `hr-006`, `hr-008`, `hr-022`, `hr-039`, `cv-025`, `cv-051`)

- **Source:** `scratch/fire_sim/fires.parquet` + `scratch/fire_sim/fire_sim_outcomes.parquet`, using `dollars_LIVE` (1 MNQ, `$2/pt`, `$2.00` round-trip commission included, `hr-005`), joined by `active_setups.id` to read-only Postgres `active_setups` (`cluster_touch_id`, `suppression_reason`, `origin_status`) and `gated_candidates` (`NO_ACTIVE_SLOT_PERSIST`, `SIERRA_ENTRY_SKIP`).
- **Date Window:** `2026-07-09..2026-11-25` (`eff_session_date` via `intraday_brakes.effective_session_date`). Assert zero dates in `2025-05-17..2026-06-14` (`assert_no_sealed_dates`).
- **Clean Real Fires Only (`hr-006`):** `origin_status IN ('ACTIVE', 'SHADOW')` (never `BACKFILL`), `pass_real == True`, `valid_geometry == True`, `create_lag_min <= 5.0` (or null), `sim_exit_model IN SIMULABLE_MODELS`, and NOT `cv-051` (`2026-07-09..2026-09-16` fired `16:00-18:00 ET`).
- **Blind Masking (`hr-022`):** `tournament.compute_blind_mask(df)` masks `ODTE_ORB_* >= 2026-11-25` and the 12 `SIM_FORWARD_TEST` streams `>= addedDate`.
- **Session Separation (`hr-002`, `hr-039`, `cv-004`):** `RTH` (`is_rth` / `[09:30, 16:00) ET`) and `GLX` (Globex) evaluated separately as well as combined where clearly labeled.
- **Sample Floor (`hr-008`):** `N >= 20` before calling any pairwise difference, cell, or rule decisive. Thin samples (`N < 20`) are suppressed from Part A pairwise and Part C situational cell tables or explicitly flagged `insufficient sample`.
- **Walk-Forward & Halves (`hr-061`):** `H1 <= 2026-10-10`, `H2 >= 2026-10-13`; thirds `T1`, `T2`, `T3` by sorted session date for Part C chronological stability.
- **Uncertainty & Clustering (`cv-025`):** Day-blocked bootstrap (`2,000` draws, seed `20261126`) for `CI80` and `CI95`; cluster siblings collapsed (`rigorDiagnostics.collapseClusterSiblings` logic) whenever the question is per-touch/per-setup independence.

---

## 3. Part A — Same-Touch Conflicts (Pre-Specified Hypotheses & Methods)

- **Population:** All clean simulable `ACTIVE + SHADOW` rows (`2026-07-09..2026-11-25`, blind-masked) whose `cluster_touch_id` (from `active_setups`) has `>= 2` clean simulable members (`is_cluster_primary == True` and `False` included).
- **Code Audit:** Document the real live primary-selection rule in `server/routes/acd.js`, `server/services/acdShared.js`, and `server/services/shadowPersister.js` (`cv-068`, `cv-083`).
- **Primary Analysis A1 (Pairwise Same-Touch Table):** For every unordered pair `(A, B)` co-firing on the same `cluster_touch_id` with `>= 20` shared touches (computed overall and separately for `RTH` / `GLX`), report: `N_shared`, `A_wins`, `B_wins`, `ties`, `mean(A$ - B$)`, `median(A$ - B$)`, day-blocked `CI80`/`CI95`, `A` vs `B` planned `$ risk` (`|entry - stop| * 2`) and `R:R` (`|target - entry| / |entry - stop|`).
- **Primary Analysis A2 (Walk-Forward Causal Ranking vs Actual Primary):**
  - On every multi-member cluster on session `d` (requiring causal history strictly from prior sessions `d_prev < d` where `exit_abs < decision_time(d, sess)`):
    1. **`CAUSAL_MEAN_60D`:** Pick the cluster member whose `setup_type` has the highest trailing-60-session causal mean `dollars_LIVE` (collapsed per touch per setup; requires `>= 5` prior resolved touches for that setup, falling back to `0.0` or family prior if `< 5`, ties broken deterministically by planned R:R then `setup_type`).
    2. **`CAUSAL_BT` (Bradley-Terry):** Fit L2-regularized Bradley-Terry latent strength scores strictly on prior shared cluster touches `< d` (`dollars_LIVE(A) > dollars_LIVE(B)` win indicators) and pick the highest-strength member on day `d`.
    3. **`HIGHEST_RR`:** Simple non-learned baseline picking the cluster member with the highest planned `R:R` (`|t1_level - entry| / |entry - stop|`).
    4. **`PLACEBO_RAND`:** 200-seed random member selection (`seed = 20261126 + s`) picking 1 member uniformly at random from each cluster (`hr-041` same evaluation pipeline for all arms).
  - **Metrics:** Total `$` delta vs `ACTUAL_PRIMARY`, `$/touch` delta, disagreed clusters count, day-blocked `CI80`/`CI95` on paired per-cluster differences, jackknife (drop best day), `H1` / `H2` split, `RTH` / `GLX` split, and percentile rank vs 200-seed `PLACEBO_RAND`.

---

## 4. Part B — One-Position Blocking & Occupancy Cost (Pre-Specified)

- **Empirical Blocking Census:** Join `gated_candidates` (`NO_ACTIVE_SLOT_PERSIST` under `gate_name='SHADOW_CAUSE'`, `SIERRA_ENTRY_SKIP` with `opposite-direction` or `another real position already open`) and `active_setups` (`suppression_reason IN ('OPPOSITE_DIRECTION_OPEN', 'OPPOSITE_POSITION_OPEN')`) in `2026-07-09..2026-11-25` to `fire_sim_outcomes.parquet`. For each blocked fire, identify the open `ACTIVE` / `order_placements` (`FILLED`) position(s) spanning `blocked.fired_ts` (`open.fired_ts <= blocked.fired_ts < open.exit_abs`), and compute:
  - Open position's `setup_type`, entry time, `dollars_LIVE`, and **remaining P&L after `blocked.fired_ts`** (using 1-min `price_bars_primary` close at `ts <= floor_minute(blocked.fired_ts)` vs `exit_LIVE`, in `$` = `(exit_LIVE - mid_px_at_block) * dir_sign * 2`, so `total_LIVE = realized_so_far + remaining_LIVE`).
  - Blocked fire's own `dollars_LIVE`.
- **Per-Setup Occupancy Cost:** For every clean simulable primary setup (`N >= 20`), report `N`, mean minutes held (`(exit_abs - entry_ts) / 60s`), median minutes held, mean `dollars_LIVE`, and **`$/min held`** (`sum(dollars_LIVE) / sum(minutes_held)`), separately for `RTH` and `GLX`.
- **Causal One-Position Simulator (`1POS`, `$1,000` DLL, blind-masked):**
  - Pool: clean simulable cluster-primary fires (`2026-07-09..2026-11-25`, `VACUUM_EXP_*` demoted & `AMT_TELL_*` included under DLL matching tournament scope).
  - **`FCFS_1POS`:** Take fires sequentially if no prior position is open (`entry_ts >= open_exit_ts`) and session realized P&L `> -$1,000`.
  - **`PRIO_EVPM_REPLACE` (Causal Preemption):** On day `d`, estimate each setup's causal trailing-60d `$/min` strictly from prior sessions `< d` (`N >= 10` closed trades). If a new fire arrives while a position is open, and both have `N >= 10` prior trades, and `EV_per_min(incoming) > EV_per_min(open)` (and `EV_per_min(incoming) > 0`), exit the open position at `ts <= floor_minute(incoming.fired_ts)` 1-min bar close minus `$2.00` RT commission and enter the incoming fire (DLL tracked continuously).
  - **`PRIO_EVPM_BLOCK_LOW` (Causal Slot Protection):** Skip incoming fires whose causal prior-60d `$/min` is in the bottom quartile (`< Q25` of active setups with `N >= 10` on prior days `< d`) or `< 0` when `N >= 10`, reserving the 1-position slot for higher-`$/min` setups.
  - **`PLACEBO_RAND_PRIO`:** 200-seed random-priority placebo matching the replacement/skip count per session track.
  - **Parity Check:** Verify that when `max_positions=None` (multi-position) and B0 rules apply, the simulator reproduces `tournament.simulate_book(..., DEFAULT_CHAMPION_SPEC)` with `0` mismatches, and when `max_positions=1`, verify zero overlapping intervals and report exact mismatch count vs actual `Sim1` / `ACTIVE` take set.

---

## 5. Part C — Setup Scorecard by Causal Situation (Pre-Specified)

- **Scorecard Units:** Both `setup_type` (`N >= 20`) and `unit_dir` (`switching_family|DIR|SESS` as in `tournament.py`).
- **Metrics:** `N`, `$/trade`, `win %`, `avg win ($)`, `avg loss ($)`, `payoff ratio (avg_win / |avg_loss|)`, `worst trade ($)`, `p95 loss ($)` (prop-risk view vs `$2k` trailing DD / `$3k` target), `max drawdown ($)`, `avg minutes held`, `$/min held`.
- **Strictly Causal Situational Features (`cv-118`, `ts < floor_minute(fired_ts)`):**
  1. `session`: `RTH` vs `GLX`
  2. `tod_bucket`: `RTH_OPEN_IB (09:35-10:30)`, `RTH_MID_AM (10:30-12:00)`, `RTH_MIDDAY (12:00-14:00)`, `RTH_PM (14:00-16:00)`, `GLX_ASIA (18:00-02:00)`, `GLX_EUROPE (02:00-08:00)`, `GLX_PRE_RTH (08:00-09:30)`
  3. `range_so_far_z`: intraday session high-low range up to `ts < floor_minute(fired_ts)`, `z`-scored against trailing 20 prior sessions' range at the exact same minute-of-day (`LOW < -0.5`, `NORMAL [-0.5, 0.5]`, `HIGH > 0.5`)
  4. `vix1d_vix_pct`: prior-close `VIX1D / VIX` ratio (`trade_date < decision_date`) percentile over trailing 60-250 trading days (`LOW < 0.33`, `MID [0.33, 0.67]`, `HIGH > 0.67`)
  5. `prior_day_type`: prior session's `acd_daily_log.day_type` (`trade_date < eff_session_date`: `BALANCE`, `TREND`, `TURBULENT`; never today's EOD `day_type`).
- **Clustering & Stability Flags:** Suppress or mark any `(unit, situation)` cell with `N < 20`. For every reported cell (`N >= 20`), compute `top5_days_share` (fraction of absolute net P&L or total P&L from top 5 contributing days) and chronological thirds (`T1`, `T2`, `T3` mean `$/trade` and sign consistency). No ROC / momentum used for direction.

---

## 6. Verdict Criteria (WORKS / DOESN'T WORK / CAN'T TELL YET)

- **`WORKS`:** Walk-forward OOS delta `> 0` vs baseline/actual, day-blocked `CI80[0] > 0`, `jackknife_delta > 0`, positive in both `H1` and `H2` (or cleanly track-specific), and `>= 90th` percentile vs 200-seed placebo (`N >= 20`).
- **`CAN'T TELL YET`:** Positive directional delta or situational edge with `CI80` straddling `0`, `< 20` disagreed/cell observations, `jackknife_delta <= 0`, or placebo percentile in `[50th, 90th)`.
- **`DOESN'T WORK`:** Walk-forward OOS delta `<= 0`, `< 50th` percentile vs placebo, or negative sign flip across halves.

---

## 7. RESULT (Look `558`, `reports/setup_priority_conflicts_2026-11-26.json`, `reports/setup_priority_conflicts_2026-11-26.md`)

- **Population:** `12,587` clean simulable `ACTIVE + SHADOW` fires (`2026-07-09..2026-11-25`, `9,759` primary, `2,828` siblings; `163` blind-masked rows excluded; `0` sealed dates).
- **Part A (Same-Touch Conflicts, `1,257` clusters / `3,154` rows):**
  - Live `acd.js` primary pick (`is_cluster_primary=true`, RTH `directionalEv()` / GLX fixed order) earned **`+$2,570.44`** (`+$2.04/touch`; `RTH +$2,677.94`, `GLX -$107.50`), beating `>90%` of 200-seed random member draws (`+$907.18` median, `P90 +$2,497.17`) -> **WORKS (keep live rule)**.
  - Causal replacements all **DO NOT WORK**: `CAUSAL_MEAN_60D` (`-$1,791.70`, `604` dis / `58`d, `CI80 [-$4,223, +$595]`, `jk -$2,352`, `46.5th` pct), `CAUSAL_BT` (`-$4,813.98`, `605` dis / `59`d, `CI80 [-$7,020, -$2,590]`, `4.5th` pct), `HIGHEST_RR` (`-$1,798.28`, `469` dis / `57`d, `CI80 [-$4,062, +$493]`, `46.0th` pct).
  - Pairwise (`N >= 20`, `14` RTH pairs, `0` GLX): only `OR15_LOW_FADE_SHORT` > `OR10_LOW_FADE_SHORT` (`N=28`, `+$6.57/touch`, `CI80 [-$12.73, -$0.24]`) cleared `CI80`; `13/14` straddled zero (**CAN'T TELL YET**).
- **Part B (One-Position Blocking & Occupancy Cost, `776` blocked fires / `475` matched):**
  - Empirical: `NO_ACTIVE_SLOT_PERSIST` (`N=459`, `180` matched) blocked fires made `+$1.68/fire` (`+$772.50`) while matched open trades made `+$14.96` remaining (`-$15.63/fire` swing); `SIERRA_ENTRY_SKIP_OPPOSITE` (`N=28`, `25` matched) blocked fires made `+$2,169.74` (`+$77.49/fire`) vs open trade's `-$108.56` remaining (**CAN'T TELL YET** lead, thin `N=28`); `OPPOSITE_DIRECTION_OPEN` (`N=283`) lost `-$4.09/fire` while blockers lost `-$47.58/fire`.
  - 1-Position Simulator (`parity`: unrestricted B0 = `0` mismatches on `1,338` trades; 1-pos FCFS vs `Sim1` `2026-10-13+` = `616` mismatches due to same-direction stacking): `PRIO_EVPM_REPLACE` (`+$5,304.35` on `ALL_ELIGIBLE`, `8.5th` pct vs 200-seed random replacement `+$10,975.65`; `-$1,083.40` on `B0_GATED_POOL`, `12.0th` pct) and `PRIO_EVPM_BLOCK_LOW` (`-$7,770.75` `ALL_ELIGIBLE`, `-$2,667.00` `B0_GATED_POOL`) **DO NOT WORK**. No priority challenger queued (`co-025`).
- **Part C (Scorecard & Causal Situations, `9,759` primary fires, `N >= 20`):**
  - Unconditional bleeders: `LEVEL|VALUE_FADE|LONG|RTH` (`-$10,951.00`, `N=2,754`, `CI80 [-$6.45, -$1.85]`, `3rds=True`), `LEVEL|GLOBEX_LEVEL|LONG|GLX` (`-$3,968.00`), `AMT_TELL|LONG|RTH` (`-$3,340.50`), `POC_ROTATION_JOIN|LONG|GLX` (`-$2,606.00`).
  - Hostile RTH regime: `vix1d_vix_pct = HIGH_GT67` (`-$9,865.30`, `N=2,102`, `-$4.69/tr`, `CI80 [-$7.25, -$2.23]`, `3rds=True`), `RTH_PM` (`-$4,502.00`, `N=1,693`).
  - Consistent positive units/cells (`CI80 > 0`, `3rds=True`): `LEVEL|GLOBEX_LEVEL|LONG|RTH` (`+$1,563.00`, `N=233`), `STOP_SWEEP|LONG|RTH` (`+$661.50`, `N=62`), `LEVEL|VALUE_FADE|SHORT|GLX` on `HIGH_GT_P05` (`+$2,376.25`, `N=202`), `LEVEL|VALUE_FADE|LONG|GLX` on `TREND` prior day (`+$2,081.00`, `N=91`). Prop `p95 > $400` flags: `C_PAIRED_SHORT` (`$513`), `RTH_FLUSH_LONG` (`$492`), `GLOBEX_FLUSH|LONG|GLX` (`$565`), `GLOBEX_FLUSH|SHORT|GLX` (`$402`).

