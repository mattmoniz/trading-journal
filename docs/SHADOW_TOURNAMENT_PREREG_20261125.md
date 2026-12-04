# Shadow Self-Improvement Tournament ("The Tournament") — Pre-Registration (2026-11-25)

- **Job:** J103
- **Family:** `shadow_tournament_20261125`
- **Register:** row 187 (`docs/IMPROVEMENT_REGISTER_20261104.md`)
- **Design Input:** `docs/SELF_IMPROVEMENT_LOOP_DESIGN_INPUT_20261125.md`
- **Script:** `scripts/fire_sim/tournament.py` (nightly after `unified_account.py` in `scripts/msm/nightly.sh`)
- **Outputs:** `scratch/onoff_journal/tournament.json`, `scratch/onoff_journal/tournament_state.json`, challenger queue `scripts/fire_sim/tournament_queue.json`
- **Scope:** Strictly **SHADOW-ONLY**. Controls zero orders (`orderSweep.js`, `sim1SwitchGate.js`, `acd.js`, and `active_setups` untouched).

---

## 1. Candidate Fire Pool, Clock, and Causality Rules

- **Candidate Pool (`hr-022`):** Exact same fire pool as `scripts/fire_sim/unified_account.py` (`engine_b_ml.prepare_all_fires(window_end=...)` -> `switch_day_replay.prepare_fires` -> `leaderboard.load_clean_sim_data`), 1 MNQ, `dollars_LIVE` (`$2.00` round-trip commission included).
- **Sealed & Blind Exclusions:**
  - Sealed window `2025-05-17..2026-06-14` is strictly excluded and never read.
  - All 12 `SIM_FORWARD_TEST` streams are masked on/after their `addedDate` (blind rule preserved in both JSON and UI).
- **Primary Unit (`unit_dir`):** `switching_family|DIR|SESS` (identical to `unified_account.py` and `sim1SwitchGate.js`).
- **Forward Clock vs Replay Context:**
  - **Forward window:** `eff_session_date >= '2026-11-26'` (first session after build). **ONLY forward fires enter kill / promote evaluations.**
  - **Context Replay:** `2026-07-09..2026-11-24` (`eff_session_date < '2026-11-26'`, 1 `EXPLORE` ledger look) is shown clearly labelled **`REPLAY`** for context only and is **NEVER** used for kill or promote decisions.
- **Strict Causality:**
  - Day-level / pre-session decisions at `(eff_session_date d, sess)` use ONLY closed fires with `exit_abs < decision_time_for_session(d, sess)` (`09:25 ET` for RTH, `17:55 ET` prior calendar day for GLX).
  - Intraday gates (off-for-the-day, `$1,000` DLL, E1 all-clear, refire cooldown) evaluate fires chronologically within each `eff_session_date` (`18:00 ET` boundary) and update state ONLY from trades taken by that book whose `exit_abs < fired_ts_i` (or `fired_ts_i` for refire-cooldown entry timestamp).

---

## 2. Named Business Parameters (External Prop / Account Rules, Not Tuned Thresholds)

1. **`DAILY_LOSS_LIMIT_USD = 1000.0`** — Live Sim1 `$1,000` daily loss limit (`DTC_DLL_LIMIT_USD`).
2. **`PROP_RISK_LIMIT_USD = 400.0`** — Single-trade p95 loss cap tied to a `$2,000` prop trailing drawdown (`20%` of DD).
3. **`PROP_DD_WEIGHT = 1.5`** — Business preference weight in `Prop Score = net - 1.5 * max_trailing_dd`.
4. **`MAX_GATING_LAYERS = 3`** — Complexity cap from design doc (day switch, intraday brake / DLL, one regime or signal/cooldown layer).

---

## 3. The 5 Tournament Books (All Evaluated on the Exact Same Candidate Fires)

Every book takes a subset of the candidate pool; un-taken fires score `$0` and do not affect that book's intraday open-trade / DLL / off-for-the-day state.

