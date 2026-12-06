# Does a busier night lead to a bigger day, and can the day's break trade use it?

Register row 324. Family / claim `busy_night_big_day_20261205`. Runner `scripts/edge_plan/busy_night_big_day.py`.
Drafted 2026-12-05 19:32 ET. User, about 19:30: "I just wish we could figure out a pattern of events prove. A higher
probability that lead to large up or down moves. We just dont have it. Also the busier overnight may lead to busier rth / But
using it effectively". Sections 1 to 8 are FROZEN at the commit that adds this file, before the script reads an outcome.
Section 9 (outcome-free counts and power) is added and committed before the look. Results go in section 10.

## 1. The question

Three parts, in the user's order:

1. Size: when the night (18:00-09:29) is busier than usual, is the cash session larger, and by how much? Is that more than
   yesterday's size already says?
2. Direction: does the cash session go the way the night went, more so after a busy night? (Described.)
3. Use: a size reading has no direction, so it can only pay through a trade that does not need one. The one candidate on the
   record is row 322's go-with-the-break trade in cash hours. Does it pay more after a busy night than after a quiet one?

## 2. What has already been seen (disclosed)

- Row 209 (2026-11-27): the app's pre-open day-size forecast already uses the night's relative volume (`ovn_rvol_z`) beside
  VIX1D / VIX, fitted on about 312 recent days. Arming setups by it did not pass (0 of 3); a forward log runs to 2027-01-08.
  The night's volume was never measured against the day on the long history, and never paired with a break trade.
- Row 163: VIX1D / VIX marks sessions with a larger range (confirmed). Row 267: the 2-hour size forecast is tighter in the
  morning.
- Rows 322 / 323 (looks 930, 931, 934): the cash-hours with-the-break quarter-stop trade reads +$27.76 (overnight range) and
  +$22.30 (IB) a trade on one MNQ at ADR20 910.4 with on-grid fills, picked after look 930: described, not tested. Its trades
  on these years HAVE been read, pooled. They have not been split by any reading of the night.
- Row 322: a narrow overnight range is traversed and extended more often than a wide one, both ways alike (plain odds).
- Row 174: an opening-range breakout on high VIX1D / VIX days was not shown (+12.6 against +4.7 points a day, not separable).
- Row 299: after a one-sided opening half hour the afternoon and the evening are not larger or busier.

## 3. Data

NQ stitched 1-minute bars 2016-09-09..2025-05-16 (calibration window only), ES as the second market. Sessions as in row 322:
a full cash session (385 bars or more), 300 or more night bars, one contract, not thin-front, ADR20 known.

## 4. The reading (frozen; known at 09:30, no cash bar used)

The night's volume (bars closed from 18:00 to 09:30) ranked against the same span of the prior 60 traded, non-thin sessions (30
or more needed); row 321's rank function, unchanged. BUSY = rank 2/3 or higher. QUIET = rank 1/3 or lower. The cuts are fixed
here, not taken from the data. Second reading, described: the night's RANGE as a share of ADR20, in thirds.

## 5. Outcomes (frozen)

- Size: the cash session's range (09:30-15:59 high minus low) as a share of ADR20. "Big day" = a cash range in the top quarter
  of all sessions. Also the first hour's range.
- Direction (described): the cash session's net move (09:30 open to 15:59 close) in the direction of the night's net move.
- Use: row 322's events (first break of the overnight range in cash hours; first break of the IB), traded with the break:
  next bar open, target one distance beyond the entry, stop a quarter of it, on the tick grid (row 323's fills), out at the
  close, 1.0 point of costs, dollars on one MNQ at ADR20 910.4.

## 6. Counted tests and the rule (frozen)

- T1 (size): cash range / ADR20, BUSY minus QUIET, two-sided, the larger of the day-block and month-block bootstrap p.
  SHOWN = p under 0.05, same sign in 2023-25, same sign on ES.
- T2, T3 (use): dollars a trade, BUSY minus QUIET, for the overnight-range break and the IB break; two-sided; Holm over the two
  at 0.10. SHOWN = Holm under 0.10, same sign in both halves and in 2023-25, same sign on ES.
- If T2 or T3 is SHOWN: the busy gate is written into the registration of the 2010-2016 look as the counted version (trade
  only after a busy night). If neither is shown: that look stays ungated, and the size reading is kept for sizing and
  stand-down planning only.

## 7. Described, no verdict

The share of big days by group; the same inside each third of the prior day's size (is the night adding to what yesterday
says); the night's range as the reading; the first hour; direction carry; trade exits, medians and 2023-25 by group; the
break trade by the night's range third; ES for every line.

## 8. Next steps

- T1 shown, T2 / T3 not: the size reading is real but does not pick the break trade's good days. Uses left: sizing and
  stand-down in the pass-odds plan (a big day is when the trailing loss limit is most at risk), nothing wired without the
  user's go.
- T2 or T3 shown: see section 6. No Sim1 change before the 2010-2016 look.
- Nothing shown: parked. No other night reading (other windows, other cuts) is run on these years for this question.
- Retire rule: co-025 does not apply (first test of this pairing).
- My odds before the look: T1 shown about 19 in 20 (size clusters); T2 or T3 shown about 1 in 6 (power in section 9).

## 9. Counts and power (before any outcome)

| | NQ | ES |
|---|---|---|
| Sessions | 2,142 | 2,142 |
| BUSY / MID / QUIET / no rank | 765 / 656 / 711 / 10 | 735 / 633 / 764 / 10 |
| 2023-25: BUSY / MID / QUIET | 198 / 198 / 194 | 197 / 192 / 201 |
| Overnight-range breaks: BUSY / MID / QUIET | 707 / 622 / 692 | 665 / 580 / 709 |
| IB breaks: BUSY / MID / QUIET | 730 / 619 / 674 | 712 / 617 / 725 |

**Power.** T1 (size): about 700 sessions a side; a range gap of a few percent of ADR20 is found easily. T2, T3 (use): one
trade's spread is about $500 (overnight range) and $432 (IB), so a busy-minus-quiet gap is found 80% of the time only from
about $75 and $65 a trade. The pooled trade reads +$28 and +$22, so the split is found only if nearly all of the trade's
dollars sit in the busy third. A flat split is therefore weak evidence either way.

**Audit before the look (no outcome read).** Night-volume ranks against a plain-loop recount: NQ 200 of 200, ES 200 of 200.
Synthetic checks 6 of 6.
