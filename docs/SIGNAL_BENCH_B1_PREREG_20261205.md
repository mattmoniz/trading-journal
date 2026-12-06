# The signal bench, batch 1: 20 new weak inputs on top of the plain rule (register row 330)

Registered 2026-12-05 22:53 ET, before any of the 20 inputs was set against an outcome.
Family / claim `signal_bench_b1_20261205`. Script `scripts/edge_plan/signal_bench.py`.

## 1. Why

The user (2026-12-05, about 22:45): "How do we keep honing the signal like renaissance the best WE can?", with a pasted list of signal kinds
(calendar and time-of-day patterns, positioning habits, release windows, short mean reversion, short trend, price / volume / volatility data) and the
note that signals are weighted by expected return after costs, not switched on and off.

Where the break trade stands (rows 325, 327, 329, all on 2016-09 to 2025-05 unless said):

- The break trade itself is confirmed on 2010-2016 (row 325).
- Row 327 stacked 31 inputs into a picker on NQ. Row 329 showed the picker does not travel to ES and RTY, but one plain rule inside it does: take the
  break only when the break bar closes in the half of yesterday's cash range on the break's side.
- Inside the rule, the picker's other inputs added about +14 a trade on NQ (described, not a test). So more weight-fitting on the same 31 inputs has
  little left to give. Honing needs NEW information.

The bench is the way new information gets in:

1. Inputs are chosen in batches BEFORE their outcomes are read, each with one frozen definition.
2. A batch is judged by ONE test: does it sort the trades the current stack already takes? Single inputs are described, never tested one by one.
3. The fit is pooled over NQ, ES and RTY (the picker fitted on NQ alone did not travel) and walk-forward (a trade is scored only by a model fitted on
   earlier sessions).
4. What is already known is taken out first, so it cannot pass as news: the trade's side, the market, and side by market (row 329 showed longs doing
   better than shorts on all three markets, and the markets differing in level).
5. A batch that passes is frozen and logged beside each paper-log trade. It changes no order. Clean confirmation is the one 2010-2016 look (the user's
   go) and the forward paper log.

## 2. The trades

Row 325's break trades, built by row 329's code path (NQ from the saved trade file, ES and RTY from the same book function), 2016-09-09..2025-05-16.
Outcomes in ADR20 units after cost, shown as dollars a trade on one MNQ at ADR20 910.4. The test uses only RULE-TRUE trades (row 329's rule; about
8,700 over the three markets). No bar after 2025-05-16 and none of 2010-2016 is opened.

## 3. The 20 inputs (frozen)

All are read at the close of the break bar or earlier. "Turned to the side" means multiplied by +1 for a long, -1 for a short. None is among the
picker's 31 inputs.

| Group | Input | Definition |
|---|---|---|
| Bigger-range location | `p_wk` | where the break bar's close sits in LAST WEEK's cash range (Mon-Fri, bars 09:30-15:59): (close - midpoint) / range, clipped to +/-2, turned to the side |
| | `p_20d` | the same against the cash high / low of the 20 sessions before today (at least 10) |
| Calendar | `mon`, `fri` | the session is a Monday / a Friday |
| | `tom` | turn of the month: the last session of a month or one of its first three |
| | `opex` | the session's week holds the third Friday of the month |
| | `monS`, `friS`, `tomS`, `opexS` | each flag turned to the side (a long or short lean on those days) |
| Fed day | `fomc`, `fomcS` | a scheduled FOMC decision day (`scripts/quant/data/fomc_scheduled_2010_2025.csv`); the flag turned to the side |
| Sequence in the day | `n_prior` | counted break trades of this market earlier in the session |
| | `opp_prior`, `same_prior` | an earlier one today was the other way / the same way |
| Other markets agree | `conf` | how many of the other two markets have their last close beyond their OWN same edge (overnight or first hour) on the trade's side: 0, 1, 2 |
| Volatility | `yr_rng` | yesterday's cash range in ADR20 units |
| | `vix_lvl` | the last VIX close before today, ranked among the 250 closes before it, minus one half (`scripts/quant/data/vix_close_1990_20250516.csv`) |
| | `vix_d1S`, `vix_d5S` | minus the log change of that VIX close over 1 / 5 closes, turned to the side (positive = VIX moved with the trade) |

Left for a later batch because the data is not on hand: CPI and payroll days (the download of public release dates was refused), yesterday's value
area, break-bar order flow from ticks, bond and currency moves.

## 4. The test (one, frozen)

1. Pooled rule-true trades, sorted by date. Blocks: `validate.purged_walk_forward`, 9 blocks, expanding, at least 200 training trades (row 327's
   settings). A block is scored by a model fitted on strictly earlier sessions; the first block has no forecast.
