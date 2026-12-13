# What breaks the back: a hazard model of which side wins a contested box, and which breaks are real (row 453): pre-registration

- Family / claim: `back_break_20261211`.
- Script: `scripts/tape_state/back_break.py`.
- Frozen 2026-12-11 08:20 ET, before any outcome is read.

## The user's ask (2026-12-11 ~08:10 ET)
"We were making good progress here. Let's not fall flat on our faces here. Rocket science, baby. Let's find what breaks the back."

Their read, from earlier messages:
- At a level, the two sides trade punches.
- One side starts winning the rounds: it gains ground and its pullbacks are defended.
- The weaker hand gives up, and then the market takes off.

## Why this design is different from rows 445-452
J290 (Gemini Hydrogen High, `scratch/hydrogen_queue_reports/J290.md`, audited) made four criticisms. Each is fixed here.

1. **Too many candidates.** Rows 446, 447 and 450 tested 65-190 hair-trigger candidates a day.
   - Fix: the unit here is a contested BOX, a few a day. The model asks how each box resolves.
2. **Stops at noise scale.** Rows 446-447 used 4-30 pt stops.
   - Fix: the stop is the far side of the box plus a buffer, and the target is 1:1.
   - Being symmetric, the trade has a clean opposite-side placebo (cv-029).
3. **Plain short-term return was missing as a control.** Row 451's impact asymmetry (IA) is algebraically 2 x the drift not explained by delta, divided by sd(dP), on a volume clock. Claude verified this on synthetic data.
   - Fix: RET15 and the day's trend enter as controls beside every flow measure.
4. **No inference on mechanisms.** Fix: a discrete-time competing-risks hazard model (multinomial logit, standard errors clustered by day). It states, with standard errors, which forces push a box to break up rather than down. That is the "what breaks the back" table.

Also added, per J290 section D:
- the ES lead (index arbitrage forces NQ toward ES);
- large prints and multi-fill sweeps (`size`, `nsub`);
- VPIN as a conditioner;
- whether a key level sits inside the box.

## Data
**DISCOVER**
- NQ ticks 2023-03-07..2026-12-10 (`scratch/msm/ticks/NQ`), plus ES ticks from the same store for ES_REL.
- The first 20 sessions are burn-in for ADR20 and the same-slot references.
- Sibling rows 445-452 have already read this window for related questions. It is used for discovery only, and nothing here is called a confirmation.

**CONFIRM**
- NQ and ES ticks 2016-09-08..2022-12-30 (`scratch/stat_model/ticks/<SYM>`, causal latched roll contracts).
- One look, everything frozen from DISCOVER.
- No row of this tape line (445-452) has read these years. Other families (the stat model, the signal bench) have used these ticks for other questions.
- Halves for the both-halves rule: split by date count, about 2016-09..2019-10 and 2019-11..2022-12.

## Construction (all causal; minute bars stamped at their start, cv-118; the decision time is the close of minute t)
- **Minute bars:** `store.minute_bars(load_session(d))` on slots 0..1379 from the 18:00 ET open.
- **ADR20:** the mean full-session range of the prior 20 sessions with their evening present.
- **Same-slot references:** the median over the prior 20 sessions of the 20-minute range and the 20-minute volume ending at the same slot. At least 10 of the 20 must be present.
- **FIGHT** at decision t (bars t-19..t all present):
  - the 20-minute range is <= 0.8 x its reference,
  - the 20-minute volume is >= 1.0 x its reference,
  - and the range is >= 2 pt.
  - The multipliers are fixed design choices on rolling references and are not swept.
- **Episode.**
  - It opens at the first FIGHT decision while no episode is open.
  - Box = [lo, hi] of bars t-19..t, frozen. H = hi - lo; buffer b = 0.25 H.
  - It resolves at the first later bar j whose CLOSE is > hi + b (UP) or < lo - b (DOWN).
  - It expires after 120 minutes or at the session cut (`tug_of_war.cut_sec`).
  - A new episode needs a box window that starts after the previous resolution or expiry bar.
  - Sessions: RTH = decision time 09:30-16:00 ET; Globex = the rest (`tug_of_war.sess_of`).
- **Hazard rows:** one per open-episode decision minute t. Outcome y = what bar t+1 does (UP / DOWN / none). Rows stop at the resolution.

