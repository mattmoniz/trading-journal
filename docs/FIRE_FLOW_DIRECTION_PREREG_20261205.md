# Does the trade-by-trade flow at a liquidity-pull or tell fire say which way the move goes? (PREREG, register row 311)

**Written 2026-12-05 11:56 ET, before any outcome was read.** Family / claim `fire_flow_direction_20261205`. Runner
`scripts/edge_plan/fire_flow_direction.py`.

**User, 2026-12-05 ~11:51:** "Maybe you can analyze tick level and cumulative tick level to assess the vacuum pull setups that seem to pick
good spots but wrong direction and same with the tell setup."

**My reading of the request:** "tick level" = every trade, with its aggressor side; "cumulative tick level" = the running net of aggressor
buying minus selling (cumulative delta). The question: at the moment one of these setups fires, does that flow tell the direction of the
move that follows, so the fire's SPOT is kept and its DIRECTION is taken from the flow instead? (If the user meant the NYSE / Nasdaq TICK
index instead, that feed only exists from 2026-05 and was stopped 11-20: a different, forward-only test.)

## 1. What is new here, and the higher bar

The liquidity pull's own direction has been read as a coin flip (50.2%), and aggressor imbalance in the two minutes before a pull did not
sort good from bad on the 2026 sample. NOT yet done, and done here: the flow read from every trade over 8-9 years at the fires themselves;
the SESSION-LONG cumulative flow; flow against price at the fire; the flow in the first 30 seconds AFTER the fire; and the tell with the same
lens. Because this setup has been sliced many times, the bar is higher than usual: Holm at 0.05 on the screen years AND a confirming pass on
later years it was not chosen on.

## 2. Data and events (no outcome)

- Fires: the 10-year rebuilds of the live detectors (row 248; live parity tell 379 / 379, liquidity pull 734 / 735):
  `scratch/vacuum_10y/expansion_fires.parquet` (taken, live-comparable) and `scratch/amt_tell_10y/fires_split.parquet` (book V1,
  live-comparable). Three units: **VAC_RTH** (24,539 fires in all years), **VAC_GBX** (7,529), **TELL** (6,547, cash session only).
- Flow: `scratch/edge_plan/stalled_push/s10` = EVERY trade of the 10-year tick store summed into 10-second buckets (net aggressor
  contracts, volume, prices). A reading uses only buckets that ended before the fire's own second.
- Trade scoring: the stitched minute series (`opening_half_hour_vault.frame`), entry at the open of the first minute bar that starts at
  or after the decision time.
- Years: 2016-10 (tell) / 2017-07 (pull) to 2025-05-16 only. SCREEN = to 2021-12-31. CONFIRM = 2022-01-01..2025-05-16. The held-back
  year from 2025-05-17 is not read.

## 3. The four readings (each gives a direction: up if positive, down if negative)

| Reading | What it is | Decision time |
|---|---|---|
| CUM | net aggressor contracts / all contracts, from the session's start to the fire (09:30 for cash-session fires, 18:00 for overnight ones) | the fire |
| LAST5 | the same share over the 5 minutes before the fire | the fire |
| DIV | only fires where CUM and the price change over the same span DISAGREE in sign: trade with the flow | the fire |
| POST30 | the same share over the 30 seconds after the fire | 30 seconds after the fire |

## 4. Tests

- 12 counted tests = 3 units x 4 readings. Trade = the reading's direction, stop and target 0.10 x ADR20, out after 30 minutes (the time
  scale these setups trade on). Statistic = targets minus stops per trade, day-block bootstrap, TWO-SIDED (negative = trade against the
  flow).
- SCREEN: Holm 0.05 across the 12. A test survives with Holm p < 0.05, |effect| >= 0.05, and the same sign in both halves of the screen years.
- CONFIRM (survivors only, 2022-01..2025-05-16): one-sided in the found direction, Holm 0.05, effect >= +0.05, dollars positive after
  costs at ADR20 910.
- Described, not counted: the setup's OWN direction (is it wrong, or a coin flip); how often a 0.10 ADR20 move follows within 30 minutes
  at fires against the same clock time on the previous session (is it a good spot); each reading at those ordinary times (is it the spot
  or the reading); the top third by size of each reading; the setup's own direction when the flow agrees against when it disagrees; the
  wider 0.25 / 120 trade.

## 5. Power and what to expect

Day counts are large (about 1,100 screen days for each unit), so each test can see an effect of roughly 0.03-0.05. A null here is a real
null. My estimate before the look: flow read at ordinary times has carried no direction in this project's earlier trade-level tests, so the
most likely outcome is that no reading gives direction at the fires either; about 1 in 10 that one does.

## 6. What each outcome leads to

- A reading confirms -> a registered replay of the setup with its direction taken from that reading, then the held-back year on the user's
  go. Nothing live changes from this test.
- Nothing survives -> the fires mark busy moments, and neither the setup nor the trade-by-trade flow at that moment says which way. The
  setups stay log-only. Parked (co-025).
- The setup's own direction clearly NEGATIVE (not zero) -> the flip is its own registered test.

## 7. Checks before the look (no outcome)

