# The kind of day: does a broad first hour in the stock-market statistics say what the rest of the day does? (register row 414; family / claim `breadth_day_type_20261209`)

The user, 2026-12-09 about 09:32, after rows 412 / 413: "Are we just talking about the last 10 minutes? I'm talking about the full
day and analyzing it against patterns in the full day ... I'm assuming you're talking about all the possible insight we can get with
this new market statistics data." This is the full-day question, and Neon's first-ranked test (J273, section E, test 1). Written
BEFORE any outcome is read. Script `scripts/edge_plan/breadth_day_type.py`.

## What is asked
Desks read the stock statistics as a label for the KIND of day, not as an entry trigger: when buying or selling programs run across
hundreds of stocks for hours, the TICK stays on one side of zero, the advance-decline line keeps going, volume flows with the move and
the small caps join in, and the day tends to trend; when that is missing, price tends to rotate. At 10:30, does how BROAD the first
hour was say how big, how directional and how one-way the rest of the day (10:30 to the close) is, beyond what NQ's own first hour and
the VIX already say?

## The score (one, frozen now; no search)
Data through the 10:29 bar. The sign s = the direction of NQ's 09:30 open to 10:29 close.
- a. TICK persistence: the share of first-hour minutes with the NYSE TICK (minute mean) on the side of the move. Zero-anchored, no
  reference period.
- b. Participation: the advance-decline line of all Nasdaq issues, change since the open, times s.
- c. Volume with the move: minus the first-hour mean of log TRIN (NYSE), times s (low TRIN = volume flowing into advancers). An
  outcome-blind check: first-hour mean log TRIN is 0.001 on up first hours and 0.032 on down ones, so the sign is right but weak.
- d. Small caps join: the Russell's first-hour move over its own ADR20, times s.
- The score B = the average of the four components' ranks, each against its own prior 252 sessions (at least 60). 0 = narrow, 1 =
  broad. The ranks need no fixed cut-off (hr-003). B3 = the same without the Russell (from 2016-12) as a sensitivity.
- Outcome-blind facts from `build`: 1,900 sessions with a score (2017-09-19..2025-05-16; the Russell starts 2017-06); rank
  correlations a~b 0.22, a~c -0.15, a~d 0.48, b~c 0.10, b~d 0.78, c~d 0.04; the score correlates 0.31 with the size of NQ's first-hour
  move and 0.29 with its straightness, which is why those are controls.