## Covariates at decision t (ticks with ts < decision time; signed, + = up pressure)
1. **OI_EP:** (aggressive buy - sell volume) / volume, from the box window start to t.
2. **IA15:** row 451's IA over the trailing 15 minutes (`pressure_lab.measures` [0]). Also HX15 [3], FA15 [4] and VPIN15 [8], which is unsigned.
3. **RET15:** (close t - close t-15) / H. The plain-return control.
4. **POS:** (close t - lo) / H - 0.5.
5. **ROUNDS:** (OLS slope of bar lows + slope of bar highs over the last 15 bars) x 15 / H. Rising lows and highs mean the buyers are winning rounds.
   - **SQUEEZE:** (slope of lows - slope of highs) x 15 / H, which is unsigned.
6. **EDGE:** (aggressive buy volume at prices >= hi - 0.2 H minus aggressive sell volume at prices <= lo + 0.2 H) / episode volume.
   - Positive means buyers hit the top harder than sellers hit the bottom.
   - The SIGN of its coefficient says whether that is an attack that wins or an attack that gets absorbed.
7. **BIG:** the imbalance of trades of size >= the prior session's 99th percentile trade size: (buy - sell) / (total + 1).
   - **SWEEP:** the same for nsub >= the prior session's 99th percentile nsub.
8. **ES_REL:** ES's move since the box window start / ES ADR20 minus NQ's move / NQ ADR20.
9. **Controls:**
   - DAY = (close t - session open) / ADR20;
   - MOM60 = (close at the box start - close 60 min earlier) / ADR20;
   - H_ADR = H / ADR20;
   - LOGT = log(1 + minutes since the episode opened);
   - LEVEL = a key level (prior RTH high / low / close; in RTH also the overnight high / low and the RTH open) inside [lo - b, hi + b], unsigned.
- **Preprocessing:** winsorize each continuous covariate at its DISCOVER 1st / 99th percentile, then z-score with the DISCOVER mean and sd. The frozen values are applied unchanged to CONFIRM.

## Model A: what breaks the back (inference)
- Per session (RTH, Globex): a multinomial logit of y on all covariates plus a constant, with day-clustered standard errors (statsmodels MNLogit, cov_type cluster).
- For each signed covariate, the directional contrast delta = beta_UP - beta_DOWN, with its clustered SE from the covariance matrix (Wald z).
- Holm across the signed covariates within each session.
- REPLICATION on CONFIRM: refit the same model. A covariate replicates if its CONFIRM delta has the DISCOVER sign with z >= 2, Holm across the covariates that passed Holm on DISCOVER.

## Model B: is the break real?
- **At each resolution bar j:**
  - entry = the open of bar j+1;
  - FT = 1 if price reaches entry + dir x H before it reaches the box middle, within 90 minutes or the session cut; otherwise 0.
- **Covariates:** Model A's covariates at decision j, multiplied by dir, plus:
  - BRK_VOL = bar j volume / the mean bar volume of the episode;
  - BRK_RNG = bar j range / H.
- A logit per session with day-clustered SE.

## Trades (frozen on DISCOVER, one test on CONFIRM). MNQ $2/pt, $2 round trip, entry +1 tick against us. Minute walk `tug_of_war.walk` (90 minutes, stop first in a bar, gaps fill at the open).
**T1, get on before it takes off.**
- score = the linear-predictor difference UP minus DOWN from Model A.
- theta = the DISCOVER 90th percentile of |score| over hazard rows, per session.
- At the first decision minute of an episode with |score| >= theta:
  - side = sign(score);
  - enter at the next bar's open;
  - stop = lo - b (long) or hi + b (short);
  - target 1:1.
- Skipped if the entry is already at or beyond the stop.
- Placebo: the opposite side with the same structure (stop beyond the other side of the box, 1:1).

**T2, the real break.**
- Breaks whose Model B p(FT) >= the DISCOVER 2/3 quantile, per session.
- Enter in the break direction at bar j+1's open; stop = the box middle; target 1:1.
- Placebo: fade the same breaks (stop and target the same distance, reversed).
- All breaks traded both ways are reported as a description.

## PASS rules (CONFIRM only; 4 trade tests: T1 / T2 x RTH / Globex, Holm across the 4)
**MONEY:**
- mean $/trade > 0;
- day-blocked t >= 2, with Holm p < 0.05 from the day-mean t;
- both CONFIRM halves > 0;
- the mean beats the placebo's mean.

**WATCH (paper only, "a lean"):** mean > 0, t >= 1.5, both halves > 0.

**Mechanism table:** the Model A replications above, reported regardless of the trades.

