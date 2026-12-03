# Edge Factory: a perpetual, honest loop that finds, rides and retires edges (design, register row 244)

Status: **DESIGN DRAFT 2026-12-02**. It needs a Hydrogen High critique (user, 2026-12-02: "Design it and have hydrogen check it first,
hydrogen high"), then the user's OK. Each family's first screen gets its own frozen prereg before it runs. Nothing here places an order.
Any live change needs hr-031, hr-073 and the user's go.

## 0. What the user asked for (verbatim intent)
- "a model that can cross-reference and search for edges perpetually and build and grow the edges", including "between markets as
  confirmation of one market".
- And: "If we can forecast the direction based on how the setups are shaping up, what's paying, what's not, the other markets, all of it,
  and we just have edge for one month, that is the edge too ... as long as we know when to stop and we do a statistically".
- So the unit of edge is a **RULE that detects a regime, rides it, and stops** (memory feedback_regime_riding_is_edge_20261202). It is not a
  fixed signal that must work forever.

## 1. The one principle: history suggests, new data decides
- A search that keeps mining the same history always "finds" edges, and most are mirages. Tonight's case: the tell / order-flow shorts were
  November's direction, and the LONG side of the same setups lost the same amount.
- So the factory has two halves:
  - a SCREEN on history that only filters, with multiple-testing control;
  - a FORWARD stage on new data that decides.
- Nothing is promoted on history alone.

## 2. The unit: an "arm"
An arm is a causal rule that maps state at a decision time to a stance for the next period:
- for setup families: on / off per strategy_family x direction (the same shape as the live S2 day switch);
- for direction: long-bias / short-bias / neutral for NQ, which turns long or short setups on or off.

Each arm includes its own START and STOP logic (riding a regime and exiting at a change-point). The judged object is the whole
ride-plus-stop rule, as one rule.

Arms run as paper stand-down / allow masks inside the combined B0 engine (unified_account.build / j146, hr-022 / hr-073), next to:
- the incumbent (live B0 with S2);
- an always-on control.
The comparison is always paired against the incumbent, in the same pass (hr-041).

## 3. Hypothesis families (v1). Each family is a small, fixed grid registered BEFORE its screen
**F1 "What's paying" (strategy momentum, the user's idea).**
- State: trailing realized P&L of each strategy_family x direction over the candidate universe. This uses ALL causal candidate fires,
  including those not taken, at LIVE fills.
- Grid: lookback in {5, 10, 20} sessions; signal = sign of the trailing mean, or a t-stat above a rolling quantile (hr-003).
- Stance: ride the unit while positive.
- STOP: a CUSUM change-point on the unit's own P&L, with its threshold from the unit's rolling SD. AMENDED 2026-12-02 (Opus review A0.2): the reference must be ZERO after costs, never the unit's own trailing mean (that never stops a steady loser). Use `scripts/mining/evidence.py` `cusum_vs_zero` for every row 244 stop / kill switch; `f1_cusum.py`'s mean-referenced CUSUM stays only for frozen rows 248 / 251.
- The incumbent S2 is already a version of this. F1 must beat S2, not just "nothing".

**F2 Cross-market direction (confirmation between markets).**
- State, all causal, prior bars only (cv-118): ES vs NQ relative strength, ZN (bonds) move, VIX / VIX9D / VX term structure, the
  stock-vs-bond 20-day gap, the realized-vs-implied volatility gap, and RTY / DX when the user supplies the data.
- Target: NQ's next-session (or next-4-hour) direction. Arms turn long or short setups on.
- History: 10 years of bars exist, so this family gets a real historical screen.
- Prior evidence to respect: row 238's lean (NQ described, ES not shown), and v2 / v3 skill without profit.

**F3 Today's setup tape ("how the setups are shaping up").**
- State: intraday counts and early outcomes of long vs short candidate fires so far today (e.g. "shorts paying, longs stopped out").
- Target: the rest-of-day direction.
- History: the fire universe only exists from 2026-07-08, so the screen is thin. This family is judged forward.

**F4 Combination (later).** Only arms that each survived forward can be combined (a confirmation AND rule, or a meta-model). Never
combined on history.

## 4. Pipeline
**S0 Registry.** Every family and grid is registered at its start (co-023: prereg, ledger look, register row). The grid size counts as the
number of tests.

**S1 Historical screen** (a filter, never a promotion):
- walk-forward and causal; LIVE-band costs;
- both sessions (hr-002); the hr-061 boundary is reported;
- inference calibrated on synthetic nulls first (row 241's lesson: a failed bootstrap calibration means a jackknife or block method
  chosen BEFORE any real read);
- Benjamini-Hochberg q = 0.10 across the family's grid;
- a survivor must also have the same sign in both halves and beat a placebo (time-shifted or sign-randomized state);
- the MDE is stated before the look.

**S2 Forward paper arms.**
- Survivors (and, for F1 / F3, the pre-registered grid itself, since history is too thin) enter as paper arms, scored nightly.
- **Statistic:** the paired daily P&L difference vs the incumbent.
- **Reads:** group-sequential (Lan-DeMets O'Brien-Fleming, one-sided 0.05). There is no efficacy read before 60 sessions; reads at 60 and
  120 (and 250 if pre-registered).
- **Harm stop:** a pre-registered alpha-spent harm boundary.
- Between reads: counts only on the card (cv-006).
- At most 8 live forward arms at a time (co-024).

**S3 Promotion.** A PASS leads to a Sim1 proposal through hr-031 (critique, analysis, review) and hr-073 (the combined B0 replay with every
live gate), with the user's go. Never automatic.

**S4 Pruning and refill.**
- Arms that fail their read, or hit the harm stop, are retired with a co-025 autopsy.
- Their slots refill from the queue on the quarterly cadence (co-024).
- A retired idea is revived only by the user.

## 5. What makes it "perpetual"
- A nightly job scores the forward arms and updates the card.
- A quarterly job opens the next family screen (new data since the last screen plus new families) and refills slots.
- Every arm's ride / stop decisions are logged append-only (hr-068), so a "one-month edge" can be audited after the fact: when it
  turned on, how much it made, and when the CUSUM stopped it.

## 6. Honest expectations
- Intraday futures edges are small and costs are similar in size (v2 / v3: real skill, about 0 net).
- The factory's value is DISCIPLINE plus COMPOUNDING: it finds regime-riding rules that survive new data, slowly (60-120 sessions per
  verdict), and it stops us chasing mirages.
- The first family most likely to matter is F1 / F2 steering the existing on / off switch by direction. Tonight's evidence: the book's
  results swing with market direction.

## 7. Build plan (after the critique and the user's OK)
1. The arm framework inside the card engine: allow / stand-down masks per arm, a paired scorer, a group-sequential reader, a CUSUM stop
   helper, the card.
2. The F2 historical screen (prereg first). It has the most data.
3. F1 / F3 grids registered straight to forward.
4. The nightly + quarterly jobs.

## 8. Ten-year retro test FIRST (added 2026-12-02 08:10 EST, user: "test the edge factory on the 10-year data and see how it forecasted ... if there is a proven effect, we can ride it right into the current live market")
- **Rule:** no family gets forward slots until it has passed a 10-year walk-forward retro test. A family that fails the retro test parks (no
  3-6 months spent on it).
- **F2, cross-market direction:** 2016-10..2026-11 bars (stitched NQ / ES / ZN 1-minute, VIX / VX daily, COT).
  - Screen on 2016-2022 (walk-forward, causal, BH q 0.10 over the grid, placebo).
  - Then ONE confirmation read on 2023-2026 (a pseudo-forward, pre-registered, one look).
  - Honest note: NQ / ES direction paths were read before (v1-v3, row 238 looks 709 / 712 / 733 / 734), so this is weaker than true forward
    data. That is why it is counted in the ledger and why forward confirmation follows.
- **F1 "what's paying" and F3 "today's setup tape":** a SIMULATED setup universe over 10 years from scripts/backtest_unified.js (about 10
  families of the user's setups rebuilt from bars, hr-022; cv-068: simulated != live, so this tests the MECHANISM).
  - F1 asks whether trailing family x direction P&L predicts the next period. It tests BOTH ride (momentum) and fade (reversal) variants,
    because the step-down evidence (8 trades, +$1,327 cut) hints that turning off losers may cut right before recovery.
  - Same split (screen 2016-2022, one confirmation read 2023-2026).
- **If a rule passes both:**
  - its state today is computed from history (no warm-up), and it starts immediately as a paper arm;
  - the forward stage is a CONFIRMATION with lighter, pre-registered boundaries;
  - promotion to Sim1 still needs hr-031 / hr-073 and the user's go.

## 9. Hydrogen High J177 critique amendments (appended 2026-12-02 08:11 EST; BINDING, supersede sections 1-7 where they conflict; section 8, the 10-year retro test, stands: J177 confirms a simulated setup universe tests the MECHANISM and that retro screens on already-read NQ/ES/ZN/VIX inputs are LEAD-only, with a retro FAIL parking the idea. NOT adopted: E's P(pass $2k) co-reporting (row 243 parked by the user). The heading below was numbered 8 in the J177 report)

A. **Single forward budget & tournament unification (`co-024`, `hr-073`).**
- The Edge Factory does NOT run a separate 8-arm forward scoreboard alongside `tournament.py`. All active forward challenger arms (existing `tournament.py` slots + Edge Factory arms) share ONE combined cap of at most 8 concurrent live forward slots and ONE family-wise Holm step-down at `alpha = 0.10` per scheduled read.
- All arms share a single `build_context()` pass per nightly run.
- `run_live_like_book` / `simulate_book` must explicitly distinguish:
  1. `stand_down_mask`: additive veto on B0-taken non-exempt fires;
  2. `day_gate` override: replaces B0's S2 `day_mask` (mandatory for any F1 arm competing against S2);
  3. `allow_types` (`candidate_add`): lifts `DEMOTED` / `SHADOW` suppression for explicitly named candidate types.
- `AMT_TELL_*` remains `EXEMPT_FROZEN` (`J94`) unless an arm explicitly declares `override_tell_exempt = True` in its prereg and is evaluated with and without tell-cascade attribution (`is_cascade_disagreement`).

B. **F1 granularity, `hr-003` CUSUM calibration, and explicit restart rule.**
- F1 arms operate on pooled macro-units (`style_group x direction x session`, 8 units) and pure direction (`direction x session`, 4 units) rather than thin `strategy_family` shards (`hr-072`), and must pass an outcome-blind `--dry` check plus a `trades_V1_explore.csv` whipsaw check against J95 `S5` before taking a forward slot.
- Every F1 CUSUM stop is defined on day-session or mean-shifted standardized returns `z_t = (pnl_t - mu_ref_t) / sigma_t` using a trailing 60-active-session reference (`mu_ref_t`, `sigma_t`), with zero hardcoded thresholds (`hr-003`): the stop boundary `h_stop(u, t)` is derived causally per unit as the rolling 60-session stationary-bootstrap quantile yielding a pre-registered null false-stop rate `alpha_stop` over `W` sessions.
- Every F1 arm must specify an explicit **restart rule** (symmetric `c_pos >= h_start` on shadow P&L, or `c_min` cooldown + trailing positive shadow window matching S2) before registration.

C. **F2 target, session separation, and non-double-counting.**
- F2 screens `RTH` and `GLX` separately (`hr-002`, `hr-039`) at session (`09:25` / `17:55` ET decision times) and 240-min block horizons, targeting directional expansion / fade run-over asymmetry (e.g., asymmetric tail/excursion outcomes) rather than raw next-day mean drift (`row 238`).
- F2 directional bias (`BULL` / `BEAR` / `NEUTRAL`) maps to style-specific vetoes (e.g. `FADE_SHORT` stand-down on `BULL` expansion bias) rather than blanket all-long/all-short switching, and remains veto-only in v1 (`CANDIDATE_QUEUE_PROTOCOL_20261108.md` rule 6).
- Because NQ/ES/ZN/VIX/VX features on 2016-2026 are already read (`v2`, `v3`, `row 238`), any S1 screen on those existing inputs is `LEAD`/filter-only and must report incremental value conditional on `s_lean` (`row 238`), `vix1d_high` (`B5`), and `va_ib` (`L1`) (`hr-041`). True historical freshness in S1 requires newly supplied exogenous data (e.g. RTY/DX).

D. **F3 causal tape rules.**
- F3 (`today's setup tape`) may read ONLY candidate fires (`ACTIVE + SHADOW`, `is_cluster_primary = True`) whose realized resolution timestamp strictly satisfies `exit_abs < fired_ts_i` (`hr-020`), with a pre-registered minimum resolved-fire floor per session (`m_min >= 2`) before overriding neutral state.

E. **Calibrated forward inference, reads, harm stop, and promotion gates.**
- **Estimator:** Paired daily diff `d_t = P&L_arm(t) - P&L_B0(t)` (over CME session dates `eff_session_date`) is tested using delete-a-block jackknife `t_{G-1}` inference (`JK_G = min(20, n_days // 5)`, `setup_size_forecast.py`), calibrated prior to launch on synthetic `AR(1) + Student-t(4) + sparse-zero` nulls (`<= 5%` two-sided rejection across all grid cells, `cv-120`).
- **Sequential efficacy boundaries:** Standard `N_max = 120` sessions with reads at `60` (`t_1 = 0.50`) and `120` (`t_2 = 1.00`), requiring `n_disagreed_sessions >= 10` at Read 1 and `>= 20` at Read 2 (or pre-registered `N_max = 250` for slow arms). At each read, LD-OBF p-values across all concurrent active arms are Holm-adjusted at family-wise `alpha = 0.10`.
- **Harm & futility stop:** Evaluated ONLY at fixed milestones `30` and `60` sessions (never continuous nightly peeking) once `n_disagreed_sessions >= 10`: retire early as `HARMFUL / FUTILE` if one-sided `p(mean(d) < 0) < 0.01` OR `dd_arm - dd_B0 > $1,000` (or conditional power `< 10%`).
- **Promotion (`S3`) additional guards:** Beyond clearing the Holm-corrected LD-OBF boundary, a PASS requires: `jackknife_delta > 0` (removing the best single day stays positive), `passes_both_directions` (`beta_split.py`: positive delta on both NQ up days and NQ down days, `MODEL_CHANGELOG.md` 2026-11-29), `dd_arm <= dd_B0`, and reporting of `P(pass $2k eval)` via `pass_race.race_intraday` (synchronous open-P&L MTM, `row 243`).

F. **Anti-peeking in quarterly S1 & incumbent stability.**
- The quarterly S1 job may ONLY run BH (`q = 0.10`) on (i) strictly new incremental sessions since the prior S1 screen or (ii) genuinely new feature families never previously screened on the 10-year archive (`cv-006`). It never re-mines overlapping 2016-2026 history.
- If live Sim1 (`B0`) adds/removes a `SIM1_STEPDOWN` or gate mid-cohort (`hr-063`), ongoing arms are scored against both the cohort-start frozen B0 spec and current live B0.
- Between scheduled reads, only counts and **causal input-state telemetry** (F1 macro-unit states, F2 regime dials, F3 resolved-tape counts) are displayed on the `Models` tab (`cv-110`); forward arm P&L stays hidden until the read (`cv-006`).

## 10. The user's direction (appended 2026-12-02 08:12 EST; BINDING; supersedes sections 4 S2 / S3 and 9 E where they conflict)
The user, 2026-12-02: "consider what I just told you". That refers to three earlier statements: use "all of it" (what's paying, how the
setups are shaping up, the other markets); a one-month edge counts "as long as we know when to stop"; and "I don't want to invest 60 to 120
days if there's no proven effect ... if there is ... ride it right into the current live market from its history".
- **A. Combined arms from day one.**
  - Cohort 1 includes pre-registered combined rules: F1 macro-unit ON AND F2 non-adverse AND F3 tape agreeing; and F2 as a direction
    switch for F1.
  - They sit beside each family alone, all in one Holm family.
- **B. Episode-level judging on 10 years (section 8 retro test).** Besides the mean daily difference, each rule reports, over all regime
  episodes in 2016-2026:
  - episodes ridden;
  - hit rate of entries;
  - median lag at entry and at exit vs the episode's true start / end (defined after the fact, labelled non-causal, for the description only);
  - P&L per episode;
  - the share of episodes it stopped before giving back more than half its gain.
  - PASS still needs the calibrated test on the screen / confirmation split. The episode table explains HOW it earns.
- **C. Proven on history, then ride into now.**
  - A rule that PASSES the retro test (screen + the one 2023-2026 confirmation read) starts as a paper arm at its history-computed state.
  - After a MECHANICS check of 20-30 sessions (live trades and decisions match the replay engine; parity by the J174-style nightly check;
    no significance test), it goes to a Sim1 proposal through hr-031 / hr-073 with the user's go.
  - Sim1 is paper money (memory: move fast on Sim1, keep the guards).
  - Once live, a CUSUM kill switch on its own live P&L (threshold from its historical episode distribution, hr-003) stands it down
    automatically. The forward record keeps accruing as confirmation and never as a gate.
  - A rule that FAILS the retro test parks: no forward slot.
- **D. Honesty stays.**
  - The retro data was partly read before (section 9 C), so a retro PASS is labelled "historically proven on read data", not "confirmed".
  - The user accepts that risk explicitly, in exchange for speed on paper money.
  - The live kill switch is the protection.
