# The level fight model: who wins the fight at a known level, and how far the winner goes (register row 457)

Draft written 2026-12-11 09:18-09:20 ET (stamps checked with `date`). DESIGN ONLY: no outcome has been read for this unit. Family `level_fight_model_20261211`. Higher-stakes work,
so it goes through the three phases (hr-031): this design, then a design critique (Gemini Hydrogen High, J292), then the analysis, then a review-only pass.

## The user's framing (verbatim, 2026-12-11)

- 08:52: "Fights happen around levels, so that's the 1st trigger point. It almost always happens at a level, unless it's a continuation of a fight from earlier in the day.
  ... When the market drifts up it might be a few fights at a level, then it just continues on. Sellers get run over, Delta flips, it keeps moving up until it doesn't."
- 09:00: "Globex trades off longer-term levels better (prior day, prior week, prior month), intraday trades off more frequent levels."
- ~09:10, replay picker D01: "I spotted a fight on the second retouch of the overnight low before it broke lower: it bounced kind of hard up, then immediately came back down."
- ~09:16: "The levels didn't fail, but the tussle happened at the level. Sometimes the levels hold, other times they break, but the fight happened at the level, and you
  gotta wait to see who wins. As you learn who wins, you probably pick up patterns statistically to predict who might win and who's gonna go further, and we can probably
  get a better price forecast in that situation, given all the other data points we know."

## What this changes from rows 445-456

1. **The unit is a fight AT a known level**, not a box found anywhere (row 456: with about 40 lines a day, "at a level" stopped meaning anything).
2. **The level is not the signal.** It is where the fight is. The outcome is (a) WHO WINS (break through vs reject) and (b) HOW FAR THE WINNER GOES.
3. **The trade waits for the winner.** The money question is the size of the move after resolution, which can be forecast even when the direction cannot.
   - Size is the one thing this project has repeatedly confirmed is forecastable: VIX1D/VIX row 163, the T5A size forecast row 267.
4. **Every earlier result is an input or a prior**, not a separate verdict:
   - VPIN forecasts how long a Globex fight lasts (row 453, both eras), so it is a hazard covariate.
   - The geometry trap (cv-137) is handled by a placebo.
   - The VIX1D day flag and the size forecast are context.

## Levels (per session; the user may still correct the list)

| Session | Levels |
|---|---|
| GLX (longer-term) | PD_H, PD_L, PD_C, PD_VAH, PD_VAL, PD_POC; PW_H, PW_L, PW_VAH, PW_VAL, PW_POC; PM_H, PM_L; W_OPEN |
| RTH (adds the frequent intraday ones) | the GLX list plus ON_H, ON_L, RTH_OPEN, IB_H, IB_L (only once the IB is complete, 10:30) |

- Builders: `scripts/tape_state/box_break_location.py` (`day_levels` / `named_levels`; PD and PW values match `level_prices` to the tick on one-contract days).
- Levels within 2 ticks of each other merge into one zone. The zone keeps every name.

## Unit, resolution, outcomes

- **APPROACH.** Price trades within 2 ticks of a zone after being at least D = 0.15 x ADR20 away from it since the zone's last touch episode (or since the session start).
  Each approach starts a TOUCH EPISODE, numbered per zone per session: touch 1, 2, 3...
- **RESOLUTION**, first event on 1-minute closes:
  - BREAK: a close at least R beyond the zone, on the side away from the approach.
  - REJECT: a close at least R back on the approach side.
  - R = 0.06 x ADR20 (about 18-25 pt).
  - The episode is unresolved after 90 minutes, or at the session cut.
  - Robustness, reported only: R x 0.5 and x 1.5.
- **WHO WINS:** BREAK or REJECT, a competing-risks outcome.
- **HOW FAR** (the main target):
  - From the resolution bar's close, the maximum favourable excursion in the winner's direction.
  - It runs until price returns to the zone, or for 90 minutes, whichever comes first.
  - Measured in ADR20 units, giving a distribution.
- **THE TRADE:**
  - Entry on the open after the resolution minute, +1 tick.
  - The stop goes just past the zone on the loser's side, by 2 ticks. The stop distance is then about R plus a few ticks.
  - The target is the model's forecast median excursion. A 90-minute time exit applies.
  - $2/pt, $2 RT, minute walk, stop first on a shared bar, gap-through fills at the open (cv-030).

## Inputs (all strictly before each decision time; minute bars stamped at their start, cv-118)

**Context** (known before the touch):
- session;
- level family and horizon;
- touch number;
- minutes since that zone's last touch;
- the approach: speed (pt/min over the last 15 min), delta of the approach, ADR-scaled distance travelled;
- the day's drift so far (open to now / ADR20), which encodes the user's "drift up vs down move";
- the continuation flag: an earlier level fight today resolved at most 120 minutes ago in the approach direction;
- time of day;
- VIX1D flag (2023-04+);
- the day-size forecast (ADR20 and the recent range ratio).