Selftest 4 / 4 (span sums; where CUM starts; ordinary times; a fire never reads its own 10-second bucket). The four readings recounted on
240 random fires straight from the day files: all equal. Counts to 2025-05-16: VAC_RTH 23,274 fires (screen 11,378 / confirm 11,896),
VAC_GBX 7,036 (3,561 / 3,475), TELL 6,044 (3,022 / 3,022); 15,488 ordinary times. Outcome-free facts: the last-5-minute flow points the
setup's own way on 74% (pull, cash), 87% (pull, overnight) and 79% (tell) of fires, so LAST5 is close to the setup's own direction; the
session cumulative flow agrees with the setup only 46-54% of the time; the 30 seconds after the fire agree 49-52%.

## 8. Screen result (look 900) and Amendment A1

**Screen, years to 2021: no reading survives (smallest Holm p 0.47). The confirm years were not read for any reading.**
- Are they good spots? In the plain sense yes: a 0.10 ADR20 move within 30 minutes follows 78% of cash-session pulls against 55% of
  ordinary times (same clock time, previous session), 39% against 30% overnight, 82% against 71% for the tell. (Not matched for recent
  volatility: look 481 found no extra move once that is matched. The fires mark moments when the tape is already moving.)
- Is the direction wrong? Cash-session pull: own direction -0.024 on the screen years, -0.015 [-0.024, -0.006] on all read years:
  slightly wrong, by too little to pay when flipped (about +$1 a trade after costs). Overnight pull: +0.032 [+0.020, +0.044]: slightly
  right, about +$0.56 a trade. Tell: -0.013 [-0.032, +0.007]: a coin flip.
- Direction from the flow: session cumulative +0.014 / +0.024 / +0.017 (pull cash / pull overnight / tell), and the same reading does
  +0.035 / +0.027 / +0.021 at ordinary times: a weak general tendency, not something the fire unlocks. Last 5 minutes -0.006 / +0.019 /
  -0.033. Flow against price -0.015 / +0.019 / -0.010. The 30 seconds after the fire -0.011 / -0.019 / -0.006.
- Described: in all three units the setup's own direction did better when the session cumulative flow agreed with it than when it did not:
  pull cash -0.011 against -0.035, pull overnight +0.055 against +0.012, tell +0.001 against -0.031.

**Amendment A1, written 12:01 ET, after the screen and before any confirm-year reading result.** The agree / disagree gap is a post-screen
observation (one of 24 described splits), so it gets its own test on the unread years 2022-01-01..2025-05-16, two tests, one-sided, Holm 0.05:
- **A (the filter):** own-direction ride when CUM agrees minus when it disagrees, per unit, combined with weights fixed from the screen
  counts (pull cash 0.635, pull overnight 0.196, tell 0.169); day-block bootstrap. Screen value +0.029.
- **B (a candidate):** the overnight pull in its own direction on fires where CUM agrees: effect >= +0.05 and dollars positive after costs.
A confirmed -> "skip fires that fight the session's cumulative flow" is a real loss-trimming filter, registered forward on the log-only
fires. B confirmed -> a small overnight candidate for the held-back year (user's go). Neither -> the gap was noise; nothing is added.

## 9. RESULT of Amendment A1 on 2022-01..2025-05-16 (look 901, 2026-12-05 12:03)

- **A, the filter: NOT SHOWN.** Agree minus disagree +0.011 [90% -0.012, +0.035], p 0.20 (screen years +0.029). By unit: pull cash -0.002
  against -0.010; pull overnight +0.049 against +0.003; tell -0.018 against -0.003 (reversed). The gap repeats only overnight.
- **B, the overnight pull in its own direction when the session cumulative flow agrees: SAME DIRECTION, UNDER THE BAR.** +0.049
  [+0.026, +0.071], p 0.0002, N 1,794 (screen years +0.055, N 1,896): the same size on years it was not chosen on, 57.1% right among
  trades that reach a barrier in both periods (418 / 314 and 354 / 266). It misses the 0.05 floor by 0.001, and the money is small:
  +$3.70 a trade on one MNQ at ADR20 910, about +$0.50 at an ADR20 of 400, about 450 trades a year. Real in direction, not worth trading
  on its own after costs.

**Verdict for row 311 (to 2025-05-16; the held-back year was not read).** The fires mark busy moments (a move follows more often than
at an ordinary time), and neither the setup nor the trade-by-trade flow at that moment gives a direction that pays: cash-session pull 49.0%
right among decided trades, tell 49.2%, overnight pull 54.3%. No flow reading (session cumulative, last 5 minutes, against price, 30 seconds
after) survives; the session cumulative flow leans the same small way at ordinary times, so it is the reading, not the spot. The setups
stay log-only. PARKED (co-025). Kept as a described lead, forward-only: the overnight pull with flow agreement (same family as row 310's
overnight continuation).

## 10. Correction, 2026-12-05 (from row 313)

The "ordinary times" in sections 8 and 9 (57% / 73% / 28% followed by a move) excluded minutes within 15 minutes of a fire, which are the
busy ones, so they understated an ordinary minute: any cash-session minute is 68%, any overnight minute 21%, and a minute as active as a
fire's (same year, half hour, last-30 and last-5-minute range) is 80% / 83% / 38%. A fire is not followed by a move more often than an
equally active minute (`docs/FIRE_READINESS_PREREG_20261205.md`). The direction results are unaffected.
