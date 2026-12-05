# The good list, round 2, batch B2: the five setups left without a verdict (PREREG, row 318)

**Written 2026-12-05 14:24 ET, before any of its outcomes was read.** Family / claim `good_list_r2b_20261205` (its own family: row
317's 2011-2016 look is spent). Runner `scripts/edge_plan/good_list_r2b.py` (+ `r2b_js_events.mjs`, which calls the live functions).
User, 2026-12-05 ~14:00, on "Port the five untested setups as a second batch? They would need their own look at 2011-2016": "Push ahead".

## 1. Recipe

Row 317's exactly: NQ stitched one-minute bars 2016-09-09..2025-05-16; each cell = one setup's trigger, taken in the setup's own
direction at the open of the bar after the trigger bar, +-0.25 ADR20, 120 minutes, 1.0 point a round trip; targets minus stops;
two-sided; Benjamini-Hochberg q 0.10 within each sub-batch; SURVIVOR = q < 0.10, |effect| >= 0.05, both halves (split 2021-01-01) the
same sign, dollars today > 0 at ADR 637.9 on its side; 2023-25 printed beside every pooled figure; reworked forms only for a survivor
and only at 1.5 times the dollars. All survivors of B2a and B2b go to ONE look at 2011-02..2016-09 at the end (the go is given).

## 2. Sub-batch B2a (2 counted cells), frozen now

- **POC_JOIN:** the live signal function itself (`detectSignalEvents` in `server/services/pocRotationService.js`), run on each
  23-hour session's bars: a leg of the session that has converged back to the running fair value, joined in the leg's direction at
  the next bar's open. The live call uses a fixed leg size of 65 points; over ten years the function's own percentage mode is used
  (0.22% of the running extreme, the value its code documents for multi-year runs) and its tolerance (the median one-minute bar
  range) is taken from the previous 60 sessions instead of the whole database. Cash and overnight triggers are pooled and printed
  apart. Described too: the live exit shape (stop 0.04 ADR20 = 20 points, out at 60 minutes, no target).
- **FSR (failed sweep reversal, the merged rule of 2026-10-21):** a port of the live `evaluateSweepReversal`, checked against the
  live function on random cases in the self-test. Levels in the live priority order: overnight low / high (the calendar day before
  09:30), prior-day low / high, IB low / high (from 10:31), prior-day POC / VAH / VAL, floor pivot / R1 / S1, 5-minute opening-range
  high / low. Within the last 10 cash bars price poked more than 0.006 ADR20 (3 points) beyond a level and the bar closes back
  inside; the drive into the level (the 60 bars before the extreme, in ADR20) must be at or above the 80th percentile of the previous
  250 loose candidates (the live cutoff is the same percentile, recalibrated by a job); at most one a direction a day; the
  reversal's direction. ADR20 stands in for the live rolling cash-session range.

## 3. Sub-batch B2b (4 cells, 2 counted after Amendment B1), frozen 2026-12-05 15:47 ET, before any of its outcomes

Written from the live code, after B2a's result (section 5) and before any B2b trigger was scored.

- **MPDB (major pivot defended break), 1 cell.** The live recipe of `majorPivotDefendedBreakDetector.js`: every one-minute bar
  bucketed to 5 minutes (the live `bucketTo5mBars`), swing points of width 5 (the live `findSwingPoints`), accepted as major pivots
  by the zig-zag walk at 1.5 times the rolling cash range (the live `walkZigZagAcceptance`; the range = the mean cash-session
  high minus low of the 20 sessions before the bar's calendar date, recomputed from the stitched bars, which is what
  `getRollingATR` returns), roll-week dates skipped (the live `buildRollWeekDateSet`). Around each pivot a band of 0.02 times the
  range; a touch that closes back out the way it came is a denial; two 5-minute closes in a row through the band are a break; only
  a pivot denied at least once counts. The state machine sits inside a database function, so it is mirrored line by line in
  `r2b_js_events.mjs` and checked two ways: its accepted pivots equal the real walk's on every day of the run, and in hindsight
  mode its breaks equal the live `computeDefendedBreaks` on the app's own bars for the last 120 days (triggers only, no outcome).
  **As of each bar, no hindsight:** live rebuilds its pivots from the last 120 days at every poll, and a later, more extreme
  swing replaces the last accepted pivot. A break therefore counts only if its pivot is in the accepted list when the break bar
  closes (window = the break's calendar day and the 120 days before it). The live dead zones for a cash-hours break (a close inside
  09:30-09:35 or 16:00-18:00) are removed by the live functions. Entry: the open of the first one-minute bar after the 5-minute
  bar closes, in the break's direction. Cash-hours and overnight breaks (the live boundary: 18:00-08:30 = overnight) are pooled
  and printed apart. Described too: the live exit shapes (cash: stop 1.5 times the distance to the defended extreme, target 2.5
  ranges, 720 minutes; overnight: 1.0 times, 1.5 ranges, 240 minutes), which run past the session.
- **FA (failed auction), 3 cells,** from `acdCandidateBuilder.js` and the timeline of `acdService.js`: cash bars 09:35-15:59.
  Prior-week high / low = the highest high / lowest low of the cash bars (09:30-15:59) of the previous Monday-Sunday week. The
  opening range = 09:30-09:34 (the live setting).
  - **FA_PWH (short):** the first bar of the day at which a high has reached the prior-week high today, no bar has closed above
    it, and the bar closes below the opening-range high.
  - **FA_PWL (long):** the mirror at the prior-week low (a low has reached it, no close below, the bar closes above the
    opening-range low).
  - **FA_GLINE (long):** the weekly open ("G-Line" = the open of the first bar at or after 18:00 on the Sunday that starts the
    week): the first bar at which a close below it has happened today and a later bar closes above it, while neither of the two
    conditions above holds (the live order of precedence).
  Once a day each; the live priority among ACD setups and its one-open-row rule are not modelled (the trigger alone is judged).
- **Stack volume break: NOT in this batch (no verdict).** Its trigger is a bar closing through a cluster of stacked levels drawn
  from the day's whole level table (59 to 77 named levels a day this week, plus the two-day POC, the prior-prior value area and the
  developing VWAP), with volume, one-sided volume and pace cutoffs that jobs recalibrate. That table exists only for recent
  months; a ten-year run needs it rebuilt on the stitched history first (a build of its own). With the 13 levels of this
  project's history kit the clusters would be different ones, so the result would not be a verdict on the live setup.
  NEXT for it: rebuild the level table for 2016-2025 from `compute_levels.js`, then run this recipe; until then its own SHADOW log
  is the only evidence.