- **Book 0 (`B0`, Champion):**
  1. **S2 rate-scaled day switch:** Reuses `adaptive_switch.simulate_rate_scaled_unit` (`W_down=5, C_min=5, W_up=7, k_scale=0.75, cap_at_s1=True`, starting `ON`, the rule Sunday plans to ship).
  2. **Off-for-the-day:** Reuses `first_two_tell.classify_signals_causally` + causal trailing-60 P90 big loss + `BASE_PLUS_RO1` (`1` run-over OR `2` losses OR `1` big loss per `unit_dir` per session, closed losses only).
  3. **`$1,000` DLL replay:** Within each `eff_session_date`, once closed realized P&L of trades taken by this book reaches `<= -$1,000.00`, block all subsequent entries for the rest of the session.
- **Book 1 (`B1`, Zero-Tuition):**
  - Same `off_for_day` + `$1,000 DLL` layers, EXCEPT every `unit_dir` starts `BENCHED` instead of `ON` until its causal prior-window closed shadow P&L `> 0`: specifically, `len(hist) >= W_up (7)` prior closed active days, `sum(hist[-W_up:] fires) >= floor_up` (rate-scaled per `hr-072`), and `sum(hist[-W_up:] pnl) > 0`. Once graduated, it follows the standard S2 day switch.
- **Book 2 (`B2`, Prop-Sized Core):**
  - `B1` minus any `unit_dir` whose causal rolling trailing-60-active-day p95 single-trade loss (`np.quantile(-y[y < 0], 0.95)` over closed losing trades strictly `< dec_t`, requiring `>= 5` closed trades and `>= 3` closed losing trades; `0.0` if `< 3` losses) exceeds `PROP_RISK_LIMIT_USD` (`$400.00`).
- **Book 3 (`B3`, Challenger Slot 1 — starts as `E1_ALLCLEAR`):**
  - `B0` + J96 Environment All-Clear `E1` (`env_allclear.py`: `build_env_features`, `compute_causal_env_scores`, `simulate_e1_dataset` with frozen `q_clear = 0.60`), stacked with `off_for_day` + `$1,000 DLL`. When S2 benches a unit and later says `EARNED`, `B3` waits to flip back `ON` until a fire arrives with causal `env_pct >= 0.60`.
- **Book 4 (`B4`, Challenger Slot 2 — starts as `REFIRE_COOLDOWN`):**
  - `B0` + causal per-unit refire cooldown counting at most one taken fire per `unit_dir` per `N_u(d)` minutes, where `N_u(d)` is derived causally at `dec_t(d, sess)` as the median closed-trade holding duration `(exit_abs - fired_ts)` in minutes over the unit's trailing 60 active days (`min 10` closed trades for `unit_dir`, else fallback to `(style_group, sess)`, else global prior closed trades, else `0.0`). When `B4` takes a fire at `fired_ts_i`, subsequent fires of that `unit_dir` with `fired_ts < fired_ts_i + N_u(d) minutes` are skipped.

---

## 4. Nightly Causal Tier Assignment (Never by Name)

At each session boundary `dec_t(target, sess)` using strictly closed fires `exit_abs < dec_t` within the trailing `60` active days:
- Let `n_closed` = closed fires in trailing 60 active days, `floor_down` = causal rate-scaled floor (`adaptive_switch._causal_scaled_floor(hist_counts, 5, 0.75, cap_val=15)`), `shadow_net` = sum of closed `y`, `p95_loss` = causal p95 single-trade loss (`>= 3` losses and `>= 5` closed trades).
- **Tier 1 (`prop_ready`):** `n_closed >= floor_down` AND `shadow_net > 0` AND `p95_loss <= PROP_RISK_LIMIT_USD`.
- **Tier 2 (`sim1_only`):** `n_closed >= floor_down` AND `shadow_net > 0` AND `p95_loss > PROP_RISK_LIMIT_USD`.
- **Tier 3 (`quarantine`):** `n_closed < floor_down` OR `shadow_net <= 0`. (Benched by default in `B1`/`B2`; nothing is deleted — graduates automatically when causal shadow P&L turns `> 0`.)

