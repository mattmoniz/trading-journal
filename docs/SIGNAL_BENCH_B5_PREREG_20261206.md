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
