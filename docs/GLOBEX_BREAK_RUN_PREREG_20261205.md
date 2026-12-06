# Overnight: go with the first break of a fresh range, small stop, let it run

Register row 323. Family / claim `globex_break_run_20261205`. Runner `scripts/edge_plan/globex_break_run.py`.
Drafted 2026-12-05 19:24 ET. User, about 19:10: "There has to be a better way to spot a move in globex with tick data or
probability of a busy night and a move". Sections 1 to 8 are FROZEN at the commit that adds this file, before the script reads
an outcome. Section 9 (outcome-free counts, cuts and power) is added and committed before the look. Results go in section 10.

## 1. The question

Two parts of "spot a move overnight" are already in hand (section 2): how big a night will be can be forecast, and the start of a
move can be seen in the tape. Neither has paid as a trade. The one shape that has shown life in cash hours is: go WITH the first
break of a range that has just formed, risk a quarter of the range, aim for a full range, hold to the end of the session (row
322; seen after its look, not yet tested on unseen years). This row asks two things on the overnight session:

1. Does the same shape, unchanged, pay when the range is the reopen hour (18:00-18:59) or the Asian hours (18:00-01:59)?
2. Does busy or quiet volume into the break separate the breaks that run from the ones that fail?

## 2. What has already been seen (disclosed)

- Row 322 (looks 930 / 931), cash hours, NQ 2016-09..2025-05: with the break of the overnight range / the IB at the quarter stop
  +$28.66 / +$23.13 a trade on one MNQ at ADR20 910.4, about 0.070 / 0.058 of one trade's spread. Picked after the look among
  about 66 described lines. The shape counted here is copied from it; no other shape is counted.
- Row 321 (look 929): four named overnight ideas (level break, flush continuation, monthly-open break, wake-up burst). Their
  with-the-move drift peaks at one to two hours and is gone by 09:25. Busy against quiet was not separable; described: a busy
  event pops and is faded by the morning, a quiet one drifts and holds. None of those events is the first break of the
  session's own early range, and none was scored with a stop and target set by a range.
- Row 307 (look 885): the strong-open recipe at the European open +0.035 (under the floor, zero in points), Tokyo open 0.000.
- Row 322: the prior-day value area watched overnight, far edge 27.0% against 28.7% the other way (plain odds, no trades).
- Row 163: the VIX1D / VIX flag marks nights with a 31% larger range (size, not direction). Its series starts in 2022, so it
  cannot split this history; the volume ranks below are the busy reading that covers all the years.
- No outcome of a reopen-hour or Asian-hours range break has been read at any shape.

## 3. Data

NQ stitched 1-minute bars, 2016-09-09..2025-05-16 (the calibration window; the held-back bars after 2025-05-16 and the
2010-2016 history are not touched). ES over the same dates as the sign check. Sessions used: a cash session of 60 or more bars,
one contract through the session, not a thin-front session, ADR20 known.

## 4. Events (frozen; session minutes count from 18:00 ET)

| Range | Built from | Bars needed | Watched |
|---|---|---|---|
| GIB (reopen hour) | high / low of the bars starting 18:00-18:59 | 50 of 60 | 19:00-09:24 |
| EVE (Asian hours) | high / low of the bars starting 18:00-01:59 | 400 of 480 | 02:00-09:24 |

- The range must be 1.0 point or wider and the watch must hold 30 or more bars.
- Event = the FIRST watch bar that trades a tick or more through an edge (the prior bar closed inside). A bar through both edges
  is not used. The bar must start before 08:30. One event a session for each range.
- Busy reading, taken at the break bar's close (row 321's ranks, unchanged): the volume of the last 30 minutes ranked against
  the same clock window on the prior 60 traded, non-thin sessions (30 or more needed). Second reading, described: the
  session's volume so far, ranked the same way.

## 5. The trade (frozen: row 322's with-the-break quarter stop)

- Entry at the open of the bar after the break bar, in the direction of the break.
- D = the distance from the entry back to the far edge of the range (about one range width).
- Target = D beyond the entry. Stop = 0.25 x D back toward the range.
- New here: target and stop are moved AWAY from the entry to the 0.25-point tick grid. Row 322 filled stops at off-grid
  prices, which flatters a small stop by up to a tick; these ranges are small enough for that to matter.
