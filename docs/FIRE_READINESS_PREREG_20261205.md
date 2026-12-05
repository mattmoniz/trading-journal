# Fires as a readiness signal: does a pull or tell fire add to "a move is coming", and do level trades change after one? (PREREG, row 313)

**Written 2026-12-05 12:19 ET, before any of its outcomes was read.** Family / claim `fire_readiness_20261205`. Runner
`scripts/edge_plan/fire_readiness.py`.

**User, 2026-12-05 ~12:17**, on row 311's table (a 0.10 ADR20 move within 30 minutes follows 79% of cash-session pulls against 57% of
ordinary times; tell 83% / 73%; overnight pull 37% / 28%): "Could we use these facts and time frames in setup detection and readiness".

## 1. Two things decide whether it can be used

**R1, described (not counted): does the fire ADD anything?** Row 311's ordinary times were only matched by clock time. Here every minute of
the session is the baseline, and a fire is compared with ordinary minutes of the same year, the same half hour of the day, the same
tenth of the range over the previous 30 minutes and the same third of the range over the previous 5 minutes. Reported: how often a
0.10 ADR20 move follows within 30 minutes at fires, against what the clock alone, the clock + the last 30 minutes, and the clock + the
last 30 + the last 5 minutes predict. If the last column equals the fire's own rate, "a fire happened" carries no readiness beyond "the
tape has been this active", and the gauge to use is recent activity (which the live move-size forecast already reads).

**R2 and R3, counted (two-sided, Holm 0.05 on the years to 2021; a survivor needs |effect| >= 0.05 and both halves; then one-sided on
2022-01..2025-05-16): do level trades change in the 30 minutes after a fire?** Level first tests and their trade-by-trade fades are row
312's (entry 30 s after the touch, +-0.10 ADR20, 30 minutes). Fires = cash-session pull and tell.
- **R2:** the fade at a level's first test when a fire happened in the 30 minutes before the touch, minus when none did.
- **R3:** among first tests with such a fire: the latest fire points the fade's way, minus it points INTO the level.

## 2. What follows

- R1 shows an excess -> the fire is a usable "move is coming in the next 30 minutes" flag: a readiness state on the phone page and a
  tag on every setup row that fires inside it, counted forward.
- R2 or R3 confirms -> that split becomes a registered same-day rule for the level setups (skip, or take only one side, in the 30 minutes
  after a fire), judged on the combined replay (hr-073) before anything live.
- Neither -> the fires describe a tape that is already moving; readiness should come from recent activity, and the fires stay log-only.

## 3. RESULT (look 907, 2026-12-05 12:21)

**Process note.** The run borrowed row 312's look function, whose reference collided with look 902 and was silently deduplicated, so the
look was logged a few minutes AFTER the read (look 907, noted on the row); this document and its commit (22df9b2f) predate the read. The
script now has its own look function and refuses to read when no look id comes back.

**R1, described (all read years to 2025-05-16): the fire adds nothing to readiness beyond recent activity.**

| | At fires | Any minute, same year and half hour | + same last-30-minute range | + same last-5-minute range | Excess over the full match |
|---|---|---|---|---|---|
| Pull, cash session (22,046) | 78.7% | 73.3% | 77.7% | 80.4% | -1.7 points [-2.2, -1.3] |
| Tell (6,038) | 83.4% | 73.8% | 80.8% | 82.7% | +0.7 [-0.1, +1.4] |
| Pull, overnight (5,819) | 34.9% | 25.9% | 35.8% | 37.8% | -2.9 [-3.9, -1.8] |

(A move = 0.10 ADR20 either way within 30 minutes.) Correction to row 311's table: its "ordinary times" (57%, 73%, 28%) excluded minutes
near a fire, which are the busy ones, so they understated an ordinary minute; any cash-session minute is 68%, overnight 21%.
Recent activity alone sorts far more than a fire does: by tenth of the last-30-minute range, quietest to busiest, a move follows 31% ->
97% of cash-session minutes and 4% -> 57% of overnight minutes (2023-2025: 38% -> 97% and 2% -> 51%).

**R2, R3, counted (years to 2021): NOT SHOWN; the confirm years were not read.** Fade at a level's first test with a fire in the prior 30
minutes -0.012 (N 6,048) against +0.002 without (N 3,801): -0.014 [90% -0.060, +0.030], p 0.59. Fire pointing the fade's way +0.014
(N 1,986) against into the level -0.024 (N 4,062): +0.038 [-0.018, +0.095], p 0.27, halves +0.010 / +0.056.

**Verdict.** The time frame is usable; the fire is not what carries it. "A move is coming in the next 30 minutes" is read from how active
the last 5 and 30 minutes were for the time of day, and that gauge runs from about 3 in 10 to nearly certain in the cash session. A pull or
tell fire is a minute that is already in the busy part of that scale and adds nothing to it; level trades are no different in the 30
minutes after one. Readiness says WHEN, not WHICH WAY. PARKED (co-025); fires stay log-only.