---

## 5. Nightly Book Metrics, Disagreed-Fire Scoring, Kill / Promote & One-in-One-Out

### Per-Book Metrics (Computed Separately for `forward` and `replay`)
- `net`: sum of `y` over taken fires (`$`).
- `max_trailing_dd`: max drawdown of the book's cumulative daily P&L series (`max_d (peak_d - cum_d)`, matching `intraday_brakes._equity_stats`).
- `prop_score`: `net - PROP_DD_WEIGHT * max_trailing_dd`.
- `trades`: count of taken fires; `fires`: count of candidate fires; `sessions`: distinct active session count.

### Disagreed-Fire Pairing (Challenger `Bk` vs Champion `B0`, Forward Window Only)
- Disagreed fire set: `D = { i in forward since slot_start_date : taken_k[i] != taken_0[i] }`.
- Per-fire paired delta on `D`: `delta_i = (y_i if taken_k[i] else 0) - (y_i if taken_0[i] else 0)`.
- Cumulative paired delta: `delta = sum_{i in D} delta_i`.
- Day-block aggregation: `D_s = sum_{i in D, date(i)=s} delta_i` across the `G` distinct sessions containing at least 1 disagreed fire (`disagreed_sessions`).
- Day-clustered SE (when `G >= 2`): `se_delta = sqrt(G * var(D_s, ddof=1))`, `z_score = delta / se_delta` (if `se_delta > 0`).
- Day-block `CI80`: 2,000-draw bootstrap (fixed seed `20261125`) resampling the `G` disagreed sessions (`[P10, P90]` of resampled cumulative sum; `None` if `G < 2`).

### Frozen Kill & Promote Thresholds (Forward Data Only)
- **KILL (`KILL`):**
  - `n_disagreed >= 12` AND (`(se_delta > 0 and z_score < -1.5)` OR `(dd_challenger - dd_champion > 500.0)`).
  - Action: Log structured autopsy (`slot`, `challenger_id`, `start_date`, `kill_date`, `reason`, `n_disagreed`, `delta`, `z_score`, `ci80`, `dd`, `champion_dd`, `prop_score`), free the slot, and load the next unstarted idea from `scripts/fire_sim/tournament_queue.json` starting the next session (or leave slot `OPEN` if queue is empty). Never auto-invent rules from one week of losses.
- **PROMOTE (`PROMOTE_READY`):**
  - `n_disagreed >= 25` AND `n_forward_sessions >= 15` AND `n_disagreed_sessions >= 2` AND `delta > 0` AND `ci80[0] > 0` AND `dd_challenger <= dd_champion`.
  - Action: Flag `PROMOTE_READY` on the card and report. When promoted (via one-in-one-out `apply_promotion`), the challenger replaces the champion layer named in `replaces_layer` (respecting `MAX_GATING_LAYERS = 3`), logs the promotion history, resets the forward disagreed-fire clock for the new champion baseline, and frees the slot for the next queued challenger.
- **Verdict Buckets:** `RUNNING`, `KILL`, `PROMOTE_READY` (plus `OPEN` if a freed slot awaits a queued idea).

---

## Amendment 1 (2026-11-26, before the first forward session — JOB J106)

Because **0 forward sessions** have been scored yet (forward clock starts `2026-11-26` / first live-scored session `2026-11-27`), the J105 critique improvements take effect prior to the first forward outcome read:

