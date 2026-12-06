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

## 9. Result, 2026-12-05 23:04 (looks 961 the run, 962 audit)

All figures: rule-true break trades, NQ + ES + RTY, the 7,730 with a walk-forward forecast (2017-09 to 2025-05), dollars a trade on one MNQ at
ADR20 910.4. No bar after 2025-05-16 and none of 2010-2016 was opened.

### 9.1 The test: LEANS (not a pass)

| | HIGH | LOW | Gap | 90% range | p |
|---|---|---|---|---|---|
| All 16 inputs | +31.52 (n 3,844) | +13.82 (n 3,886) | **+17.70** | -0.96 to +36.41 | 0.0883 |

- The split is balanced this time: HIGH is 57% longs, LOW 55%; inside market-and-side cells the gap is +17.8.
- By market: NQ +9.8, ES +43.1, RTY +2.6. Inside longs +1.8, inside shorts +37.0. Halves +21.1 / +15.7. **2023-25 +0.2.** Ahead in 5 of 8 years
  (2018 -16, 2019 +45, 2020 +37, 2021 +49, 2022 +16, 2023 -5, 2024 -2, 2025 to May +12).
- Sized by the forecast in place of a yes / no split: +8.26 a trade, 90% range -1.66 to +18.31, p 0.12.
- The heaviest penalty was chosen in 7 of 8 blocks. Placebo (20 runs): mean -3.0, spread 13.5, largest +23.3; 2 of 20 at or above the real gap.

### 9.2 The groups (described, no verdicts)

| Group alone | Gap | 90% range | p | 2023-25 | Years ahead |
|---|---|---|---|---|---|
| The break bar (7) | -2.4 | -20.4 to +15.8 | 0.58 | -10.5 | 4 of 8 |
| The path into it (3) | **+24.1** | +5.0 to +43.3 | 0.021 | +23.2 | 8 of 8 |
| Time of day (6) | -1.3 | -21.3 to +18.6 | 0.53 | +10.5 | 4 of 8 |

The batch without the path group: -10.8. The whole lean comes from that group, and inside it from one input (audit, look 962):

| Input alone | Gap | 90% range | p | NQ / ES / RTY | Longs / shorts | 2023-25 | Years ahead |
|---|---|---|---|---|---|---|---|
| `run5` (the move over the 5 bars before the break bar, with the break) | **+31.7** | +12.4 to +50.8 | 0.005 | +33.1 / +49.0 / +13.0 | +7.4 / +62.5 | +48.6 | 7 of 8 |
| `touches` | +10.9 | -8.1 to +30.1 | 0.17 | +19.4 / +16.4 / -3.1 | +13.9 / +6.2 | +8.1 | 6 of 8 |
| `squeeze` | +2.7 | -16.9 to +21.7 | 0.42 | -23.2 / +4.4 / +27.3 | -13.0 / +22.9 | -10.0 | 5 of 8 |

- Plain thirds of `run5` with no model (cuts 0.031 and 0.074 ADR, from the whole sample): low +13.5, middle +21.1, high +40.8 a trade (n 2,899
  each); NQ alone +31.9 / +38.9 / +54.0; 2023-25 -32.5 / +36.3 / +2.2 (not in order in the latest stretch).
- It is not the first-five-minutes effect: the path group on breaks from 09:35 on gives +24.1 (p 0.033). `run5` is linked -0.19 with the
  first-five-minutes flag, +0.35 with the picker's 30-minute move (which is among the controls) and -0.04 with the break bar's body.
- It sits almost wholly in shorts: a downside break that comes after five minutes of falling did far better than one that drifted to the edge.
  That fits the user's own read of this market (ups grind, downs are fast), which is a reason to take it seriously and also a story told after
  seeing the number.
- **Selection.** `run5` is the best of 16 inputs in this batch and of 36 over the two batches. Allowing for that, the chance that the best one
  looks this good by luck alone is about 1 in 12 (this batch) to 1 in 6 (both batches). It is a lead for a clean test, not a result.

### 9.3 Time of day read directly (described; for the dead-zone decision of row 328)

| Break bar starts | Pooled (n) | NQ alone (n) | NQ alone 2023-25 (n) |
|---|---|---|---|
| 09:30-09:34 | +10.0 (1,772) | +28.8 (635) | +14.3 (200) |
| 09:35-09:44 | +41.3 (873) | +49.9 (299) | +11.6 (62) |
| 09:45-10:29 | +34.4 (1,158) | +56.2 (394) | +54.7 (107) |
| 10:30-10:44 | +22.9 (2,314) | +44.8 (814) | +56.4 (235) |
| 10:45-11:59 | +25.7 (1,826) | +36.3 (614) | +17.4 (154) |
| 12:00-13:29 | +42.7 (486) | +49.0 (173) | -20.0 (53) |
| 13:30-15:00 | +15.8 (268) | +32.0 (81) | +8.8 (21) |

First five minutes against the rest: pooled +10.0 against +29.0, gap -18.9 (90% range -45.3 to +8.2); NQ alone +28.8 against +45.0, gap -16.2
(-52.6 to +21.0). The first five minutes are the weakest bucket and still above zero on NQ in history, where the entry is priced at the next
bar's open with the flat house cost; live fills at the open are worse than that. A fifth of the trades are there.

### 9.4 Other described figures

- On the trades the rule skips: HIGH -8.73 against LOW -21.77, gap +13.0 (p 0.25). No rescue.
- Weights of the last model (dollars per standard deviation; share of blocks with the same sign): run5 +7.8 (100%), t_ib -4.4 (100%), t_lunch
  +4.0 (88%), t_open +3.3 (100%), closed_out +3.1 (100%), bb_vol -2.8 (88%), t_dead -2.4 (62%), t_am1 +1.9 (88%), squeeze +1.6 (100%), touches
  -1.5 (38%), bb_flow -0.9 (62%), t_am2 -0.5 (62%), bb_body +0.5 (50%), bb_ext -0.5 (88%), bb_rng +0.4 (25%), bb_close +0.2 (100%).
- The break bar's own shape (size, close-through or wick, volume, flow) adds nothing once the picker's inputs are held equal.

### 9.5 Where it stands

- Batch 2 does not pass. Under section 7 nothing is frozen and nothing is logged; no order changes.
- One lead comes out of it: speed into the break (`run5`), strongest on shorts. It cannot be tested again on 2016-2025. Its clean test is the
  2010-2016 look: if the user gives that go, the look would carry three named tests under Holm 0.05: the plain rule, the frozen picker, and
  "rule-true trades with `run5` above 0.05 ADR against those below" (the cut frozen here, before any 2010-2016 bar is read; 0.05 sits between the
  two third-cuts). Power for the third on NQ + ES there (about 4,400 rule-true trades, error about 15): a true gap of 32 is found about half the
  time under Holm.
- Next batch (3): information from outside the minute bars of the market itself: bond and currency night moves, yesterday's value area, CPI and
  payroll days (needs a date list), tick-level flow at the break.
