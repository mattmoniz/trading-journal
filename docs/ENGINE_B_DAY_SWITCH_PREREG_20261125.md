# Engine B Day-Level Come-and-Go Switch — Offline Replay (Prereg, 2026-11-25)

- **Family:** `engine_b_day_switch_20261125`
- **Kind:** `EXPLORE` (`hr-031` Phase 2a; offline replay only — forward Sim1 is the judge)
- **Plan / Design:** `docs/FLUID_EDGE_PLAN_20261125.md` item 3; `scratch/hydrogen_queue_reports/J81.md` sections 2.1–2.3 and 5.1
- **Script:** `scripts/fire_sim/switch_day_replay.py`
- **Unit Tests:** `scripts/fire_sim/test_switch_day_replay.py`

---

## 1. Data, Window, and Strict Causality

- **Source:** `scratch/fire_sim/fire_sim_outcomes.parquet` loaded via `leaderboard.load_clean_sim_data` (`is_cluster_primary == True`, `pass_real == True`, `create_lag_min <= 5` or null, `valid_geometry == True`, `cv-051` out, `SIMULABLE_MODELS` only, `A30*` + `ODTE_ORB` blind rows masked).
- **Window:** `2026-07-09..2026-11-23` (98 sessions).
- **Halves (`hr-061`):** `H1 <= 2026-10-10`, `H2 >= 2026-10-13`.
- **Uniform P&L yardstick:** `dollars_LIVE` (all clean `ACTIVE + SHADOW` fires treated as 1 MNQ so switching `BENCHED -> ON` never mixes `broker_pnl` with counterfactual P&L).
- **Session boundary:** `18:00 ET` effective session date (`intraday_brakes.effective_session_date`); `session` in `{'RTH', 'GLX'}` (`'RTH'` if `session == 'RTH'` else `'GLX'`).
- **Causality (`t_exit_LIVE < decision_time`):**
  - Day-level decisions for `(unit, eff_session_date)` are made prior to session open (`09:25 ET` for `RTH`, `17:55 ET` for `GLX`).
  - Only prior completed active days `d < eff_session_date` whose fires have `exit_abs < decision_time(eff_session_date, session)` enter the trailing window `D_{u,d} = sum(dollars_LIVE)`.
  - For `L2 + day-switch`, Engine B's recovery check (`BENCHED -> ON`) always reads unfiltered clean `SHADOW` fires (`dollars_LIVE`), never post-`L2`-filtered fires, preventing Engine A + Engine B feedback starvation.

---

## 2. Switching Units (`J81.md` Section 2.1)

Canonical unit is `(switching_family, session)`:
- **`MARKET_MECHANICS`:** `switching_family = mm_family` (from `leaderboard.load_setup_classification()`).
- **`LEVEL` / `STRUCTURE` (and any other):** `switching_family = f"{kind}|{bet_class}"` (e.g., `LEVEL|VALUE_FADE`, `LEVEL|GLOBEX_LEVEL`, `STRUCTURE|CONTINUATION_LEGACY`).
- **Optional Formation Sub-Split Ablation:** Split `LEVEL|VALUE_FADE|RTH` via `classifyLevelFormation()` (`server/config/setupTypes.js:649`) into `LEVEL|VALUE_FADE|SAME_DAY_FORMING|RTH` vs `LEVEL|VALUE_FADE|PRIOR_DAY_OR_DEVELOPING|RTH` (plus `OTHER` if any).

Units with `< 60` clean fires total or `< 20` fires in either `H1` or `H2` are classified as `CAN'T TELL YET`.

---

## 3. Arms (Fixed Before Reading Outcomes; 7 Counted Arms)

- **Baseline:** `ALWAYS_ON` (every clean fire taken at 1 MNQ).
- **Day-Level Hysteresis Grid (6 counted arms):**
  - `DAY_HYS_W5_C5_U5`: `W_down=5, C_min=5, W_up=5`
  - `DAY_HYS_W5_C5_U7`: `W_down=5, C_min=5, W_up=7`
  - `DAY_HYS_W5_C5_U10`: `W_down=5, C_min=5, W_up=10`
  - `DAY_HYS_W7_C5_U5`: `W_down=7, C_min=5, W_up=5`
  - `DAY_HYS_W7_C5_U7`: `W_down=7, C_min=5, W_up=7`
  - `DAY_HYS_W7_C5_U10`: `W_down=7, C_min=5, W_up=10`
  - **Rule:**
    - *Initial state:* `ON`.
    - *Fast Bench (`ON -> BENCHED`):* Trailing `W_down` active days have `>= 15` fires total AND (`sum(D_k) < 0` AND (`losing_day_frac >= 0.70` OR `day_mean_CI80_upper < 0`)), OR `3` consecutive active losing days whose cumulative loss exceeds `trailing_60d_median_loss_day` (computed from prior losing active days, requiring `>= 5` prior losing days; zero static `$` literal, `hr-003`).
    - *Slow Return (`BENCHED -> ON`):* At least `C_min` trading days AND `>= 3` active days since the bench flip, AND trailing `W_up` active days (with `>= 20` clean fires total) satisfy `mean(D_k) > 0` AND `CI80_lower > 0` (normal/t-approx `mean - 1.2816 * std(ddof=1) / sqrt(W_up)`), AND both halves of the recovery window (`first W_up//2` and `last W_up - W_up//2` days) have `sum > 0`.
- **Combo Arm (1 counted arm): `L2_PLUS_DAY_SWITCH`**
  - Applies Engine A (`L2`: `level_loss_limit = 2` per `(eff_session_date, session, level_key)` using `levelLockKey` logic — level/VWAP setups only, `null` for non-level `MARKET_MECHANICS`) on top of each unit's selected day-switch arm (`ON` days run `L2`; `BENCHED` days block all fires; Engine B recovery still reads unfiltered `SHADOW` fires).
- **Placebo (`Random-Day-Bench`, 1,000 draws):**
  - Markov run-length-matched random day-level `ON`/`BENCHED` sequence per unit (matching `on_share` and mean run length over active days). Reports `placebo_pct` = % of 1,000 random draws beaten by `delta = switched - always_on`.

---

## 4. Reporting & Success Rule (Three Buckets)

Per unit: `always_on`, `switched`, `delta`, `halves` (`[H1_delta, H2_delta]`), `placebo_pct`, `on_share`, `day_ac1`.

- **`WORKS` (Candidate for `SIM1_ROTATION`):** `n >= 60`, `h1_n >= 20`, `h2_n >= 20`, AND for at least one fixed day-switch arm: (`delta > 0` OR (`switched >= 0.80 * always_on` with `always_on > 0` and max DD cut `>= 25%`)), AND `H1_delta > 0` AND `H2_delta > 0`, AND `placebo_pct >= 90.0`.
- **`DOESN'T WORK (ENOUGH DATA)`:** `n >= 60`, `h1_n >= 20`, `h2_n >= 20`, but no arm meets `WORKS`.
- **`CAN'T TELL YET`:** `n < 60` OR `h1_n < 20` OR `h2_n < 20`.