1. **`B0` Champion Live Sim1 Parity (and shared rule for `B1..B5` except the layer each changes):**
   - `AMT_TELL_*` is **exempt** from the day switch, off-for-the-day, prop risk cap, env gate, refire cooldown, and signal skip, firing by its own frozen rules (`EXEMPT_FROZEN`) while remaining subject to the `$1,000` intraday DLL (`DLL_1K`, contributing realized P&L to session DLL).
   - `VACUUM_EXP_*` and `VACUUM_EXP_TURN_*` are **NOT taken** (`DEMOTED`, mirroring Sim1 demotion); they remain in the candidate pool as shadow-scored fires for other books only if a book explicitly enables `allow_demoted=True` (default `False`).
   - `ODTE_ORB_*` (>= `2026-11-25`) and the 12 `SIM_FORWARD_TEST` streams (>= `addedDate`) remain blind-masked (`MASKED_BLIND`).
   - `scripts/fire_sim/unified_account.py` uses `B0` (`tournament.simulate_book` with `DEFAULT_CHAMPION_SPEC`) as its single source of truth (`hr-022`), so the unified paper account includes `$1,000` DLL, `AMT_TELL_*` exemption, and `VACUUM_EXP_*` demotion identically.

2. **Per-Fire Deciding-Layer Reason Codes & Cascade Flag:**
   - `simulate_book(..., return_reasons=True)` emits the deciding-layer code per fire: `TAKEN`, `EXEMPT_FROZEN`, `MASKED_BLIND`, `DEMOTED`, `ZERO_TUITION_BENCH`, `DAY_BENCHED`, `E1_WAIT`, `PROP_RISK_CAP`, `OFF_FOR_DAY`, `REFIRE_COOLDOWN`, `SIGNAL_SKIP_P2`, `DLL_1K`.
   - Each disagreed fire (`B1..B5` vs `B0`) records `cascade = True` when the book's own direct rule did not differ on that fire (i.e., `DLL_1K` or `OFF_FOR_DAY` differed solely because prior fires in the same session changed session P&L or loss counters).
   - Reasoning displays neutral `$ delta vs B0`, per-unit totals, per-reason totals, per-day deltas, and running cumulative delta — **never** per-trade "right/wrong" checkmarks. Compact dictionary encoding in `tournament.json` inlines only the last `20` forward sessions of fire rows; older forward sessions and all of `REPLAY` store summaries only (`REPLAY` never emits a fire list).

3. **Tightened Promotion Threshold, Jackknife & Holm Control:**
   - `PROMOTE_MIN_DISAGREED_SESSIONS` raised from `2` to **`10`** (`n_disagreed_sessions >= 10`).
   - Existing thresholds retained: `n_disagreed >= 25`, `n_sessions >= 15`, `delta > 0`, `ci80[0] > 0`, `dd_challenger <= dd_champion`.
   - Added **jackknife check**: dropping the single largest positive disagreed day must leave `jackknife_delta > 0`.
   - Added **Holm-Bonferroni step-down** across all concurrent active challenger slots at one-sided family-wise `alpha = 0.10` using the bootstrap one-sided p-value `p_boot = (1 + count(boot_sums <= 0)) / (N_BOOT + 1)`.

4. **Reality-Check Benchmark Books (Never Promoted):**
   - `B_ALLON`: every candidate fire taken (`allow_demoted=True`, `exempt_frozen=False`, no switch/off-day) with `$1,000` DLL applied.
   - `B_RAND`: matched-rate random placebo matching `B0`'s per-unit take counts across `200` deterministic seeds (`RAND_SEED = 20261126`), reporting median and `P10..P90` band + `B0` percentile vs random.
   - `B_PROP_EVAL`: `B0` under the `$2,000` EOD trailing drawdown / `$3,000` profit target prop evaluation rules (`reference_prop_account_rules_20261102`: floor `min(1000, best_eod - 2000)`, intraday adverse check `realized - mae_dollars <= floor`), counting `busts`, `passes`, `days_to_bust`, `days_to_pass`, and `current_cushion`.

5. **4 Challenger Slots (2 Fast-Clock, 2 Slow-Clock) & Queue:**
   - **Fast-clock slots:** `B2` (`b2_prop_core`: `s2_zero_tuition` + `$400` causal p95 cap, promoted from benchmark to challenger slot) and `B3` (`no_offday_s2`: Champion without off-for-the-day).
   - **Slow-clock slots:** `B4` (`refire_cooldown_med_hold`: Refire Cooldown) and `B5` (`e1_allclear_q060`: E1 All-Clear `q_clear=0.60`).
   - **Queue (`scripts/fire_sim/tournament_queue.json`):** `phase2_signal_skip_gbm` (`signal_skip` using `signal_skip_oos_rows.parquet` in replay and `signal_skip_tags.jsonl` forward) and placeholder `bar_duration_large_trade` (not built yet; skipped until implemented).

