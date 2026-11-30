# Statistical Edge Model — Design (2026-11-30)

Spec `docs/NQ_TRADING_SPEC.md` · plan + revisions `docs/NQ_STAT_MODEL_PHASE0_AUDIT_20261130.md` (sections 6, 8, 9) · register row 226.
Status: DESIGN, for Opus xhigh review before code. Nothing here is live.

## 0. In plain words

The model does four things, all the time, in RTH and Globex:

1. **Reads the market as it is, live.** Every minute it answers: how fast is it moving compared with normal for this time of day? How big is today likely to be? Is it balancing or expanding, and which way? Who is pushing (buyers or sellers, NQ or ES)? Is news near? A fast day is recognized while it is fast, not after the close.
2. **Watches for setups.** A setup is a defined trigger: today's Sim1 families, plus whatever survives the broad screen and the order-flow tests.
3. **Decides each fire by the odds in the current state.** When a setup fires, it looks up how that setup has done in states like this one (10 years, shrunk toward its overall record so thin cells do not swing it), subtracts today's costs, and decides take or paper. The same fade can be a take on a slow balance day and a paper trade on a fast expansion day.
4. **Keeps learning.** Every finished trade, real or paper, updates those odds. An edge that breaks gets benched automatically, and comes back when its paper record recovers.

Every past idea in this app that was worth something has a defined place in it (section 7).

## 1. Layer A: the live Market State Engine

Runs every minute (bar close, cv-118), RTH and Globex, from ticks and minute bars. Every reading is **relative to the recent past**: a percentile against a rolling window of the same time of day (hr-003; memory "watcher readings relative to the recent past"). There are no fixed point thresholds, so 2016 (NQ ~5,000) and today (~27,000) read alike.

| State dimension | What it measures (live) | Inputs | Evidence from this app |
|---|---|---|---|
| **Speed** (fast / normal / slow, right now) | realized range and volume of the last 5 / 15 / 30 min vs the same clock time over the prior 20-60 sessions | minute bars, ticks | volatility clock (row 194/198, live watcher J117); MSM Head 1 activity passed its sealed look (activity, not direction) |
| **Expected day size** (set before the open, revised live) | expected RTH range from VIX1D/VIX, VIX trend, overnight range and rotation count, gap; revised by the IB range and range-so-far vs the expectation | daily VIX family (scratch/iv), overnight bars | CONFIRMED: VIX1D/VIX top tercile -> RTH range +25% explore / +31% sealed; CONFIRMED: overnight rotation count predicts RTH range (weekly recalibrated); IB range predicts the remainder; forecast arc: persistence + clock is the baseline to beat |
| **Shape** (balance or expansion, which side) | open inside / outside overnight value; IB extension; one-time-framing; higher-low grind in a quiet tape | profile (computeProfile convention), swing structure | CONFIRMED: ODTE ORB only works in EXPANSION (sealed pass); lead: open outside overnight value = trend day (row 94); grind-up leaning, replicated on ES (rows 221-225); watcher DRIVE state at 11:00 vs final shape (lead) |
| **Pressure** (who is pushing) | aggressor delta over 1 / 5 / 15 min as a percentile; delta vs price divergence; large-trade share; ES vs NQ move | ticks (buyer / seller side recorded 100% back to 2016, checked) | lead: ES's past move predicts NQ's next move at 1 s (row 196); pause anatomy fingerprint found (row 222); trade-flow cue leaning (row 223) |
| **Context** | minutes to / from CPI, NFP, FOMC; session phase (Globex thirds, RTH open / lunch / close); distance to key levels in ADR units | calendars (2016-22 file + event_calendar), level computations | measured news windows (event_window_profile); levels are context, not setups (user 2026-11-18; CONFIRMED: named levels show no reaction beyond placebo levels) |

