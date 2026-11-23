# Model spec v3: Globex regime model, trade-management model, risk / size model (2026-11-22)

Status: SPEC, not a pre-registration. Nothing here changes live trading. Each counted test below gets its own frozen prereg + ledger look (hr-023) BEFORE any outcome is joined. Live order changes need the user's go at each step.

Origin: the user's "v2 spec" (Models 1A FFD, 1B HMM, 2A VaR / fractional Kelly) was never saved in the repo; only Gemini's review of it (user message 2026-11-18 20:25 ET) and the implied-volatility add-on (2026-11-18 20:52 ET) were pasted. v3 rebuilds v2 from those references, applies Gemini's three tweaks, adds the IV add-on, adds risk management that scales size as the account grows (user 2026-11-22), and corrects what the 2026-11-19 VX suite audit found (section 7). User priority (2026-11-18): (1) Globex model, (2) trade-management model; market-mechanics setups first, levels as context (memory project_market_mechanics_first_levels_as_context_20261118).

> **Plain names (2026-11-23, user request):** Model G = **Overnight: Quiet or Wild?**, Model T = **Exit & Stop Tests**, Model R = **Position Size & Halts**. Full glossary: docs/MODEL_NAMES_GLOSSARY.md. The shorthand below is kept as the identifier.

## 0. Names

| v3 name | Gemini / v2 name | What it decides |
|---|---|---|
| Model G (Globex regime) | 1A FFD features + 1B HMM gate ("Model 2 HMM regime" in the IV note) | Which overnight / opening regime we are in; skip-only conviction for market-mechanics fires |
| Model T (trade management) | the "runner / add" parts of v2 | Stop placement and movement, target vs let-run, adds to winners |
| Model R (risk and size) | 2A VaR / fractional Kelly ("Model 1 VaR floor" in the IV note) | Contracts per trade (0 = VAR_VETO), step-up / step-down as the account grows |

## 1. Ground rules (all models)