## Amendment 2 (2026-11-26, still before the first forward session; Claude, J106 audit)

- `B_RAND` now randomizes by DAY, not by fire: per unit it keeps B0's number of ON days and per-day take counts and draws the ON days at random from the unit's fire-days (first k fires of each drawn day). Reason: B0 decides by day, so the fire-level band was too narrow (B0 1.5th pct fire-level vs 4.0th day-level, replay 2026-07-09..11-25).
- New queued challenger `tier_select_slow_units` (layer day_switch, fast clock): unit ON for a session iff its causal trailing-window tier (shadow net > 0 with the rate-scaled floor, `compute_causal_unit_stats_by_day`) is 1 or 2; no day-by-day timing. Replay context only (not scored): +$2,405.8 vs B0 on 1,198 disagreed fires / 99 days, jackknife +$773.8, chronological thirds +$1,139 / +$553 / +$713. It enters a slot only through the normal queue; promotion only on the forward rules of Amendment 1.

## Amendment 3 (2026-11-26, still before the first forward session; Claude, J108 audit)

- New queued challenger `vix1d_regime_standdown` (layer env_gate, fast clock, FIRST in queue): no new non-exempt fire on sessions whose latest prior close has VIX1D/VIX in the top third of its 60 strictly prior closes (flag `vix1d_high_latest`, identical to odteOrbOrders.computeDayFlag on all 102 sessions 2026-07-09..11-27). Exempt AMT_TELL and the day switch are unchanged.
- Replay context only (not scored): B0 -$5,153.70 / 1,221 -> challenger -$1,221.65 / 815; +$3,932.05 on 434 disagreed fires / 38 days; jackknife +$2,541.05; CI80 [-$1,975, +$9,683]; chronological thirds -$56 / +$3,196 / +$792. Source lead: J108 (look 558) + Claude recheck (looks 559): B0 lost -$4,327 on 474 trades on those days vs -$827 on 747 otherwise.
- Known data issue (not changed here): env_allclear's `vix1d_high` / `vix1d_vix_pct60` uses the close BEFORE the fire's calendar day, i.e. one close older than needed for Globex fires (agreement with the latest close: RTH 97%, Globex 73%). E1 (slot B5) and the phase-2 features inherit it; the stand-down challenger does not. Fix is a separate, pre-registered change.

## Amendment 4 (2026-11-26, before the first forward session; user go "Swap it in for E1")

- Slot B5 (slow clock) now runs `vix1d_regime_standdown` from 2026-11-27; `e1_allclear_q060` goes back to the FRONT of the queue (not killed, no autopsy: it never ran forward). Reasons: E1 barely disagreed with B0 (~0.46 fires/day) and reads a one-day-older overnight VIX close (Amendment 3); the stand-down disagrees ~11 fires per flagged day.
- Breakdown known at swap time (replay, already seen): B0 on flagged days -$3,729 Globex (142 trades) / -$598 RTH (332); concentrated in OVERNIGHT_ORDERFLOW LONG (5 trades, -$2,815), AMT_TELL LONG (34, -$2,009; exempt, untouched by the gate) and GLOBEX_FLUSH SHORT (10, -$1,137); worst 5 of 38 flagged days = 138% of the flagged-day loss. Expect a fragile forward result; promotion rules of Amendment 1 unchanged.
- State file backed up: scratch/onoff_journal/tournament_state.backup_before_b5_swap_20261126.json.

## Amendment 5 (2026-11-26, still before the first forward session; JOB J111)

