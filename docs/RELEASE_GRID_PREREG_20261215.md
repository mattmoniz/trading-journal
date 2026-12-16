# Scheduled reports against every market on disk: one grid, one family (register row 592)

Written 2026-12-15 18:30 ET, before any outcome of this grid is read. Family / claim `release_grid_20261215`. Script `scripts/edge_plan/release_grid.py`.

## The ask

The user, 2026-12-15 evening: "is it possible to consider all the instruments we're using against scheduled market announcements, similar to PPI CPI nonfarm payrolls, all those types of announcements ... and see how the instruments we're now tracking respond in general to those ... retail sales ... to see if that's something we can trade off of".

## What is already known (so this does not re-ask it)

- Row 115: with / against the first minutes after CPI, NFP and the Fed decision on NQ: 0 of 24 cells.
- Row 315: the 10-year note does not forecast NQ around reports.
- Row 553: the S&P after Thursday jobless claims: not shown.
- Rows 542 / 545: crude after the industry inventory report PASSED (a Sim1 trial seat); after the government report not shown.
- Rows 573 to 576 (today): gold after PPI = an ordinary day; NQ back inside the 08:00-08:29 range after a report = a thin lean, on the watch list.
- Row 112 listed the wider calendar (PPI, PCE, ISM, retail sales, claims, GDP) as untested. This grid is that test, on every market.

## Data

- **Markets (9):** NQ, ES, RTY, ZN, 6E, 6J, GC, SI, CL. Stitched one-minute bars (`stitched_1m_<ROOT>.parquet`, the directory `scripts/gold_crude/stage_ab.py` names as `SC`).
- **Period:** each market's first non-vault date (panel manifest `vault_before`; 2016-10-01 where the manifest has none) to 2025-05-16. Nothing after 2025-05-16 is read (held back). PICK = to 2021-12-31. CHECK = 2022-01-01 to 2025-05-16.
- **Reports (15) and their New York clocks:** CPI, NFP, PPI, RETAIL (advance retail sales), GDP, PCE (personal income and outlays), CLAIMS (weekly jobless claims), HOUSING (new residential construction): 08:30. ADP: 08:15. INDPRO (industrial production): 09:15. JOLTS, UMICH (consumer sentiment), NEWHOME (new home sales), FACTORY (factory orders): 10:00. FOMC (scheduled decisions): 14:00.
- **Dates:** CPI and NFP 2016-22 and the Fed decisions from the files already on disk (`scripts/stat_model/data/event_calendar_2016_2022.csv`, the `event_calendar` table); PPI from `scripts/gold_crude/data/ppi_release_dates.csv`; the rest from the St. Louis Fed archive's release-date lists downloaded 2026-12-15 (`scratch/downloads/release_dates_20261215/`). Checked before writing this: the archive holds every official CPI, NFP and PPI date on file (84 of 84, 84 of 84, 131 of 131) plus a few extra postings (annual revisions, about 1 a year).

## Step A, no outcome read: the calendar and the clock check

1. A date stays in a report's list only if the release minute shows on the tape: the volume of the bar that starts at the release minute, on the S&P (ES), divided by the median of that same minute over the prior 20 sessions, is above the 90th percentile of the same ratio on ordinary days (days with no listed report at that clock). This drops revision postings and wrong dates without looking at any price.
2. A report x market cell is kept only if the market itself wakes up: the median of its own volume ratio on the kept dates is above the 90th percentile of its ordinary days, and at least 30 kept dates fall in PICK and 20 in CHECK.
3. Printed before step B: kept dates a report, kept cells, and the dropped ones with the reason.

## Step B, described only: the size map

For each kept cell, against ordinary days at the same clock, in shares of the market's ADR20 (mean full-session range of the prior 20 sessions): the size of the first five minutes, the range of the next 60 minutes, and how often the five-minute extreme still stands 60 and 120 minutes later. This is for the stat book and for risk; it is not a counted test.

## Step C, the counted test

For each kept cell and each kept date, with t0 the release minute (bars are stamped at their start, so a price "at t" is the close of the bar that starts at t minus one minute):

- First reaction r0 = price at t0+5 minus price at t0. Side s = sign of r0 (a zero is skipped).
- Entry = the open of the bar that starts at t0+5. Exits: H1 = price at t0+60; H2 = price at t0+120 (for the Fed decision: 15:00 and 15:55).
- x = s x (exit minus entry) / ADR20. The same on every ordinary day at the same clock gives the control.
- **Effect** = mean x on report days minus mean x on ordinary days (so a habit of that clock on every day is not credited to the report).
- **PICK** chooses, a cell, the direction (WITH the first reaction or AGAINST it) and the horizon (H1 or H2) with the largest t of the effect.
- **CHECK** scores that one choice: the t of the effect in the picked direction at the picked horizon, and the dollars a trade on one micro after the market's round-trip cost.