BH q 0.10 over the 4 cells; survivor rule of section 1. Trigger counts and the power line (below) are added after the triggers
are built and before their outcomes are read.

**Trigger counts (2026-12-05 15:50 ET, `eventsB2b`: no outcome read) and Amendment B1, written before the outcomes.**

| cell | fires | days | note |
|---|---|---|---|
| MPDB | 1,396 (945 long, 451 short) | 865 | 782 cash-hours config, 614 overnight; 90 more fell in a live dead zone and were dropped as live drops them |
| FA_GLINE | 605 | 605 | |
| FA_PWH | 54 | 54 | about six a year |
| FA_PWL | 30 | 30 | about three a year |

Checks on the pivot-break triggers: the as-of pivot walk equals the live `walkZigZagAcceptance` on all 2,700 calendar days of
the run; in hindsight mode the mirrored machine equals the live `computeDefendedBreaks` on the app's own bars 2026-08-07..12-04
(11 of 11 breaks: same bar, direction, pivot, entry, stop, denial count; triggers only).

**Amendment B1:** the two prior-week cells fire 54 and 30 times in 8.7 years. A cell that small cannot be judged here (it could
only show an effect above about 0.35) and a setup that fires six times a year cannot be a daily base hit whatever it shows. They
are DESCRIBED only. Counted: MPDB and FA_GLINE, BH q 0.10 over the two.

**Power:** MPDB sees about 0.08 (its fires cluster on 865 days); FA_GLINE about 0.11. My odds of a survivor: about 1 in 8.

## 4. Power and odds

POC_JOIN fires several times a session (thousands of trades: it sees 0.03); FSR about once a day a side at most (about 1,500: 0.07).
The live code's own notes say the sweep rule's research showed no edge and the POC join's was thin. My odds of a survivor in B2a:
about 1 in 8.

## 5. B2a result (look 922, read 2026-12-05 15:41 ET)

2,166 sessions, 2016-09-09..2025-05-16. Neither cell survives the screen (the floor is 0.05).