- `env_allclear` (`E1`, `e1_allclear_q060`, queued at the front of `tournament_queue.json`, never ran forward) inputs switched from legacy `v1` (`vix1d_vix_z60`, `vix1d_high`) to versioned `v2` (`ENV_FEAT_COLS_V2`: `vix1d_vix_z60_v2`, `vix1d_high_v2`) before `E1` ever entered a forward-scored session. `v2` reads the latest `iv_daily_history` close strictly before `eff_session_date` (known by 16:15 ET prior to the 18:00 ET Globex open) over uninterrupted IV closes using the strict-less 60-day percentile matching `odteOrbOrders.computeDayFlag` and `tournament.vix1d_high_latest_by_session` (`0` mismatches across all `102` sessions `2026-07-09..2026-11-27`).
- Replay context old vs new (`2026-07-09..2026-11-25`, `9,759` clean simulable fires; `B0`: `1,221` trades, `-$5,153.70` net, `$11,056.75` DD, `-$21,738.83` prop score):
  - **`E1` OLD (`v1`):** `1,203` trades, `-$5,524.70` net, `$11,751.25` DD, `-$23,151.58` prop score; `46` disagreed fires vs `B0` (`11` GLX, `35` RTH) across `13` sessions, `delta = -$371.00`, `CI80 [-$1,143.05, +$347.15]`, `jackknife = -$530.00`, `p_boot = 0.7471`.
  - **`E1` NEW (`v2`):** `1,205` trades, `-$5,920.20` net, `$11,923.75` DD, `-$23,805.83` prop score; `50` disagreed fires vs `B0` (`18` GLX, `32` RTH) across `12` sessions, `delta = -$766.50`, `CI80 [-$1,418.20, -$162.15]`, `jackknife = -$925.50`, `p_boot = 0.9515`. (`vix1d_high` flips on `599 / 2,187` GLX and `230 / 7,572` RTH fires; `env_pct >= 0.60` flips on `428 / 2,187` GLX and `186 / 7,572` RTH fires.)
- Standalone `env_allclear.py` `unified_pool` OOS test (`2026-10-01..2026-11-24`, `E1` at `q_clear=0.60`): old `v1` `1,710` trades, `+$4,920.70` net (`+$622.00` vs `E0`, `CI90 [-$343.60, +$1,592.25]`) -> new `v2` `1,708` trades, `+$4,547.70` net (`+$249.00` vs `E0`, `CI90 [-$651.08, +$1,177.03]`).
- Frozen / already-scored models (`signal_skip_ml` Phase 2 GBM and `engine_b_ml` Engine B-ML) retain legacy `v1` columns unchanged until refitted on `v2` (`docs/MODEL_CHANGELOG.md`, `hr-040`).

## Amendment 6 (2026-11-26, before the first forward session; user go after the J112 Hydrogen review)

- `e1_allclear_q060` REMOVED from the queue (kept under `parked` in tournament_queue.json): on the corrected v2 VIX inputs its replay is -$766.50 vs B0, CI80 [-$1,418, -$162], DD +$867; it is the only slow-clock item, and `_pop_next_queued` prefers clock matches, so leaving it anywhere in the queue would let it jump into the next slow slot. Revisit only after the planned E1 v2 volatility-feature rebuild.
- Queue order now: `tier_select_slow_units` (fast) -> `phase2_signal_skip_gbm` (implemented: false, status BLOCKED_REFIT_V2 until refit on v2 VIX features) -> `bar_duration_large_trade` (clock relabelled slow: 0.24 disagreed fires/day).
- Not a tournament item but recorded here for completeness: the J110 75th-percentile stale-trade exit (T1_q75) is PARKED (user go): J112 reproduced it exactly, but random exit times give 68-82% of its drawdown cut, it reversed in November, H2 and the all-eligible pool were negative, and the close-only-if-losing version failed.

## Amendment 7 (2026-11-26 evening; Claude, after auditing J114)