**The fight** (from the touch, updated each minute, ticks only, so 2016-2026):
- volume vs the same-clock norm;
- paired big orders: count of seconds with 30+ lot orders on BOTH sides inside the zone (the user's D01 tussle);
- net big-order imbalance (bubbles, 30+ and 70+);
- edge absorption (EDGE from row 453);
- bounce hollowness: delta per point of each bounce off the zone, so a strong bounce is compared with a hollow one (D01: +404 vs +15 per 30 s);
- VPIN;
- ROUNDS: who is gaining ground, from the slopes of the highs and lows (row 453);
- ES relative.

**Book** (2026-07+ only, so forward or descriptive): resting size at the zone; stacked vs pulled at the zone (TapeLens PULL_BAL); refills.

**Named user patterns**, each tested as a pre-specified contrast:
- P1, second touch hollow bounce: touch >= 2, and the episode's last bounce off the zone had delta per point in the bottom third (vs touch 1, or a real bounce). It predicts BREAK.
- P2, tussle: paired big orders on both sides >= 2 in the episode. It predicts a longer fight, and a bigger winner's run.
- P3, continuation: the continuation flag, which predicts the winner runs in the continuation direction.
- P4, Globex long-term levels: in Globex, PD, PW and PM zones give larger winner runs than W_OPEN or intraday levels. In RTH, the reverse.

## Models and inference

1. **WHO WINS**, a discrete-time competing-risks hazard (MNLogit per minute of the episode, day-clustered SE, contrast BREAK minus REJECT), as in row 453.
   - P1, P2 and P4 are the pre-specified contrasts, with Holm.
   - Each is judged against a placebo: the same model on fake zones at +-0.37 ADR20 (geometry control, cv-137).
2. **HOW FAR:** distributional regression of the winner's excursion.
   - Quantile regression (q 0.1 to 0.9) on the context and fight inputs at the resolution minute; a LightGBM quantile model as a challenger.
   - Baseline: the empirical quantiles by session x winner from the trailing LEARN data.
   - Skill = 1 minus (model pinball loss / baseline pinball loss), with a day-blocked bootstrap CI (hr-038).
3. **THE TRADE:** the frozen rule.
   - Trade every resolved episode whose forecast median excursion is at least 1.5 x the stop distance.
   - Controls:
     - the same trade on every resolved episode (no forecast);
     - a random-skip arm at the same trade rate;
     - a fixed 1:1 target.
   - By-day t, both halves, and the placebo.
4. **The human benchmark:** the user's replay picks (row 455). If the model cannot match the eye, the gap names the missing cues.

## Data, splits, looks

| Use | Data | Looks |
|---|---|---|
| LEARN (fit, choose) | NQ ticks 2023-03..2025-06 | explore looks, logged |
| CHECK | 2025-07..2026-12-10, one look for the frozen models and trade | the 2025-09..12 CHECK used by rows 445-453 overlaps it, so that reuse is declared |
| CONFIRM | NQ ticks 2016-09..2022-12, one look, frozen models | the trades-only inputs; VIX1D does not exist yet |
| FORWARD | from the build date: outcome_gate e-process (betting_block5, placebo_difference), bar 20, park at 270 sessions | the book inputs are judged here only |

## Power (to be finalised in the critique)

- Roughly 4-10 episodes a day over the two lists gives about 4,000 to 8,000 LEARN episodes and about 6,000+ CONFIRM.
- A who-wins contrast of about 4-5 percentage points is detectable per pattern at alpha 0.05 after Holm.
- For HOW FAR, a pinball skill of about 2-3% is detectable with day-block CIs.
- The trade: an MDE of about $5-8 a trade at an expected 1-3 trades a day.

## Next-step tree (co-022)

- **HOW FAR skill > 0 in CHECK and CONFIRM, and the trade passes:** forward log (like row 454), then Sim1 after the forward bar. The forecast also feeds stop / target width for the existing roster.
- **WHO WINS patterns confirmed, no money:** they feed the live read (phone card: "fight at PD_L, touch 2, hollow bounce: break more likely") and the picker cues.
- **Nothing beats baseline or placebo:** park, and state exactly what could not be shown (co-025). The user's eye (row 455) then becomes the main line.

## Build order

1. Episode builder (levels, zones, approach, touch numbering, resolution). Selftest on synthetic paths plus a hand check on 5 days, D01's hidden date included, outside the picker.
2. Fight-input builder from ticks, with a prefix-invariance test (cv-031 style: deleting later ticks changes nothing).
3. LEARN explore: the hazard and the quantile models. Freeze.
4. CHECK, then CONFIRM (one look each).
5. The forward logger and its board line.

## DESIGN AMENDMENT A (2026-12-11 09:21 by `date`, still before any outcome; J292 critique running on the first draft)

The user, ~09:20: "We see this on a high VIX1D day. Where is the BRK at this point? How is the RVOL? All these factors, the volume, all of it, is part of the
assessment: market levels, fighting. You can't look at it myopically, which is why I thought a tree model would help, but apparently it failed."

**1. Context inputs added**, all known before each decision time:
- **RVOL:** volume in the last 30 minutes and the session so far, each divided by the median of the same clock window over the prior 20 sessions.
- **Day range so far / ADR20:** the user's "wide-range day" read (D01 at 09:37: 0.53 of a 550-pt ADR20).
- **BRK state, the break-and-run rule's own clock:**
  - has the overnight range broken yet today, and which side;
  - has the IB range broken;
  - would the BRK trade be open now, and is it in heat or in profit, in units of its stop.
  - This uses the frozen rule (first break of the ON / IB edge with the prior close inside; entry the next open; D = the distance to the far edge; stop 0.25 D), computed on bars from history, not the live table. BRK only went live on 2026-12-07.
- The VIX1D / VIX value as a percentile of the trailing 60, not just the top-tercile flag.

**2. The tree is a main model, not a challenger.** The earlier tree models (rows 429 and 432) asked a different question: which way the next hour goes, at every moment, everywhere. They had many factors but no fight and no level. Here the same kind of model is used only at level fights:
- a LightGBM classifier for WHO WINS (BREAK vs REJECT at resolution);
- LightGBM quantile models for HOW FAR.

Both are fitted on LEARN with day-grouped cross-validation, then frozen. The hazard (MNLogit) stays as the interpretable check on the named patterns P1-P4. For every prediction, the tree's per-input contributions (SHAP) are kept, so the trader can see which factors drove it. That is the "whole picture" made readable.

**3. Overfitting guard for the tree:**
- capped depth and leaves;
- monotone constraints only where the mechanism is clear (none at first);
- an input-permutation leakage control (cv-007: a day-block LABEL permutation must collapse skill to about 0);
- the frozen model is judged once on CHECK and once on CONFIRM.

## DESIGN AMENDMENT B (2026-12-11 09:22, before any outcome)

The user: "It was the LLM model you just built". The model they meant is row 429, the next-move sequence model: a small sequence net plus LightGBM on the last 64 bars, predicting +1 ATR before -1 ATR at every bar, all hours.
- Its best cell, the 4h sequence net, made +$6.57 a trade on 205 fires (p 0.24, not significant). It is tracked forward as tracking-tournament entry T5.
- What it lacked, in the user's terms: the map (levels, the ON / IB ranges, BRK state, VIX1D, clock-matched RVOL) and the fight. It read a strip of recent bars, everywhere.

**Change:** the sequence model returns as a third learner here, reading the STORY OF THE FIGHT instead of a bar strip.
- **Input:** the episode's event sequence from the approach to the decision time. Events are:
  - the approach;
  - each touch;
  - each 30+ lot order (side, size);
  - each bounce off the zone, with its delta per point;
  - paired big orders;
  - each 1-minute RVOL step;
  - book pull / stack (2026+ only).
- **The context vector:** session, level, touch number, VIX1D percentile, day range / ADR20, BRK state, drift.
- **Targets:** the same two as the tree (WHO WINS; HOW FAR as quantiles).
- **Small model:** 1-2 layers; day-grouped CV; the same label-permutation control.
- **How the three learners are judged:** tree, sequence net and hazard compete on LEARN by day-grouped CV. ONE pre-named winner per target is frozen before CHECK, chosen by the lowest CV pinball / log loss. No pick after CHECK.

## DESIGN AMENDMENT C (2026-12-11 09:27): the J292 design critique, audited

Report: `scratch/hydrogen_queue_reports/J292.md`, from Gemini Hydrogen High, review-only.

Claude re-checked these key claims, all confirmed:
- the 97 replay-picker days span 2026-07-24..12-09, so D01 sits inside CHECK;
- the leg gaps in `leg_cadence.json` have a median of 79.5 min and a p75 of 224.75;
- row 456's thin RTH LONG_ONLY cells (78 / 132).

**ADOPTED**

1. **Zones:**
   - touch tolerance tol = max(4 ticks, 0.015 x ADR20);
   - levels merge within 2 x tol, with a zone span cap of 0.05 x ADR20;
   - touch = a bar range within [zone_lo - tol, zone_hi + tol].

   The 2-tick zone was finer than the data's resolution (hr-044).
2. **Approach and lock:**
   - D_init = 0.10 x ADR20 (from the session start, or after an unresolved episode expires);
   - D_retest = R after a resolved episode, so a fast double-tap like D01's counts as touch 2;
   - ONE active episode at a time across all zones (n_zones_within_R logged);
   - touch_day and touch_session both kept, plus prior_zone_outcome (BREAK / REJECT / NONE);
   - IB_H / IB_L are attached only from 10:30 and never split an open fight.
3. **Resolution and causality:**
   - R = max(12 ticks, 0.06 x ADR20), with sensitivity at 1.5 x R only (0.5 x R hits the 1-minute floor);
   - duration = resolution minute minus touch minute; duration 0 is kept and flagged, but excluded from the fight-input fits;
   - bubbles use only orders ending at or before decision minus 1 ms;
   - the contract-roll guards carry over from row 456;
   - HOW FAR and THE TRADE need at least 30 minutes to the session cut, and the censored share is reported.
4. **HOW FAR is measured from the tradeable entry:**
   - MFE_to_stop runs from open[j+1] + 1 tick in the winner's direction, until price trades tol past the loser's side of the zone (the trade's own stop), or 90 minutes;
   - a row whose entry is already past its stop is voided;
   - the zone-return MFE and the 30 / 60 / 90-minute returns are kept as descriptive extras.
5. **The trade:**
   - the stop is tol past the zone on the loser's side;
   - primary target = the forecast q50 clamped to [1.5 x stop, forecast q75];
   - 1.0 / 1.5 / 2.0 x stop fixed targets and a 60-90 minute trail are reported as descriptive arms, not tests.
6. **The hazard:** a flexible time term (spline of minutes into the fight); P1 / P2 stay 0 until completed; the cumulative incidence P(BREAK before 90 min) is reported.
7. **Partial pooling:**
   - L2-penalised (session x level family) deviations, tuned by day-grouped CV in LEARN;
   - min_data_in_leaf >= 100 plus L2 in LightGBM;
   - Empirical-Bayes shrinkage of cell estimates.
8. **ONE joint primary test: FULL vs CONTEXT-ONLY.**
   - CONTEXT-ONLY uses session, winner, clock, VIX1D, ADR20, range ratio, drift, RVOL and BRK state.
   - FULL adds the level and fight inputs.
   - It is judged on log-likelihood (WHO WINS), pinball skill q0.1-q0.9 (HOW FAR) and THE TRADE.
   - P1-P4 become leave-one-out ablations with 95% CIs, for both targets. They are no longer four separate pass / fail gates, so the user's patterns cannot each "die alone".
   - P2 uses the trailing p99 order size (not a fixed 30 lots), since sizes differ before 2023 (hr-003).
9. **The HOW FAR benchmarks:**
   - the trailing 120-day session x winner quantiles;
   - the CONTEXT-ONLY model;
   - +-0.37 x ADR20 fake zones.

   Trade controls: opposite side, shuffled target, random skip. Bootstrap = 3-5 day blocks.
10. **Hand checks:** use 5 early LEARN days (2023-04..2024-12). Never D01 or any of the 97 replay days. Any D01 comparison shown to the user stays at or before their cursor, and only once they have finished that day in the picker.
11. **Splits:**
    - LEARN 2023-03..2025-06 (fit, choose, freeze).
    - 2025-07..2026-12-10 is demoted to an internal sanity / VIX1D gate (rows 445-456 used it about 12 times). It is reported, but it is not the confirmation.
    - CONFIRM 2016-09..2022-12, one look: the sole historical confirmation, also split 2016-2019 vs 2020-2022, in R units and $.
    - FORWARD from the build date: outcome_gate betting_block5 + placebo_difference >= 5. Book and VIX1D inputs are confirmed here.

**NOT ADOPTED (hr-035: diagnosis taken, remedy adjusted)**

- **Modelling mid-range continuation fights as their own units.** That would rebuild the "box anywhere" unit that row 456 showed carries no information. Continuation stays an input (the flag plus its age). Mid-range units are a later, separate extension if the level unit works.
- **Lowering R to 0.05 x ADR20.** No reason was given. The 0.06 primary is kept, with the 12-tick floor added.

**Power, using J292's synthetic numbers:**
- about 2.5-4.5 resolved episodes a day;
- CONFIRM MDE about 4-5 pp on WHO WINS pooled, about $3-6 per day-mean on THE TRADE, and about 0.5-0.9% pinball skill;
- the demoted 2025-26 gate is underpowered (about 9-14 pp), which is one more reason it is not the confirmation.

## BUILD RECORD, STAGES 1-2 (2026-12-11, by `date`)

- **Stage 1, the episode finder** (`scripts/tape_state/level_fight.py`, selftest 8/8; hand check look 1220, 5 early LEARN days, none a replay day):
  - 126 episodes, 13-44 a day; 93% resolved; duration 0 in 2%.
  - An independent re-walk of every resolved episode against the minute bars (resolution close, first-event order, touch reach, entry = open[j+1] +- 1 tick) found 0 mismatches in 117.
  - Episodes run far denser than J292's synthetic 2.5-4.5 a day, because nearby zones chain (a BREAK of one zone often lands on the next one). n_zones_near and the continuation flag carry this, and the day-block bootstrap absorbs the within-day dependence.
- **Stage 2, the fight inputs** (`scripts/tape_state/level_fight_inputs.py`, selftest 10/10 on a synthetic fight; prefix invariance PASS on 916 real rows, two days each cut at 04:00 and 10:45, 0 missing, 0 differing):
  - Every signed input is in the BREAK frame (bd = -approach side).
  - Penetration and bounce start at the first tick that reaches the zone, not at the touch bar's start (a first draft counted the approach prices; fixed before any outcome was read).
  - BRK uses range_traverse.first_cross + globex_break_run.grid, the functions breakRunOrders.js ports. Short sessions come from the calendar, which the prefix test passes in.
  - The prior day's p99 order size is 12-15 lots on 2023-24 days, so P2's "big" is p99-relative as amendment C says (the user's 30+ lots sit around p99.7). The fixed 70-lot bubble imbalance is kept as its own input (B70_IMB).
- **LEARN build** started 09:41 (look 1221).

## DESIGN AMENDMENT D (2026-12-11 09:42 by `date`, before any fit or outcome summary): targets, decision times, learners, freezing

1. **WHO WINS target:** the episode's eventual winner, BREAK vs REJECT, predicted at every fight minute u from the inputs known at the end of u.
   - Unresolved (NONE) episodes are left out of the loss, with their share reported. Duration-0 episodes have no fight minute, so they drop out (amendment C).
   - Each episode carries total weight 1 (row weight 1 / its fight minutes), so long fights do not dominate.
   - Score = log loss under blocked cross-validation: 5 folds of whole calendar months (no random day folds, so neighbouring days never straddle a fold edge).
2. **HOW FAR target:** mfe_adr on resolution rows with to_cut_min >= 30, not void, duration >= 1, at quantiles 0.1..0.9 (9 levels).
   - Score = mean pinball loss over the 9 quantiles, same folds.
   - Rows ended by the session cut stay in, with their share reported.
3. **The three learners** (amendment B), with hyper-parameters fixed now and not tuned further:
   - **Tree:** LightGBM, num_leaves 15, max_depth 4, min_data_in_leaf 100, lambda_l2 10, learning_rate 0.03, feature_fraction 0.8, up to 1,000 rounds. Early stopping uses the last 20% of each training fold's days (time-ordered). WHO WINS is a binary classifier; HOW FAR is one quantile model per level.
   - **Hazard / linear:** WHO WINS = an MNLogit per fight minute (continue / BREAK / REJECT at the next minute) with a natural cubic spline of minutes into the fight (4 df). Its eventual P(BREAK first) holds the minute-u inputs fixed over the minutes left to 90 (constant-covariate cumulative incidence). HOW FAR = linear quantile regression. Both use standardised inputs, NaN replaced by the fold's training median plus a missing flag for any input more than 5% missing, and L2 0.01.
   - **Sequence net:** a GRU (1 layer, 32 hidden, dropout 0.2, Adam 1e-3, up to 30 epochs, early stopping as above, seed 457). It reads the episode's minute-by-minute input vectors from the touch to u, plus the context vector at the touch. WHO WINS is a sigmoid head at every step; HOW FAR is a 9-quantile head at the resolution step.
     - **Deviation from B, stated:** the fight's events (each big order, bounce, paired second, RVOL step) enter as their per-minute values and counts, not as a tick-time event stream. A tick-event version is a later variant only if the minute version beats the others.
4. **Winner per target:** the lowest CV loss among the three, named in the LEARN report. That learner is refit on all of LEARN and frozen (files plus golden rows) before any CHECK or CONFIRM row is built. No pick after CHECK.
   - Two frozen copies: WITH VIX_PCT and B70_IMB (the CHECK gate and forward), and WITHOUT them (CONFIRM 2016-22, where VIX1D does not exist and 70-lot orders mean a different size).
5. **Input sets:**
   - **CONTEXT-ONLY:** SESS, CLOCK, VIX_PCT, LOG_ADR, RANGE_RATIO, DRIFT_D, DRIFT_S, RVOL30, RVOL_S, BRK_ALIGN, BRK_STATUS, BRK_R, plus the winner for HOW FAR.
   - **FULL** adds the level inputs (F_*, N_NAMES, ZONE_W, TOUCH_N, PRIOR_OUT, N_ZONES_NEAR, MIN_SINCE, CONT, CONT_AGE, APPR_*) and the fight inputs (LOGT, OI_EP, IA15, HX15, FA15, VPIN15, ROUNDS, SQUEEZE, PEN_BRK, PEN_REJ, POS, BOUNCE_*, PREV_BOUNCE_*, ABSORB, ABS_NET, BIG_IMB, BIG_N, PAIRED, B70_IMB, VOL_EP, ES_REL).
   - **Ablation groups** (leave one group out, refit by CV, delta loss with a 95% 5-day-block bootstrap CI):
     - P1 = BOUNCE_OI, BOUNCE_PTS, PREV_BOUNCE_OI, PREV_BOUNCE_PTS;
     - P2 = PAIRED, BIG_IMB, BIG_N, B70_IMB;
     - P3 = CONT, CONT_AGE;
     - P4 = the F_* level-family flags.
6. **Controls in LEARN:**
   - an episode-level label permutation (all minutes of an episode get one shuffled label), whose CV skill must collapse to about 0 (cv-007);
   - the trailing 120-day session x winner quantile baseline (HOW FAR) and the trailing 120-day session BREAK share (WHO WINS);
   - fake zones: every level shifted +0.37 and -0.37 ADR20 (row 456's SHIFT), built and scored identically. The real-zone FULL-over-CONTEXT gain must exceed the fake-zone gain (a CI on the difference).
7. **Primary verdict (CONFIRM, one look):** HOW FAR pinball skill of FULL over CONTEXT-ONLY, with a 5-day-block bootstrap 95% CI lower bound > 0, and greater than the fake-zone skill.
   - WHO WINS delta log loss and THE TRADE (amendment C rule; by-day t, both halves 2016-19 / 2020-22, the controls) are co-primary for the money decision.
   - The next-step tree above is unchanged.

## DESIGN AMENDMENT E (2026-12-11 09:53 by `date`; written after the first tree CV summary, before any geometry, minute-split, fake-zone, hazard or GRU result)

**What was seen:** tree CV only (look 1224).
- WHO WINS: FULL vs CONTEXT-ONLY log-loss skill +25.0% (CI 24.1-26.0%); label permutation about 0.
- HOW FAR: FULL vs CONTEXT-ONLY pinball skill +0.66% (CI 0.47-0.86%); q10-q90 coverage 79%.
- 13,910 resolved WHO episodes; 40.0% BREAK.

**Why the WHO number is not yet evidence:** FULL contains price-position inputs (POS, PEN_BRK, PEN_REJ, LOGT). Late in a fight, price already sits near the BREAK or REJECT line, so "near the line, so it crosses the line" is geometry (cv-137), not the fight.

**Added now:**
1. **GEOMETRY baseline:** CONTEXT-ONLY + POS, PEN_BRK, PEN_REJ, LOGT, the same learner. The fight's value = FULL vs GEOMETRY. This is the comparison that counts for WHO WINS. FULL vs CONTEXT is kept, but reported as an upper bound only.
2. **WHO WINS by fight minute m** (0, 1-2, 3-5, 6-15, 16+), FULL vs GEOMETRY in each. The decision that matters to a trader is an EARLY one (m <= 5), before geometry has decided the fight.
3. **The fake-zone placebo** (amendment D) is run on FULL vs GEOMETRY as well.
4. **An early-entry trade variant** (development, LEARN only). The user enters during the fight, not after a 0.06-ADR move away:
   - at the first minute m <= 5 where the frozen WHO forecast gives P(side) >= a threshold, enter that side at the next open;
   - stop tol past the zone on the other side; target from the HOW FAR forecast, floored at 1.5 x stop; 90 minutes;
   - threshold grid {0.60, 0.65, 0.70, 0.75}, by side.
5. **Exploration budget on LEARN** (the user, 09:52: "look at different angles, tweak numbers, try it"):
   - any variant may be tried on LEARN, each logged as an explore look;
   - every variant tried is listed in a `variants` table in the LEARN report (no silent drops);
   - CONFIRM 2016-22 stays sealed. It gets ONE look at no more than 4 frozen variants, named before the look, Holm at 0.10 across them;
   - the 2025-07..2026-12 sanity gate is used once, on the same named variants.

## LEARN EXPLORE RESULTS UNDER AMENDMENT E (2026-12-11 10:03 by `date`; looks 1224-1231; LEARN 2023-03..2025-06 only, nothing sealed touched)

1. **The fight adds nothing to WHO WINS beyond price position** (look 1225, tree, blocked month CV).
   - FULL vs GEOMETRY log-loss skill, by fight minute:
     - m0 -0.09% (CI -0.27 to +0.09);
     - m1-2 -0.09%;
     - m3-5 -0.11%;
     - m6-15 -0.10%;
     - m16+ -0.43%;
     - all -0.21% (CI -0.43 to +0.02).
   - GEOMETRY vs constant grows from 1.0% at m0 to 24.5% at m16+: the +25% of look 1224 was geometry (cv-137).
   - HOW FAR FULL vs GEOMETRY +0.13% (CI -0.01 to +0.28).
2. **Subsets (look 1226, OOF splits, early minutes m <= 5):**
   - FULL vs GEOMETRY sits inside about +-0.3% in RTH, GLX, touch 1, touch >= 2, touch >= 2 after a REJECT, VIX top tercile, PD/PW/PM zones, ON/IB zones and PAIRED >= 1.
   - RVOL30 > 1.3 gives +0.40% (CI +0.08 to +0.71), 1 of 11 cuts, so it is not read as a finding.
   - **P1 direct** (the user's D01 read): on touch >= 2 after a REJECT, a hollow prior bounce (bottom-third OI) breaks 39.3% (n 2,114) vs a strong prior bounce 39.2% (n 2,114); difference CI -3.0 to +3.3 pp.
3. **Real levels hold no more than random prices** (looks 1227-1229, 5-day-block CIs):
   - Fake zones at +-0.37 ADR20: 61.0% real hold vs 61.3% fake (CI -1.3 to +0.5 pp).
   - Fakes at least 0.06 ADR20 from any real level: 61.0% vs 60.9% (CI -1.2 to +1.3).
   - Isolated real vs clean fake at 0.10 ADR20: 61.3% vs 60.2% (CI -0.7 to +2.8).
   - By family, only PW was positive (+2.4 pp, CI +0.2 to +4.5), 1 of 7 families with no multiplicity correction.
   - The 61% is the measuring stick: touch detection sits about tol on the approach side, so a driftless walk rejects with probability (R + tol) / 2R, about 0.62.
   - **SCALE SWEEP (look 1229):** real vs clean-fake hold at R = 0.06 / 0.10 / 0.15 / 0.25 ADR20 (90 / 120 / 180 / 240 min):
     - differences +0.1, -1.5, -1.6 and -1.0 pp, every CI covering 0;
     - the hold rate falls toward 50% as R grows (61.0 -> 57.0 -> 54.6 -> 51.9%), as geometry predicts.
4. **Run size after resolution** (look 1231): mean MFE_to_stop 0.137 ADR20 real vs 0.139 fake (CI -0.006 to +0.001). BREAK-only: real runs slightly SHORTER (CI -0.010 to -0.0002). Median MFE 0.081 ADR20 is below the median stop of 0.091.

**Reading (what could not be shown, co-025):**
- On NQ 2023-03..2025-06, at 1-minute resolution and fight scales of 0.06-0.25 ADR20, this level set (PD / PW / PM / W_OPEN / ON / IB / RTH_OPEN) does not change WHO WINS, the hold rate or the run size versus random prices.
- Trades-only fight inputs (flow, big orders both sides, bounce hollowness, absorption, VPIN, rounds) add nothing beyond price position.
- NOT shown either way:
  - the BOOK (pull / stack at the zone, the user's own stated missing cue; 2026-07+ only);
  - sub-minute timing;
  - levels outside this list (volume-profile nodes of longer windows, round numbers, prior swing pivots row 456 covered only for box breaks);
  - the hazard / GRU learners (running).
- Not retired. The next angle is the book at the zone.

## DESIGN AMENDMENT F (2026-12-11 10:11 by `date`, before any result): PROFILE SHELVES as levels (the user's D02 read)

**The read:** on picker D02, the 09:30 flush stopped and fought at the edge of a thin overnight zone. Overnight volume per 5 pts was 65-235 lots at 20,270-20,285 against 430-660 at 20,240-20,260. That is a shelf where the overnight did business. None of the listed levels was within 90 pts.
- The user, 10:10: "This is a great observation ... sitting on a shelf where the overnight did real business."
- The level list of looks 1227-1231 never contained volume-profile structure beyond prior-RTH / prior-week POC / VAH / VAL.

**Levels (causal):**
- **ONP** = the overnight profile (18:00-09:29, minute volume spread evenly across each bar's high-low range, hr-021), used in RTH only.
- **PDP** = the prior RTH session's profile (same contract), used in both sessions.
- **Profile:** tick bins, smoothed with a triangular kernel of half-width 0.01 ADR20.
- **Shelf** = a run of bins at or above the profile's own median (non-zero bins), at least 0.02 ADR20 long.
- **Edges** = each shelf's lower and upper boundary, each tagged with its THIN side (the side outside the shelf).
- Edges within 0.02 ADR20 of the profile's own high / low are dropped (those are ON_H / ON_L / PD_H / PD_L, already tested).

**Unit and outcomes:** unchanged from amendment C (stage 1 episode finder, R = 0.06 ADR20, 90 minutes, tol, one active episode at a time), with zones from these edges only.
- **FROM_THIN** = the approach arrives through the thin side.

**Tests** (LEARN 2023-03..2025-06; 5-day-block 95% CIs; fakes = every edge shifted +-0.37 ADR20, kept only if at least 0.06 ADR20 from every real edge; the thin tag moves with the edge):
- **H1 (the user's read):** FROM_THIN edges hold (REJECT) more than clean fakes, ONP in RTH.
- **H2:** the same for PDP, RTH and GLX separately.
- **Described:** FROM_THICK holds; fight duration; run size after resolution.
- **Pass on LEARN:** the H1 difference CI lower bound > 0. A pass names H1 as one of the at most 4 CONFIRM variants (amendment E). A miss: the D02 read is reported as not shown at this unit, and the book angle continues.

**AMENDMENT F REVISION** (2026-12-11 10:15, before any outcome; only D02's levels were printed): the global-median shelf found no edge at D02's own shelf. With ADR20 at 1,078 and a 650-pt night, the 20,240-20,260 shelf sits below the night's median, because the read is a LOCAL contrast.

Replaced by a contrast-edge detector:
- r(x) = log(mean volume in (x, x + w] / mean volume in [x - w, x)), w = 0.02 ADR20, on the profile smoothed with half-width 0.005 ADR20;
- edges = local extrema of |r| (suppression within w), in the top 5% of that profile's own |r| and at least log 2;
- the thin side = the low-volume side.

Everything else in F is unchanged.

**AMENDMENT F RESULT** (look 1232; post-hoc look 1233):
- **H1 NOT SHOWN.** ONP edges in RTH, approached from the thin side, hold 57.7% (n 1,414) vs 61.3% at clean fakes (CI -7.6 to +0.2 pp): less, not more.
- **H2 NOT SHOWN.** PDP from the thin side: RTH +2.0 (CI -1.8 to +5.9), GLX -4.6 (CI -10.2 to +0.8).
- **Post-hoc:** all shelf edges pooled, price goes THROUGH 2.0 pp more often than at random prices (CI -3.5 to -0.5). That is -3.8 pp in the first half of LEARN and -0.9 in the second (fading).
- Run size after resolution is slightly smaller at real edges.
- **Reading:** a shelf edge is not a wall. If anything, price is drawn through it (value attracts: arriving from thin volume, price tends to enter the node). The effect is small (about 2 pp) and fading.
- The detector reproduced D02's shelf exactly (edge 20,266.75, thin above; the tussle low printed 1 tick above it). The read was right about WHERE the fight would be, but at this unit the location carries no edge on who wins.

## DESIGN AMENDMENT G (2026-12-11 10:16 by `date`, before any result): LEVEL MEMORY, "what happened last time price was here" (the user, 10:15)

**Source:** D02's overnight story at the shelf (no data after the cursor). The evening rally paused 32 min on the shelf (4,439 lots, delta +153), then left UP fast through the thin zone (8 min) and never returned for 12 h. The 09:30 flush came back to the top of that launch pad.
- The user: "Way to recall what happened earlier in the overnight in the business that was conducted at that level? That's good context."

**Memory of a zone at an episode's touch t** (minute bars of the previous and the current session only; band = [lo - tol, hi + tol]):
- **j_far** = the latest minute before t whose bar lies wholly at least R outside the band (the excursion the approach came from).
- **j_last** = the latest minute before j_far whose bar reaches the band: the end of the LAST VISIT. None in the window = NONE.
- **The visit** runs back from j_last while bars reach the band, allowing gaps up to 10 minutes during which price stays within R of the band.
- **ENTRY side** = the side of the last minute before the visit that lay at least R outside the band. **DEPARTURE side** = the side at j_far, which equals the current approach side by construction.
- **KIND:**
  - CONT = entered and left on opposite sides (price passed through and paused: D02);
  - REV = entered and left on the same side (price turned there);
  - EDGE = the visit starts at the window start (unknown entry).
- **Also recorded:**
  - DWELL = visit minutes, plus the visit's volume relative to the window's median minute volume;
  - DEPART = minutes from j_last to the first later minute at least R outside the band (launch speed; corrected in the selftest before any run, from j_far);
  - AGE = t - j_last.

**Tests** (LEARN, real list-level episodes AND fake-zone episodes pooled, because memory is a property of any price; hold = REJECT share; 5-day-block 95% CIs):
- **G1 (primary):** REV memory holds more than CONT memory.
- **G2:** a FAST departure (DEPART in its bottom tercile: a launch) holds more than a SLOW one (top tercile).
- **Described:**
  - REV / CONT vs NONE;
  - DWELL terciles;
  - touch_n == 1 only (memory reaching back to the overnight / prior day, the D02 case);
  - real vs fake zones separately.
- **Pass:** a CI lower bound > 0 on LEARN names the feature for the stage-3 inputs and as a CONFIRM candidate (amendment E). A miss is reported as not shown at this unit.
- Delta during the visit needs ticks and is a v2 only if G1 or G2 shows something.

**AMENDMENT G RESULT** (looks 1234-1236; 1235 is a re-run to save the episode key, identical numbers):
- **G1 NOT SHOWN.** REV 60.9% (n 20,732) vs CONT 61.5% (n 15,431), CI -1.7 to +0.4 pp.
- **G2 REVERSED.** A fast launch (<= 3 min) holds 60.6% vs a slow drift away (>= 7 min) 62.6%, CI -3.1 to -0.8 pp. Where price left fast, it goes back through more often: the same direction as amendment F's post-hoc lean (price drawn through shelf edges).
- **Described:**
  - touch 1 REV vs CONT -2.7 pp (CI -5.4 to -0.0);
  - D02-type touch-1 CONT, fast vs slow launch, -3.1 (CI -7.4 to +1.5);
  - real and fake zones alike; RTH and GLX alike.
- **In the tree:**
  - GEOM+MEM vs GEOM: WHO -0.12% (CI -0.21 to -0.03);
  - FULL+MEM vs FULL: WHO +0.08% (CI 0.00 to +0.16);
  - HOW FAR +0.01%.
- **Reading:** the memory of a level shifts the outcome by 3 pp or less. That is real context for a story, not an edge.

## AMENDMENT H (2026-12-11 10:31 ET from `date`; written before any round-number episode was built or looked at): ROUND NUMBERS AS TUSSLE AREAS

**The user's claim** (12-11, after D02): "round numbers like 300s, 200s, 500s tend to be tussle areas as well if there happens to be one there."
- On D02 the page's disguised "20300" was not a real round number. The real 500-multiple sat at displayed ~20291, inside the circled fight.

**What is already known:** row 120 (looks 354, 355) found no difference in DIRECTIONAL reaction at the 100-point grid vs a shifted grid in RTH (informative null). It never measured the TUSSLE itself, i.e. how long price stays and fights at the line. That is the new outcome here.

**Grids** (real prices; the same episode machine as stage 1, `level_fight.find_episodes`, with identical tol / R / arming / HOLD; one arm per run, so arms never block each other):
- **ROUND** = multiples of 100 points.
- **PLACEBO** = the same grid shifted by +37 and by +63 (row 120's convention; it avoids 25 / 50 multiples). The two shifts are pooled.
- Lines are kept within the prior session's last close +- 3 ADR20 (causal).
- Globex evening on another contract is excluded (the stage-1 roll guard).

**Outcome:** TUSSLE15 = an episode that does NOT resolve (no close R beyond either side) within 15 minutes of the touch.
- Only touches with at least 15 minutes left before the session cut count.

**Tests** (LEARN 2023-03-07..2025-06-30; 5-day-block bootstrap 95% CIs over trade dates, 2,000 resamples):
- **H1 (primary):** the TUSSLE15 share is higher at ROUND than at PLACEBO.
- **H2:** the hold rate (REJECT share of the resolved) is higher at ROUND than at PLACEBO.
- **H3:** among stage-1 REAL list-level episodes, those whose zone [lo - tol, hi + tol] contains a 100-multiple ("if there happens to be one there") vs those that don't, on TUSSLE15 and on hold.
  - This is confounded by zone width, so it is also reported on single-price zones (lo == hi) only.
- **Described:**
  - 500-multiples (1000s included) vs the other 100s;
  - RTH vs GLX (hr-002);
  - touch 1 vs later touches;
  - first vs second half of LEARN;
  - minutes to resolve (capped at the minutes available);
  - zone crossings (closes switching side of the line in the first 15 min);
  - volume in the first 15 min relative to the day's median minute so far.

**Pass:** an H1 or H3 CI lower bound > 0 names ROUND as a stage-3 input and a CONFIRM candidate (amendment E rules). A miss is reported as not shown at this unit, with its MDE.

**Display, not a test:** the picker's per-day price offset becomes a multiple of 1000 points, so the round numbers on the page are real round numbers. The level stays hidden beyond the thousands.

**AMENDMENT H RESULT** (look 1237; 10,556 ROUND and 21,040 PLACEBO episodes; claim level_fight_round_numbers_tussle_20261211):
- **H1 NOT SHOWN (informative null).** TUSSLE15 at ROUND 25.7% vs PLACEBO 25.8%, diff -0.1 pp, CI -1.4 to +1.2 (MDE about 1.8 pp).
  - Minutes to resolve (median 6 / 6), line crossings (1.63 / 1.58) and the volume ratio (176.6 / 176.6) are the same at both.
- **H2 NOT SHOWN.** Hold 60.1% vs 61.1%, CI -2.2 to +0.4.
- **H3 NOT SHOWN.**
  - Real levels containing a 100: tussle +1.6 pp (CI -1.9 to +5.6), hold -1.4 (CI -4.1 to +1.4).
  - Single-price zones: -1.0 / -1.1.
- **Described:**
  - 500s: tussle +1.2 (CI -1.5 to +3.8).
  - RTH: identical.
  - **GLX round lines hold LESS**, 60.2% vs 63.3% (CI -5.0 to -1.2): price goes through round numbers more overnight. Not counted (one of several described cuts).
  - The two halves of LEARN disagree (+2.2, then -1.4).
- **Reading:** a round number is an ordinary place for a fight, neither more nor less of one. On D02 / D03 the round lines coincided with fights that had other causes (an overnight shelf edge, the bounce box).

## AMENDMENT I (2026-12-11 10:38 ET from `date`; written before any area episode was built): ROUND NUMBERS AS A TUSSLE *AREA*, not a point

**The user's correction** (after amendment H): "it's not like price just stays at 500 or 300, but the tussle sort of happens in that area ... it shoots over it, it comes back around back and forth."
- Amendment H's area was narrow: price may swing about +-20 pt around the line, and a close R (about 16 pt) clear of the zone ends the fight.
- The user's fights are wider: about 67 pt on D02 (-24 / +43 around the 500 line) and about 85 pt on D03.
- With 100-lines every 100 pt, a +-40 pt area covers about 80% of all prices. So the fair test of an AREA is on the 500 grid (500s, 1000s included).

**Event:**
- **Lines:** a 500-multiple p. **Placebo lines:** p + 137, p + 263 and p + 363 (none a multiple of 25), pooled. Lines are kept within the prior close +- 3 ADR20.
- **Area:** p +- W with W = 0.12 x ADR20 (primary; about 32 pt at the median ADR).
- **Entry:** a minute bar whose range reaches the area, after a close at least W + 0.05 ADR away. Approach side = that close's side.
- **Window:** the next 60 minutes from the entry minute (inclusive). Only entries with at least 60 minutes before the session cut count. After the window or an exit, the line re-arms only after a close at least W + 0.05 ADR away.
- **Outcomes per event:**
  - **DWELL60 (primary)** = minutes out of the 60 whose close is inside the area;
  - **CROSS60** = changes of side of the line (closes above vs below p);
  - **EXIT** = the first close at least W + R beyond the line (R = max(12 ticks, 0.06 ADR)), its minute and its direction: THROUGH (beyond the far side) vs BACK (the approach side); none within 60 minutes = STAYED.

**Tests** (LEARN 2023-03-07..2025-06-30, 5-day-block bootstrap 95% CIs over dates, 2,000 resamples):
- **I1 (primary):** mean DWELL60 at 500-lines minus PLACEBO.
- **I2:** mean CROSS60, same comparison.
- **I3:** the THROUGH share of exits, same comparison (does the area hold or get crossed).
- **Described:**
  - W = 0.08 and 0.16 ADR;
  - 1000s vs other 500s;
  - RTH vs GLX;
  - halves of LEARN;
  - the 100-grid vs a +50 placebo at W = 0.06 ADR (narrow enough that the areas don't overlap at most ADRs).

**Pass:** an I1 CI lower bound > 0 names "inside a 500 area" as a stage-3 input and a CONFIRM candidate. A miss is reported as not shown, with its MDE.

## AMENDMENT J (2026-12-11 10:40 ET from `date`; written before any post-break path was computed): THE SKID (a "break" that backs up to the level)

**The user's picture** (12-11): "a car going full speed towards a stop sign ... hits the brake ... skid[s] past the stop sign quite a bit and then [has] to back up; that's kind of how the tussle works ... it happened at this round number or this level, but not exactly at that pinpoint level."
- **The stage-1 risk:** BREAK = the first close R beyond the far edge. A skid that backs up is then labelled a BREAK (sellers / buyers won), which would scramble the who-wins target.

**Population:** stage-1 BREAK episodes.
- REAL = `learn_episodes`.
- FAKE = `learn_fake+0.37` and `learn_fake-0.37`, pooled.
- ROUND vs PLACEBO = amendment H's `rounds_learn.parquet` BREAKs.
- With approach side s and the zone [lo, hi], the FAR edge is the one the break went through.

**Outcomes** (minute closes after the break minute t_res, up to 30 minutes, stopping at the session cut):
- **RETURN30:** a close back at or across the far edge, i.e. price backs up to the stop sign.
- **RECLAIM30:** a close at least R beyond the NEAR edge on the approach side (the break fully failed).
- **SKID:** the maximum excursion beyond the far edge before the first return, in ADR, for the RETURN30 events only.
- **APPROACH SPEED:** |c[t-1] - c[t-11]| / 10 in ADR per minute (the 10 minutes before the touch; causal).

**Tests** (LEARN, 5-day-block bootstrap 95% CIs over dates, 2,000 resamples):
- **J1 (primary):** RETURN30, REAL minus FAKE.
- **J2:** RECLAIM30, REAL minus FAKE.
- **J3:** RETURN30, ROUND minus PLACEBO.
- **Described:**
  - the base RETURN30 rate itself (how often any "break" is a skid, real or not);
  - SKID depth by approach-speed tercile (does a faster approach skid further), REAL and FAKE;
  - RTH vs GLX;
  - the mirror case for REJECTs (a bounce that comes back to the level within 30 minutes).

**Next step, whatever J1 shows:** if the base RETURN30 rate is high (> 30%), a stage-1 label variant is built with outcome tri-state WIN_HELD / SKID / NONE. Under it, a BREAK counts only if no RETURN30 happens; a skid counts as still fighting. The who-wins tree (GEOM vs FULL, amendment E's comparison) is then re-run on that label, as a new LEARN look. A pass there is a CONFIRM candidate.

## AMENDMENT K (2026-12-11 10:43 ET from `date`; written before J's results and before any overshoot was computed): THE OVERSHOOT MODEL (how far the car skids, from how it comes in)

**The user** (12-11): "study how far these levels overshoot, maybe develop some velocity trajectory as it comes in so that you don't stop out or enter too soon when the level overshoots like a car at a stop sign."

**Target, per stage-1 touch** (REAL episodes; the FAKE ones are run alongside as the placebo):
- Start at the touch minute t. Let s be the approach side and [lo, hi] the zone.
- **BACKUP** = the first minute u in (t, t + 60] whose close is back on the approach side of the NEAR edge (s * (c[u] - near) >= 0, the car back at the sign) AFTER price has gone past the FAR edge. Or, if price never went past the far edge, after the touch itself.
- **OVERSHOOT** = the maximum excursion beyond the far edge from t until BACKUP, in ADR (0 when it never crossed).
- No BACKUP within 60 minutes = **WENT THROUGH** (censored).

**Causal inputs at the touch** (minute bars ending before t, cv-118; volume from those bars):
- approach speed over 5 / 10 / 30 min (|close change| / minutes / ADR);
- acceleration = the 5-min speed minus the speed of the 5 minutes before;
- straightness = net move / path length over 10 min;
- approach volume over 10 min relative to the same-session median;
- distance travelled since the last 30-min swing extreme (ADR);
- the GEOM set (amendment E: CTX + POS, PEN, LOGT at the touch);
- the zone kind (list level / round / shelf flags where known).

**Models** (fixed hyperparameters as amendment D; blocked month CV on LEARN):
- **(a) P(BACKUP within 60):** LightGBM binary, TRAJECTORY + GEOM vs GEOM alone.
- **(b) OVERSHOOT quantiles** q50 / q80 / q90 given BACKUP: LightGBM quantile, TRAJECTORY + GEOM vs GEOM vs the unconditional rolling quantile.
- **K1 (primary):** the q80 pinball loss of (b), TRAJECTORY + GEOM vs GEOM. The day-block CI of the per-day loss difference must lie below 0.
- **K2:** the coverage of the q80 / q90 predictions (calibration, within +-3 pp).

**Trade test** (only if K1 passes; same episodes, ticks for fills; per-trade P&L in points minus $4 round trip at MNQ; hr-042 controls):
- **(i) BASE fade:** enter at the touch, stop tol past the far edge (stage-1 geometry).
- **(ii) SKID-AWARE fade:** a resting limit at the far edge + predicted q50 OVERSHOOT; stop at predicted q90 + tol; target back at the near edge.
- **(iii) ENTRY-ONLY control:** (ii)'s entry with (i)'s fixed stop distance, scaled.
- **(iv) Placebo:** (ii) on FAKE zones.
- **Pass:** (ii) beats both (i) and (iii) on day-blocked mean points with CI > 0, and beats (iv).
- RTH and GLX are reported separately (hr-002 / hr-039).

**Order:** J first (does the skid exist beyond random?). K runs in any case: the overshoot distribution is useful for stop placement even if levels are no different from random prices.

**AMENDMENT J RESULT** (look 1239; claim level_fight_skid_20261211):
- **Base rate:** 45.4% of stage-1 BREAKs at real levels back up to the level within 30 min, and 23.4% fully reclaim.
  - Fake zones: 46.5% / 24.4%. Round: 48.8%. Placebo: 46.9%.
  - RTH 51%, GLX 32%.
- **J1 NOT SHOWN:** real minus fake RETURN30 -1.1 pp (CI -2.4 to +0.3).
- **J2 NOT SHOWN:** -1.0 (CI -2.2 to +0.2).
- **J3 NOT SHOWN (borderline):** round minus placebo +2.0 (CI -0.0 to +3.9).
- **Speed:** the faster the approach, the more back-ups (slow / mid / fast tercile 40 / 44 / 52%) and the longer the median skid (0.106 / 0.107 / 0.122 ADR). Real and fake zones show the same thing.
- **Mirror:** 44% of REJECT bounces come back to the level within 30 minutes (fake 45%).
- **Reading:** the user's stop-sign picture describes price motion near ANY price, levels included. The who-wins label is about half skids.
  - The next step is triggered (base rate > 30%): the tri-state label (WIN_HELD / SKID / NONE), then re-run the who-wins tree on it.
  - Amendment K (the overshoot model) goes ahead.

**AMENDMENT I RESULT** (look 1238; 1,058 ROUND-area and 3,092 PLACEBO-area events; claim level_fight_round_area_20261211):
- **I1 NOT SHOWN.** Minutes inside the area: 26.9 vs 25.6 of 60, +1.3 (CI -0.3 to +2.9).
- **I2 NOT SHOWN.** Side changes 1.46 vs 1.42 (CI -0.15 to +0.22).
- **I3 NOT SHOWN.** Through share 11.4% vs 11.2%.
- **Area width:** W 0.08 / 0.16 ADR give +0.8 / -0.4 min.
- **Described leans:**
  - GLX 500 areas: +3.1 min (CI +0.5 to +5.8); RTH +0.0.
  - The 100-grid at +-0.06 ADR crosses slightly more (+0.13 side changes, CI +0.005 to +0.256), dwell +0.6 min (CI -0.1 to +1.2).
- **Reading:** taken as an area, a round number is at most a small overnight lingering effect.

**AMENDMENT J follow-up spec** (written before the re-run; the time is from `date` above this block in the session log):
- **Labels per REAL episode** (J's RETURN30, mirror included; episodes without a 30-minute verdict are dropped):
  - HELD_BREAK = BREAK and no return;
  - HELD_REJECT = REJECT and no return;
  - SKID = either kind with a return.
- **Targets on the stage-1 WHO rows** (fight minutes u up to the first resolution, episode-weighted; the inputs are unchanged and causal at u):
  - **(T1)** held-only: P(HELD_BREAK) among HELD episodes;
  - **(T2)** P(SKID) among all resolved episodes.
- **Learner and comparison:** the tree, blocked month CV, FULL vs GEOM; also CTX vs GEOM. The day-block CI of the log-loss gain is the verdict for each target.
- **Pass:** a FULL vs GEOM CI lower bound > 0 on T1 or T2 names the target as the stage-3 who-wins label going forward, and a CONFIRM candidate.

## AMENDMENT L (2026-12-11 10:46 ET from `date`; written before any post-backup path was computed): THE SECOND ATTEMPT (overshoot -> small recoil -> push again)

**The user** (12-11): "very often it overshoots and then there's a small recoil effect in the opposite direction and then tries to push back down again and then that's where the battle is as well on the second attempt down or up, but discounting it at the first overshoot isn't gonna work." This is a STUDY (what happens, who wins attempt 2), not a trade rule.

**Sequence** (per stage-1 touch with amendment K's BACKUP after an overshoot > 0, i.e. price went past the far edge and came back; side s; zone [lo, hi]; R as stage 1):
- **ATTEMPT 1** = the touch -> skid -> BACKUP (first close back on the approach side of the near edge).
- **RECOIL** = the excursion on the approach side beyond the near edge after BACKUP. **ESCAPED** = the recoil reaches 2R before price returns: the approach side won outright, and there is no second attempt.
- **ATTEMPT 2** = the first minute within 30 min after BACKUP whose bar reaches the near edge again before ESCAPED. None within 30 min = DRIFTED.
- **Attempt-2 outcome**, from its start, up to 60 min:
  - BREAK2 = a close R beyond the far edge;
  - REJECT2 = a close R beyond the near edge on the approach side, whichever comes first; else NONE2.
  - HELD versions: BREAK2 or REJECT2 with no close back to the level within the next 30 min (J's definition).
- **Attempt-1 comparison:** the stage-1 resolution of the same touch, and its J-held version.

**Tests** (LEARN; REAL = learn_episodes, FAKE = the +-0.37 fakes pooled; 5-day-block 95% CIs):
- **L1 (primary):** the ATTEMPT-2 share (an attempt 2 happens, vs ESCAPED / DRIFTED), REAL minus FAKE.
- **L2:** the held-BREAK2 share among attempt-2 resolutions, REAL minus FAKE (does the level decide attempt 2 differently from a random price).
- **L3:** the fight length of attempt 2 (minutes to resolve, NONE2 = 60) vs attempt 1 (stage-1 duration), within REAL. Is attempt 2 "where the battle is"?
- **Described** (study, the user's mechanics):
  - BREAK2 share by overshoot-depth tercile, by recoil-size tercile, and by minutes from BACKUP to attempt 2;
  - the attempt-2 approach speed (10 min) relative to attempt 1's (a weaker second push);
  - RTH vs GLX;
  - round 500 areas vs not.
- **Pass:** an L1 or L2 CI lower bound > 0 makes "attempt 2" a stage-3 episode type (its own row in the who-wins data). The described splits feed the overshoot model's inputs either way.

**AMENDMENT L RESULT** (look 1243; 6,186 REAL and 10,496 FAKE skid-and-backup touches; claim level_fight_second_attempt_20261211):
- **The sequence is the norm.** An ATTEMPT 2 follows 82.5% of the time; the recoil runs away (ESCAPED) 15%, DRIFTED 2%.
- **L1 NOT SHOWN:** real minus fake +0.2 pp (CI -0.9 to +1.1).
- **L2 NOT SHOWN:** held BREAK2 48.4% vs 49.3% (CI -3.1 to +1.2).
  - Raw BREAK2 is -1.8 pp at real levels (CI -3.3 to -0.3; RTH -2.0, CI -3.9 to -0.2): real levels defend attempt 2 slightly better (described lean).
- **L3 REVERSED:** attempt 2 resolves 1.8 min FASTER than attempt 1 (CI -2.1 to -1.6).
- **Described:** overshoot depth, recoil size, gap and the 2nd / 1st push speed ratio all move the BREAK2 share by 1.5 pp or less.
  - The recoil is often zero: a third of attempt 2s are price chopping on the level.
  - Round 500 areas: -1.5 (CI -5.2 to +2.2).
- **Reading:** the user's sequence describes how price moves. From price shape alone, who wins attempt 2 is a coin flip. The tape at attempt 2 is the next measurement.

**AMENDMENT J FOLLOW-UP RESULT** (look 1240):
- **T1 (held break vs held reject, 7,227 episodes):** FULL vs GEOM skill +0.29% (CI +0.004 to +0.59). That is a formal pass by the written rule, but the lower bound is at 0.
  - On the original label it was -0.21% (CI -0.43 to +0.02).
  - GEOM vs the constant: +27%.
- **T2 (skid vs held, 12,878 episodes):** FULL vs GEOM -0.06% (CI -0.31 to +0.19).
  - Geometry predicts skids somewhat (GEOM vs the constant +5.2%, CI +4.6 to +5.8). The fight inputs add nothing.

**T1 AUDIT** (10:52 ET from `date`, written before it runs; hope-then-kill rule: audit before reporting):
- **(a)** Out-of-fold FULL / GEOM predictions are saved, with the day-block CI of the gain in each half of LEARN.
- **(b)** The same T1 on the FAKE zones (+-0.37, held labels from J's FAKE rows; (td, t) keys shared by the two shifts are dropped as ambiguous).
- **(c)** The gain by fight minute (m = 0-2, 3-9, 10+).
- **(d)** Leave-one-group-out (P1-P4).
- **T1 stands as a stage-3 label** only if (a) is positive in both halves and (b)'s fake gain is clearly smaller than the real one. Otherwise it is reported as a lean.

## AMENDMENT M (2026-12-11 10:53 ET from `date`; written before any attempt-2 tape input was built): THE TAPE AT THE SECOND ATTEMPT

**Why:** amendment L showed that a second attempt follows 82.5% of skid-backups, and that price shape does not say who wins it (about 48 / 50). The user's own reads are tape reads (the hollow bounce, paired big orders, thin bids, one side's big order going through). Amendment M measures the tape at attempt 2.

**Episodes:** amendment L's ATTEMPT2 events (REAL, and FAKE +0.37 / -0.37), each run as a stage-1-style episode:
- t = the attempt-2 start minute; zone, side, R and tol unchanged;
- res = BREAK2 -> BREAK, REJECT2 -> REJECT, NONE2 -> NONE; t_res = the resolution minute;
- prior_outcome = the stage-1 outcome of the same touch; touch_n = the stage-1 touch_n + 1.

**Inputs:** produced by the SAME stage-2 code (`level_fight_inputs.ep_rows` through `day_rows`, hr-022; causal per minute, prefix-tested).
- **SEQ** (known at the attempt-2 start): attempt 1's overshoot depth, the recoil size, the gap minutes, and the attempt-2 / attempt-1 approach-speed ratio.

**Targets:**
- **(M1, primary)** P(held BREAK2) among HELD attempt-2 resolutions (J's hold rule);
- **(M2)** P(raw BREAK2) among resolved attempt 2s.

**Learner and comparison:** the tree, blocked month CV, episode-weighted fight minutes.
- **M1 / M2:** FULL + SEQ vs GEOM + SEQ, with the day-block CI of the log-loss skill.
- **Placebo:** the same gain on FAKE attempt 2s. The real gain must exceed the fake gain (difference CI on shared 5-day blocks).
- **Described:** leave-one-group-out P1-P4, the minute split, RTH / GLX.

**Pass:** an M1 CI lower bound > 0 AND real minus fake > 0 makes "attempt-2 tape" a stage-3 model component and a CONFIRM candidate. A miss is reported with its MDE, and the 2026 order-book (depth) days are the next layer.

**AMENDMENT K RESULT** (looks 1241 build, 1242 CV, 1245 audit; claims level_fight_overshoot_velocity_20261211 NOT SHOWN and level_fight_overshoot_forecast_20261211 PROVISIONAL):
- **Distribution:** 95% of touches back up within 60 min. Overshoot past the far edge: q50 0.001, q80 0.033, q90 0.068 ADR.
- **K1 NOT SHOWN.** The trajectory adds nothing to geometry:
  - q80 +0.53% (CI -0.02 to +1.05); q50 +0.14; q90 +0.21; backup probability -0.30.
  - Fake zones: +0.16.
- **K2 PASS (calibration).** q80 cover 0.796 / 0.787, q90 0.894 / 0.899.
- **Geometry beats the rolling quantile** by 26.5% at q80 (CI 24.9 to 28.3). This is partly mechanical, because the touch bar's own penetration is in both the inputs and the target.
- **Audit (look 1245): the overshoot BEYOND the touch-minute penetration.**
  - GEOM vs rolling: +14.7% at q80 (CI 13.3 to 16.1), cover 0.799. Context only: +3.2%.
  - TRAJ+GEOM vs GEOM: +0.37 (CI -0.18 to +0.91).
- **Reading:** a calibrated "how much further will it skid" forecast exists at the end of the touch minute. It comes from geometry, not velocity, and works at real and fake zones alike (price motion). The skid-aware trade test is not run (K1 failed, and the user is in study mode). The forecast is kept as a model component (a stop-distance input), LEARN-only until confirmed.

**T1 AUDIT RESULT** (look 1244; claim level_fight_held_label_20261211, recorded as a LEAN):
- **(a) Halves:** first half +0.58% (CI +0.18 to +1.00), second half -0.02% (CI -0.37 to +0.31). This FAILS "positive in both halves".
- **(b) Fake zones:** +0.14% (CI -0.09 to +0.38), against the real +0.29%.
- **(c) Fight minute:** 0-2 +0.28 (CI -0.13 to +0.69), 3-9 +0.44 (CI +0.08 to +0.79), 10+ +0.14.
- **(d) Leave-one-group-out:**
  - P1 BOUNCE (bounce size + the bounce's order imbalance) +0.18% (CI +0.03 to +0.33);
  - P4 level family +0.16% (CI +0.06 to +0.28);
  - P2 big orders +0.06 (CI -0.02 to +0.15);
  - P3 continuation +0.03.
- **Verdict by the written rule: a LEAN, not a stage-3 label yet.**
  - The skid-aware label turned the fight inputs from a loss into a small gain.
  - The gain comes from the user's hollow-bounce measures and the level family, in fight minutes 3-9.
  - It faded in the second half of LEARN.
- The held label is carried into amendment M (the attempt-2 tape) as M1, as pre-registered.

## AMENDMENT N (2026-12-11 10:59 ET from `date`; written before any attempt-2 tape row exists): THE COUNTER GETS RUN OVER (the user's direction tell at the recoil)

**The user** (12-11): "At the recoil point, you tend to know a direction because ... you'll start to see usually the counter get run over ... if the market is moving down, you'll see a ton of buying, but the price keeps going down, or ... a ton of selling, but the price keeps going up, which is sort of the signal that we're gonna move in that direction, and this usually happens at the recoil, after the recoil."

**Measures, per fight minute u of an episode** (break frame bd; causal at the end of minute u; both come from the stage-2 rows already built, no new inputs):
- **dd** = OI_EP, the aggressor imbalance from the episode start to u ((buy - sell) / volume, in the break frame: > 0 = aggressors pushing the break way).
- **dp** = POS[u] - POS[first row], the price progress since the episode start in R units (> 0 = toward the break).

**Event:** the first minute u, from the episode start + 2 to before the resolution, with |dp| >= 0.5 R AND |dd| >= THR.
- THR = the median |OI_EP| of the same population's qualifying rows over the trailing 60 trading days (rolling, causal; >= 20 days needed).
- **RUN-OVER** = sign(dd) = -sign(dp): heavy aggression against the way price is going.
- **CONFIRM** = sign(dd) = sign(dp): aggression and price agree.
- **Prediction in both cases:** price keeps going, so the winner is the sign(dp) side.

**Tests** (5-day-block bootstrap 95% CIs):
- **N1 (primary):** on attempt 2 (REAL), the accuracy of the sign(dp) call against the HELD outcome (J's rule), RUN-OVER minus CONFIRM. The user's claim is RUN-OVER > CONFIRM.
- **N2:** the same on FAKE attempt 2s. Is it a level effect or tape mechanics everywhere?
- **N3:** the same on stage-1 attempt 1 (REAL), for the user's "after the recoil" timing claim: N1's difference should be larger than N3's.
- **Described:**
  - RTH / GLX;
  - the raw (not held) outcome;
  - the RUN-OVER accuracy against the base rate of the sign(dp) side winning at the same |dp| (geometry);
  - |dd| terciles.

**Pass:** an N1 CI lower bound > 0 makes RUN-OVER a named stage-3 input (an explicit dp x dd feature) and a CONFIRM candidate. The trees already see OI_EP and POS, so M's fit may absorb it too. N tests the user's rule as stated.

**AMENDMENT N RESULT** (look 1247; described follow-up look 1249; claim level_fight_counter_run_over_20261211):
- **N1 FAILS (reversed).** On attempt 2 at real levels, the run-over call is right 69.8% (n 169) vs CONFIRM 79.2% (n 1,159): diff -9.4 pp (CI -16.1 to -2.8).
  - RTH -12.3 (CI -21.3 to -3.3); GLX -5.0.
  - Raw outcome -13.7.
  - The heaviest third of |dd| gives -22.3.
- **N2:** fake attempt 2s show -19.5 (CI -26.5 to -12.9). The real-level penalty is about half the fake one (not CI-tested).
- **N3 (attempt 1, real):** run-over +5.9 pp (CI +2.0 to +9.7).
  - GLX +7.3 (CI +2.5 to +11.9); RTH +1.7 (CI -5.4 to +8.3).
  - Fake attempt 1: +4.3 (CI +1.2 to +7.6), GLX +7.4 (CI +2.8 to +11.7), RTH -1.7.
- **Reading:** "the counter gets run over" is a real tape tell on the FIRST push, overnight, at any price (a mechanic, not a level effect). At the second attempt it reverses: heavy aggression against price there more often means the attempt fails. The direction call from price progress alone is right about 78% (held), largely geometry.

**AMENDMENT M, look 1248 VOID (leak).**
- **What happened:** the first fit reported FULL+SEQ vs GEOM+SEQ skill of 66%. That was too good to be true. The diagnosis: PRIOR_OUT carried the stage-1 outcome of the same touch, and that outcome was resolved AFTER attempt 2 started in 71% of episodes (often the same move). Single-input AUC 0.13.
- **Fix:**
  - prior_outcome = the stage-1 outcome only if its t_res < the attempt-2 start, else NONE.
  - Overlapping same-zone attempt-2 episodes are dropped (the later one), so PREV_BOUNCE never reads an unfinished episode.
- Rebuild and refit follow as looks 1250+. They are the M result. Amendment N (look 1247) does not use PRIOR_OUT and stands.

**AMENDMENT M RESULT** (rebuild look 1250, fit look 1251, leak scan clean; claim level_fight_attempt2_tape_20261211):
- **M1 NOT SHOWN.** FULL+SEQ vs GEOM+SEQ +0.34% (CI -0.34 to +1.03; 2,194 held episodes); halves +0.39 / +0.30.
  - Fake zones +0.18. Real minus fake +0.17 (CI -0.69 to +1.04).
- **M2 NOT SHOWN.** +0.25 (CI -0.23 to +0.73); fake +0.27.
- **Leave-one-group-out:** P1-P4 and SEQ all within +-0.2.
- **Reading:** at the bar / tick resolution of the stage-2 inputs, the tape at attempt 2 adds at most about 1% log-loss over price shape.
- **Next layers:**
  - the user's ROUNDS read (shrinking recoils across several pushes, amendment O);
  - the 2026 order-book (depth) days for pulls and refills at the zone.

## AMENDMENT O (2026-12-11 11:11 ET from `date`; written before any round sequence was computed): ROUNDS, i.e. SHRINKING RECOILS (the user's D05 read)

**The user's read**, D05 (12-11), in Claude's words, confirmed on the tape up to the cursor: at the PDH, each recoil topped lower (18,540 -> 18,520 -> 18,514 -> 18,509) while big buying at the level was absorbed, then the level broke. This is the 12-10 tug-of-war read: one side wins rounds, gains ground, and the other side's pullbacks get weaker.

**Rounds:**
- From each stage-1 touch (REAL; FAKE +-0.37 as the placebo), walk minute closes for up to 60 min with a zigzag.
- A swing is confirmed when price reverses by 0.5 R from its extreme. R is stage 1's structural unit, so this is not a tuned threshold.
- **PUSH** = an extreme in the break direction. **RECOIL** = an extreme in the approach direction.
- The decision time d = the confirmation minute of the 3rd recoil. An event needs 3 recoils before any close is 2R past the far edge, or 2R back past the near edge on the approach side; otherwise it has already been decided.
- **RECOIL_TREND** = the least-squares slope of the 3 recoil extremes, in the break direction, in R per round (> 0 = recoils shrinking toward the break side).
- **PUSH_TREND** = the same for the 3 pushes (> 0 = pushes gaining ground).

**Outcome, from d:**
- BREAK = the first close R beyond the far edge; REJECT = R beyond the near edge on the approach side; up to 60 min.
- Held per J's rule (no return within 30 min).

**Tests** (LEARN; logistic regression on held events; coefficients and CIs by a 5-day-block bootstrap, 2,000 resamples):
- **O1 (primary):** P(held BREAK) ~ POS_d + RECOIL_TREND. The RECOIL_TREND coefficient must be > 0. POS_d = the close at d relative to the zone, in R; this controls geometry.
- **O2:** the same on FAKE. Is it a level effect or how rounds work everywhere?
- **O3:** + PUSH_TREND. Does losing ground on recoils matter beyond gaining ground on pushes?
- **Described:**
  - break share by RECOIL_TREND tercile;
  - RTH / GLX;
  - 4+ rounds.

**Pass:** an O1 CI lower bound > 0 makes RECOIL_TREND a stage-3 input and a CONFIRM candidate.

**AMENDMENT O RESULT** (look 1252; 3,591 REAL and 5,910 FAKE 3-round events, 1,750 / 2,713 resolved and held; claim level_fight_shrinking_recoils_20261211):
- **Described:** the held-break share is 31.6% / 50.8% / 78.4% for growing / flat / shrinking recoils. The user's read is accurate.
- **O1 NOT SHOWN.** Given POS_d, RECOIL_TREND is +0.13 (CI -0.27 to +0.52); POS_d is +2.07 (CI +1.86 to +2.32).
- **O2:** fake zones show the same: terciles 30.7 / 53.9 / 79.3, coefficient -0.07.
- **O3:** PUSH_TREND +0.13 (CI -0.24 to +0.51).
- **RTH / GLX:** both CIs span 0.
- **Reading:** shrinking recoils are the round-by-round picture of price position; the current position already contains it.

## AMENDMENT Q (2026-12-11 11:51 ET from `date`; written before any trapped-order row was built or looked at): THE TRAPPED BIG ORDER (the user's D10 "buyers get stuffed")

**The user** (12-11, replay D10): "buyers get stuffed twice"; then "Is there anything here in seeing the classic run-over that helps the model decide early on to put on a sell trade or advise a sell trade?". On D10 (a 2026 picker day, NOT in LEARN; used only as the motivating example) a 40-lot buy printed near the top of the recoil after a skid through a level, the bids were pulled, and price traded back through the 40-lot's price within seconds; the second push then made a new low.

**Mechanism** (who is forced to trade, and when): a big order on the side that is losing the recoil is underwater as soon as price trades back through its price; its owner must exit (sell, for a trapped buyer) into the break, and its protective stops sit just beyond. This differs from amendment M's BIG_IMB / B70_IMB (big-order imbalance regardless of what price did next) and from N (aggregate aggression vs price): Q needs a specific big order AND price running through it.

**Episodes:** the REAL attempt-2 episodes of amendment M (level_fight_attempt2, leak-fixed build, look 1250; LEARN 2023-03-07..2025-06-30 only; nothing sealed touched), their per-minute hazard rows (POS, bd, R, sess) and held outcome (J's rule). FAKE (+-0.37 ADR) attempt 2s for Q2; stage-1 attempt 1s for Q3.

**Definitions** (all causal; ticks via level_fight_inputs.day_arrays, 1 ms orders via bubbles.orders, exactly as the stage-2 inputs):
- **BIG order** = a 1 ms aggregated order with size >= the same rolling threshold BIG_IMB uses (trailing-days 99th percentile of order size, level_fight_inputs.order_p99; no fixed lot size). Described: fixed 30 and 70 lots.
- **Window:** orders that END from the BACKUP minute of attempt 1 (the start of the recoil) to the decision time.
- **TRAPPED:** a BIG order of side b (+1 buy, -1 sell) at VWAP p is trapped when, within W = 120 s after its last tick, a later tick trades at or beyond p - b * 0.25 R, before any tick trades at or beyond p + b * 0.25 R. The trap TIME is that tick.
- **TRAP_NET at the end of minute u** = sum over orders trapped by then of (-b * bd), so +1 per trapped order of the side opposing the break (a trapped buyer when the break is down) and -1 per trapped order on the break side. Prediction of the user's rule: TRAP_NET > 0 -> the break side wins attempt 2; < 0 -> the approach side wins.

**Tests** (5-day-block bootstrap 95% CIs, 2,000 draws; each episode weighted 1 / its number of minutes, as M):
- **Q0 (counts before outcomes):** episodes with any trap, traps per episode, by session. Reported with the minimum detectable effect BEFORE any outcome is read. If fewer than 150 REAL attempt-2 episodes carry a nonzero TRAP_NET, Q is declared UNDERPOWERED, reported as described only, and not counted as a null under co-025.
- **Q1 (primary):** on REAL attempt-2 episode-minutes, logistic held_break ~ POS + sign(TRAP_NET). Pass = the sign(TRAP_NET) coefficient's CI lower bound > 0 (it adds to where price sits).
- **Q1b (plain-language companion, same rows):** at each episode's FIRST trap time, the accuracy of the call "the side opposing the trapped order wins" vs the POS-only logistic call at the same minute; difference with CI.
- **Q2:** Q1 on FAKE attempt 2s (a tape mechanic anywhere is acceptable for direction; reported so the level effect is not overclaimed).
- **Q3:** Q1 on REAL stage-1 attempt 1s (window from the touch), the user's "early on" question.
- **Described:** RTH / GLX; 0.15 R and 0.40 R trap depths; W 60 / 300 s; fixed 30 / 70 lots; with BIG_IMB added to the fit (does trapping add beyond big-order imbalance); traps against the break vs on the break side separately.

**Next-step tree** (co-022):
- **Q1 pass** -> TRAP_NET becomes a named stage-3 input; a pre-registered trade test on LEARN (entry at the trap time on the break side, stop beyond the trapped order + K's skid forecast, held to the attempt-2 resolution, $4 round-trip costs), then CHECK 2025-07..2026-12; the picker gets a "model lean" only after the trade test.
- **Q1 fail, Q3 pass** -> the trap matters on the first push only; same trade test on attempt 1.
- **Both fail** -> autopsy: too few traps, or traps that geometry already knew (POS at the trap time vs at the attempt-2 start); next = the 2026 depth-day version (were the trapped order's own bids pulled right after: book pulls at the trapped price), forward-logged.
- **UNDERPOWERED** -> loosen nothing on LEARN; count on CHECK + forward days.

**AMENDMENT Q ADDENDUM** (2026-12-11 11:58 ET from `date`; before the Q build has run, no trap row exists): the user's D11 correction ("misread that last one, sellers ended up taking that at the top"). A 125-lot sell looked trapped for ~90 s, then a 140-lot buy on the pullback was trapped and the sellers won: traps can FLIP, and the later one called it. Added as DESCRIBED (not a new primary, Q1 unchanged):
- **TRAP_LAST** = the sign of the most recent trapped order by the end of minute u (0 if none), same POS-controlled fit and same Q1b-style first-call accuracy at the minute of each episode's LAST trap before resolution.
- **Flips:** the share of trap episodes whose trapped orders include both sides, and Q1b accuracy within them for TRAP_LAST vs sign(TRAP_NET).

**AMENDMENT Q ADDENDUM 2** (2026-12-11 12:01 ET from `date`; still before the Q build, no trap row exists): the user's D11 second circle ("once that second circle of buyers got stuffed again, you were off to the races"): the key 66-lot buyer was first IN PROFIT (+36 pt) and was run over ~2 min later, which the main rule (trapped only if -0.25 R comes before +0.25 R, within 120 s) cannot catch. Added as DESCRIBED variant **late**: a BIG order counts as trapped at the first tick at or beyond vwap - side * 0.25 R within 300 s of its end, whether or not it was in profit first. Same POS-controlled fit; Q1 unchanged.

**AMENDMENT Q BUILD FIX** (2026-12-11, after the first build and Q0 counts, BEFORE any outcome was read; look 1255's build is superseded): the first build took the tick-list file just before each day as the "prior session" for the BIG threshold; for every Monday that file is a near-empty Sunday file with no orders (p99 NaN), so all Mondays were dropped (101 of 507 attempt-2 days). Fixed to the nearest earlier session with a finite p99 (the Friday), matching level_fight_inputs.prepare (which takes B[k-1] over real sessions). Rebuild and Q0 counts rerun; the threshold's distribution is printed.

**AMENDMENT Q RESULT** (2026-12-11 12:27 ET from `date`; look 1257; fit = `scratch/tape_state/level_fight/trapped_fit.json`; claim `level_fight_trapped_big_order_q_20261211` NOT_SHOWN):
- **Q1 (primary) FAIL.** REAL attempt 2 (2,195 episodes): sign(TRAP_NET) coefficient -0.028 [-0.126, +0.072] beside POS 2.96 [2.80, 3.13].
- **Q1b.** "The stuffed side loses" called at the first trap: 52.5% right vs POS-only 62.2% (diff -9.7 pp [-12.3, -6.9]); 1,011 calls against the break, 869 with it.
- **Q2 (FAKE) null** -0.022 [-0.093, +0.045]. **Q3 (attempt 1) null** +0.008 [-0.042, +0.058].
- **Described.** RTH / GLX, depths 0.15 / 0.40 R, W 60 / 300 s, fixed 30 lots and the late variant are all null in all three populations. Fixed 70 lots: A1 +0.112 [+0.007, +0.224], A2_REAL +0.081 [-0.083, +0.240], A2_FAKE -0.058 [-0.199, +0.086]. That is 1 positive cell out of about 24 described cells, NOT counted.
- **Addendum (D11 flips).** Both sides were trapped in 91% (A2_REAL), 91% (FAKE) and 83% (A1) of trap episodes. TRAP_LAST is 53.5% right vs sign(TRAP_NET) 53.6% (A2_REAL), so "the later trap calls it" is NOT shown.
- **with_BIG_IMB.** TRAP stays null. BIG_IMB is +0.196 [-0.026, +0.430] on A2_REAL and +0.304 [+0.111, +0.492] on FAKE, but it is already an input of M / E's FULL learners, which added nothing over GEOM.
- **Autopsy (tree "both fail").** Not too few traps: at the p99 size threshold (median 14 lots), both sides get stuffed in nearly every fight, so the net count is noise. Geometry (POS) already carries the call.
- **Parked, not retired** (co-025 needs 2 nulls at a stated MDE).
- **Next:**
  - (a) A big-only version: rolling size much larger than p99, the scale of the user's bubbles (70+ lots). Pre-registered fresh on CHECK 2025-07..2026-12 via spendSealedLook, never re-cut on LEARN.
  - (b) The 2026 depth-day pull test (were the trapped order's own resting orders pulled).

## AMENDMENT S (2026-12-11 14:44 ET from `date`; written before any exit-path row was built or looked at): THE HOLD TEST (the user's D21 "hang on while buyers keep getting stuffed")

**The user** (12-11, replay D21 note): "Buyers kept getting stuffed on the way down, so if you were in a trade, hopefully the system can see the order flow and just hang on to the trade." After Q (the stuffed side does not call direction), the user agreed (12-11 14:4x) to test the stuffed signal as an EXIT / HOLD rule instead of an entry.

**Mechanism:** once a trade is on, a big order on OUR side going underwater means our side is now the one being forced out (the D11 / D21 pattern seen from inside the trade); while only the OTHER side's big orders get stuffed, the move has fuel. Q showed that at the p99 size (median 14 lots) both sides are stuffed in 83-91% of fights. So the main BIG size here is the prior session's **p99.9** order size: rolling, no fixed lot, and set now, before any S outcome.

**Trades** (existing stage-1 definition, unchanged; `level_fight.py`):
- LEARN REAL episodes (`learn_episodes.parquet`, 2023-04-04..2025-06-30, 569 days; nothing sealed touched) with res BREAK or REJECT, an entry, and not void (about 14,600).
- Entry at the open of the minute after resolution, plus 1 tick in win_dir.
- Stop: tol past the zone on the loser's side.
- Cap: HOLD 90 minutes or the session cut, whichever comes first.
- Every arm shares the same entry, stop and cap (hr-042: entries identical, only the exit differs).

**Exit arms** (simulated on ticks, all causal):
- **X_TIME:** hold to the cap.
- **X_T1 / X_T2:** limit target at 1x / 2x stop_pts. Filled only when a tick trades 1 tick through the target.
- **X_HOLD (the user's rule):** exit at market at the first tick at least 250 ms after a BIG order on OUR side (order side == win_dir, ending after entry) is TRAPPED: price trades 0.25 R through its VWAP within 120 s before 0.25 R in its favour, R = 0.06 ADR20 (Q's definition).
- **X_RAND (placebo for X_HOLD):** exit at entry + a holding time drawn from X_HOLD's realized holding times in the same session family (RTH / GLX), shuffled across episodes. Seeds fixed, 20 draws averaged, same stop and cap.
- **Described:**
  - X_HOLD at Q's p99 size and at fixed 70 lots.
  - X_HOLD2: exit on our-side trap only when, since entry, our-side traps are at least the other side's.
- **Fills:**
  - A stop fills at the first tick at or through the stop, at that tick's price (cv-030).
  - A market exit fills at the first tick at or after the signal time + 250 ms.
  - Costs: 1.0 pt round trip (MNQ $2 RT at $2/pt, hr-005) + 0.25 pt slippage on every stop or market exit.

**Metric:** net points per trade / ADR20 (the trade's own day scale). Each episode is paired across arms. 5-day-block bootstrap CI, 2,000 draws. N, mean, median, win rate, average win / average loss and top-10% share of gains are reported per arm.

**Tests:**
- **S0 (before outcomes):** trades, BIG threshold distribution, share of trades with an our-side trap before the cap (exits are triggered by it), and the MDE from the pre-outcome risk scale (stop_pts / ADR).
- **S1 (primary):** mean(X_HOLD - X_RAND) > 0, CI lower bound > 0. Does the stuffed signal time exits better than chance at the same holding length?
- **S2:** X_HOLD - X_TIME, X_HOLD - X_T1 and X_HOLD - X_T2, Holm-adjusted across the 3 at 0.05. Does it beat a plain exit?
- **Described:** RTH / GLX separately (hr-002); attempt 2 only (touch_n 2); BREAK vs REJECT trades; the described arms.

**Next-step tree** (co-022):
- **S1 and S2 pass:** X_HOLD is spent once on CHECK 2025-07..2026-12 via spendSealedLook. If it holds, it gets a SHADOW forward log, then Sim1 per the house bar.
- **S1 pass, S2 fail:** the signal carries exit timing but does not beat a plain target. Next is a combined exit (target + our-side-trap early exit), pre-registered fresh.
- **S1 fail:** stuffed-order timing carries no exit information at p99.9. Parked with the 2026 depth version (our side's resting orders pulled) as the next step; not retired (co-025).

**AMENDMENT S CLARIFICATION** (2026-12-11 14:52 ET, before the build; no S row exists): X_RAND draws from X_HOLD's SIGNAL times, not its realized holds. A signal time is the time from entry to the our-side-trap exit signal, or the cap when there is none. Realized holds include stop-outs, and the stop is already applied to every arm separately, so drawing realized holds would bias the placebo toward early exits. X_RAND's exit = the stop if it trades first, else market at entry + draw, else the cap.

## AMENDMENT R (2026-12-11 14:48 ET from `date`; written before any thin-zone row was built or looked at): THE THIN-ZONE RUN (the user's D12 / D15 / D24 reads)

**The user** (12-11):
- D12: "The thin shelf made me feel like there wasn't a lot of depth there and sellers were going to break through."
- D15: "Thin shelf getting breached below here."
- D24: "Thin shelves below. I had a feeling that price was gonna break through those once we approached."
- 14:4x: "It does seem there's thin shelves nearby that price gravitates to break through them."
- D18 went the other way: "surprisingly, thin shelf held."

**What is already known (honest overlap):**
- F tested shelf EDGES as stage-1 fight zones (hold vs break). The from-thin hold was NOT shown.
- Post-hoc (look 1233), all edges pooled, price went through 2.0 pp more often than at random prices (CI -3.5 to -0.5), fading (-3.8 then -0.9 pp).
- R asks a different question at a different unit: once price ENTERS a thin zone, does it run across to the far side?

**Thin zone** (causal, F's contrast detector unchanged: ONP frozen at 09:30 for RTH, PDP from the prior RTH for both sessions):
- Built from a pair of edges of the same profile: an edge with thin ABOVE at x1, and the nearest edge above it with thin BELOW at x2. The mirror case (thin below at x1, nearest edge below it with thin above at x2) is included too.
- Width W = |x2 - x1| >= 0.02 ADR20.

**Event ENTER** (minute bars, stamped at their start; cv-118):
- Bar k's close is at least tol inside the zone (tol = level_fight.tol_of), and bar k-1's close was on the thick side of x1 (outside the zone).
- After an event, the zone re-arms only once a close is back on the thick side of x1. One open event per zone.
- Time windows: RTH from 09:35, GLX all session, the 16:00-18:00 gap excluded.

**Outcome CROSS** (from bar k+1, up to 90 minutes or the session cut): price trades to x2 (the far side) before trading back to x1 - tol (back out on the thick side). A time-out is counted as not crossed.

**Placebo:** the same zone (x1, x2, direction and width) shifted +-0.37 ADR20, kept only if both ends are at least 0.06 ADR20 from every real edge (F's clean fakes). Real and fake zones have identical width and tol, so the race geometry is identical.

**Tests** (LEARN 2023-04..2025-06; 5-day-block 95% CIs, 2,000 draws):
- **R0 (before outcomes):** events, zones per day and width distribution, real vs fake, by session.
- **R1 (primary):** P(CROSS | real) - P(CROSS | fake) > 0, all families pooled. Pass = CI lower bound > 0.
- **R2 (the trade):**
  - Enter at the open of bar k+1 in the zone direction, +1 tick.
  - Stop at x1 - tol (back out), filled at the bar's worst price if it gaps through (cv-030).
  - Target x2 - 1 tick, limit.
  - Cap 90 min.
  - Costs 1.0 pt + 0.25 pt slip on stop / market exits.
  - Net points / ADR20, real minus fake.
- **R3 (the user's "gravitates"):** at the first minute a close is within [0.03, 0.10] ADR20 of a real zone's x1 on its thick side, P(price trades to x1 within 60 min), real minus fake.
- **Described:** RTH / GLX (hr-002); ONP vs PDP; zone width terciles; time to cross; first vs later entries of the same zone.

**Next-step tree** (co-022):
- **R1 pass:** R2 is spent once on CHECK 2025-07..2026-12 (spendSealedLook) only if R2 is positive on LEARN. The far side of the zone becomes a candidate TARGET for the hold test (S) family.
- **R1 fail:** price does not cross thin zones more than equal-width random zones. The user's read is about location, not travel; parked. Next = the 2026 depth-day version (thin resting book inside the zone).

**AMENDMENT S RESULT** (2026-12-11 14:50 ET from `date`; build look 1258, fit look 1259; `scratch/tape_state/level_fight/hold_fit.json`; claim `level_fight_hold_exit_stuffed_s_20261211` NOT_SHOWN):
- **S0:** 14,547 trades (RTH 10,272, GLX 4,275), 566 days. The p99.9 BIG size is median 45 lots (p10 39, p90 50). 85% of trades get an our-side trap signal (RTH 97.5%, GLX 56%), median 5.3 min after entry. MDE about 0.0035 ADR.
- **S1 FAIL.** X_HOLD - X_RAND = +0.00015 ADR [-0.00097, +0.00131] (about 0.04 pt per trade).
- **S2 FAIL.** vs X_TIME -0.00057 [-0.0042, +0.0031]; vs X_T1 -0.00013 [-0.0013, +0.0011]; vs X_T2 +0.00027 [-0.0016, +0.0023]. Holm p = 1.0 on all three.
- **Splits:** RTH, GLX, touch 2, BREAK and REJECT are all null. The p99 and 70-lot sizes and X_HOLD2 are null.
- **Every arm loses.** Net pts per trade (mean / median / win rate):
  - X_TIME -1.48 / -20.5 / 32%
  - X_T1 -1.59 / -3.5 / 48.6%
  - X_T2 -1.76 / -19.5 / 37%
  - X_HOLD -1.75 / -1.25 / 46%
  - X_RAND -1.70 / -3.6 / 41%
- **Gross X_TIME is -0.23 pt.**
- **Reading:**
  - The stage-1 entry (the open after resolution, either side) has no edge before costs. The 1:1 bracket wins 48.6%, a coin flip after costs.
  - The stuffed-on-our-side exit carries no timing information beyond holding for that long.
  - The problem is upstream: the entry. No exit rule can manage an entry with zero edge.
- **Defect:** X_HOLD2 (described only) dropped 3.4% of rows with no BIG order after entry, which should have held to the stop / cap. Fixed in code after the look; it changes no reading.
- **Parked, not retired.** The next exit test needs an entry with positive gross edge first (R's thin-zone run, if R1 passes; or a context lean).

**AMENDMENT R0 COUNTS** (2026-12-11, look 1260, BEFORE any cross / R2 outcome was read):
- **R1 entries:** real 935 (188 days; RTH 797, GLX 138; first entries 412) vs fake 697 (166 days). Median width 0.084 ADR20 (real) / 0.083 (fake).
- **R3:** real 666 vs fake 606.
- **MDE.** Thin zones are rare: two facing edges of the same profile. The R1 MDE is about 8 pp (rate near 0.5, SE about 0.025, day-cluster design effect 1.2). A real effect smaller than about 8 pp will read as null at this N.
- **Underpowered rule.** A null here is UNDERPOWERED, not a co-025 null. It would be followed by CHECK + forward counting, or a wider-detector variant pre-registered fresh, never re-cut on LEARN.

**AMENDMENT R RESULT** (2026-12-11 14:51 ET from `date`; fit look 1261; `scratch/tape_state/level_fight/thinzone_fit.json`; claim `level_fight_thin_zone_run_r_20261211` NOT_SHOWN, UNDERPOWERED):
- **R1:** cross 43.5% real (n 935) vs 46.3% fake (n 697), diff -2.8 pp [-9.5, +3.4]. Not shown; underpowered by the R0 rule (MDE about 8 pp), and the point estimate goes the wrong way.
- **R2:** the trade nets -0.005 ADR per trade real vs -0.000 fake (diff -0.005 [-0.013, +0.003]).
- **R3:** gravitation is 69.1% vs 68.0% (+1.1 [-3.6, +6.1]).
- **Described:**
  - RTH R1 -1.0 [-9.0, +6.4]; GLX R1 -12.8 [-25.4, +0.7].
  - ONP and PDP alike.
  - Width sets the cross rate: narrow 69%, mid 45%, wide 18%, the same for real and fake.
  - First entries -4.7 [-11.3, +1.7].
  - Median minutes to cross, when it crosses: 1 real vs 2 fake (descriptive only).
- **Reading.** What the eye sees, price reaching a nearby thin shelf and running through it, happens just as often at a same-width line drawn at a random price nearby. Geometry (distance and width) explains it; the volume profile adds nothing detectable at this N.
- **Next.** Parked as UNDERPOWERED: count on CHECK + forward days, or a wider-detector variant pre-registered fresh. The 2026 depth-day version (thin RESTING book inside the zone, not thin past volume) stays the mechanism-level next step.

## AMENDMENT T (2026-12-11 14:59 ET from `date`; written after the outcome-blind power count (look 1262) and BEFORE any T split of trade outcomes): CONFIRMATION + THE BIG STUFFED ORDER (the user's D13 236 / 486-lot read and their 15:0x framing)

**The user:** "We don't need to be at the earliest point in the move. Once we get confirmation that it's moving in our direction, I'll forsake a few points ... if there is a tussle back and forth, and then one direction starts to win that tussle and breaks through a point and you see what you need to see, let's hop on that train."
- The D13 orders that impressed the user were 236 and 486 lots. Q's sizes (14-lot p99, and S's 45-lot p99.9) were much smaller and trapped on both sides.

**Power count (look 1262, LEARN, outcome-blind):** fights whose touch..resolution window holds orders of 200+ lots: 1,466. Of those, 575 had one trapped and 555 had trapped orders on ONE side only (about 1 a day). 150+: 1,065 one-sided; 300+: 242.
- At these sizes a trap is almost always one-sided (unlike 14 lots: 83-91% both sides).
- The per-fight file is rebuilt with traps restricted to BEFORE the entry minute (causal) and the trapped side saved: `bigcount_learn.parquet`.

**Trades:** exactly S's stage-1 trades and exits (`hold_learn.parquet`: entry at the open after resolution + 1 tick in win_dir, stop tol past the zone, X_T1 / X_T2 / X_TIME), unchanged, joined by episode id.
- **BIG_LOSER (the confirmation):** the trapped 200+ orders in the fight were all on the LOSING side (trapped side == -win_dir).
- **BIG_WINNER (the contradiction):** trapped side == win_dir.
- **NONE:** no trapped 200+ order.
- Win_dir is known at entry (entry follows resolution), so the split is causal.

**Tests** (5-day-block CIs; net pts per trade and / ADR20):
- **T1 (primary):** mean net X_T1 (the 1:1 bracket, the lowest-variance read of "did it go our way first") of BIG_LOSER minus NONE > 0, CI lower > 0.
- **T2:** BIG_LOSER's own mean net X_T1 > 0 after costs (does the confirmed trade pay by itself?).
- **Described:** X_TIME and X_T2 (riding it); BIG_WINNER minus NONE (should be negative if the mechanism holds); 150+ and 300+ sizes; RTH / GLX (hr-002); touch 2.
- **Power** (before outcomes): BIG_LOSER is expected near half of 555 (about 280) if traps carry nothing. Per-trade sd is about 25-30 pts (X_T1), so the MDE is about 5-6 pts per trade. A smaller real edge reads as null: UNDERPOWERED, not a co-025 null.

**Next-step tree:** LEARN is EXPLORE here (the trades' pooled outcomes were already seen in S; this split was not).
- **T1 and T2 lean positive:** the identical rule is spent once on CHECK 2025-07..2026-12 (spendSealedLook; expected about 400 BIG_LOSER trades). A pass there = a SHADOW forward log, then the Sim1 bar.
- **Fail:** the big-stuffed confirmation adds nothing, parked. Remaining: the 2026 depth-day book version and the 'trade the move, not the side' bracket at volume-spike moments (row 449).

**AMENDMENT T NOTE:** look 1264 crashed at the join (the per-fight file lacked the episode id: an edit to the count script did not apply) BEFORE any trade outcome was split or printed. The count was rebuilt with the id (same counts), then T was run.

**AMENDMENT T RESULT** (look 1266; `scratch/tape_state/level_fight/confirm_big_fit.json`; claim `level_fight_confirm_big_stuffed_t_20261211` NOT_SHOWN):
- **Groups at 200+ lots:** BIG_LOSER 213, BIG_WINNER 309, NONE 14,025.
- **T1 FAIL.** X_T1 BIG_LOSER - NONE +0.33 pt [-3.5, +4.2].
- **T2 FAIL.** BIG_LOSER X_T1 -1.26 [-5.0, +2.6], win rate 47.4% vs 48.6%.
- **Described sizes:** 150+ (BIG_LOSER 436) +1.66 [-1.5, +4.8]; 300+ (87) -0.39 [-6.4, +5.8].
- **Described splits:** RTH -0.22 [-4.4, +4.1]; GLX 20 trades. X_T2 and X_TIME null. The 300+ BIG_WINNER X_T2 is +5.35 [+0.17, +10.6]: one described cell of about 30 that contradicts the mechanism. Not counted.
- **Composition:** the trapped 200+ side WON the fight 59% of the time, about the REJECT base rate (61%). Defenders' big orders get trapped by the skid, then the level holds.
- **Reading:** confirmation plus the big stuffed order adds nothing detectable. It rules out edges above about 4 pts per trade. Per the tree, CHECK is NOT spent. Parked.

## AMENDMENT U (2026-12-11 15:06 ET from `date`; written before any U split of trade outcomes): ENGAGE AT THE TUSSLE WHEN A MOVE IS COMING, AND RE-ENGAGE AFTER A BASE HIT (the user, 15:0x)

**The user:** "The tussle matters, not necessarily for direction, but it's the point at which you need to engage ... waiting for who wins that and who gets forward progress, tucking your stop in a good spot and set your target at a reasonable spot so you get those base hits; if the market keeps driving in a certain direction, then you start moving targets out. You just keep re-engaging." Also: go for 'trade the move at volume-spike moments'.

**Trades:** exactly S's stage-1 trades (`hold_learn.parquet`, LEARN 2023-04..2025-06, 14,547).
- Engage after the fight resolves, entry at the next open + 1 tick in win_dir.
- Stop tucked tol past the zone.
- Base hit = X_T1 (1:1). Moving the target out = X_T2 / X_TIME (described).

**U1 (the move is coming):** SPIKE_AT_ENTRY uses row 449's definition, unchanged in form, measured on the minute bars that have closed at the entry time (bars up to t_res; cv-118):
- vr = 15-min volume / the median of the same session minute over the prior 20 sessions; rr likewise for the 15-min range.
- SPIKE = vr >= the 80th percentile of vr in that clock hour, and rr > the hour's median rr. Hour quantiles come from all LEARN minutes.
- **Test:** mean net X_T1, SPIKE minus non-SPIKE, CI lower > 0. Reported with SPIKE's own mean vs 0.

**U2 (re-engage after a base hit):** for each trade, PREV = the most recent same-day trade whose X_T1 exit came BEFORE this entry.
- PREV_WIN_SAME = PREV won (X_T1 > 0) in the same direction.
- **Test:** mean net X_T1, PREV_WIN_SAME minus all other trades with a PREV, CI lower > 0.

**Multiplicity:** U1 and U2 are both primary, Holm across the 2 at 0.05.

**Described:**
- X_T2 / X_TIME for both (moving targets out).
- PREV_WIN_OPP and PREV_LOSS_SAME.
- SPIKE and PREV_WIN_SAME together.
- RTH / GLX (hr-002).
- A second-trade-of-the-day-only view.

**Power** (before outcomes): SPIKE about 20-30% of trades (about 3,000-4,000) and PREV_WIN_SAME probably about 1,500-2,500. Per-trade sd is about 28 pts (X_T1), so the MDE is about 2 pts per trade.

**Next-step tree:**
- **Either passes on LEARN:** the identical rule is spent once on CHECK 2025-07..2026-12 (spendSealedLook). A pass there = a SHADOW forward log (counts + anytime-valid verdict via outcome_gate), then the Sim1 bar.
- **Both fail:** the base-hit trade at the tussle does not pay even when a move is flagged or after a win. Parked; the remaining idea is the 2026 depth-day resting-book version.

**AMENDMENT U RESULT** (2026-12-11 15:07 ET from `date`; look 1267; `scratch/tape_state/level_fight/engage_fit.json`; claim `level_fight_engage_spike_reengage_u_20261211` NOT_SHOWN):
- **Slot check:** the median close at slot t_res vs the entry open is 0.25 pt, so the spike is measured at the right minute.
- **Counts:** SPIKE at entry 4,846 of 14,547; trades with a PREV 13,817; PREV_WIN_SAME 4,157.
- **U1 FAIL.** X_T1 SPIKE - rest +0.54 [-0.61, +1.55]. SPIKE trades net -1.23 [-2.12, -0.40].
- **U2 FAIL.** X_T1 PREV_WIN_SAME - rest -0.20 [-1.57, +1.14]. Those trades net -1.67 [-2.86, -0.54].
- **Holm:** 0.75 / 0.75.
- **Described, all null:** X_T2 / X_TIME for both; PREV_WIN_OPP; PREV_LOSS_SAME; SPIKE and PREV_WIN_SAME together; second trade of the day.
- **Described, sessions:** RTH U1 +1.44 [-0.11, +2.71]; GLX U1 -0.86 [-2.68, +0.71]. Opposite signs, not counted.
- **co-025:** S (MDE about 0.0035 ADR) and U (CI half-width about 1.1 pt, about 0.004 ADR) are two pre-registered powered nulls on the stage-1 confirmation trade at level fights. That trade is **RETIRED**: engage after the fight resolves, stop tucked past the zone, with any of the tested exits / filters. Only the user revives it.
- **Still open, a different mechanism:** the 2026 depth-day resting-book version.
