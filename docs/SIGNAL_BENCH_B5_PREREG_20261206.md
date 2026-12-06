# The signal bench, batch 5: the ticks inside the break bar (register row 335)

Registered 2026-12-06 02:44 ET, before any of the 12 inputs was set against an outcome.
Family / claim `signal_bench_b5_20261206`. Script `scripts/edge_plan/signal_bench_b5.py`. Method: `docs/SIGNAL_BENCH_B2_PREREG_20261205.md`
section 4 (controls and split), unchanged.

## 1. Why this batch

The last source on the bench's plan. Batches 1 to 4 (rows 330, 331, 333, 334) used minute bars, the calendar, weather and other markets; none
passed. The user's standing rule (2026-12-04): flow and break ideas are tested at the tick level, bars only score the trade. A minute bar says
how much was bought and sold in the break bar (batch 2's `bb_flow`); it cannot say who was pushing in the last seconds before the entry,
whether large prints were behind the break, or whether trade held beyond the edge once it was crossed.

## 2. The trades

Batch 1's table, NQ and ES only (the ten-year tick store `scratch/stat_model/ticks` has no RTY): row 325's break trades, 2016-09-09..
2025-05-16; the test uses the rule-true trades (NQ 3,010, ES 3,001). No tick or bar after 2025-05-16 and none of 2010-2016 is opened.

## 3. The 12 inputs (frozen)

All read from prints stamped before the break bar's end, which is before the entry (the next bar's open). "Turned to the side" = multiplied
by +1 for a long, -1 for a short. Imbalance = (lots bought at the ask minus lots sold at the bid) / lots. The edge = the range edge the trade
broke (overnight high / low, or the first hour's).

| Group | Input | Definition |
|---|---|---|
| The last seconds of the break bar | `tk_end10S` | imbalance of the bar's last 10 seconds, turned to the side |
| | `tk_end10_share` | share of the bar's volume done in its last 10 seconds, minus one sixth |
| | `tk_burst` | the busiest single second's share of the bar's volume |
| | `tk_burstS` | whether that second was bought (+1) or sold (-1), turned to the side |
| Large prints | `tk_big_share` | share of the bar's volume in large prints (at or above the 95th percentile print size of the bar and the five minutes before it, and at least 2 lots) |
| | `tk_bigS` | imbalance of those large prints, turned to the side |
| | `tk_trade_size` | log of the bar's average print size over the average of the five minutes before |
| At the range edge | `tk_break_early` | how much of the bar was left when the first print beyond the edge came (1 = at its first second, near 0 = a last-second poke) |
| | `tk_held` | of the volume from that print on, the share traded beyond the edge |
| | `tk_postS` | imbalance from that print to the bar's end, turned to the side |
| | `tk_pre10S` | imbalance of the 10 seconds before that print, turned to the side |
| | `tk_absorb` | log of (lots per tick beyond the edge) over (lots per tick of the whole bar): heavy trade for little progress past the edge |

A trade gets tick inputs only when the bar's ticks reach the bar's own high and low within two ticks (the tick store rolls contracts a session
or two apart from the bars); otherwise its inputs are missing and take the training mean (batch 2's rule).

## 4. The test (one, frozen)

Exactly batch 2's on the NQ / ES rule-true trades: 9 walk-forward blocks; side, market, side-by-market and the picker's 31 inputs taken out of
the outcome and of every input in each training set; row 327's ridge recipe; HIGH / LOW split at the training median inside each
market-and-side cell; statistic = mean outcome of HIGH minus LOW; one-sided p with days (then months) resampled whole.

Labels: **ADDS TO THE RULE** (gap above zero, p <= 0.05), **LEANS** (above zero, p > 0.05), **NOT SHOWN** (not above zero). The run stage
refuses a second run.

## 5. Described beside it (no verdicts)

The usual breakdowns, each group alone, weights, placebo; and nine direct readings fixed here: the last 10 seconds were with the trade; a late
break (first print beyond the edge in the last 15 seconds); an early break that held (beyond the edge in the first 15 seconds and 80% of the
later volume beyond it); flow after the break print went against the trade; large prints with / against the trade; one second held a third of
the bar's volume, and that second with / against the trade. No flag is joined after the run.

## 6. Power and odds

About 5,300 trades get a forecast; the error of the gap is near 13 dollars a trade. A true gap of 21 is found half the time and 32 four times
in five.

My odds before the run: ADDS about 1 in 8, LEANS about 1 in 2, NOT SHOWN about 3 in 8. This is the fifth batch-level test on these years;
luck alone passes at least one of five about 1 time in 4.

## 7. What each outcome means

- **ADDS:** a lead only. Tick inputs were never read on 2010-2016, but that window's break trades have been opened three times; a look
  there, on the held-back ticks after 2025-05-16 or on forward trades each needs the user's go.
- **LEANS / NOT SHOWN:** parked for the break trade. The bench has then used every source on its plan; whether it goes on is the user's call.

Retire rule: a batch is not re-run with changed definitions on 2016-2025; the bench stops only on the user's word.

## 8. Limits known before the run

- Aggressor side comes from the data vendor's bid / ask flag; prints with no flag count as neither.
- A break bar in the first minute of the cash session has no quiet five minutes before it; `tk_trade_size` then compares against the
  pre-open minutes.
- The entry is the next bar's open: on Sim1 the order goes out at the bar's end, so these inputs could be computed live only with a tick feed
  read in that same second.

## 9. Build checks, written 2026-12-06 02:46 ET before the run (look 973)

- Table: 8,089 NQ / ES break trades, 6,011 rule-true; 6,002 of them carry tick inputs (99.9%).
- **The ticks and the bars agree.** A tick file with at least five prints in the bar exists for 99.8% (NQ) and 99.9% (ES) of the trades, and
  on every one of those the bar's ticks reach the bar's own high and low within two ticks. The bar's own high / low is beyond the rebuilt
  edge on 100% of trades, so the edge used here is the one the trade broke.
- Counts (rule-true trades): the last 10 seconds with the trade 3,315, against 2,646; a late break 1,110; an early break that held 937; flow
  after the break print against the trade 1,453; large prints with the trade 5,096, against 897; one second holding a third of the bar 250.
- Typical values: the busiest second is with the trade about nine times in ten; the 10 seconds before the first print beyond the edge lean
  the trade's way (+0.34); large prints carry 31% of the bar's volume.
- Wrecked-ticks check: with every print at or after the break bar's end spoiled (price 9e9, a million lots, sold against the trade) on 120
  trades, no input moved (largest change 0).
- Two fixes after registration, neither to a definition: the self-test's large-print example (its first version made every print "large")
  and an argument check in the wrecked-ticks routine. The inputs and the table are as registered.

## 10. Result, 2026-12-06 02:48 ET (looks 974 the run, 975 audit)

Dollars a trade on one MNQ at ADR20 910.4. Period 2017-09..2025-05 for the test (5,343 rule-true NQ / ES break trades with a forecast),
2016-10..2025-05 for the direct readings (6,011). Nothing after 2025-05-16 and none of 2010-2016 was opened.

### 10.1 The test: NOT SHOWN

HIGH +26.81 (n 2,775) vs LOW +33.15 (n 2,568): **gap -6.34 [-29.44, +16.27], one-sided p 0.68.** NQ +7.9, ES -15.8; inside longs -10.5, inside
shorts +2.4; halves -7.2 / -4.5; **2023-25 -7.5**; ahead in 3 of 9 years. Placebo mean +6.2 (14 of 20 at or above the real gap).

Fifth batch-level test on these years, none passed (p 0.29, 0.088, 0.059, 0.996, 0.68).

### 10.2 Groups alone (described)

| Group | Gap HIGH - LOW | p | 2023-25 | Years ahead |
|---|---|---|---|---|
| The last seconds of the break bar (4) | +12.83 [-10.29, +35.63] | 0.17 | +38.6 | 6 of 9 |
| Large prints (3) | -8.85 [-31.11, +13.08] | 0.75 | -47.1 | 5 of 9 |
| At the range edge (5) | -19.34 [-40.40, +1.19] | 0.94 | -31.9 | 3 of 9 |

The model chose its heaviest penalty in 7 of 8 blocks: it found almost nothing to fit.

### 10.3 Direct readings (flagged trades against the rest)

| Reading | Flagged | The rest | Gap | 2023-25 flagged |
|---|---|---|---|---|
| The last 10 seconds were with the trade | +28.6 (n 3,315) | +35.9 | -7.3 [-27.7, +12.9] | -0.9 |
| A late break (first print beyond the edge in the last 15 seconds) | +41.4 (n 1,110) | +29.7 | +11.7 [-14.4, +37.9] | -0.3 |
| An early break that held | +18.4 (n 937) | +34.4 | -16.0 [-43.9, +12.4] | +14.5 |
| After the break print the flow went against the trade | +39.1 (n 1,453) | +29.6 | +9.5 [-14.1, +32.7] | +15.9 |
| Large prints were with the trade | +36.2 (n 5,096) | +7.8 | +28.5 [+1.5, +55.9] | +16.9 |
| Large prints were against the trade | +8.5 (n 897) | +36.0 | -27.5 [-55.1, -0.2] | -42.5 |
| One second held a third of the bar's volume | +45.0 (n 250) | +31.3 | +13.7 [-28.1, +56.0] | +7.0 |
| That burst second was with the trade | +42.7 (n 234) | +31.4 | +11.3 [-31.7, +54.5] | +17.2 |
| That burst second was against the trade | +78.5 (n 16) | +31.8 | +46.7 [-78.2, +180.4] | 16 trades: cannot be judged |

What a trader would expect does not show: a push still going in the last 10 seconds, an early break that held, and trade holding beyond
the edge are no better than their opposites.

### 10.4 Audit of the large-prints reading (look 975)

- Raw, trades whose large prints went against them (15% of trades) made +8.5 against +36.0: below the rest in 8 of 10 years (2018 +33 and 2021
  +40 above), NQ -39.3, ES -15.8, 2023-25 -58.9, before 2023 -16.1.
- **With side, market and the picker's 31 inputs taken out by the training fit the gap is -17.3 [-47.7, +13.5]:** about a third of it was
  already in the picker's inputs, and what is left cannot be told from zero.
- It is mostly the minute bar's own flow seen again (link +0.83 with batch 2's `bb_flow`, which showed nothing: -1.4), and as a single input
  through the walk-forward it sorts the wrong way (gap -23.2, ahead 1 of 9 years).
- It is the largest of nine direct readings; one of nine looks this good by luck about one time in three.

Reading: a weak described lead, not a filter. To use it live the tick feed would have to be read in the second the break bar ends.

### 10.5 What follows

- Label NOT SHOWN: parked for the break trade. Nothing is frozen, logged or gated; Sim1 is unchanged.
- **The bench has used every source on its plan: five batches, 79 inputs beyond the picker's 31, none passed.** The inputs were the calendar
  and bigger picture, the break bar and the path into it, weather / news / seasons / holidays, yesterday's value area and bonds / euro, and
  the ticks inside the break bar.
- **Why more batches on these years cannot settle it:** the effects that showed are 20 to 30 dollars a trade, and the error of a gap on
  these trades is 11 to 16. Each further batch adds one more chance of a lucky pass (five so far: about 1 in 4) without adding trades.
  The clean look at 2010-2016 had an error near 19 and left the two best leads (the near-half rule, speed into the break) leaning.
- Whether the bench goes on, and with what, is the user's call (section 7).