**Luck check for the whole grid (1,000 repeats).** Each report's dates are replaced by the same number of random ordinary days a calendar year (one draw a report, shared by all nine markets, so markets that move together stay together), and the whole pick-then-check is redone. This gives the null for (i) the largest CHECK t over all cells and (ii) the number of cells with a CHECK t of 2 or more.

**Verdicts, frozen:**

- A cell **PASSES** when its CHECK t is beyond the 90th percentile of the null's largest t, its two CHECK halves have the picked sign, and its dollars a trade after cost are above zero.
- The grid is a **LEAN** when no cell passes but the count of cells with CHECK t of 2 or more is beyond the null's 90th percentile. Then the top cells (at most five) go on paper trackers on the watch list; none is called a pass.
- Otherwise **NOT SHOWN**.
- Days where two listed reports share a clock count for both and are flagged; "single-report days only" is printed beside, described.
- Described beside, for any passing or lean cell only: the three context splits the user asked for on every test (VIX9D / VIX, VXN / VIX, relative volume).

## Power and odds, stated before the look

A monthly report has about 40 CHECK dates, claims about 170. With about 40 dates a cell needs an effect near 0.4 of the standard deviation of x to reach t 2.5, a large effect. With some 100 cells the family bar sits near t 3.3. My estimate before the look: about 1 in 6 that any cell passes, about 1 in 3 for a lean. The prior on the index markets is low (row 115: 0 of 24); the new ground is the other reports and the other six markets.

## What each outcome leads to

- PASS on NQ, ES or RTY: a forward paper log and a tracker at once; a Sim1 seat only on the user's word after the paper log's own read. Only these three can move the evaluation's pass odds (the prop account trades their micros only).
- PASS on another market: paper log + tracker; personal-account material.
- LEAN: trackers. NOT SHOWN: the size map still goes into the stat book as its report-day chapter; the grid is parked (one null), and the next step named is the days BEFORE and AFTER a report (T-1 / T+1), which this grid does not read.

## Amendment 1 (2026-12-15, after the volume-only step A, before any price outcome was read)

- **PICK floor 30 -> 25 kept dates.** Step A left PPI with 29 kept PICK dates on every market, one short of the floor, because the tape ignored PPI through most of 2016-2019 (40 of its 41 dates since 2022 are kept). The floor was a round number, so it is lowered to 25 for every cell; the CHECK floor stays 20. Known when this was written: volumes and date counts only.
- **Cost of the three index micros = commission + four ticks** (NQ $4, ES $7, RTY $4), the house research figure (rows 432 / 436), in place of the worker's two ticks. The other six keep commission + two ticks.
- **How step C's open points were settled by the build (none by looking at prices):** the effect's t is a two-sample (Welch) t of report days against ordinary days inside the same period; an ordinary day has no listed report at that clock (kept or dropped); the CHECK halves split at the window's calendar midpoint; "dollars a trade" is the plain trade on report days after cost; a price may be at most 5 minutes old; the Fed's second exit is 15:55; random report days are drawn a calendar year from ordinary days and taken out of the control.
- **Not in this run:** the three context splits (computed only for a PASS or LEAN cell, afterwards).

## Result (2026-12-15 18:43 ET, look 1597): NOT SHOWN

- **Step A:** 66 of 135 cells kept, all in 8 reports (CPI, payrolls, PPI, retail sales, GDP, jobless claims, ADP, the Fed decision). PCE, housing starts, industrial production, job openings, consumer sentiment, new home sales and factory orders show in volume on too few dates. Crude wakes up only for CPI and payrolls.
- **Step C:** the largest CHECK t is 2.70 (payrolls on NQ) against the family bar of 2.99; 25% of random-date grids have a cell at least that good. Cells with CHECK t of 2 or more: 3, against a bar of more than 4. No cell passes; the grid is not a lean.
- **The one coherent pattern (described):** payrolls days on the index markets, against the first five minutes. NQ +$43.81 a trade on one micro after cost, out at 09:30 (40 days, 65% winners, both halves positive, 2024 only +$8, +$22.58 without the best three). S&P +$39.28 on one micro, out at 10:30. Russell +$13.73. One bet, not three. The picking years (2016-21) showed little of it. A second-method rebuild from the bars gives the same dollars to the cent.
- **Retail sales** (the user's example): nothing on the index markets.
- **Step B:** the size map is in `reports/statbook_report_days_20261215.md`.
- **Next:** parked (null 1). The payrolls pattern is already counted forward by the watch list's report-reversal trackers (rows 575 / 576). The named next step is the days before and after a report.
