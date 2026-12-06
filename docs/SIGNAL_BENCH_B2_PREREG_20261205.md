# The signal bench, batch 2: the break bar, the path into it, the time of day (register row 331)

Registered 2026-12-05 23:01 ET, before any of the 16 inputs was set against an outcome.
Family / claim `signal_bench_b2_20261205`. Script `scripts/edge_plan/signal_bench_b2.py`. The method and its reasons are in
`docs/SIGNAL_BENCH_B1_PREREG_20261205.md` (register row 330); this page freezes only what is new.

## 1. Why this batch

The user (2026-12-05, about 22:45): "How do we keep honing the signal like renaissance the best WE can?" Batch 1 (row 330) put 20 inputs about the
bigger picture on top of the plain rule (bigger ranges, calendar, Fed day, sequence, other markets, volatility) and did not pass: gap +9.71,
p 0.29. Batch 2 takes a different kind of information: what the break itself looked like, how price came into it, and when in the day it happened.
The picker's 31 inputs hold the 30-minute move, flow and volume state, but nothing about the break bar itself and only a straight-line time of day.

## 2. The trades

Batch 1's table (`scratch/edge_plan/signal_bench_b1/pooled.parquet`): row 325's break trades on NQ, ES and RTY, 2016-09-09..2025-05-16, 11,592
trades, 8,697 of them rule-true. The test uses the rule-true trades. No bar after 2025-05-16 and none of 2010-2016 is opened.

## 3. The 16 inputs (frozen)

`b` = the break bar (the first bar to trade beyond the edge). The entry bar `b + 1` is never read. ADR = the session's ADR20. "Turned to the side"
= multiplied by +1 for a long, -1 for a short. The edge = the broken side of the overnight range or of the first hour.

| Group | Input | Definition |
|---|---|---|
| The break bar | `bb_rng` | its high minus low, in ADR units |
| | `bb_close` | where it closed inside its own range: (close - midpoint) / range, turned to the side; 0 for a bar with no range |
| | `bb_body` | its close minus its open, in ADR units, turned to the side |
| | `bb_vol` | log of (its volume + 1) over (the mean volume of the 30 bars before it + 1) |
| | `bb_flow` | (at-ask - at-bid volume) / (their sum) of the bar, turned to the side |
| | `bb_ext` | how far past the edge it closed: (close - edge) turned to the side, in ADR units (negative = closed back inside) |
| | `closed_out` | 1 when it closed beyond the edge, 0 when only its wick did |
| The path into it | `touches` | bars before it (up to 60, not before the range was complete) whose extreme on the trade's side lay within 0.01 ADR of the edge |
| | `squeeze` | high minus low of the 30 bars before it, in ADR units |
| | `run5` | the move over the 5 bars before it, in ADR units, turned to the side |
| Time of day | `t_dead`, `t_open`, `t_am1`, `t_ib`, `t_am2`, `t_lunch` | the break bar starts 09:30-09:34, 09:35-09:44, 09:45-10:29, 10:30-10:44, 10:45-11:59, 12:00-13:29 (13:30-15:00 is the base) |

Counts by time bucket among rule-true trades, read before registration with no outcome: 1,772 / 873 / 1,158 / 2,314 / 1,826 / 486 / 268.

## 4. The test (one, frozen)

As batch 1's section 4, with two changes that its section 8.2 called for:

1. **Controls.** Out of the outcome and of every input, by least squares in each training set: constant, side, ES, RTY, side x ES, side x RTY, and
   the picker's 31 inputs (standardized on the training set, clipped at 4). Batch 1's inputs are not used at all.
2. **The split.** HIGH = the forecast from the 16 inputs is at or above the training median of fitted forecasts of the trade's OWN market-and-side
   cell (six cells; the overall median for a cell with under 20 training trades). So HIGH and LOW hold the same mix of longs, shorts and markets.

The rest is unchanged: pooled rule-true trades, 9 walk-forward blocks, expanding, at least 200 training trades, row 327's ridge recipe; statistic =
mean outcome of HIGH minus LOW; one-sided p from `overnight_busy_quiet.diff_test` (days, then months, resampled whole).

Labels: **ADDS TO THE RULE** if the gap is above zero with p <= 0.05; **LEANS** if above zero with p > 0.05; **NOT SHOWN** otherwise. The run
stage refuses a second run.

## 5. Described beside it (no verdicts)

- The gap inside market-and-side cells; by market, side, half, 2023-25, year; the HIGH share and long share.
- The sized book: forecast (in training standard deviations, clipped at 2) times the outcome with the controls taken out. This is the dollars a
  trade gained by sizing up and down with the forecast in place of a yes / no split.
- Each group alone, and the batch without each group; the last model's weights and their sign over the blocks.
- The time-of-day table read directly: dollars a trade and count per bucket, pooled and NQ alone, and the first five minutes against the rest
  (Sim1's 09:30-09:34 dead zone is not applied to this trade today; row 328's open flag).
- The same models on the trades the rule skips. Placebo: outcomes shifted within each market, 20 runs.

## 6. Power and odds (from batch 1's look 957; the same trades)

7,730 rule-true trades get a forecast. All 16 inputs differ trade by trade, so the trade-by-trade error applies: about 10.7 dollars a trade. A true
gap of 18 is found half the time, 27 four times in five, 39 nearly always. The plain rule's own gap was +64 / +35 / +30 on NQ / ES / RTY.

My odds before the run: ADDS about 1 in 5, LEANS about 1 in 2, NOT SHOWN about 3 in 10. This is the second batch-level test on these years, so
the chance that at least one of the two passes by luck alone is about 1 in 10. A pass is therefore a ticket to the clean look, not a result.

## 6a. Build checks, written 2026-12-05 23:02 before the run (look 960; no statistic on outcomes)

11,592 trades, 8,697 rule-true; every input has a reading on every trade. Wrecked-bars check: with the entry bar and every later bar of the session
set to nonsense (prices and volumes), one trade at a time over 120 trades, no input changed. Recount of "closed beyond the edge" from the raw NQ
bars by plain pandas (the overnight or first-hour edge rebuilt from scratch): 300 of 300 equal. Among rule-true trades 59% of break bars closed
beyond the edge; 60% had no earlier touch of the edge.

## 7. What each outcome means

- **ADDS:** freeze the batch on all rule-true trades; log HIGH / LOW beside the picker tag and the rule tag on the break trade's paper log (logged
  only, no order changes); name it as a test of the 2010-2016 look if the user gives that go (NQ and ES have those years).
- **LEANS / NOT SHOWN:** nothing frozen or logged. The time-of-day table still answers row 328's dead-zone flag as a described reading for the
  user's decision. Batch 3 takes information from outside the minute bars (CPI and payroll days once a date list is on hand, tick-level flow at
  the break, yesterday's value area, bond and currency night moves).

Retire rule: a batch is not re-run with changed definitions on 2016-2025; the bench stops only on the user's word.

## 8. Limits known before the run

- The same years and markets as rows 329 and 330.
- `bb_ext`, `bb_rng` and `bb_body` move the entry price (the next bar's open) and so the trade's distance, which the picker's `dist` already
  holds; with `dist` among the controls what is tested is their information beyond it.
- A fifth of rule-true breaks fall in the first five minutes, when live fills are at their worst; the history prices entries at the next bar's
  open with the house cost, so the first-five-minutes figure may flatter what Sim1 would get.