| cell | n | targets minus stops | q | halves | 2023-25 | long / short | reading |
|---|---|---|---|---|---|---|---|
| POC_JOIN | 12,784 | +0.012 [90% +0.004, +0.019] | 0.025 | +0.013 / +0.011 | +0.012 (n 3,371) | -0.014 / +0.039 | real but a quarter of the floor: $1.68 a trade per MNQ at ADR 637.9 before any slippage; does not survive |
| FSR | 1,974 | -0.042 [90% -0.072, -0.011] | 0.025 | -0.043 / -0.041 | -0.023 (n 575) | -0.067 / -0.015 | the reversal LOSES in both halves (going with the sweep paid $10.42 at ADR 637.9, $0.82 on 2023-25); under the floor; does not survive |

Described: POC_JOIN cash +0.015 (n 4,366), overnight +0.010 (n 8,418); with its live exit shape (stop 0.04 ADR20, out at 60
minutes) $0.50 a trade per MNQ. FSR's long side (a swept low that closes back above, bought) is the weak one, -0.067 on 1,028: a
described split, not a counted cell, and its 2023-25 pooled figure has faded to -0.023, so it is a lead and nothing more.

## 6. B2b result (look 923, read 2026-12-05 15:52 ET)

Neither counted cell survives the screen.

| cell | n | targets minus stops | q | halves | 2023-25 | reading |
|---|---|---|---|---|---|---|
| MPDB | 1,394 | +0.006 [90% -0.024, +0.035] | 0.77 | -0.003 / +0.015 | +0.016 (n 364) | flat on the recipe (281 targets, 273 stops, 840 neither); does not survive |
| FA_GLINE | 605 | -0.033 [90% -0.088, +0.021] | 0.67 | -0.031 / -0.035 | +0.017 (n 179) | no edge, leaning against the setup; does not survive |
| FA_PWH (described) | 54 | +0.019 | | +0.033 / 0.000 | -0.071 (n 14) | too rare to judge |
| FA_PWL (described) | 30 | +0.100 | | -0.071 / +0.250 | +0.222 (n 9) | too rare to judge |

By the plan no cell of B2a or B2b goes to 2011-2016: **the look for this family is NOT spent.**

One described figure does not fit the flat recipe result and is not reported as a finding until it is audited (section 7): the
pivot break's cash-hours fires with the LIVE exit shape (stop 1.5 times the distance to the defended extreme, target 2.5 ranges,
720 minutes, running past the close) printed +$39.27 a trade per MNQ at ADR 637.9 on 781 fires with 47% winners; the overnight
config printed -$0.41 on 614.

## 7. Autopsy plan for the pivot break's live exit shape (written 15:52 ET, before it is run; post hoc, described, not a test)

The figure above could be made by three things that are not an edge, so each is checked on the same years (its own EXPLORE look):

1. **Stop fills through a gap.** A 12-hour hold crosses the 17:00 halt and weekends; the first pass filled every stop at the stop
   price. The audit fills a stop at the bar's open when the bar opens beyond it.
2. **Drift.** Two fires in three are long and NQ rose for most of these years. Control: the same direction, the same stop /
   target / hold (scaled by that day's ADR20) entered at the same clock minute on each of the five sessions before and after the
   fire. The figure of interest is fire minus control, with a day-block interval.
3. **A few days.** By year, by half, by direction, the share of the total made by the best five days, the median.

Also printed, because the prop bucket must be flat by 16:59: the same fires with the same stop, out at 16:55 at the latest
(fire minus the same control). If fire minus control is not clearly above zero with the honest fills, the figure is drift and
the autopsy ends there. If it is, it becomes a lead that needs its own frozen test before 2011-2016 is touched (user's go).

## 8. Autopsy result (look 924, read 2026-12-05 15:55 ET; post hoc, described)

Runner `scripts/edge_plan/good_list_r2b_mpdb_audit.py`. Two controls, not one: the plan's NEAR control (five sessions either
side) turned out harsh, because the sessions BEFORE a break lean the break's way by construction; a FAR control (sessions 6 to 15
away either side) was added before any conclusion was drawn. Figures are % of ADR20 a trade; dollars are per MNQ at ADR 637.9.