2. In each training set: least squares of the outcome and of every input on the controls (constant, side, ES, RTY, side x ES, side x RTY). Then row
   327's ridge recipe on what is left: standardize, clip at 4, penalty from (10 ... 10000) by the 70 / 30 rule, ridge. Missing readings take the
   training mean.
3. HIGH = a trade whose forecast from the 20 inputs is at or above the training median of fitted forecasts; LOW = the rest.
4. Statistic: mean outcome of HIGH minus LOW. One-sided p from `overnight_busy_quiet.diff_test` (days, then months, resampled whole; the three
   markets' trades of one day stay together).

Labels: **ADDS TO THE RULE** if the gap is above zero with p <= 0.05; **LEANS** if above zero with p > 0.05; **NOT SHOWN** if not above zero.
One test, so no multiple-test correction. The run stage refuses a second run.

## 5. Described beside it (no verdicts)

- The gap by market, by side, by half, for 2023-25 and by year; the long share and market mix of HIGH and LOW (they should match).
- Each group alone, and the batch without each group.
- The last model's weights and how often each kept its sign over the blocks.
- The batch with the picker's 31 inputs also taken out (is it new information?).
- The same models on the trades the rule skips.
- Placebo: outcomes shifted within each market by a random number of trades, 20 runs.

Power (section 5a) is added from the spread of outcomes before the run.

## 5a. Power and odds, written 2026-12-05 22:55 before the run (looks 956 build, 957 power)

Build (look 956; no statistic on outcomes): 11,592 trades (NQ 4,063, ES 4,026, RTY 3,503), the same counts as row 329; 8,697 rule-true
(NQ 3,010, ES 3,001, RTY 2,686). Every input has a reading on every trade. Wrecked-bars check: with the entry bar and every later bar of the
session set to a nonsense price in all three markets, one trade at a time over 120 trades, no bar-reading input changed. Recount of last week's
location from the raw NQ bars by plain pandas: 300 of 300 equal. A session holds at most two break trades (one per range), so `n_prior` is 0 or 1
and equals `opp_prior` + `same_prior`; the ridge is indifferent to that.

Power (look 957; random splits, no input used): 7,730 rule-true trades get a walk-forward forecast. The standard error of a half-and-half gap is
10.7 dollars a trade when trades are split one by one and 15.7 when whole days are split; the batch mixes both kinds of input, so the truth lies
between.

| True gap | Found (trade-by-trade error) | Found (whole-day error) |
|---|---|---|
| 18 | half the time | about 1 time in 3 |
| 27 | 4 times in 5 | about half the time |
| 39 | nearly always | 4 times in 5 |

For scale: the plain rule's own gap was +64 on NQ, +35 on ES, +30 on RTY; the picker inside the rule added about +14 on NQ.

My odds before the run: ADDS about 1 in 4, LEANS a little under 1 in 2, NOT SHOWN about 3 in 10. Most of the 20 are long shots one by one; the
bigger-range location is the one with a reason behind it (the rule that replicated is the same idea on yesterday's range).

## 6. What each outcome means

- **ADDS:** the batch is a lead with a passed walk-forward test on years and markets already used for the rule. Next: freeze it on all rule-true
  trades, log HIGH / LOW beside the picker tag and the rule tag on the paper log (logged only), and add it as the third named test of the 2010-2016
  look if the user gives that go (NQ and ES have those years; RTY does not). The groups that carried it steer batch 2.
- **LEANS:** nothing is frozen or logged. The described group table steers batch 2; no group may be re-tested on these years as if new.
- **NOT SHOWN:** these 20 inputs are parked as inputs for the break trade. Batch 2 takes other kinds of information (section 3's last paragraph).

Retire rule: the bench is stopped as a method only on the user's word. A batch is not re-run with changed definitions on 2016-2025.

## 7. Limits known before the run

- The same years and markets in which the rule was found and replicated. ES and RTY share NQ's calendar days.
- Day-level inputs (calendar, Fed day, VIX, yesterday's range) put whole days in HIGH or LOW, which widens the error; the power section gives both
  the trade-by-trade and the whole-day figure.
- Markets agreeing (row 320) and crossing from one side of a range to the other (row 322) were not shown as trades of their own. Here they are
  inputs to a stack, which is a different use, and they get no verdict of their own.
- A pass here is not a clean confirmation. That needs 2010-2016 (the user's go) or forward trades.

## 8. Result, 2026-12-05 22:58 (looks 958 the run, 959 audit)

All figures: rule-true break trades, NQ + ES + RTY, the 7,730 with a walk-forward forecast (2017-09 to 2025-05), dollars a trade on one MNQ at
ADR20 910.4. No bar after 2025-05-16 and none of 2010-2016 was opened.

### 8.1 The test: LEANS (not a pass)

| | HIGH | LOW | Gap | 90% range | p |
|---|---|---|---|---|---|
| All 20 inputs | +27.00 (n 4,244) | +17.29 (n 3,486) | **+9.71** | -13.55 to +32.89 | 0.2919 |

- By market: NQ +8.9, ES +7.8, RTY +11.8. Halves +14.0 / +4.8. 2023-25 +44.3. Ahead in 6 of 8 years (2018 +54, 2019 -24, 2020 +14, 2021 +3,
  2022 -88, 2023 +98, 2024 +10, 2025 to May +43).
- The fit chose the heaviest penalty on the list (10,000) in 7 of 8 blocks: it found almost nothing to hold on to. No weight is above 8 dollars
  per standard deviation.
- Placebo (outcomes shifted within each market, 20 runs): mean gap -0.9, spread 11.4, largest +23.7; 3 of 20 at or above the real gap.
- Side balance: HIGH is 60% longs, LOW 52%. Longs are known to do better (row 329), so part of the gap is that. With side and market held equal
  (the gap inside each market-and-side cell, weighted by size) the gap is **+7.0**; inside longs +2.5, inside shorts +13.2.

### 8.2 The groups (described; two of the figures are not usable)

| Group alone | Gap | p | Reading |
|---|---|---|---|
| Bigger-range location (2) | -3.5 | 0.59 | nothing: last week's and the 20-session range add nothing to yesterday's range |
| Calendar (8) | +12.6 | 0.22 | not usable as printed: inside longs +35.5, inside shorts -20.3 |
| Fed day (2) | +33.8 | 0.024 | **an artifact, not a Fed-day effect** (below) |
| Sequence in the day (3) | +9.5 | 0.20 | inside longs +1.1, inside shorts +14.6 |
| Other markets agree (1) | -12.4 | 0.87 | leans the WRONG way; ahead in 1 of 8 years |
| Volatility (4) | +3.5 | 0.41 | nothing |

**Audit of the Fed-day figure (look 959).** A group made of rare flags gives nearly every trade the same forecast, and the median split then falls
back on the tiny differences left by the side-and-market adjustment. In the Fed-day-alone model every non-Fed long was HIGH and every non-Fed short
was LOW (long share 98% against 5%). Its +33.8 is the long-against-short gap already known from row 329. Read directly: rule-true break trades on
the 66 Fed days made -18.7 a trade (n 250; longs -35.2 on 162, shorts +11.7 on 88) against +24.0 on other days (n 7,480); gap -42.7, 90% range
-91.5 to +7.0. Worse on Fed days if anything, and too few trades to say.

**Method fix for the next batch:** the HIGH / LOW split is made inside each market-and-side cell, and rare flags are read directly, not through a
median split.

### 8.3 Other described figures

- **With the picker's 31 inputs also taken out:** HIGH +35.03 (n 4,097) against LOW +8.62 (n 3,633), gap +26.41, 90% range +2.82 to +50.18,
  p 0.0456; halves +28.5 / +24.2; 2023-25 +21.9; inside longs +25.9, inside shorts +23.1; NQ +24.8, ES +22.6, RTY +31.7; ahead in 4 of 8 years.
  One of about ten side figures, so it carries no verdict. What it suggests: the new inputs may only show once the old ones are held equal, so the
  next stack should be fitted with old and new inputs together.
- **On the trades the rule skips:** HIGH -16.47 against LOW -14.60. The batch rescues nothing there.
- **Weights of the last model** (dollars per standard deviation; share of blocks with the same sign): fri +7.6 (88%), tom +6.2 (100%), vix_lvl +6.2
  (100%), tomS -4.9 (100%), friS +4.8 (100%), mon +4.5 (88%), fomcS -4.0 (100%), p_wk -2.9 (50%), fomc -2.9 (88%), monS +2.3 (75%), n_prior +2.2
  (100%), vix_d1S -2.1 (100%), same_prior +2.0 (100%), vix_d5S -1.7 (75%), yr_rng -1.6 (50%), opex -1.0 (62%), opp_prior +0.5 (75%), p_20d +0.5
  (75%), conf +0.3 (12%), opexS +0.2 (100%).

### 8.4 Where it stands

- Batch 1 does not pass. Under section 6 nothing is frozen and nothing is logged on the paper log. None of the six groups may be re-tested on
  2016-2025 as if new.
- What it does tell us: the rule is about YESTERDAY's range in particular (bigger ranges add nothing), and a break the other markets have already
  made is no better (if anything worse), in line with row 320.
- Next test: batch 2, other kinds of information: the break bar itself (its size, where it closed, its volume and flow, how far past the edge),
  the path into it (tests of the edge, how tight the range was, the last few bars), and finer time of day; split inside market-and-side cells.
  CPI and payroll days wait for a date list.
- Retire rule unchanged (section 6).
