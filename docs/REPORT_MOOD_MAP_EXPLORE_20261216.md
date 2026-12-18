# Reading the market's mood before a report: does the side of the overnight hold follow the market's recent direction? (MAP on 2016-21, ONE frozen check on 2022-25) — 2026-12-16

Family `report_mood_map_20261216` (map), `report_mood_check_20261216` (check). Script `scripts/edge_plan/report_mood.py`. Written BEFORE any outcome of these readers is read.

## Why (the user, 2026-12-16)
Row 615: the CPI-morning euro long (row 601) made +$153 a trade on one 6E in 2022-25 and lost -$134 a trade in the held-back year: the euro rose into CPI while
inflation was the scare and fell into it after. Claude: "the edge, if any, would come from a rule that reads the mood before the entry (e.g. the euro's direction
over the prior few weeks, or what the previous CPI morning did)". The user: "Yeah, let's do that ... It might be something worth doing for all instruments."

## The trade (row 601's OVERNIGHT window, reused: release_windows.window_values, hr-022)
Entry = open of the 18:00 New York bar starting the report day's session; exit = price 5 minutes before the release clock. One contract per row 601's SPECS
(micro where one exists; 6E = M6E, 10x for the full 6E), cost = SPECS cost (index micros 4 ticks + fee, others 2 ticks + fee). Side = the reader's sign.

## Readers (all known before 18:00 the evening before; session closes = last 1-minute close of each trade date)
- TREND20: sign of the market's return over the 20 sessions ending at the prior session's close.
- RUNIN5: sign of the return over the 5 sessions ending at the prior session's close.
- LAST1: sign of this market's OVERNIGHT move into the PREVIOUS release of the same report.
- LAST3: sign of the mean of the previous 3 such moves (ADR20 units).
17 reports (row 601's 15 + ISM manufacturing / services) x 9 markets (NQ ES RTY ZN 6E 6J GC SI CL) x 4 readers = 612 cells.

## Data windows
MAP = report dates 2016-01..2021-12-31 (row 592's PICK). CHECK = 2022-01-01..2025-05-16 (row 592's CHECK). Nothing after 2025-05-16 is loaded (release_grid.load_bars refuses).
Disclosed contamination: rows 592-601 read the CHECK years' UNCONDITIONAL overnight means for every cell (looks 1607 / 1608), e.g. CPI/6E rose in 2022-25. A reader that
was mostly one-sided in 2022-25 would inherit that known drift. So the check also requires the TIMING part > 0: mean(side x move) - mean(side) x mean(move), the part
that a fixed side cannot earn.

## Map outputs (described, no verdict)
Per cell: n, net $ a trade, t on net $, halves 2016-18 / 2019-21, timing part (ADR20), share of long sides. Beside it, for TREND20 / RUNIN5 only: the same reader on
ORDINARY nights at the same clock and weekdays (no listed report at that clock): is it a report effect or plain overnight momentum? Scan vs a shuffle null:
the number of cells with t >= 2 against 200 shuffles of the side across each cell's dates (keeps the side balance and the moves).

## Cells carried to the check (rule frozen now)
PICK net t >= 2.0, n >= 25, both PICK halves net > 0, timing part > 0. If none qualify: NOT SHOWN, no check. At most 12 carried (highest t first).

## The check (frozen now; ONE look, family report_mood_check_20261216)
Per carried cell on 2022-01..2025-05-16: net $ a trade, one-sided t, timing part, halves (2022-23 / 2024-25).
CONFIRMED = Holm-adjusted one-sided p <= 0.10 across carried cells AND net > 0 AND both halves net > 0 AND timing part > 0.
LEAN = net > 0, timing > 0, raw p <= 0.10 but not Holm. Otherwise NOT CONFIRMED.
Context splits beside it (user rule 12-14): VIX9D/VIX above / below its trailing median at entry; described only.
A CONFIRMED cell is the candidate for the held-back year (2025-05-17..2026-06-14, plus months after) on the user's go; NOT CONFIRMED gets no paper log.

## Result
RUN 2026-12-16 14:05-14:07 (selftest 7/7; map look 1654; rehearsal reproduced the 4 carried cells exactly; check look 1655). **NOT SHOWN.**
- Map: 612 cells; 4 with t >= 2 against a side-shuffle median of 5 (q90 8; share of shuffles >= real 0.785): no more than chance. Mean net a trade by reader:
  TREND20 -$8.22, RUNIN5 -$7.51, LAST1 -$4.92, LAST3 -$5.89. CPI/6E: TREND20 +$6.36 a M6E (t 1.26), RUNIN5 +0.34, LAST1 -7.81, LAST3 -2.60.
- Carried (frozen rule): CPI/GC/LAST3, ISM_M/CL/LAST1, FOMC/CL/RUNIN5, NFP/CL/RUNIN5. Check 2022-01..2025-05-16: -$8.77 (t -0.52), -$16.46 (t -0.59),
  +$26.33 (n 27, t 0.80, halves +53.8 / -13.6), +$17.15 (n 40, t 0.76, halves +5.0 / +33.6); Holm 0.86-1.0: all NOT CONFIRMED. No paper log. Register row 616.