- `phase2_signal_skip_gbm` re-enabled in the queue (implemented: true) with `params.model = p2_gbm_v2`: a SEPARATE v2 model on the corrected VIX inputs (J111), legacy model and its nightly shadow log untouched. J114: legacy parity exact on skip flags; v2 agrees with legacy on 95.3% of OOS fires; on the B0 book v2 minus v1 = -$172 (CI80 [-$744, +$415]) = noise; VIX inputs carry ~0 GBM importance. Queue: tier_select -> phase2 (v2) -> bar_duration; E1 parked.
- Fact recorded: the forward clock counted 2026-11-26 (Thanksgiving abbreviated session) as the first forward session for slots whose slot_start_date is 2026-11-26 (B0 baseline, B2, B4); B3 and B5 start 2026-11-27, as set in Amendment 4.

## Amendment 8 (2026-11-27, Claude; user go "lets do 5-8")
Queue: appended `low_participation_velocity_fade_skip` (C2, signal_skip model `mechanics_dims`, slow clock), from
docs/MECHANICS_LEADS_TOURNAMENT_PREREG_20261127.md (look 578; replay vs B0 on the corrected simulator +$1,758, CI80
[+$88, +$3,377], jackknife +$1,331, Holm p 0.36; replay is context only). Its per-fire causal buckets are built nightly
(setup_priority_conflicts.py --dims-only -> scratch/fire_sim/mechanics_dims.parquet). Order for the slow clock is now
bar_duration -> C2 -> (fallback) tier_select -> phase2. C1 (RTH fast-bar fade skip) was tested and PARKED (-$141 on B0).
Also 2026-11-26/27: the simulator was corrected (market entries fill at market, commit 508b71df); every replay number in
earlier amendments was computed on the old simulator and is superseded by the nightly rebuild.


## Amendment 6 (2026-12-04 09:40 ET, Claude; user "Ok build it", after asking to feed positive-expectancy candidates into the pool)
- **New slot B6 (fast clock), challenger `daily_lean_skip`** (layer signal_skip, model `daily_lean_against`, `scripts/fire_sim/daily_lean_skip.py`):
  B0 + skip every fire whose fire_sim `direction` is against sign(s_lean) of the latest NQ 4-hour block of row 238's daily-lean model
  (replicated on never-scored 2013-19, row 279, look 837); no lean within 5 h (weekends, gaps) or unknown direction = never skip. Lean
  source: replay = `htf_dir/preds_NQ.parquet` (OOS fold 2026), forward = `htf_dir/forward/NQ_forward_log.parquet` (one model). A day's
  blocks are logged the next night, so a day's B6 result is final one night later (the tournament recomputes all days nightly).
- **slot_start_date 2026-12-07** (the first session after this freeze; 12-04's Globex fires happened before it). Same kill / promote /
  Holm rules as every slot; Holm now runs over five slots. B2-B5 untouched.
- Verified before the first B6 session: a dry run of `build('2026-12-03')` on a COPY of the state reproduced every existing book
  (B0-B5, B1, B_ALLON, B_RAND, B_PROP_EVAL) identically to the published tournament.json; B6 replay 542 trades vs B0 970 (context only);
  a synthetic check of causality (block at the fire time used, later never), the 5 h age limit and the direction mapping passed.
- **Not slotted, recorded in the queue's `parked` list:** Swing10 wide-wall skip (its own forward read, SWING10_REGIME_PREREG A7, is
  counts-only until the 40-day checkpoint; a daily card would expose it early, cv-006); ODTE_ORB expansion-only (blind Sim1 streams
  since 11-25; after their read); grind_up_candidate stays queued unimplemented (10-year history NOT CONFIRMED, row 247).
- Known, pre-existing: `test_tournament.test_4_slots_and_placeholder_queue_and_one_in_one_out` fails on the queue order with or without
  this change (stale expectation; not fixed here).

## Amendment 7 (2026-12-04 11:20 ET, Claude; user "Yes, option one is fine")
- **New slot B7 (slow clock), challenger `swing10_wide_wall_skip`** (layer signal_skip, model `swing10_wide_wall`, `scripts/fire_sim/swing10_skip.py`):
  B0 + skip every 09:30-11:00 ET RTH fade whose frozen Swing10 tag (`swing10_fade_tags`, code_version sw10-v1) says the wall ahead is WIDE;
  untagged fires never skipped. slot_start_date 2026-12-07.