- Fills: the barrier, or the bar's open when it opened beyond the barrier. Stop and target inside one bar = the stop.
- Out at the close of the 09:24 bar if neither is reached.
- Costs 1.0 point a round trip. Dollars on one MNQ at today's ADR20 (910.4): 2 x 910.4 x (points / ADR20 - 1.0 / 910.4).

## 6. Counted tests and the rule (frozen)

- T1, T2: dollars a trade after costs above zero, GIB and EVE. One-sided p = the larger of the day-block and the month-block
  bootstrap. Holm over the two at 0.05.
- LEAD for a range needs all of: Holm p under 0.05; dollars positive in both halves (split at 2021-01-01) and in 2023-25;
  still positive without the best 20 nights; ES points the same sign; and the twin (the opposite direction, same stop, target
  = the far edge) NOT positive after costs (cv-029: if both directions pay, the shape is paying, not the break).
- T3, T4: BUSY third minus QUIET third of the 30-minute rank (cuts = the thirds of the NQ events' own ranks, fixed in section
  9), two-sided, Holm over the two at 0.10. A split alone cannot make a lead.
- Anything else is NOT SHOWN.

## 7. Described, no verdict

Stops of 0.5 and 1.0 x D; the exit mix; the median trade; the share of the total from the best 5 nights; each year; long and
short; part of the night (evening, Europe, pre-open); the second busy reading; 2023-25 for the split; a worse fill (1.5 points
of costs); ES detail.

## 8. Next steps

- LEAD on a range: it joins the with-the-break book proposed for ONE look at 2010-03-11..2016-09-08 (the user's go, registered
  as its own family first). No Sim1 order and no forward log before that look.
- NOT SHOWN, even with a positive lean: parked as context, not added to the book. No other range, clock or stop fraction is
  run on these years for this question.
- A busy split that is shown: reported as "which nights". A tick-level read of the break itself (who is lifting or hitting in
  the minute of the break) is the follow-up only then; minute bars cannot see it.
- Retire rule: co-025 does not apply yet (first test of this question).
- My odds before the look: about 1 in 6 that either range is a lead. Every earlier read of overnight continuation found it
  short-lived. Power is in section 9.

## 9. Counts, the cuts they fix, and the power (written 19:26 ET, before any outcome)

| | GIB (reopen hour) | EVE (Asian hours) |
|---|---|---|
| NQ sessions / events | 2,166 / 2,137 | 2,166 / 1,921 |
| Dropped | 19 too few bars, 10 no break | 19 too few bars, 156 no break, 69 first break after 08:30, 1 both edges in one bar |
| High broken first / low | 1,154 / 983 | 1,101 / 820 |
| Median range width | 0.111 ADR20 (about 101 points today) | 0.268 ADR20 (about 244 points today) |
| Stop / target on one MNQ today, about | $50 / $200 | $122 / $490 |
| When the break comes | 2,091 evening, 45 Europe, 1 pre-open | 1,871 Europe, 50 pre-open |
| Events 2023-25 | 594 | 554 |
| ES events | 2,146 | 1,965 |
| BUSY / QUIET cuts (30-minute rank) | 0.6833 and above / 0.3167 and below | 0.75 and above / 0.4167 and below |
| Cuts for the second reading (session so far) | 0.6333 / 0.30 | 0.65 / 0.30 |

**Power (from the counts and row 322's exit mix, one trade's spread taken as 0.46 x the range width).**

| | GIB | EVE |
|---|---|---|
| One trade's spread, about | $93 | $224 |
| Found 80% of the time (Holm over two, one-sided 0.05) from | $5.66 a trade | $14.31 a trade |
| Dollars if the edge is the cash-hours size (0.070 / 0.058 of the spread) | $6.54 / $5.42 | $15.68 / $12.99 |
| Power at that size | 90% / 76% | 87% / 72% |
| Power at half that size | 37% / 27% | 34% / 25% |

So a result the size of the cash-hours reading would be found about four times in five; half that size about one time in
three. A flat result is therefore not proof of nothing: it rules out an edge of the cash-hours size, not a smaller one.

**Audit before the look (no outcome read).** Ranges and first breaks recounted bar by bar from this text: NQ 400 of 400
session-range checks, ES 400 of 400 (200 sessions each). Stored volume ranks against a plain-loop recount: NQ 200 of 200 on each
reading, ES 200 of 200. Synthetic checks 14 of 14, including a no-drift single-tick walk on which this shape pays -0.0002 range
widths a trade (standard error 0.0084, 4,000 sessions): the shape has no built-in profit.