Output each minute: a state vector, plus a plain label for the screen, e.g. `FAST · EXPANDING UP · buyers · CPI +12 min`. Every dimension is also logged with every fire (the spec's "decision snapshot"), whether used or not.

**State buckets for decisions** are deliberately coarse, to keep enough trades per cell: speed (3) × shape (balance / expanding with / expanding against the trade's side) × session (RTH / Globex). Other dimensions enter through shrinkage or the later ML filter, not as more slices. These bucket dimensions are fixed **now**, before any discovery run, to avoid choosing them after seeing results.

## 2. Layer B: the setup library (candidates)

- **B0 families** (what Sim1 trades now): level fades (OR / IB / PD / VWAP), AMT tell, liquidity pull (vacuum), ODTE ORB, overnight order flow, Globex flush, stop sweep / failed sweep. Each is rewritten as a pure trigger and checked against live pre-gate triggers on 2023-26 (roll day ±1 excluded).
- **Broad-screen survivors** (section 4): setup-free state -> forward-move cells that pass.
- **Order-flow triggers** testable on 10 years: delta divergence at extremes, absorption (large opposite flow, price holds), stealth flow, pause-resume fingerprint.
- **The user's reads**, as written hypotheses: grind-up; defended IB edge on balance days; busy morning -> bottom -> grind; falling-VIX calm = up.

Each trigger is frozen as a formula before its first test. Families are pre-registered as primary × session × side.

## 3. Layer C: the decision at each fire

For setup `s` firing in state `x`:

1. **Expected net R.** `mu(s, x)` = empirical-Bayes posterior mean of per-trade net R in that state cell, shrunk toward the setup's all-state mean, which in turn shrinks toward the family mean. Normal-normal model on net R (it models wins, losses and their sizes together, not a win rate alone). Day-blocked: same-day trades are collapsed to one observation per cell-day before estimation (cv-025); the parent excludes the cell itself (leave-one-out).
2. **Uncertainty.** `P(edge > 0)` from the posterior, including uncertainty in costs.
3. **Take or paper.** Take if `P(edge > 0) >= c`; otherwise paper. One threshold `c`, chosen by the pass-race simulation on the walk-forward and frozen before the SEEN replay. At 1 MNQ there is no half size.
4. **Conflicts.** One position at a time (as live). When two fires coincide, the higher `mu` wins; the loser is papered.
5. **Hard limits always on:** derived daily stop, news-window entry block, kill switch, stop on every trade, no new entries 16:00-18:00 ET.

The fast / slow day answer comes from here: the state is live, so as a day turns fast and expanding, `mu` for fades in that state drops and they are papered from that minute, while breakout-type setups gain.

**Later, only if something has passed:** an ML filter (gradient boosting on the full decision snapshot) that may override take / paper, adopted only if it beats the posterior out of sample.

## 4. The broad screen (discovery of things nobody thought to test)

On 2016-2022 only: for every coarse state cell (the section 1 dimensions at their coarse levels, plus time-of-day windows), measure the forward 15 / 30 / 60-min move in ADR units, long and short, against the same-direction random-time baseline. The number of cells is fixed in advance. Cells that pass BH-FDR become candidate setups ("in state X, go with / fade for N minutes") and must then pass the SEEN window and the forward hold-out like everything else.

## 5. Learning loop

- Every finished trade (real or paper) updates its cells nightly, using time decay with a half-life derived on the walk-forward, not hand-set.
- **Change-point alarm:** one alarm per setup with a calibrated false-alarm rate. A break benches the setup to paper; it returns when its paper posterior crosses `c` again. Shadow outcomes are free, so no exploration bonus is needed.
- Labels apply to every trade (win or loss): execution slippage vs model, state at entry vs 30 min later. Bad-execution trades of either sign feed the cost model, not the edge estimate.
- Monthly re-discovery is informational only (cv-006); changes go through a pre-registered test.

## 6. Testing (from plan revision 2, unchanged)

Discovery 2016-22 walk-forward -> SEEN 2023 to the trigger freeze (rebuilt from .scid, labeled seen) -> forward blind hold-out from the day after the trigger freeze. Gates: BH (q 0.10) across families, then Romano-Wolf within a family, on daily net R with a block bootstrap (3-10 days); out-of-sample mean > 0; beats the same-direction random baseline and the direction placebo; no year above half the P&L. Fills on ticks with the fire_sim bands from bar close (STRESS until the sidecar's latency is measured). First result: B0's frozen roster on 2016-22.

The live comparison with Sim1 is non-inferiority with stated power, run as shadow arms: Arm 1 = this decision layer over B0's ported candidates; Arm 2 = the full model.

## 7. Every past idea, and its place in this model

Sources: all 225 rows of `docs/IMPROVEMENT_REGISTER_20261104.md` and the `RESEARCH_CLAIM` ledger (read 2026-11-30). "Worth considering" = confirmed, a lead, leaning, or a powered-null whose mechanism still makes sense as an input. Most ideas here were tested on 2023-26 only, so they get a fresh, fair test on 2016-22: a past NOT SHOWN on two years is not a verdict on ten.

### 7a. Inputs to the live Market State Engine (Layer A)

| Idea (register row / claim) | Past result | Role here |
|---|---|---|
| VIX1D/VIX -> bigger day (`iv_0dte_vix1d_nq_20261124`, rows 163/170/171) | CONFIRMED (+25% explore, +31% sealed RTH range) | Expected day size (VIX1D 2022+; VIX9D / VIX / VXN term-structure stand-ins for 2016-22, checked on the overlap) |
| Overnight rotation count -> RTH range (`overnight_rotation_count_predicts_rth_range`) | CONFIRMED, weekly recalibrated | Expected day size |
| Overnight range / busy overnight -> RTH range (lead), IB range -> remainder | leads | Expected day size, live revision |
| Volatility clock (rows 194, 198; J117 watcher) | live log-only; exits: don't replace the stop | Speed |
| MSM Head 1 activity (sealed pass) | activity yes, direction no | Speed (activity forecast) |
| Balance vs expansion, va_ib regime (rows 210-212) | CONFIRMED for ODTE (row 211); tell-only-in-balance failed confirmation | Shape |
| Open outside overnight value = trend day (row 94) | LEAD, forward log live | Shape |
| Watcher drive state at 11:00 vs final day shape | LEAD (descriptive) | Shape |
| Grind-up, quiet tape higher lows (rows 221, 224, 225) | leaning; ES replicates; VIX-down split p 0.007 on ES | Shape + setup (7b) |
| Opening gap and level-map density as a day regime (row 89) | WATCHING | Context |
| Scheduled release days (rows 112, 115; event_window_profile) | measured windows; follow / fade after release: forward count | Context + news block |
| NQ / ES second-by-second lead-lag (row 196) | LEAD (timing) | Pressure |
| Time-of-day continuation vs reversal map (row 59) | OPEN | Context (session phase) |
| Market-mechanics situation clusters (rows 200, 201) | 11 stable clusters found | Cross-check for the state buckets |
| Day-level on / off ML (rows 180, 204) | CAN'T TELL YET (GBM lead) | Later ML filter input, not a gate |

### 7b. Setup candidates (Layer B), each gets the 10-year test

| Idea | Past result | Role here |
|---|---|---|
| ODTE ORB (rows 174, 186, 211, 214) | only in expansion: sealed PASS | B0 family; expansion state built in |
| AMT tell (rows 1, 10-12, 46-48, 51, 62) | live, LONG paused; direction knowledge in doubt | B0 family, judged per state |
| Liquidity pull / vacuum (rows 19-20, 28-29, 34-36, 65-111, 143, 147) | many variants NOT SHOWN; Globex level-gate live | B0 family; variants NOT re-run (7d) |
| Overnight order flow (rows 98, 99, 185, 197, 213) | can't tell yet / regime split registered | B0 family; overnight regime = state |
| Globex flush (row 215) | LEAD | B0 family |
| Stop sweep, failed sweep reversal (rows 80, 85, 136) | WATCHING / registered | B0 family |
| Level fades OR / IB / PD / VWAP (rows 8, 22, 116-119, 126) | 3.5-year replay at today's stops NEGATIVE; named levels no reaction beyond placebo | B0 family for Arm 1 only; levels mainly as context |
| Open-noise-band breakout held to the close (row 139) | LEAD, forward tracker | Setup candidate |
| Grind-up long (rows 221-225) | leaning, replicated on ES | Setup candidate (user read) |
| Defended IB edge on balance days (row 83), poor highs / lows (row 82), overnight / IB breakout that builds (row 81) | CANDIDATE, never run | Setup candidates (user reads) |
| Pause anatomy / trade-flow cue (rows 222, 223) | fingerprint found; leaning | Order-flow setup candidates |
| Delta absorption at levels (rows 144-146), stealth flow (row 149), crowded-level breakout (row 148) | thin / powered nulls on 2 years | Order-flow candidates, one fresh 10-year test each |
| Capitulation at a defended level, bounce vs resume (rows 42-44) | PARKED (null Monte Carlo passed; sealed not confirmed) | Candidate, one fresh test |
| End-of-day continuation 15:30-15:55 (row 55), opening-drive continuation (row 63), intraday momentum (spec) | PARKED / literature | Candidates |
| Session hand-offs (row 64), overnight breakout fade / continuation (rows 86, 88) | NOT SHOWN / sign flips | Candidates only through the broad screen |

### 7c. Exits, sizing and gates (used later, after an edge passes)

| Idea | Past result | Role here |
|---|---|---|
| Exits are not the edge; long holds win (rows 45, 192-194, 207) | standing finding | Each setup keeps one designed exit; exit research deferred |
| Capitulation as an exit (row 30) | shadow logging | Deferred |
| Fixed 20-pt target on losing setups (`target20_losing_setups`) | CONFIRMED on its sample | Re-checked in ADR units only if a setup passes |
| Same-direction fire-density throttle (`same_direction_throttle_stage1`) | confirmed at stage 1 | Conflict rule input (section 3.4) |
| Post-stop cooldown / halt (row 137) | powered null | NOT used (matches the user's "no streak pause") |
| Prop pass race, stay at 1 MNQ (rows 78, 142, 151) | done | Derived daily stop; 1 MNQ cap |
| Regime router, B0 tournament (rows 187, 212) | running / registered | The comparison frame for Arms 1 and 2 |

### 7d. Tested enough to not repeat as-is (recorded, not retired)

Rotation-direction gate (3.5-year replay not supported); ML meta-label take / skip on setups (several nulls; MSM Head 3 not passed); setup-free direction models (D-RTH Gate A not passed, D-GLX sealed not passed); ROC as a direction signal (user distrust, row 106 null); order-book-only direction (MSM Head 2, book refill row 202); liquidity-pull parameter sweeps (rows 102, 105-107); VX flow leading NQ (sealed not confirmed); dealer-wall grid (row 120). These stay parked (co-025); the broad screen may still surface a mechanism they share, which is then a new pre-registered idea.

## 8. What this design deliberately leaves out (for now)

Order-book depth (only ~100 recorded sessions, no 2016-22 history); headline / social-media news feeds (deferred by the user 2026-11-30: no affordable 10-year history to train on; the market's reaction to news is already in the features; revisit with a news-sentiment service only if headline shocks prove to be where the model struggles); the adaptive meta-machinery beyond section 5; any change to live Sim1. The model runs as a shadow challenger until it beats B0 on the forward hold-out and the user says go.

## 9. Revision 1 after the Opus xhigh design review (2026-11-30): verdict BUILD, with five changes

Review: `scratch/stat_model/opus_review3_design_20261130.md`. Claims checked against the register by Claude (hr-034): row 184 (causal hierarchical EB score over VIX1D/VIX, prior range, overnight range, open vs value / OR expansion, 15-min RV, time of day: E1 CAN'T TELL YET); row 191 (CAUSAL_MEAN_60D conflict pick at the 46.5th percentile vs random; live acd.js pick above the 90th); row 183 (per-trade Bayes / Thompson / CUSUM switches below placebo); row 156 (past setup results do not predict next week); row 176 (only day-level streaks). All confirmed.

**The honest prior.** Routing setups by market state is the idea this app has tested most and confirmed least: one sealed pass (ODTE only in expansion, row 211) against about ten nulls (rows 4, 14, 93, 113, 122, 140, 162, 167, 173, 174, 189, 206, 209 Part 3; and rows 57, 76: the library picks volatility, not direction). So "state adds value" becomes the model's FIRST pre-registered test, and the model falls back to setup-level estimates if state adds nothing.

1. **Decision core = hierarchical regression on continuous state** (replaces the 18-cell lookup in section 3). Net R ~ setup effect + slopes on speed-surprise, expected size, shape, pressure and time-of-day window, with slopes partially pooled within each family; day-collapsed. It uses every trade and brings Pressure and Context in (the section 1 claim that they "enter through shrinkage" was wrong). The 3 × 3 × 2 cells stay as the reporting view. Three arms on the same walk-forward: (i) setup only, (ii) + time of day and session, (iii) + state. State earns its place only if (iii) beats (ii).
2. **Layer A fixes.**
   - **Speed** = surprise: realized ÷ (time-of-day curve × today's size forecast), with the clock reference pooled ±15 min or as a smoothed curve, and release days excluded from the references.
   - **Expected size** revision is a frozen per-minute regression of log(final range) on log(pre-open forecast) and log(range so far), fit on discovery, with persistence + clock (row 4) as the baseline to beat.
   - **One input set across eras** (VIX / VIX9D / VXN / VVIX in both history and live); VIX1D is tested as an add-on on SEEN only (cv-031).
   - **Shape** gets a "not formed yet" level before the IB completes, hysteresis at the IB edge, and a Globex definition, with the Globex phase clocked from the London open.
   - **Inputs** from row 209 Parts 1-2 (`ovn_rvol_z`, `or_size_adr`, `early_rvol_z`) are added to the size revision.
   - **A golden parity test** checks the state vector, live sidecar vs replay.
3. **Keep what already works.** The conflict pick stays the live acd.js priority unless the μ pick beats it on discovery (row 191). The learning loop is static by default with a long half-life; only the day-level bench / return (S2, row 176) is tested. Per-trade switches are not rebuilt (row 183).
4. **Broad screen, tightened.**
   - One pre-registered horizon (30 min) and one signed test per cell.
   - One sample per state entry or per day, not per minute (overlapping windows inflate N about 60×).
   - Cells = one dimension × time-of-day window only, capped at 150 per session (300 total).
   - Scored as a tradeable rule net of today's cost; survivors go straight to SEEN and forward.
   - It explicitly re-opens the setup-free direction question (rows 57, 218), with few hits expected.
5. **Inventory fixes.**
   - Row 184 goes to the top of 7a as the closest prior test.
   - The routing nulls above are listed as the prior against state routing.
   - The ML filter in section 3 is justified only by the 10-year sample, which no earlier ML test had.
   - VX flow leading NQ (row 158) and the day-level S2 switch get fresh 10-year tests; row 113 stays parked (powered null).

**Two checks before any look (no outcome data):**
- Costs vs stop size: cost in R = 1.5 pt ÷ each family's median stop today. A 10-pt stop pays 0.15 R, near the detection limit.
- Fires per state level per family, from Layer A run on 2016-22 bars.

**Order now:** download -> causal roll + tick store + bars -> the two no-outcome checks -> hypothesis log frozen (incl. the arm (i)/(ii)/(iii) test) -> B0 backward run with the three arms -> state engine -> regression core -> broad screen -> forward shadow.

## 10. Revision 2: the model fires on its own (user direction 2026-11-30)

User: "I'm expecting this thing to fire on its own, unrelated to setups, unless you mean other setups that the model makes on its own."

So the **primary product is the model's own signals**, not today's setups:

- **Signal generation is the model's job.** Layer A (live state + order flow) feeds a signal layer that decides, each minute, whether there is a trade (long / short / none) and how it is managed (stop and horizon in ADR units, from the tested rule family). Candidate signals come from the model itself: the broad-screen survivors (section 4 / 9.4), the order-flow triggers, and the hierarchical regression scoring the state directly. A "setup" here means a rule the model found and proved, not one written by hand.
- **Today's B0 setups become a benchmark and, at most, an input.** They are the yardstick: the model must beat B0 on the forward hold-out. "A B0 setup just fired here" may be used as one more state feature if it adds information. They are not the model's trade list. Arm 1 (gate over B0's pool) is demoted to a diagnostic. Arm 2 (the model's own signals) is the model.
- **The user's reads** (grind-up, defended IB edge on balance days, busy morning -> bottom -> grind, falling-VIX calm) are hypotheses the model tests and may adopt as its own signals, not hand-wired rules.
- **"Keep what works" in section 9.3 refers to mechanics only:** how two simultaneous signals are resolved (one position; the tested priority unless a better one is proven) and no per-trade on/off flipping. It does not mean keeping today's setups.
- **The honest prior, stated:** setup-free direction models were tried here on about two years of data and did not pass (D-RTH Gate A, D-GLX sealed look 650, MSM H60 Gate A, row 218). Ten years of ticks with order flow, a live state engine and cost-aware rules is a fairer, stronger test, not a guaranteed win. The model reports what it finds either way.
- **Order of work unchanged at the start** (data -> two no-outcome checks -> frozen hypothesis log). The B0 backward run stays as a quick benchmark answer ("how would today's Sim1 have done since 2016"), not as the model's base.

## 11. Revision 3: the core engine, as the literature builds it (user direction 2026-11-30)

User: "I just want a model that fires on statistics, just like the financial literature suggests ... with no sight towards the rest of the models ... shoot and fire, stop, use all the math behind it to make decisions, make its own decision tree based on how it builds."

**Standalone.** The model is independent of every other model in this app. It takes nothing from B0, the setups, or the other gates. Other models appear only at the very end, as a scoreboard comparison on the forward hold-out.

**The engine (López de Prado 2018, *Advances in Financial Machine Learning*, chs. 2-7; the spec's Appendix B.7):**

1. **When to look (event sampling).** The model does not evaluate every minute blindly. A symmetric CUSUM filter on price, in ADR units, raises an event when the market has moved enough to matter (AFML ch. 2.5). It does the same for an order-flow imbalance event and a state change (speed surprise, shape flip). Each event is a decision point.
2. **What it sees (features).** At each event: the full Layer A state (speed surprise, expected size and its live revision, shape incl. "not formed yet", pressure from aggressor delta and large trades, ES vs NQ, VIX-family readings, news distance, session phase, distance to levels in ADR units). All are causal, scale-free and computed identically in history and live.
3. **What it learns (labels).** For every event, both directions get triple-barrier labels: profit barrier, stop barrier and time barrier, in ADR units (AFML ch. 3). Fills are simulated on ticks from bar close, net of today's cost. A small pre-registered menu of barrier widths and horizons (e.g. 3 × 3) lets the model learn which trade shape fits which state.
4. **How it decides (its own decision tree).** Gradient-boosted decision trees learn from those features the expected net R of going long, going short, or doing nothing, per barrier shape. The trees ARE the model's decision tree: it builds its own splits ("if speed surprise is high, shape is expanding up and buyers are pressing, then long with the wide barrier"). A plain logistic / linear model is fit alongside as the literature's simple baseline; the trees must beat it.
5. **How it fires.** At an event, it fires the direction and barrier shape with the highest expected net R, if the out-of-sample-calibrated probability that it beats zero clears the threshold (section 3, chosen by the pass race). The stop and target are the barriers it chose. One position at a time, 1 MNQ, with the hard limits always on.
6. **How it is kept honest (AFML chs. 7, 8, 11-14):**
   - purged and embargoed walk-forward cross-validation, so no label leaks across the train / test boundary;
   - sample weights for overlapping labels (AFML ch. 4);
   - feature importance (MDA / SHAP), so we can see what it learned;
   - probability of backtest overfitting and deflated Sharpe, reported;
   - walk-forward 2016-22, then SEEN 2023-26, then the blind forward hold-out;
   - beats the same-direction random baseline, a direction placebo and the linear baseline.
7. **How it keeps learning.** It retrains on a fixed schedule (pre-registered, e.g. monthly, expanding window). Each retrain is a new frozen version, shadow-scored before it replaces the old one (no optional stopping, cv-006).

**Where everything else in this design fits:** Layer A = the feature set (item 2). The broad screen and the user's reads become features or event types the trees can use, not hand-wired rules. The hierarchical regression (section 9.1) becomes the linear baseline (item 4). Today's setups are not used. Earlier, much smaller studies in this app (about two years, mostly minute bars) are not a prior for this model: it is judged only by what the 10-year tick and order-flow data shows.

**Order of work:** download -> causal roll + tick store + bars -> the two no-outcome checks (cost vs barrier width, events per year per session) -> features + events + triple-barrier labels built and parity-tested -> prereg frozen (features, barrier menu, CV scheme, threshold rule) -> train / walk-forward -> results page -> forward shadow.

## 12. Feature catalog: everything the user has raised (2026-11-30)

User: "contango ... major announcement days ... relative volume ... volatility, pace, support, resistance, defended levels, cadence ... everything I've ever mentioned."

Sources: the user's own descriptions (memory: profile reading method, TPO / auction lens, grind-up read, stop / tussle / push check, original 500V notes, VIX dialogue, push-state design, mechanics-first). Every feature is **causal** (known at the decision moment, bars stamped at start, cv-118) and **relative** (a percentile or z-score against the same clock time over a rolling window, or in ADR units). Each is computed identically in history and live, and logged with every decision. The trees decide which ones matter; none is hand-weighted.

| Family (user's words) | Features | Data from |
|---|---|---|
| **Volatility / day size** | realized volatility at 5, 15, 30, 60 min and the session so far; ATR percentile; ADR20; overnight range and rotation count; gap in ADR; IB range; range-so-far ÷ expected range (the live "is today big" revision) | NQ ticks 2016+ |
| **VIX family / contango** | VIX, VIX9D, VXN, VVIX level and 1- / 5-day change ("falling VIX = calm"); VIX9D / VIX and VIX / VXN ratios; **VX futures term structure: front vs second month spread and slope (contango / backwardation), front-month basis to spot VIX, roll yield**; intraday VX move vs NQ move; VIX1D / VIX as a 2022+ add-on | daily `scratch/iv` 2016+; VX ticks 2016+ |
| **Pace / speed / cadence** | trades per second and volume rate vs this hour's normal; 500-contract bar duration (the user's institutional-involvement signal) and whether bars are speeding up or slowing; speed surprise (realized ÷ expected for this time and today's size); acceleration | NQ ticks |
| **Relative volume** | RVOL vs the same clock time (session, last 15 / 30 min); busy-morning flag (early RVOL); overnight RVOL; volume building outside the prior value (a drive that "builds") | NQ ticks |
| **Order flow** | aggressor delta over 1, 5, 15, 60 min (percentile); cumulative-delta vs price divergence; large-trade share and size; absorption (heavy opposite flow, little price progress); delta at new extremes; flow "wake-up" after a pause; ES delta vs NQ delta | NQ / ES ticks (side recorded 100% since 2016) |
| **Support / resistance** | distance in ADR to: prior-day high / low / close, prior-day VAH / VAL / POC, overnight high / low, IB high / low, weekly and monthly opens / highs / lows, VWAP and its bands, round numbers; confluence count; which side of each level price is on | bars, profiles |
| **Defended levels** (the user's "denied the second and third attempts"; "stopped, tussle, push, not sliced") | tests and rejections per zone today; time spent within a few ticks of the level; volume and delta at the level; how fast price crossed it (sliced vs fought); last defended pullback low / high; held-low pattern | ticks |
| **Auction / profile (TPO lens)** | developing and prior value area and POC (volume spread across each bar's range, hr-021); open inside / outside prior and overnight value; IB extension day type (normal, normal variation, trend, neutral), read live; profile shape (D / P / b / B from tails and value-area midpoint, UNKNOWN in the first hour, B as multi-hump); poor highs / lows; single prints; one-time-framing; POC migration | ticks, bars |
| **Trend / move shape** | higher-lows / lower-highs count (the grind); pullback depth vs the last leg; swing structure; drive past the IB / overnight high or low and whether it builds; up-grind vs fast-down asymmetry; displacement from the open in noise-band units; VWAP side and slope; rotation-anchored VWAP (current leg) | bars, ticks |
| **Announcements / calendar** | minutes to / since CPI, NFP, FOMC (and FOMC day, pre-FOMC hours); release-day flag; OPEX and quad-witching days; roll week; day of week; holiday-adjacent and early-close days; mega-cap earnings days (fetch later) | calendars (2016-22 file + `event_calendar`) |
| **Session / clock** | session phase (Asia, London, pre-market, open, morning, lunch, afternoon, close); minutes since the RTH open; Globex phase clocked from the London open | clock |
| **Cross-market** | ES vs NQ relative strength (session, last 15 min); ES leading NQ (1-second lead-lag); NQ / ES correlation regime; VX vs NQ | ES / VX ticks |
| **Positioning (CFTC Commitments of Traders, Traders in Financial Futures report)** (user 2026-11-30) | NQ, ES and VIX-futures net positions of leveraged funds, asset managers and dealers as a percentile of the trailing ~1-3 years; week-over-week change; NQ vs ES divergence; VIX-futures crowding | CFTC weekly history (fetch from cftc.gov before use, hr-027). Positions are as of Tuesday and released Friday afternoon, so each report is usable only from its release time (no lookahead). A slow weekly backdrop, not an intraday trigger |
| **Order-book depth** (the liquidity pull's ratio) | resting depth, depth ratio, book refill | Recorded only since mid-2026, so it cannot be trained on 2016-22. Kept as a live log and tested as an add-on on recent data only. |

New ideas the user raises later are added here as named features before the next training run; they are never hand-wired as rules.
