# Crude after the weekend: the Sunday-evening reaction, held into Monday (register row 543)

FROZEN 2026-12-14 13:57 ET, before any count or outcome. Family / claim `crude_weekend_reaction_20261214`. Script `scripts/gold_crude/crude_weekend_reaction.py`.

## Why (who trades, and when)
- Row 542's mechanism: news that lands in a thin market gets an incomplete first reaction, and the full market finishes it later. It PASSED for the Tuesday 16:30 API report, with the same sign in three periods.
- The biggest recurring batch of news that lands in a thin crude market is the weekend: OPEC and producer statements, geopolitics, weekend politics.
- Crude reopens Sunday 18:00 New York with Asia only. The full market (London from about 03:00, New York from 08:00-09:00) trades it Monday.
- Row 524 tested only the NQ / ES reopen gap traded AGAINST, for two hours (NOT SHOWN). WITH the weekend reaction into Monday, and crude, are untested.
- Prop fit: the Sunday 18:00 session belongs to Monday's Lucid trading day; out by Monday 09:30.

## Data and clocks
- CL stitched 1-minute bars (`clock_step.load`). P[T] = close of the bar that STARTED at T-1 minute, at most 5 minutes old (`gold_clock_times.price_at`). ADR20 = `gold_clock_times.adr20` on the Monday trade date (earlier days only).
- Event = a Monday trade date where:
  - Monday and the Friday before are both XNYS sessions;
  - the New York UTC offset is the same on that Friday and that Monday (the two clock-change weekends a year are dropped, so every offset below is the same wall-clock time).
- **Reaction r** = P[Sunday 18:30] - P[Friday 17:00]: the weekend gap plus the first 30 minutes of trading. r = 0 is dropped and counted.
- **Entry:** P[Sunday 18:35]. **Exit:** P[Monday 09:30].
- **Outcome:** y = sign(r) x (P[Mon 09:30] - P[Sun 18:35]) / ADR20.

## Test (one look, one counted test)
- PICK, 2011-03-01..2018-12-31 (described): direction D = +1 (WITH the weekend reaction) if mean y > 0, else -1.
- CHECK, 2019-01-01..2025-05-16 (counted): mean D x y > 0, one-sided stationary-bootstrap p <= 0.05. Verdict PASS / NOT SHOWN. The held-back months are not read.
- Beside, counted 0:
  - **Weekday placebo, same clocks with no weekend:** Tue-Fri trade dates. r = P[18:30] - P[17:00] on the day before (across the one-hour halt); entry 18:35; exit 09:30. Signed the same way. Plus the weekend-minus-placebo difference.
  - Reaction size thirds (pick-year cutoffs).
  - Exits Monday 03:00, 08:00, 10:25.
  - By year; dollars per MCL after $3.00.
  - The three context splits: stress VIX9D/VIX, VIX, relative volume = the 15 minutes before 18:30 on Sunday vs the 20-event median.
  - The same rule on GC (MGC) and NQ (MNQ), described only, no verdict.

## Power and odds
- The counts stage prints the hold's standard deviation and the smallest findable effect before the look.

## Next steps
- PASS: forward paper log, a held-back look on the user's go, Sim1 on the user's word.
- NOT SHOWN: park (null 1). The family stays alive only through row 542.

## RESULT 2026-12-14 13:59 ET (look 1464): NOT SHOWN
- Pick 2011-18 chose AGAINST the weekend reaction (with = -0.039, t -1.7).
- Check 2019-01..2025-05-16: -0.0004 ADR20 (n 264, p 0.51). Net -$1.01 a micro.
- The weekday placebo, same clocks, is +0.019; the weekend is no different from it (t -0.6).
- Exits at 03:00 / 08:00 / 10:25 are all about zero; years are mixed.
- GC nothing. NQ flips sign between 2016-18 and 2019-25.
- Context, described: high-VIX and high-volume Sundays positive, low ones negative (post hoc, a lead at most).
- Row 542's mechanism does not extend to the weekend. Parked (null 1).
