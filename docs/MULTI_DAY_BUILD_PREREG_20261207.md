# The multi-day build: the ending point of control, the congestion, the break (register row 372; describe only)

STATUS: REGISTERED 2026-12-07 14:56 ET, before the measurement is run. Describe only: NO counted test, no verdict word. Family
`tpo_value_edge_20261207` (the look is logged with 0 tests). Script `scripts/edge_plan/multi_day_build.py`; claim `multi_day_build_20261207`.
NQ cash sessions on the roll-adjusted series, 2016-09-09..2025-05-16. Nothing is live.

## 1. The user's read (2026-12-07, with three charts: daily TPO profiles, 4-hour, daily)

> "you can see the builds here on these 3 types of charts" ... "follow the ending point of control. the congestion points that we can fade off
> possibly. and the inevitable break one way or the other" ... "you can see where the market spent a bunch of its time on previous days and where the
> POC ended...and how it kept moving day after day"

On the charts the orange boxes are builds (several days overlapping), the circles each day's ending point of control, the arrows single prints on
the daily chart.

## 2. Why describe first

- A counted test on these years could only confirm a very large effect: a break of a build's box happens on 293 days in 8.7 years (the look could
  see about 40 dollars a trade or more), the fade of its edges 494 times on 251 days (about 43 dollars). Today's fades of known edges ran -7 to -30
  dollars and the "with the break" leans about +20: under what such a test can see. The user was to choose; a description needs no such choice and
  is what the tick-level reading of the single print (row 370) did.