- **BLIND until Swing10's own forward read (SWING10_REGIME_PREREG A7) reaches its 40-day futility checkpoint** (`swing10Tag.days >= 40` in
  `public/forward_shadow_counts.json`; missing / unreadable = blind, fail-closed; `slot_blind_info`). While blind the slot is LEFT OUT of
  books, challengers, the fire tape, Holm, kill and promote; `tournament.json.blindSlots` carries counts only (sessions, trades, disagreed
  fires / sessions), no dollars. It unblinds automatically on the first nightly after day 40; if A7's day-40 futility check says STOP,
  Claude closes the slot with an autopsy and tells the user.
- Verified: blind rule unit check (blind at 14, visible at 40, blind when the counts file is missing); a dry run on a state copy kept every
  book identical to the Amendment 6 dry run, with B7 absent from books / challengers / tape and present in blindSlots with no dollar field.
  Holm runs over the non-blind slots (B2-B6).

## Amendment 9 (2026-12-04 ~16:00 ET, Claude; user "Yea and add it to tournament", for the quiet-market wake-up, register row 284)
- **New slot B8 (slow clock), challenger `quiet_wakeup_ride`** (new layer `candidate_add`, params `allow_types: ["QUIET_WAKEUP_*"]`).
  - B0 plus the QUIET_WAKEUP_LONG / _SHORT SHADOW candidates. `tournament.is_demoted_setup` keeps those out of B0, so B0 still mirrors Sim1;
    this slot lifts the demotion for that one prefix.
  - The candidates come from `server/services/quietWakeupShadow.js`, fed by `scripts/edge_plan/quiet_wakeup_live.py`: the frozen research rule
    of `docs/QUIET_WAKEUP_PREREG_20261204.md`, run live.
  - Ride: market entry at the next bar's open; stop / target at -/+ 0.25 x ADR20 in the burst direction; 120-minute timeout, capped at 16:55 ET.
  - No gating layer changes. Each wake-up unit (QUIET_WAKEUP|DIR|RTH / GLX, mm_family QUIET_WAKEUP) runs under B0's own S2 day switch, off-for-the-day
    and DLL. The S2 switch is the forward-judged on/off "are wake-ups carrying on lately" rule the user asked for (row 284 section 11).
- **Engine:** `build_challenger_book_spec` gains the `candidate_add` branch. It sets `spec['allow_types']` (already read by `simulate_book`), adds
  no gating layer, and refuses an empty list.
  - The same engine support would let the queued `grind_up_candidate` run. That item stays `implemented: false` until the user says so.
- **slot_start_date 2026-12-07**, the first session after the build. There are no QUIET_WAKEUP_ rows before it, so B8 equals B0 on the replay window
  (context only). Same kill / promote / Holm rules as every slot; Holm now runs over B2-B6 + B8 (B7 blind).
- **Research status, stated so the forward judgement is read honestly:**
  - explore LEAD (look 841);
  - CONTRADICTED on the sealed year (look 842);
  - the autopsy (look 843) found the follow-through was a 2020-22 regime feature.

  So B8 is a forward test of "can a causal on/off switch catch the regimes where it works", not of a confirmed edge.
- **Verified before the first B8 session:**
  - A dry run of `build('2026-12-04')` on a COPY of the state, with the Lab context path redirected, reproduced every published book identically
    (B0, B1, B2 prop core, B3, B4, B5, B_ALLON, B_RAND, B_PROP_EVAL).
  - New books: `daily_lean_skip` (B6) and `quiet_wakeup_ride` (B8 = B0 replay: 970 trades, -$5,358.20). B7 stays in blindSlots.
  - `test_engine_hooks.test_candidate_add_quiet_wakeup` passes: B0 keeps the type DEMOTED; the spec takes it while GRIND_UP / VACUUM stay demoted.
  - `test_tournament` 14/14: the stale slot-count / queue-order expectations, failing since Amendments 6-7 and the 11-30 queue item, were brought
    up to date.
