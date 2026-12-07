# Once it has started: does a push that has left the last four hours stay out? (register row 373; describe only)

STATUS: REGISTERED 2026-12-07 15:07 ET, before the measurement is run on real prices. Describe only: NO counted test, no verdict word. Family
`single_print_20261207` (the look is logged with 0 tests). Script `scripts/edge_plan/single_print_onset.py`; claim `single_print_onset_20261207`.
NQ, all hours, 2016-09-09..2025-05-16. Nothing is live.

## 1. Why this row (the user, 2026-12-07)

After row 371 ("can a single print be seen coming": the best flags reach about 1 in 5) the user wrote: "I thought you could forecast the single
prints". Earlier: "being able to anticipate them happening at a smaller, more minute level seems reasonable". Row 370 showed the first seconds of a
single-print move look like any push; what makes it a single print is that it keeps going. So the place left to look is the minute AFTER it has
started: once price has closed clear of the last four hours' range, how likely is it to stay out?

## 2. Exact definitions (fixed before any real outcome)

On one-minute bars of one usable one-contract trade date (18:00 to 17:00 ET), written for an up move; down is the mirror:

- **The range**: the high and low of the 240 minutes before the minute (at least 160 bars there; all inside the trade date, so from 22:00 on).
- **A leave**: the minute's CLOSE is at or beyond the range's high by 0.05 of ADR20 (row 369's minimum strip height) and the minute before was not;
  at least 60 minutes since the last leave of either side.
- **It stayed out** (a single print in rolling terms): no bar of the next 60 minutes trades back to the old range's high, frozen at the leave (at
  least 40 bars in that hour; leaves after 15:59 are not judged).
- **Readings known at the leave**: the clock (09:30-10:59, rest of cash hours, Globex); how tight the four hours were (thirds); how far beyond the
  range the close is (thirds); the push so far, from the lowest low of the last 30 minutes (thirds); the worst pullback inside that push as a share
  of it (under a quarter, a quarter to a half, half or more): row 370's one candidate reading.
- **The trade, described**: in at the next minute's open with the leave (entries to 15:30), first passage to 0.15 of ADR20 either way, a bar
  touching both counts against, else the 15:59 open; one micro; house costs; simple 90% bands.

## 3. The yardstick: a market with no memory (run before the real data)

The same rules on 20 exact random walks (13,895 leaves, 2.6 a day; 5% of them rebuilt by a second method, 0 mismatches):

- stayed out for the next hour **19.7 in 100** (band 0.6), whatever the pullback (20.0 small, 19.5 larger) and whatever the range (19.4 tight, 19.5
  wide). Unlike row 371's half-hour strip, this rolling definition has no built-in dependence on those readings.
- the trade: held 49.0, broke 50.6 in 100, -7 dollars after costs (-11 to -4).

Anything the real market shows is read against these, not against zero.

## 4. What it can and cannot say

- It can say whether a push that has already left the range tends to keep its ground more than a random market's would, and whether the clock, the
  range or the pullback changes that.
- It cannot confirm a trade: the with-the-leave figure is a description on years read many times today, and "go with the break" has leaned positive
  on these years three times already (rows 366, 83, 369) without a check on days it was not found on. Break and run (the nearest live trade) held on
  2010-2016, faded in 2023-25, and was a small loss from May 2025 to December 2026.

## 5. Next steps, fixed now

- **Stayed-out rate clearly above the walks' in some reading, with a trade figure clear of the walks' -7**: ONE registered test on days it was not
  found on (the forward log, or 2010-2016 on the user's go), power and odds first.
- **About the walks' rate everywhere**: said plainly; "once it has started" adds no foresight either; parked.

## 6. Checks before the measurement

- Self-test: 9 hand cases (one leave and its frozen edge; the readings; a trade back inside the hour, and one minute after it; the mirror; a close
  short of a strip's height; a missing next hour; a jump before four hours exist; the second method). One reading in my first draft was wrong (the
  pullback counted a bar's own high-to-low as a pullback); it was corrected before the file was first run, and the hand case covers it.
- Random walks: section 3. In the real run 5% of the leaves are rebuilt by the second method; any mismatch stops the run.