- So this row measures what the user sees on the chart and draws it. Anything it shows is a description of years already read many times; a verdict
  on it has to come from days it was not found on (a forward log, or 2010-2016 on the user's go).

## 3. Exact definitions (fixed before any outcome)

A day's state is known at its open, from the three cash days before it:

- **Spread** = the highest minus the lowest of their three ending points of control, as a share of ADR20. **BUILD** = spread in the lowest third
  against the 250 sessions before (causal); **MOVING** = the highest third; the rest middle.
- **The box** = the highest high and the lowest low of those three days.

Measured, for BUILD against middle and MOVING days:

1. **The day and the box**: opens inside; then stays inside all day, pokes out and closes back inside, or closes outside. The day's range.
2. **"The inevitable break"**: at the first day of each run of BUILD days the box is frozen; days until the first cash close outside it (up to 10);
   the side; how far beyond the edge; the break day's range.
3. **After the break**: the next day close to close and open to close (the intraday form, with costs), three days close to close, all in the
   break's direction; how often price closes back inside the box within three days; whether the break side equals the drift of the points of
   control inside the build, or the half of the box the last point of control sat in.
4. **"Follow the ending point of control"**: how often the point of control moves the same way as the day before, and after two equal moves; what
   today's open to close does in the direction of yesterday's move.
5. **"The congestion points that we can fade"**: on days opening inside the box, row 366's numbered test of the box's top and bottom (imported), the
   fade scored the house way (0.15 of ADR20 either side, else the 15:59 open, costs taken).
6. **The same-day break**: the first one-minute close outside the box by 15:30, held to the 15:59 open, costs taken.

## 4. What would make the reading misleading (said before the numbers)

- A box of bunched days is NARROW (median 1.37 of ADR20 against 2.61 for MOVING days), so price leaves it sooner by arithmetic. "The break is
  inevitable" is true of any box; the question is what follows, against the other groups.
- Close-to-close figures hold overnight: that is the personal bucket, not the prop bucket (flat by 16:59). The open-to-close and same-day figures
  are the intraday ones.
- Already known (not repeated): row 371 today, a build does not make a single print more likely the next morning (19.5 against 17.6 in 100); rows
  364, 366, 368, 83, 369 today, fades of known edges lost and "with the break" leaned positive, on these same years.

## 5. Next steps, fixed now

- **Something large and steady across the groups** (a break out of a build that follows through clearly more than a break out of any three-day
  range): it becomes ONE registered test on days it was not found on, with power and odds told to the user first.
- **Nothing that separates a build from any three-day range**: said plainly; the pictures and the table stay in the field guide as a teaching aid;
  the watch flag (row 367) is not extended.
- Pictures: three BUILD runs that broke, drawn by seed 372 from the measured list as daily bars with the box and the ending points of control.

## 6. Checks before the measurement

- Self-test: 8 hand cases (the state uses only the three days before; the wait and the side; the first day itself can break; first days of runs; the
  day-to-day step with a flat day; the imported test rule's tuple; the imported exit's target, stop and time). All passed first time.
- In the run: the state rebuilt by a second method (pandas rolling windows shifted one day) must equal the first for every day, or the run stops.

## 7. RESULT (look 1031, describe only, 2026-12-07 14:57 ET)

Dollars: one micro at ADR 910.4, after 3 dollars of costs; the range in brackets is a simple 90% band (trades sharing a day make it a little too
narrow). Today's ADR20 is 655.5 points: multiply the dollars by 0.72. The bands were added in a second pass (`bands` stage) that reproduced the
look's figures exactly and asked nothing new: without them a few averages on about 300 cases each would have read as findings.

| | BUILD | middle | MOVING |
|---|---|---|---|
| Days | 684 | 671 | 692 |
| Spread of the three ending points of control, share of ADR20 | 0.41 | 0.93 | 1.63 |
| The box's height, share of ADR20 | 1.37 | 1.83 | 2.61 |
| The day's own range, share of ADR20 | 0.86 | 0.92 | 0.96 |
| Opens inside the box, in 100 | 72 | 77 | 75 |
| ... then stays inside all day | 36 | 45 | 55 |
| ... pokes out, closes back inside | 28 | 23 | 22 |
| ... closes outside | 35 | 32 | 23 |
| **Box frozen at the first day of a run: a close outside the same day** | 45 | 40 | 39 |
| ... within 2 days / within 5 days | 68 / 94 | 63 / 89 | 57 / 85 |
| ... none in 10 days | 0.6 | 2.0 | 3.4 |
| The break was to the up side, in 100 | 61 | 63 | 60 |
| Closed back inside the box within 3 days, in 100 | 44 | 45 | 46 |
| The day after, open to close, with the break | -72 (-183 to +40) | -52 (-159 to +55) | -68 (-193 to +57) |
| The day after went with the break, in 100 | 51 | 51 | 52 |
| Three days, close to close, share of ADR20 (one standard error) | -0.10 (0.08) | -0.01 (0.07) | 0.00 (0.08) |
| Break side = the half of the box the last point of control sat in, in 100 | 61 | 68 | 76 |
| **Fade of a tested box edge**: tests / held in 100 | 494 / 48 | 473 / 46 | 423 / 51 |
| ... a trade | -13 (-33 to +8) | -23 (-43 to -2) | +5 (-17 to +26) |
| **Same-day break** (first one-minute close outside by 15:30, held to the close) | +10 (-89 to +109) on 293 | +112 (+11 to +214) on 268 | -48 (-171 to +75) on 210 |

The point of control from day to day (all days): it moved the same way as the day before 53.1 times in 100 (2,142 days), and after two equal moves
53.1 (1,134). Today's open to close in the direction of yesterday's move: +18 a day (-28 to +65), after two equal moves +4 (-58 to +67). On a BUILD
day the point of control then moved 0.50 of ADR20 (median) against 0.41 and 0.43 on the other days.

What it says, by section 5:

1. **The build is a real shape and the break does come**: a close outside the box within five days 94 times in 100, none in ten days 6 times in
   1,000. But a narrow box is left sooner by arithmetic; the wider boxes of the other days were left within five days 85 to 89 times in 100.
2. **What follows the break does not separate a build from any three-day range.** It closes back inside within three days 44 to 46 times in 100 in
   every group; the day after goes with the break 51 or 52 times in 100; no dollar figure after a build's break can be told from zero.
3. **The side**: the half of the box the last point of control sat in called the break side 61 times in 100 in a build, the same as saying "up"
   every time in these years (61).
4. **Following the point of control**: it repeats its last move 53 times in 100. Too little to trade on its own (the band on today's open to close
   runs from -28 to +65).
5. **Fading the congestion's edges**: held 48 times in 100, -13 a trade: the same as every other edge fade measured today.
6. **The same-day break**: +10, +112, -48 across the three groups: no order, and bands of about 100 dollars either side.
7. One steady difference: a BUILD day is a little quieter (0.86 of ADR20 against 0.96), and after it the point of control moves farther than usual.

Status: DESCRIBED. Nothing separates a build from any three-day range on what follows, so no counted test is proposed from this row; the table and
the pictures go to the field guide. Pictures: three BUILD runs that broke, by seed 372, sent (the day after: -18, +365, -258 points).
