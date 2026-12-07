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