## Power, stated before the CONFIRM look
After DISCOVER, the script reports for each trade: trades a day, the sd of day-mean $, and the MDE at CONFIRM's expected day count (two-sided 0.05, 80% power, about 2.8 SE). These are written into this file before the CONFIRM look is logged. If an MDE is above $8/trade, that test is reported as underpowered before it is spent.

## Known limits
- Fixed design choices, not swept: the 20-minute box, 0.8 / 1.0 multipliers, b = 0.25 H, 120-minute expiry, the 0.2 H edge zone, the 15-minute trailing measures, the 90th-percentile and 2/3 cuts.
- A hazard model of one-minute steps has few events per row; the clustered SE handles the day correlation, not model misspecification.
- No order book (it exists only from 2026-07). VIX1D is not used, because it does not exist before 2023.
- DISCOVER is a heavily used window: a DISCOVER result alone is a hypothesis.

## Amendment log
- (none)
- 2026-12-11 08:18: mechanics-only run on 35 days of 2023-03..04 (counts and covariate ranges printed, no outcome statistic): 12.9 boxes a day (GLX 115 / RTH 66 over 14 days), 332 hazard rows a day, under 0.3% missing covariates, 7 s for 35 days. No design change.
- 2026-12-11 08:23, AMENDMENT v2 (after the DISCOVER look 1212; written before any v2 outcome; CONFIRM NOT spent).

  **What v1 DISCOVER showed:**
  - Model A's score is dominated by POS (z +37 RTH / +56 GLX), so T1's "direction right 87%" is geometry: a box breaks on the side price sits next to.
  - T1 (stop beyond the far side) hits 49-50%; by-day $ -2.84 RTH / -3.19 GLX. T2 +2.24 RTH (t 0.6) / -2.17 GLX. Breaks follow through 40-43%, near the random-walk rate.
  - Mechanism (Holm across the signed covariates, POS and RET15 held):
    - EDGE negative in both sessions (the side hammering an edge loses: absorption).
    - RTH IA15 negative (z -2.85, Holm 0.053).
    - GLX ROUNDS negative (z -4.6), HX15 positive and FA15 negative (seconds-level bursts), RET15 positive, MOM60 positive.
  - The v1 trades are NOT taken to CONFIRM. Their DISCOVER means are <= 0 or t < 1, so a confirm would test nothing.

  **The user's input after v1** (2026-12-11 ~08:20):
  - "high volume circles ... bubbles with 100, 75 ... clustered ... that is a fight";
  - "sometimes big buyers carry it when brokers pull sells".
  - Their bubbles are Delta Dynamics "Big Trades" (docs/BUBBLE_ABSORPTION_PREREG_20261020.md addendum D): consecutive same-side prints <= 1 ms apart = one order; a bubble = an order of >= 70 contracts.
  - `scripts/tape_state/bubbles.py` ports that rule. Parity vs `scratch/orders_20261020/*.tsv` is EXACT on 2024-09-27 and 2023-06-14 (orders >= 20, bubbles >= 70, buy bubbles, bubble volume all equal).

  **v2 adds four covariates.** Bubbles whose order ENDED in [box window start, decision):
  - BUB_N = log(1 + number of bubbles), unsigned; the fight's size.
  - BUB_IMB = (buy bubble contracts - sell bubble contracts) / (total + 70).
  - BUB_TRAP = (sell-bubble contracts with vwap below the current close - buy-bubble contracts with vwap above it) / (total + 70). Positive = sellers trapped under price.
  - CARRY = the mean 60-s move after buy bubbles (price 60 s after the order end - vwap) / H, minus the mean 60-s move after sell bubbles, sign-flipped. Positive = big buyers carried price and big sellers did not. Only bubbles whose 60 s ended before the decision; a side with no bubble counts 0.
  - The book pulls in the user's "brokers pull sells" exist only from 2026-07 (TapeLens) and cannot enter a 2016-2022 confirm. They are left for a separate forward / book description.

  **T1 v2** removes the geometry.
  - score_read = the Model A contrasts (beta_UP - beta_DOWN) applied ONLY to the user's-read covariates: ROUNDS, EDGE, OI_EP, IA15, BIG, SWEEP, ES_REL, BUB_IMB, BUB_TRAP, CARRY.
  - The model is still fitted with every covariate, so POS, RET15, the controls and the seconds-level HX15 / FA15 are held fixed, not scored.
  - Fires at the first minute of an episode with |score_read| >= its DISCOVER 90th percentile. Stop, target and placebo as v1.
  - T2 v2 = v1 with the bubble covariates in Model B. Everything else as v1.

  **Process:**
  - A new DISCOVER look (v2). Then the power statement here. Then the CONFIRM look only for the trades whose DISCOVER v2 by-day mean is > 0 with t >= 1.
  - The mechanism replication on CONFIRM runs regardless: the Model A contrast table is the "what breaks the back" answer.