## The three tests (one-sided; Holm at 0.05 over the three)
Outcomes from the 10:30 open to the 15:59 close, in ADR20 (the prior 20 sessions' cash range):
- **E1 size**: log(rest-of-day range / ADR20). Broad first hour = a bigger rest of day.
- **E2 follow-through**: the rest-of-day move in the first hour's direction / ADR20. Broad = the move carries on.
- **E3 one-wayness**: abs(rest-of-day move) / rest-of-day range. Broad = a trend, not a rotation.
- Statistic: the slope of the outcome on B after the controls (NQ's first-hour move size, first-hour range, first-hour straightness,
  NQ's first-hour net buying share, yesterday's range over ADR20, yesterday's VIX close), by Frisch-Waugh; one-sided p from a
  Newey-West test with lag 10 (`scripts/quant/validate.py`).
- A test passes the STATISTIC if its Holm-adjusted p < 0.05, both halves (before / from 2021-01-01) have the right sign, and a
  different-session placebo (the score from another day in the same 20-session block, the day's own controls and outcome kept, 1,000
  times) gives p < 0.05.

## The usefulness hurdle (stated before the look)
- E1 and E3: the score must explain at least 1 percent of what is left of the outcome after the controls. Smaller than that does not
  change a decision for one contract.
- E2: one MNQ in the first hour's direction from 10:30 to 15:59 on days in the score's top third (by its rank among its own prior 252
  values) must average at least 0.03 x ADR20 a trade, positive dollars after 4 dollars a round trip, Newey-West t at least 2.
- Verdict words: **SHOWN** = statistic and hurdle; **STATISTIC SHOWN, TOO SMALL TO USE**; **LEAN** = t at least 1.3; **NOT SHOWN**.

## Window and what it costs
ONE pass over 2016-10-03..2025-05-16 (the whole breadth archive). 2021-2025 has been read by six breadth studies, so this is called a
single honest pass, not an untouched confirmation, and the halves must agree. The months after 2025-05-16 are not read. Reported with
it, description only: each component alone, the score without the Russell, thirds (range, follow-through, one-wayness, dollars),
what the first hour looked like before one-way against rotating afternoons, and the same three questions at every half hour from 10:00
to 14:30 (does the score say more later in the day).

## Power and odds, before the look
About 1,900 sessions. The statistic alone needs a partial R-squared of about 0.25 percent (t about 2.2); the 1 percent hurdle is
t about 4.4, so if the hurdle is met the statistic passes. Row 405 put breadth beside NQ's state in a model and found about 0.5
percent better two-hour size forecasts (half of it from the placebo); row 407 found the morning readings leaning to REVERSAL, not
follow-through. My odds: E1 statistic about 35 percent, E1 SHOWN about 10; E2 SHOWN about 8; E3 SHOWN about 8; any SHOWN about 20
percent. Neon's: E1 40-50, E2 20-25.

## Tree
- SHOWN (any): a day-type label at 10:30 on the phone, logged forward counts-only, read at 40 / 80 sessions; it may later inform
  holding or not fading on broad days (a trade-prevention change goes through hr-073's one-family replay); no order from history.
- STATISTIC SHOWN, TOO SMALL: recorded as context; no label.
- NOT SHOWN on all three: Neon's stop rule: the intraday stock statistics are closed as a day-type signal on this archive. What is
  left of breadth: Neon's test 2 (five-session breadth narrowing -> the next session), offered, not started.
- Autopsy either way in register row 414.

## Wiring
Ledger look before the outcome (family `breadth_day_type_20261209`, group `breadth_2016_2025`); the result file
`scratch/breadth/day_type/result.json` blocks a second run; `run` re-derives the score with the afternoon loaded and stops if it
differs from the outcome-blind table (a lookahead check); claim via `scripts/edge_plan/record_claim_breadth_day_type_20261209.mjs`.

## Checks before the look (no real outcome read)
- Smoke test with the afternoon replaced by a random walk: the score with the fake afternoon loaded is identical to the outcome-blind
  table; every piece runs.
- False-positive rate of the statistic on the real scores with 400 fake outcomes each: 5.2 percent (independent days), 6.2 percent
  (day-to-day persistence 0.3 and 0.6, like volatility clustering). The test is honest at its stated level; the placebo and the two
  halves guard the rest.

## Result (2026-12-09; one pass 2016-10-03..2025-05-16, 1,900 sessions with a score from 2017-09; look 1138; second method look 1139)
**NOT SHOWN on all three.** The score was re-derived with the afternoon loaded and matched the outcome-blind table (no lookahead).

| Test | t with NQ's first hour + VIX | halves | placebo p | share of what is left |
|---|---|---|---|---|
| E1 rest-of-day size | -0.34 (without them +2.86) | +0.07 / -0.58 | 0.72 | 0.01% |
| E2 follow-through | -1.08 | -0.70 / -1.13 | 0.89 | 0.06% |
| E3 one-wayness | -0.98 | -1.07 / -0.41 | 0.90 | 0.04% |

- No component alone helps: TICK persistence t -1.26 / -0.40 / +0.46, advance-decline +0.83 / -0.47 / -0.72, TRIN -0.23 / -1.68 /
  -0.20, the Russell +0.40 / -0.10 / -1.41 (E1 / E2 / E3). Without the Russell (from 2016-12): -0.37 / -1.53 / -0.29.
- By third of the score: rest-of-day range 0.89 / 0.81 / 0.81 x ADR20 (top / middle / bottom), follow-through +0.020 / +0.036 /
  +0.030, one-wayness 0.49 / 0.47 / 0.50. One MNQ in the first hour's direction 10:30 -> 15:59: +9.38 / +13.63 / +8.79 dollars a trade
  (t 0.76 / 1.31 / 0.94). Broad first hours did not follow through better than narrow ones.
- What the first hour looked like before a one-way afternoon against a rotating one (top / bottom third of one-wayness): the score
  0.499 against 0.501, TICK persistence 0.561 against 0.553, NQ's first-hour move 0.30 against 0.29 x ADR20. The same.
- The same three questions at every half hour from 10:00 to 14:30 (description, 30 slopes): the largest is +2.27 (one-wayness from
  12:00) and -1.96 (size from 14:00); every share of variance under 0.25 percent. Nothing builds through the day.
- Second method (own loader, standardised components, statsmodels HAC): with NQ's first hour t -0.61 / -0.76 / -0.48, raw size +3.28.

Autopsy. A broad first hour IS followed by a bigger rest of the day (raw t +2.9), but only because a broad first hour is a big, straight
first hour: once NQ's own first hour, yesterday's range and the VIX are in, the stocks add nothing (0.01 percent). The kind of day is
already written in NQ's own first hour. Per Neon's stop rule: the intraday stock statistics are closed as a day-type signal on this
archive. Not re-tested in other shapes (other components, clocks, cut-offs) on 2016-2025.