| form | n | fire | far control | fire minus far control | reading |
|---|---|---|---|---|---|
| live exit, cash-hours config | 781 | +3.18 ($38.58) | +0.87 | +2.31 [90% -0.24, +4.86] | not clearly above zero; half the total made on five days |
| live exit, overnight config | 614 | +0.12 | +0.43 | -0.31 [-1.84, +1.34] | nothing |
| cash config, long | 525 | +5.62 | +1.93 | +3.69 [+1.04, +6.35] | all of it is here (a post hoc split) |
| cash config, short | 256 | -1.82 | -1.30 | -0.52 [-6.20, +5.08] | nothing |
| cash config, 2016-2020 | 378 | +4.86 | +0.98 | +3.88 [-0.15, +7.90] | |
| cash config, 2021-2025 | 403 | +1.61 | +0.77 | +0.84 [-2.26, +3.92] | |
| cash config, 2023-2025 | 216 | +1.54 | +0.05 | +1.50 [-2.69, +5.61] | 2022 -4.5, 2023 -3.0, 2024 +4.1, 2025 +5.3 (40 fires) |
| **same stop, flat by 16:55** | 720 | +2.06 ($24.34) | +0.87 | +1.20 [-1.22, +3.57] | not above zero |
| flat by 16:55, long | 481 | +4.32 | +1.98 | +2.33 [-0.25, +4.79] | |
| flat by 16:55, 2021-2025 | 374 | +0.85 | +0.60 | +0.26 [-2.67, +3.19] | |
| flat by 16:55, 2023-2025 | 200 | +0.13 (-$0.33) | +0.20 | -0.07 [-3.96, +4.01] | nothing now |

Honest stop fills moved the headline by cents ($39.27 to $38.58). Against the near control the cash config is +0.65 [-2.04,
+3.32].

**Reading.** The $39 was mostly not the break: about a quarter of it is what any trade of that shape in that direction made on
ordinary days, the interval of the rest includes zero, and five days made half the total. What is left is a long-only,
cash-hours break held about twelve hours past the close (+3.7% of ADR20 over the far control on 525 fires, strongest before 2022),
a slice picked after the splits were seen. In the form the prop bucket can hold (flat by 16:55) it is +0.26 since 2021 and -0.07
on 2023-2025. **A lead, not a finding, and not a base hit in the prop bucket today.**

## 9. Verdict for row 318 (2026-12-05 15:55 ET) and what stays open

Six cells on 2016-09-09..2025-05-16, none survives its screen: POC_JOIN +0.012, FSR -0.042, MPDB +0.006, FA_GLINE -0.033; FA_PWH
and FA_PWL too rare to judge (54 and 30 fires). Stack volume break has no verdict (it needs the level table rebuilt for 2016-2025).
**No setup joins the good list. The 2011-02..2016-09 look for family `good_list_r2b_20261205` is NOT spent.**

Spending it on the long cash-hours pivot break was weighed and not done: the slice is post hoc; about 310 fires in those years
would see an effect of about 3.1% of ADR20 (the screen's own figure is 2.3 in the flat form), so a pass has odds of about 1 in 8,
and a pass on 2011-2016 would not answer the open question, which is whether it works now (2022 and 2023 negative, the flat
form nothing since 2023).

NEXT (forward only, no history spent): the app already logs every MAJOR_PIVOT_DEFENDED_BREAK row. Count its cash-hours LONG fires
from 2026-12-07 with the flat-by-16:55 form against the same-minute control; first read at 40 fires. RETIRE the lead if that read
is not above the control.

## 10. Stack volume break: its own record (look 925, read 2026-12-05 16:04 ET; described, post hoc)

Not the ten-year test (that still needs the level table). This is how the app's own `STACK_VOL_BREAK_LIVE_LONG` / `_SHORT` rows
have done since the detector went live (`scripts/edge_plan/stack_vol_own_record.mjs`; the pipeline's real-trade filter; not a
blind stream). 132 resolved real rows on 57 days, 2026-07..2026-12-04, all in cash hours. Dollars for one MNQ, costs in.

| slice | n | per trade | 90% day-block | note |
|---|---|---|---|---|
| all | 132 | -$3.04 | -17.03, +11.91 | total -$402; without the five best days -$2,051 |
| long | 64 | +$9.34 | -13.17, +33.72 | |
| short | 68 | -$14.70 | -35.32, +7.06 | |
| took real Sim1 orders | 23 | -$11.20 | -53.23, +28.35 | 35% winners |
| before 2026-10-12 | 64 | -$12.72 | -34.31, +11.91 | |
| from 2026-10-12 | 68 | +$6.06 | -13.56, +24.21 | October -$834, November +$1,088 |
| last six weeks | 50 | +$13.11 | -9.84, +36.68 | without the five best days -$582 |

**Reading:** no edge shown on its own record. Every interval spans zero and the total hangs on a handful of days. Nothing here
argues for the several-hour level-table rebuild; the setup keeps logging and the question is left to its own count.

## 11. Amendment B2: corrections after an independent review (written 2026-12-05 16:09 ET, before any corrected number is read)

An Opus review-only pass of this batch's code (user: "use opus with its strengths") found nothing that fakes the results (no
lookahead, signs and costs right) and three places where a counted cell was not what live fires. Each claim was checked here
before acting on it.

