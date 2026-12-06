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

## 10. RESULT (look 935, logged 2026-12-05 19:33:21 ET, after commits 74dbf03f and 4c623b5c; descriptions 936, 937, 938): SIZE SHOWN, USE NOT SHOWN

**T1, size: SHOWN.** Cash session range as a share of ADR20, by the night's volume third.

| | BUSY night | MID | QUIET night | Busy minus quiet [90%] | p | Ratio | 2023-25 busy / quiet |
|---|---|---|---|---|---|---|---|
| NQ cash range | 1.009 | 0.787 | 0.725 | +0.284 [+0.247, +0.320] | 0.0002 | 1.39 | 1.022 / 0.755 |
| ES cash range | 1.034 | 0.783 | 0.681 | +0.353 [+0.313, +0.392] | 0.0002 | 1.52 | 1.060 / 0.728 |
| NQ first hour | 0.566 | | 0.398 | | 0.0002 | 1.42 | |

Share of BIG days (cash range in the top quarter of all sessions, 1.008 ADR20 or more):

| NQ | BUSY night | MID | QUIET night |
|---|---|---|---|
| All sessions | 39.0% (n 765) | 20.0% (656) | 14.8% (711) |
| 2023-25 | 38.4% | 19.2% | 17.0% |
| After a LARGE prior day | 48% (403) | 22% (192) | 18% (117) |
| After a MIDDLE prior day | 35% (221) | 20% (229) | 18% (261) |
| After a SMALL prior day | 20% (141) | 18% (235) | 11% (333) |

- The night adds to what yesterday says: inside every prior-day third the busy night roughly doubles the share of big days.
- ES is the same picture (40.4% / 20.5% / 14.0%; large prior day and busy night 52%, small prior day and quiet night 10%).
- The night's RANGE says about the same as its volume (top third 40%, bottom third 15%).

**T2, T3, use: NOT SHOWN.** Row 322's with-the-break quarter-stop trade (on-grid fills), dollars a trade on one MNQ at ADR20 910.4.

| NQ | BUSY | MID | QUIET | Busy minus quiet [90%] | p | Holm | 2023-25 busy / quiet |
|---|---|---|---|---|---|---|---|
| Overnight range broken | +41.39 (n 707) | -5.65 (622) | +46.63 (692) | -5.23 [-51.61, +41.18] | 0.87 | 1.00 | +57.63 / +52.44 |
| IB broken | +28.19 (730) | +3.97 (619) | +31.27 (674) | -3.09 [-40.65, +34.87] | 0.89 | 1.00 | +16.88 / +20.56 |

- The trade pays about the same after a busy night and after a quiet one. The test finds only a gap of $64 to $79, so this is
  weak evidence; but there is no lean to build a gate on. ES: +36.04 (p 0.21) and -18.33 (p 0.39), opposite signs.
- After a busy night the range is wider, so the same trade risks more: median risk $318 against $172 (overnight range), $232
  against $165 (IB). The target is reached less often (14.3% against 20.1% on the overnight range) and pays more when it is.
- Equal-risk sizing (look 938, description): in R multiples the trade is +0.106 R [+0.036, +0.175] (overnight range) and
  +0.088 R [+0.019, +0.157] (IB). Its mean-to-spread ratio is unchanged (0.055 against 0.055; 0.047 against 0.053): sizing
  by the range does not improve the trade, it only evens out the dollars at risk. By night: QUIET +0.219 R / BUSY +0.110 R
  (overnight range), +0.140 R / +0.129 R (IB). ES in R: overnight range +0.016 R [-0.050, +0.083] (no support), IB +0.061 R
  (p 0.075).

**Direction (described; looks 935, 936, 937).** All sessions: the cash session ends the way the night went 49.9% of the time.

| NQ (ES) | BUSY night | QUIET night |
|---|---|---|
| Cash session the same way as the night | 46.7% (46.6%) | 55.7% (50.3%) |
| Carry, share of ADR20 [90%] | -0.042 [-0.084, -0.001] (-0.055 [-0.098, -0.012]) | +0.063 [+0.030, +0.095] (+0.003) |
| As a trade from the 09:35 open to the close, after costs | fade the night: +$50 [-21, +123], p 0.15; halves -51 / +152; 2023-25 +193; 6 of 10 years; -$33 without the best 20 days (ES +$79, p 0.046, halves -23 / +173) | follow the night: +$96 [+39, +152], p 0.004; halves +68 / +123; 2023-25 +113; 8 of 10 years; +$32 without the best 20 (ES +$14, p 0.34, 4 of 10 years) |
| Cash move LONG after an up night / a down night | -$83 / +$72, gap -155 [-306, -5] (ES -122 / +80, gap -201, p 0.03) | +$144 / -$69, gap +213 [+95, +333], p 0.003 (ES +21 / +23, gap -2) |
| One day's spread on one MNQ | about $1,215 | about $900 |

- Busy night: both markets lean AGAINST the night's direction, but the first half of the history is negative and the years are
  uneven (2016 +392, 2017 -155, 2020 -125, 2023 +313, 2024 -110, 2025 +515). Not solid.
- Quiet night: NQ leans WITH the night and is steady by year, but ES shows nothing, and the lean is larger when the night's
  move was small, which is not what a real carry would do. Not a lead by the house rule (the second market disagrees).
- This is the third place today where busy moves were faded and quiet ones held (row 321's overnight events, row 323's
  Asian-range lean, here). Same years and market each time, so it is one observation seen three ways, not three confirmations.
- These lines were picked after the look among about a dozen described lines. My odds that either holds on unseen data: about
  1 in 4. An all-day hold swings $900 to $1,200 a contract, so about 500 events are needed to see a $100 lean.

**Audit.** After the look: ranges and net moves of 200 sessions equal a plain recount (200 of 200); trades 600 of 600 bar by
bar. Before the look: night-volume ranks 400 of 400, synthetic 6 of 6.

**Autopsy of the use test.** A size reading says how far, not which way. The break trade's stop and target are set by the
range, so a busier night makes the trade bigger, not better: the expected result per dollar risked is the same. The size
reading therefore cannot pick the break trade's good days.

**Next steps.**
- Size reading: kept. It is already an input to the app's pre-open size forecast (row 209); this is its long-history
  confirmation. Uses that need no direction: fewer contracts after a busy night so each day risks the same dollars against a
  fixed loss limit; knowing before 09:30 that the odds of a big day are 39% to 48% rather than 11% to 15%. Nothing is wired
  without the user's go.
- Gate for the break trade: none. The 2010-2016 look, if the user gives the go, stays ungated.
- Direction leans (busy night fade; quiet night follow on NQ): parked as described. They can only be tested on bars not yet
  read (2010-2016, or the bars after 2025-05-16), each on the user's go and as its own registered family; power is low
  (about 500 busy nights in 2010-2016 finds a lean of about $130; the long-run reading is +$50).
- No other night reading (other windows, other cuts) is run on these years for this question.
