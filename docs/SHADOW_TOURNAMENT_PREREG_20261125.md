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