1. **The failed auction can only fire live from 11:00.** Its events (weekly open lost / reclaimed, prior-week high / low tested /
   broken) are written by `scanAndSaveSetupEvents`, which `server/index.js` runs only once the hour is 11 or later; the test
   fired from 09:35 (368 of FA_GLINE's 605 fires, 52 of 54 and 26 of 30 for the prior-week cells, were before 11:00).
   **Corrected cell FA_GLINE_11** (and the two described cells): the same flags built from 09:35, the chain evaluated only at
   bars that start at or after 11:00.
2. **Live keeps one open row per calendar date and setup type** (unique index `idx_as_unique_setup`), so a second same-direction
   pivot break on a date is dropped while the first is still open; 483 of the 1,396 fires were second-or-later on their date.
   **Corrected:** a fire is kept only if no earlier same-direction fire of its calendar date is still open under the live exit.
3. **A live roll-week bug.** `getNqRollWeekDates` returns no dates for a contract month that starts on a Friday (2017-09, 2017-12,
   2018-06, 2019-03, 2023-09, 2023-12, 2024-03; next 2028-09), so in those quarters a pivot priced in the old contract is still
   tested against the new contract's prices; 326 fires sit in those spans. **Corrected:** a pivot's machine dies at the first bar
   of a different contract (everything else stays the live functions). The bug itself is logged for the live detectors.
4. **The far control** is printed separately for the sessions before (-15..-6) and after (+6..+15), because the sessions before a
   break may lean against it by construction.

**Counted (BH q 0.10 over the two, the survivor rule of section 1 unchanged): MPDB_C** (corrections 2 and 3) **and FA_GLINE_11.**
The first-pass figures of section 6 stay on record; where they differ, these replace them for the verdict. A corrected survivor
goes to the 2011-2016 look by the plan (after a separate check). The audit of section 8 is repeated on the corrected fires.
Its own EXPLORE look (a second read of the screen years).

## 12. Corrected run (look 926, read 2026-12-05 16:17 ET): the verdicts do not change

| cell | n | targets minus stops | q | halves | 2023-25 | reading |
|---|---|---|---|---|---|---|
| MPDB_C | 1,078 (1,378 with machines ended at a contract switch, 300 more dropped by the one-open-row rule) | +0.003 [90% -0.029, +0.035] | 0.90 | -0.020 / +0.027 | +0.036 (n 275) | flat; does not survive |
| FA_GLINE_11 | 603 | -0.020 [90% -0.070, +0.028] | 0.90 | +0.003 / -0.041 | -0.011 (n 179) | no edge; does not survive |
| FA_PWH_11 / FA_PWL_11 (described) | 12 / 11 | | | | | as live fires them they happen about once a year: nothing to judge |

The autopsy on the corrected fires (per trade, % of ADR20; far control = sessions 6-15 away):

| form | n | fire | fire minus far control | first pass (section 8) |
|---|---|---|---|---|
| live exit, cash-hours config | 582 | +3.02 [+0.38, +5.76] | +2.32 [-0.41, +5.13] | +2.31 |
| cash config, long | 387 | +5.02 | +3.12 [+0.17, +6.04] | +3.69 |
| cash config, 2021-2025 / 2023-2025 | 298 / 163 | +1.16 / +0.66 | +0.48 / +0.76 [-3.93, +5.49] | +0.84 / +1.50 |
| flat by 16:55 | 529 | +1.91 | +1.14 [-1.49, +3.75] | +1.20 |
| flat by 16:55, 2021-2025 / 2023-2025 | 272 / 150 | +0.34 / -1.12 | -0.24 / -1.26 [-5.62, +3.35] | +0.26 / -0.07 |

The far control is the same before and after a fire (+0.72 / +0.64 for the cash config), so it is not leaning either way. Five
days still make about half the cash-config total (0.48). **Sections 6, 8 and 9 stand on a cleaner test: no cell survives, the
long cash-hours pivot break stays a lead that has done nothing in the flat-by-close form since 2021, and the 2011-2016 look
stays unspent.** The review's smaller points (the window start held at midnight for a day; a break inserted up to an hour late)
were not corrected: both are rare and neither can make a flat cell pass.