- 2026-12-11 08:27, DISCOVER v2 (look 1213) and the POWER STATEMENT, written before the CONFIRM look.

  **Trades:**
  - T1 v2 (the user's-read score) loses in both sessions: RTH by-day -0.99 (t -0.9), GLX -2.68 (t -7.7); hit 43 / 40%.
    - The read covariates are FADE signs. In a trade, box geometry overwhelms them: the score points against the edge price sits on, and is right 20-21%.
  - T2 GLX: -2.02 (t -1.7).
  - Only **T2 RTH** meets the CONFIRM rule: by-day +4.04 (t 1.12), per trade +7.15, halves +6.53 / +8.04, placebo -12.15, 624 trades on 392 of 938 days.
  - CONFIRM therefore runs ONE trade test: T2 RTH, judged by the MONEY / WATCH rules. Holm across 1.
  - Power at the expected ~808 CONFIRM days: MDE $7.0 / trade (by-day sd). Odds of t >= 2 if the true by-day edge is $2 / $4.04 / $7.15: 12% / 35% / 81%.
  - DISCOVER is the best of 4 trade cells, so the true edge is probably below $4. A null at this power is NOT a co-025 retirement for the break idea, only for this frozen T2.

  **Mechanism replication** (runs regardless): the DISCOVER v2 Holm < 0.05 contrasts.
  - RTH: POS, IA15.
  - GLX: POS, ROUNDS, FA15, HX15, RET15.
  - The full refit table (EDGE, OI_EP, CARRY included) is reported as a description.

  **Bubbles caveat:** 70-lot orders are rarer before 2023 (sample days: 2017 about 8, 2020 about 1 at >= 75 lots). BUB_* will be near zero on much of CONFIRM, so CONFIRM says little about bubbles either way.

## RESULT 2026-12-11 08:32 (CONFIRM look 1214; DISCOVER looks 1212 v1 / 1213 v2; book description look 1215)
- **CONFIRM:** 1,605 days (2016-10-07..2022-12-30), 12,254 boxes, 11,489 breaks.
- **T2 RTH (the one trade test) FAILED**, the opposite sign: by-day -$3.89 (t -2.84), per trade -$3.00, halves -2.23 / -3.90, hit 49.4%, placebo -2.00. MONEY no, WATCH no.
  - Powered (MDE $7 < 0.015 ADR20): one co-025 null for the frozen 'real break' trade.
  - The untested cells also lose on CONFIRM: T1 RTH -2.77, T1 GLX -2.89, T2 GLX -3.56.
- **Breaks follow through 40-43%** in both windows: random-walk-like after the break.
- **Mechanism (which side breaks a contested box)**, GLX DISCOVER Holm contrasts all replicate on CONFIRM (Holm p <= 0.0013):
  - RET15 +7.6 and MOM60 +8.2: momentum carries the break.
  - HX15 +3.2 and FA15 -3.5: a fresh last-30-s burst on one side.
  - ROUNDS -7.8: holding the 15-min return fixed, a steady staircase of lows / highs leans the OTHER way.
- **RTH:**
  - IA15 does NOT replicate (-1.22).
  - The refit shows the same pattern: HX15 +5.3, MOM60 +4.9, RET15 +3.5, ROUNDS -4.9, FA15 -3.4.
  - EDGE (the edge attacker gets absorbed) is negative in all four fits: DISCOVER -2.1 / -2.5, CONFIRM -1.9 / -3.5. It was not a v2 Holm candidate, so it is described, not confirmed.
  - ES_REL +3.8 (GLX CONFIRM only).
- **Bubbles** (70-lot orders, parity-exact): no contrast in any fit. They are rare before 2023.
- **Book** (DISCOVER only, 96 days, described): at Globex breaks, the broken side's resting orders pulled AND bubbles on the breaking side gave FT 57-62% vs 37-45%; same-day difference +$22 (t 1.65, 5 min) / +$31 (t 3.7, 15 min) on 53-65 breaks.
  - RTH showed the opposite: -$15 to -$20; the 'neither' cell was best.
  - The sessions disagree and the sample is small and multi-cell: a forward-logging lead for Globex only.
- **Verdict:** NOT SHOWN as a trade. The side a box breaks to is partly predictable from momentum and bursts, but that is not money: after the break, price is a coin flip.