- No lookahead: minute bars are stamped at their START, so at signal time t use only bars with ts <= floor(t) - 1 min (cv-118). Daily values (CBOE closes, settlements) are usable only from the next session.
- No static thresholds (hr-003): every cutoff is a rolling percentile or sigma of its own causal history. External rules (the evaluation's $2,000 trailing floor, $3,000 target, broker contract caps) are inputs, not thresholds.
- Sealed window 2025-05-17..2026-06-14 is never read. Data from 2026-10-11/12 onward is reported separately (hr-061 confound).
- Blind forward tests stay blind: the 12 SIM_FORWARD_TEST streams after their addedDate, the H60 watch log P&L, U1. Every script that joins outcomes must drop those rows explicitly (see section 7, item 1).
- Every comparison uses the same simulator for both arms: scripts/msm/fire_sim.py tick first-passage, REALISTIC (15 s, 1 tick) and STRESS (90 s, 3 ticks) bands (hr-041). Two arms with different entries need an entry-price-only control (hr-042); an asymmetric stop / target with a long timer needs a randomised-direction placebo (cv-029).
- Refinements found on past fires are hypotheses: each becomes a frozen named variant judged only on new fires (report-card protocol, 2026-11-18).
- Retire only per co-025 (2 pre-registered nulls, each MDE <= 0.015 ADR20); otherwise park with a next step.

## 2. What already exists (reuse, do not rebuild; hr-022, cv-077)

| Input | Where | State |
|---|---|---|
| Realised-vol forecast (EWMA sigma of 1-min returns, forecast_range_pts) | scripts/msm (Head 1), live in the sidecar 09:31-15:00 ET | PASSED step 1 (look 391); RTH only |
| Every-fire tick simulation, 262 setup types, kinds MARKET_MECHANICS / LEVEL / STRUCTURE | scripts/fire_sim/*, table fire_sim_outcomes, setupKind() in server/config/setupTypes.js | nightly |
| Level context per fire (nearest level, distance in expected-range units, confluence, prior level-fade agreement) | scripts/fire_sim/level_context.py | built (job 41) |
| 15-min-delayed VX1 / VX2 futures (CFE) .scid, causal rolling P33 / P67 | /mnt/c/SierraChart-DTC/Data/VX*_FUT_CFE.scid; cache scratch/vx_1m_2026_forward.json; reader class in scripts/backtest_vx_setups_forward_20261119.mjs | T5 (VX1 -> next-30-min NQ range beyond ATR15) PASSED Holm on 2026 data; no live service yet |
| Order-book .depth 1-min features (82 RTH sessions) | scratch/depth_1m_rth_2026.json | exploratory only |
| ES 1-min bars | price_bars_es (nightly), ESZ26.scid live | nightly only |

## 3. Model G: Globex regime model (Stage 2G), priority 1

Goal: tell which overnight regime the market is in, so market-mechanics Globex fires can be skipped when the regime is against them (skip-only; never size up from Model G alone).

3.1 Features (session-aware; features2 is RTH-shaped, so build features_2g.py):
- Session clock dec_sec from the 18:00 ET open (cv-119). Segments: early Globex 18:00-20:00, Asia 20:00-02:00, London 02:00-08:00, pre-RTH 08:00-09:30.
- Overnight range so far / ADR20; overnight VWAP distance; position inside the prior RTH value area; distance to ONH / ONL, PDH / PDL in expected-range units (from level_context).
- Realised vol: EWMA sigma of 1-min returns (Head 1 code, run overnight too) plus a GARCH(1,1) sigma, refit on an expanding window.
- Delayed VX1 level and VX2 - VX1 spread (rolling percentiles), as in T5.
- Model 1A, fractional differentiation (FFD): log close, fixed-width window. Gemini tweak 2 applied: the weight vector w_k is computed and applied ONLY within one contract segment. At a roll boundary the FFD series is hard-reset and stays NaN until the window has refilled from the new contract (no unadjusted prices from the old contract across the roll; use scripts/lib/data/nq_roll_stitches.json for the boundaries). d is picked by ADF on the training fold only.
- IV features (section 6) once ingested: iv_term_ratio, vrp_z, prior-close VXN.

3.2 Regime gate, Model 1B (Gaussian HMM, 3 states: compress / trend / shock):
- Gemini tweak 1 applied: hmmlearn GaussianHMM with init_params='kmeans' (the default random init is replaced by a fitted k-means initialisation of the means), a fixed random_state, and n_iter / tol pinned; after each fit, states are relabelled by sorting on the emission mean of the volatility feature, so state 0 is always the quietest. A determinism test fits twice on the same data and asserts identical labels.
- Causal decoding only: the state at time t is the forward-filter posterior predict_proba(X[:t+1])[-1] (or an incremental forward pass). Never predict() / Viterbi, which uses the whole sequence (lookahead).
- Refit monthly on an expanding window plus a drift-triggered refit (the Head 1 learning policy); the state mapping must stay stable across refits (check by the share of days whose state flips under the refit alone; print it).

3.3 First counted test (G1, prereg before outcomes): on Globex MARKET_MECHANICS fires since 2026-06-15 (sealed excluded, blind excluded), does a skip rule "skip when the HMM posterior for the state that is worst on the TRAINING fold is >= its rolling P67" improve simulated REALISTIC $/trade on walk-forward folds, day-block bootstrap, Holm over the families tested, placebo = the same skip rate at random times. MDE printed first. RTH is a separate later test (hr-002 asks both; hr-039 says assume RTH findings reverse in Globex).

## 4. Model T: trade-management model, priority 2

Scope (user 2026-11-18): stops, targets including let-run, size > 1 MNQ on high conviction, adds on longer moves. The user's go reopens exit work as a MODEL test only (no ad hoc profit-lock or trail tweaks; feedback_poc_join_stop_doing_20261020).

4.1 Baseline arm = each setup's designed exit as simulated by fire_sim (stop / target / expiry, or the designed timer). Every candidate is a frozen variant against that baseline on the same tick paths.

4.2 Candidates (each its own variant):
- T-stop: stop distance scaled by sigma_eff (section 5.2) instead of the structural stop, with the target scaled by the same ratio (keeps the R geometry; cv-002).
- T-run: cancel the fixed target and switch to runner mode only when an expansion signal is present at the target touch (Head 1 forecast range expanding, delayed VX1 rising, or IV rising with price once IV is live); runner exit = structural opposite level or the designed timer.
- T-add (pyramiding), gated as v2 / Gemini praised: an add is allowed only on a SECOND, independent VACUUM_EXP ignition in the trade's direction AND a structurally defended node L_def (from the minor / major defended-level detectors) between price and the add's stop. The base stop is NOT moved to breakeven when adding: the trailing floor ratchets on the best end-of-day balance and intraday dips count, and the 2026-11-19 simulation found a naive +1.5 ATR add with a breakeven move collapsed RTH Stress liquidity-pull P&L from +$6,376 to +$510. The add's stop sits beyond L_def; combined open risk must fit Model R's budget, otherwise no add (logged ADD_VETO).
- Already tested and NOT SHOWN on 2026-11-19 (park, do not rebuild these exact forms): VX1-scaled generic targets / stops, 1-minute partial profit-locks, +10-minute exits, the blind bar-6 scratch.

4.3 Simulation needs: fire_sim must support (a) target cancel + runner exit, (b) a second leg entered mid-trade with its own stop, (c) the combined position's intraday adverse excursion against the trailing floor. Tick paths only (summary MAE / MFE loses order).

4.4 Judgement: the primary metric is the payoff distribution and P(pass) of the evaluation rules (feedback_asymmetric_payoff_not_winrate), not win rate; drawdown counts as much as P&L. Forward fires only for any promotion.

## 5. Model R: risk and size (account-growth scaling)

User 2026-11-22: "I want it to have a risk management once the account gets big enough and apply appropriate size." Today the user has no evaluation account; Sim1 has no loss rules (reference_prop_account_rules_20261102). So Model R runs in SHADOW on every fire against a synthetic copy of the evaluation rules, and Sim1 stays at 1 MNQ until a step-up passes the ladder in 5.4.

5.1 Cushion. cushion_t = equity_t - floor_t, where floor = best end-of-day balance - $2,000, fixed intraday, any intraday dip below it (open P&L included) is a breach, and the floor stops trailing at +$3,000 (stays at +$1,000). Per profile: synthetic evaluation (shadow), Sim1 (no floor: report only), later the real account with its own rules (asked of the user, cv-108).

5.2 Per-contract holding-period risk, VaR_hold. The Q95 of the adverse excursion over the trade's whole holding period for that setup family, from fire_sim tick paths on the training fold, scaled by sigma_eff / sigma_ref, plus the Q95 empirical slippage tail in ticks, in dollars per contract ($2 / point, hr-005 constants from server/config/instruments.js). Not a 1-step GARCH sigma: NQ's tails rip through a 1-bar variance at the open.
- sigma_eff = max(sigma_realised, sigma_IV_floor) when iv_term_ratio >= its rolling P75 (IV add-on), else sigma_realised. sigma_realised = the Head 1 EWMA sigma (RTH) or the Model G GARCH sigma (Globex).

5.3 Contracts. K_shadow = floor( f_kelly x cushion_t / VaR_hold ), capped by K_cap (the account's own contract cap and the ladder level).
- f_kelly = a fraction of the Kelly bet from the leaderboard's SHRUNK posterior EV and variance for that family (empirical-Bayes posterior, not the raw mean), times a fixed fraction (start 0.25 Kelly), and never more than a share of the cushion per trade. The share is itself a parameter to calibrate on the training fold; the 2026-11-19 in-window simulation suggested 10-15 % of the remaining cushion with 0 breaches at $4,500 drawdown, which is a starting point, not a result (in-window, not out of sample).
- Gemini tweak 3 applied, VAR_VETO: if K_shadow < 1 (including cushion <= 0, VaR_hold missing or <= 0, or a non-positive posterior EV), the result is K = 0 and a VAR_VETO row is logged with the reason. Never default to 1 contract, never divide by zero (guard VaR_hold <= 0 before dividing).
- Adds (Model T) use the same budget: open risk of all legs <= f x cushion.

5.4 Account-growth ladder (nothing promotes itself; mirrors the promotion ladder):
- Level 1 = 1 MNQ (today). A step up (to the next K_cap) needs: K_shadow >= the next level on at least a calibrated share of forward fires, the shadow P(pass) / breach simulation on FORWARD fires at the higher size beating 1 MNQ, and the user's explicit go.
- Step DOWN is automatic and needs no go: when the cushion falls below a calibrated share of its starting value, K_cap drops one level; at VAR_VETO the account trades nothing until the cushion recovers (a halt is always allowed, feedback_halt_vs_arm_asymmetric_permission).
- Contract cap enforcement stays in orderSweep.js (1 MNQ live cap); raising it is a code change with the user's go, never a config flip by a model.

5.5 First counted test (R1): on forward fires, shadow-sized vs fixed 1 MNQ, synthetic evaluation rules, P(pass) and breach count with day-block bootstrap; MDE printed first.

## 6. Implied-volatility add-on (Gemini 2026-11-18)

- Tier 1 (free, build now): scripts/ingest_cboe_iv.py fetches the CBOE daily history CSVs for VXN, VIX1D, VIX9D, VIX, VVIX (https://cdn.cboe.com/api/global/us_indices/daily_prices/<SYM>_History.csv), nightly, into iv_daily_history (trade_date, symbol, open, high, low, close). The table needs a migration written per docs/DB_MIGRATION_PROTOCOL.md and run by Claude after review; schema.sql regenerated; ARCHITECTURE.md row.
- Causality: a daily CLOSE is usable only from the next session. The CBOE daily OPEN is not known at 09:30:00 (it is set by the first index calculation after the open); use it only from 09:35 ET (after the cv-057 dead zone) and only if a scheduled check confirms it is published by then; otherwise use the prior close. Globex uses the prior close only.
- Notes before using the add-on's features: VIX1D and VIX are S&P 500 options, not Nasdaq (VXN is the Nasdaq-100 index); VIX1D starts 2023-04. The 15-min-delayed VX futures we already stream (T5 passed) are the tested intraday volatility input; the CBOE indices add the term ratio (VIX1D / VIX) and VRP.
- Features: iv_expected_move_pts = NQ price x (VXN / 100) / sqrt(252); iv_term_ratio = VIX1D / VIX; vrp_z = rolling 60-session z-score of (VXN - annualised realised sigma).
- Counted test T-IV1 (prereg first): does iv_term_ratio >= rolling P75 predict a larger next-session range beyond Head 1 sigma AND delayed VX1 (incremental, not stand-alone)? Only if it passes does the sigma_IV_floor in 5.2 switch on.
- Tier 2 (Sierra CBOE streaming indices, about $3.25 / month, 1-min intraday VXN / VIX1D): the user's decision (cost and subscription). Tier 3 (Databento NQ options): not now.

## 7. Corrections from the 2026-11-19 VX suite audit (Claude, 2026-11-22)

1. Blind breach: scripts/backtest_vx_setups_forward_20261119.mjs (and the combined-assembly, extended-validation, entry-bridge, 262-scan and walk-forward scripts, which use the same SIM_FORWARD_TEST set) included the 12 Sim1 forward-test streams' rows AFTER their addedDate: 79 resolved cluster-primary rows across 9 streams (counted 2026-11-22, no P&L read). The per-type figures in reports/claude_vx_regime_model_handoff_2026-11-19.md therefore include blind forward rows. The A30 read rule (read at 60 resolved rows) is unchanged and nobody acts on the peeked figures; noted in OPEN_THREADS.
2. The headline walk-forward ("pooled VX + .depth routing beats every arm and even the hindsight oracle on H2, +$6,459, 0 breaches") is NOT out of sample for the pooled arm: its family -> regime routing (which families trade in Stress vs Contango) and its depth filters were chosen from scans over 2026-06-29..11-18, which contain H2 (2026-09-09..11-18), while the individual arms were frozen on H1. It is an in-sample result compared with out-of-sample ones (hr-041). Usable as a hypothesis for a forward variant only.
3. The $4,500-drawdown 1-10 MNQ sizing results are in-window references (the report says so); not evidence for Model R.
4. Usable as inputs: T5 (delayed VX1 predicts the next 30-min NQ range beyond ATR15, Holm pass on 2026 data) and the causal VX reader (15-min delay, rolling quantiles).

## 8. Build order and Hydrogen High jobs

1. J1 (Hydrogen High, design critique only, now): critique this spec (hr-031 phase 1). Output scratch/model_v3/critique_J1.md.
2. J2 (Hydrogen High, build, outcome-blind, now): the IV Tier 1 ingester (6), the migration file (written, not run), a causal feature function with unit tests (prefix invariance, next-session-only closes). Claude audits and runs the migration.
3. J3 (Hydrogen High, build, outcome-blind, after J1): features_2g.py with FFD (roll reset) and GARCH + the HMM gate with the determinism test; no outcomes.
4. Claude: G1 prereg; then the fire_sim extensions (4.3) and the Model R shadow logger (VAR_VETO rows) as builds; then the T and R1 preregs.
5. Prospective VX tagging service (server/services/vxTermStructure.js, the handoff's item 1): outcome-blind tagging of every new fire with the delayed VX state; scheduled after J3 so Model G can read it live.

## 9. Amendment A1 (2026-11-22, after Hydrogen High critique J1, scratch/model_v3/critique_J1.md; Claude audited each point)

Accepted (verified by Claude):
- A1.1 Model R units: leaderboard.py `post_se` is the SE of the MEAN (from day_se, leaderboard.py:228-238), not per-trade variance, so Kelly cannot use it. Add a fold-scoped per-trade SD (`trade_sd`) to the leaderboard output. f_risk = clip(0.25 x shrunk_mean x VaR_hold / trade_var, 0, c_max), dimensionless; K_shadow = floor(f_risk x cushion / VaR_hold).
- A1.2 Portfolio budget: orderSweep.js allows stacking up to 10 positions (checkEntryGates, multi-position build 2026-10-13), so the budget is portfolio-wide: sum(open VaR of all legs) + K x VaR_hold <= c_max x cushion. Plus an intraday equity kill: flatten everything when equity <= floor + a buffer (buffer calibrated from the Q95 one-minute adverse move, not a literal).
- A1.3 VAR_VETO is absorbing under a trailing floor (the floor never drops, so K = 0 can never recover the cushion). Resolution: VAR_VETO with cushion < the 1-contract VaR_hold = EVALUATION HALT (logged, user decides: stop or reset). A separate shadow variant "survival mode" (1 MNQ, highest-tier setups only, hard stop <= cushion / 2) is tested, never assumed.
- A1.4 Fold scoping: VaR_hold = Q95(mae_pts / sigma at fire) x sigma_eff (unit-normalised; this defines sigma_ref) + Q95 exit slippage + the $2 round-trip commission per contract (hr-005), fitted on training fires < test start; leaderboard posteriors recomputed per fold (the nightly leaderboard is full-sample and may never feed a backtest fold). FFD d and any standardisation fitted inside the fold.
- A1.5 HMM: implement an explicit O(T) forward filter (alpha_t = normalise((alpha_{t-1} A) * emit(x_t))) with the unit test filter(X[:t+1])[-1] == filter(X)[t]; NaN segments (FFD warm-up after a roll) masked, never imputed from the future. GARCH fitted on data before the session only. (Note: a sliced predict_proba(X[:t+1])[-1] is causal but O(T^2); the filter replaces it.)
- A1.6 Roll handling: hard-reset FFD on any contract change from store.day_meta(d)['code'] (scripts/msm/store.py), and on any gap > 1 trading day or a bad_dates entry. (nq_roll_stitches.json IS rebuilt nightly by nightly.sh:50, so J1's "static file" point is overstated; day_meta is still preferred for live use.)
- A1.7 IV v1 uses the prior-session CLOSE everywhere, RTH included; IV joins use the fired_at ET calendar / session mapping, never active_setups.trade_date (J1 found 46 evening rows with trade_date = calendar date vs 1,188 with the next date). VIX1D / VIX are S&P: Globex use needs its own validation (hr-039).
- A1.8 G1 is UNDERPOWERED now: 352 Globex MARKET_MECHANICS cluster-primary rows since 2026-06-15 on 67 days (Claude's count, no outcomes), 234 (66 %) of them POC_ROTATION_JOIN, which fire_sim models as APPROXIMATE (parity corr 0.46); J1 counts 101 non-approximate fires across 5 families with 3 of them absent before 2026-10-12 (hr-061). So: G0 first (hr-057, hr-053): validate FFD + GARCH + the 3-state HMM (determinism, refit stability, separation of the NEXT-HOUR Globex range / realised vol) on raw explore bars 2023-03..2025-05-16, an EXPLORE look logged first. G1 is deferred until forward non-approximate N clears its MDE; POC_ROTATION_JOIN is reported separately.
- A1.9 Placebo: day-block regime-label permutation within (session segment, family) (cv-007) plus a plain EWMA / GARCH >= rolling P67 baseline (hr-053), instead of "random times".
- A1.10 Model T: T-run gets a separate floor-preserving stop-snap arm (cv-035). fire_sim work is split: Stage A = runner / target-cancel + a timestamped mark-to-market path per fire (needed by the Model R portfolio pass); Stage B = multi-leg adds + commission per contract + the VACUUM_EXP / L_def event streams exported from the JS detectors (hr-022, no Python re-implementation).

Build order (replaces section 8 items 3-5):
1. J2 (running): IV Tier 1 ingester, data only.
2. J3 (Hydrogen High, next): features_2g.py (FFD with A1.6, GARCH), the forward-filter HMM (A1.5) with the determinism and prefix tests, and G0 on explore bars (A1.8).
3. J4 (Hydrogen High, after J3, server edit + restart with the user's heads-up): server/services/vxTermStructure.js, outcome-blind tagging of every new fire with the delayed VX state (moved up per J1, so forward N accrues).
4. Claude / Hydrogen High: leaderboard trade_sd + fold scoping (A1.1, A1.4), fire_sim Stage A, then the Model R shadow logger (portfolio budget, kill, EVALUATION HALT), then fire_sim Stage B. Preregs before each counted test.

## 10. Amendment A2 (2026-11-22, G0 result, look 447, claim msm_g0_globex_hmm_explore_20261122; Hydrogen J3, audited by Claude)

- G0 on raw explore Globex bars (2023-03-07..2025-05-16): the 5-feature 3-state HMM separates the next-hour Globex range, but the plain causal EWMA-sigma >= rolling-60-session P67 rule separates it MORE, overall and in all four segments; the HMM's monthly refits relabel 25-31 % of minutes (the signed features on_vwap_dist / ffd_close split states differently). Report: scratch/hydrogen_queue_reports/J3.md.
- Decision: the HMM as built is not adopted. Model G's primary regime input is EWMA sigma vs its rolling 60-session P33 / P67 (simple, stable, already causal). G0 tested these percentiles POOLED across the night (J7 QA note); percentiles computed per session segment are a separate variant still to test, not an assumption. Parked, with one next step (not retired, co-025): a vol-only HMM (log EWMA sigma, log GARCH sigma, overnight range / ADR20), warm-started from the previous month's parameters, judged against the same baseline on the same explore bars; adopted only if it beats the baseline.
- FFD threshold stays 1e-4 (about 6.5 hours of warm-up after a roll; 1e-5 would leave 2+ days of NaN after every roll).
- G1 stays deferred (A1.8); when forward N allows, its candidate is the EWMA-by-segment regime, the HMM variant only if it passes the step above.
- Consequence for Model R: sigma_realised for Globex = the EWMA sigma (features_2g ewma_sigma), with GARCH as a cross-check.

## 11. Amendment A3 (2026-11-22, fire_sim Stage A merged, Hydrogen J5, audited by Claude)

Built: optional mark-to-market path per fire, runner variants RUNNER_PLAIN and RUNNER_SNAP (cv-035 floor-preserving), commission x K, leaderboard `trade_sd` and `leaderboard_as_of(cutoff)` (fold boundary = session_date, so an evening Globex fire belongs to the next session, A1.7). Audit: old vs new leaderboard on the same inputs identical apart from trade_sd; head3 bit-identity test green; dollars() at K = 1 is the unchanged expression.
Decisions on J5's questions:
- A snapped stop fills with the simulator's realistic stop model (tick through the level minus slippage, or the market if gapped through, cv-030), never a hard dollar floor at T1: the floor is a stop, not a guarantee.
- trade_sd with n < 2 falls back to the nearest ancestor node with n >= 2 (setup -> level / family -> kind), as the shrinkage already does for the mean; VAR_VETO only if no ancestor has it.
- Next build: Model R shadow logger (portfolio open-risk budget, intraday kill, EVALUATION HALT, VAR_VETO rows) reading leaderboard_as_of + the MTM paths; then the T-run prereg (runner vs designed exit vs snap arm, forward fires only).

## 12. Amendment A4 (2026-11-22, Model R shadow merged, Hydrogen J6, audited by Claude)

scripts/fire_sim/model_r_shadow.py runs nightly (non-fatal) from FORWARD_START 2026-11-23: per fire K_shadow / K_taken (K_CAP 1), VAR_VETO reasons, EVALUATION_HALT (manual reset via --reset-session), intraday kill, breaches; counts only in scratch/fire_sim/model_r_shadow.json. 48 synthetic tests (J1's 150 / 900 / 2000 cushion examples reproduce K = 0 / 1 / 2). Claude's change: the intraday-kill buffer uses the last 60 sessions, not an expanding pool since 2023 (pooled Q95 $46.50 / contract vs $68.00 post-seal, hr-003). Runtime 6 s, 0.95 GB with zero fires.
Decisions on J6's questions: (1) the kill buffer uses the full 1-minute high-low range (conservative upper bound on the adverse move) - kept; (2) N >= 20 applies at every fallback level, kind included, otherwise VAR_VETO var_missing; (3) blind SIM_FORWARD_TEST rows stay excluded until their pre-registered read; (4) the portfolio budget sums K_taken (actual simulated exposure), K_shadow is logged alongside.
Open next steps: a card on the Monitor & Learning page (cv-110) showing the counts with a next-step tree (co-022); c_max calibration and the R1 prereg (forward P(pass) shadow-sized vs fixed 1 MNQ) once forward fires accrue; T-run prereg; fire_sim Stage B (adds).

## 13. QA review J7 (2026-11-22, Hydrogen High, scratch/model_v3/qa_J7.md): PASS WITH FIXES

Fixed by Claude the same day: (1) Model R breach and intraday kill made mutually exclusive (a breach also counted a kill and a second breach); test tightened to breach_count == 1, kill 0; (2) the per-session double data load replaced by one load sliced in memory (checked identical on two cutoffs); (3) the unused fire_sim.session_date_from_fired_at deleted; (4) the one-time J5 baseline check now prints an explicit SKIP; (6) ingest_cboe_iv.py fires path relative to ROOT and the nightly upsert writes only changed rows. Open for the user: (5) the phone Models explorer defaults its gate filter to 'Accepted' (in memory only), which hides rejected fires on load; cv-049 says such filters default to 'all'.
