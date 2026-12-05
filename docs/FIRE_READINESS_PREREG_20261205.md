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
