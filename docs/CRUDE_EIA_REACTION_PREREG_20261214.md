# Crude oil after the Wednesday 10:30 government inventory report, held to before settlement (register row 545)

Frozen 2026-12-14 14:05 ET, before any outcome is read. Family / claim `crude_eia_reaction_20261214`. Script `scripts/gold_crude/crude_eia_reaction.py`.

## Mechanism
- The government's weekly petroleum status report (EIA) comes out Wednesday at 10:30 New York. It is the official storage count that row 542's Tuesday industry survey only previews.
- Refiners, producers' hedgers and commodity funds act on the official number. Many of them trade during the day and finish their positioning into the 14:28-14:30 NYMEX settlement, which marks their books.
- Tested: the first 30 minutes of reaction is incomplete, and the rest of the session carries on in the same direction (or gives it back; the side is picked on the early years).
- Row 542's prereg named this as the next step.

## Rule (one counted test)
- Event day: a Wednesday whose week has Monday to Thursday all as NYSE sessions. A holiday week moves the report, so it is dropped, as in row 542.
- Reaction r = P[11:00] - P[10:30]. Here P[T] is the close of the 1-minute bar that started at T-1 (`gold_clock_times.price_at`, at most 5 minutes old). P[10:30] is the bar that started 10:29, before the report.
- Trade 1 MCL, sign(D x r), from P[11:01] to P[14:25] (out before the settlement window). Zero-reaction days are skipped.
- y = sign(r) x (P[14:25] - P[11:01]) / ADR20, with ADR20 from `gold_clock_times.adr20` (earlier days only).
- PICK 2011-03-01..2018-12-31, described: D = +1 (with) if mean y > 0, else -1 (against).
- CHECK 2019-01-01..2025-05-16, counted: PASS if mean D x y > 0 and the one-sided p <= 0.05 (`clock_step.stat`, HAC).
- Held back, not read: 2025-05-17 onward.

## Release-clock check (outcome-blind, before the look; addendum cv-143-addendum-release-clock)
- Per year, the median 10:30-10:34 volume on event Wednesdays over the same on Tuesdays. Years with a ratio below 1.5 are dropped before the look.

## Beside (described, never counted)
- Placebo: Tuesdays, same clocks (no government report).
- Other exits: 12:00, 13:00, and P[14:31], through settlement.
- Reaction-size thirds, with cut-offs from the pick years.
- Dollars per MCL gross and net of the $3.00 round trip; by year.
- Context splits: stress (VIX9D/VIX), iv (VIX), and relative volume in the 15 minutes before the fire.

## Feed note
- Sierra's crude bars are about 10 minutes late on the simulated account. A Sim1 seat would read r at about 11:10 and enter then.
- The 11:01 entry is the study's. The delay would be judged separately if the check passes: the 11:11 entry as an "other entry" line, described.

## Verdict, next steps
- PASS: register the result, open a paper log, and give the held-back look to the user's go. A slot in the book: crude midday.
- NOT SHOWN: park it (crude null count for this mechanism: 1). Row 542's overnight trade is unaffected.

## RESULT 2026-12-14 14:06 ET (look 1466): NOT SHOWN
- Clock check: Wednesday 10:30-10:34 volume is 2.1 to 6.7 times Tuesday's in every year 2010-25; no year dropped.
- Pick (2011-18, n 348) chose WITH: +0.030 of ADR20 (t 1.36).
- Counted check (2019 to 2025-05-16, n 280): +0.0057 (t 0.23, one-sided p 0.41, MDE 0.060). The Tuesday placebo is -0.001.
- By year: +0.069, +0.072, +0.018, +0.028, 0.000, -0.086, -0.203 (2025, n 16). Whatever there was has gone.
- Beside: exit at 12:00 +0.022 (t 1.8); 11:11 delayed entry +0.004; money -$1.10 net a micro. Low stress / low VIX positive, high negative (described only).
- Parked: null 1 for this mechanism. Row 542 (the overnight trade before this report) is unaffected.
