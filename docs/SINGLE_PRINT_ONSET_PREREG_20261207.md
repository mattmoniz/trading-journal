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

## 7. RESULT (look 1032, describe only, 2026-12-07 15:08 ET)

3,493 leaves on real prices, 2.05 a day; 159 rebuilt by the second method, 0 mismatches. "Stayed out" with a simple 90% band; the trade in dollars,
one micro at ADR 910.4, after costs, with its 90% band. The random walks: stayed out 19.7 in 100, the trade -7 (-11 to -4).

| Leaves | n | Stayed out, in 100 | With-the-leave trade: held / broke | A trade |
|---|---|---|---|---|
| All | 3,493 | 27.5 (1.2) | 50.9 / 48.4 | +4 (-4 to +12) |
| 09:30-10:59 | 1,202 | 22.0 (2.0) | 53.1 / 46.9 | +14 (+1 to +27) |
| Rest of cash hours | 1,094 | 23.9 (2.1) | 49.7 / 48.0 | +1 (-14 to +16) |
| Globex | 1,197 | 36.2 (2.3) | 49.7 / 50.3 | -4 (-17 to +9) |
| Pullback inside the push under a quarter | 1,544 | 31.0 (1.9) | 50.6 / 48.8 | +2 (-10 to +14) |
| ... a quarter to a half | 1,663 | 25.9 (1.8) | 51.9 / 47.5 | +9 (-3 to +20) |
| ... half or more | 286 | 17.1 (3.7) | 47.4 / 51.8 | -15 (-42 to +12) |
| The four hours before: tight / middling / wide | 1,184 / 1,156 / 1,153 | 35.2 / 26.2 / 20.7 | | +10 / +4 / -4 |
| Close just out / middling / well out of the range | 1,179 / 1,173 / 1,141 | 21.6 / 26.0 / 35.0 | | -1 / -5 / +18 (+4 to +31) |
| Up / down | 1,550 / 1,943 | 31.0 / 24.7 | | +3 / +4 |
| 2016-19 / 2020-22 / 2023-25 | 1,418 / 1,201 / 874 | 28.3 / 28.6 / 24.5 | | +6 / -3 / +9 |

Small pullback by time of day: 09:30-10:59 stayed out 21.0 (all leaves there 22.0), rest of cash hours 25.7 (23.9), Globex 40.2 (36.2); its trade
+2, +6, 0, each with a band of about 20 dollars either side.

What it says, by section 5:

1. **Once it has started, it becomes a single print about 1 time in 4** (27.5 in 100; a market with no memory 19.7). Three times in four price
   trades back to the old range within the hour. Still not a high probability.
2. **Most of the gap to the walks is the clock, not foresight.** The walks move at the same pace all day. The real market is slow overnight, so a
   close 0.05 of ADR20 outside the range is a long way out there (stayed out 36 in 100) and a short way at the open (22 in 100, about the walks' 20).
   The with-the-leave trade says the same: overnight -4, the walks -7.
3. **Row 370's candidate, the small pullback, does not help**: at the open it changes nothing (21 against 22), elsewhere a few points, and the trade
   after it is no better (+2 against +9 after a larger pullback).
4. **Going with the leave** is about break-even after costs overall (+4, band -4 to +12; the walks -7). The one place its band clears zero is the
   first 90 minutes of the cash session (+14, band +1 to +27, held 53 in 100): the opening break, the family the system already trades (strong open;
   break and run, which held on 2010-2016, faded in 2023-25 and was a small loss from May 2025 to December 2026). A close well out of the range
   (+18, band +4 to +31) is one cut among twenty looked at here and is not read further.

Status: DESCRIBED; parked. "Once it has started" adds a little knowledge (27 against 20 in 100) and no new trade. The opening figure is a break-
trade variant: it may not use 2010-2016 (that vault is closed to further break-trade variants) and is left to the forward logs already running.
