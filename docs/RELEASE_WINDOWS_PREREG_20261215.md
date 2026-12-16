# Before, during and after a scheduled report: six windows x the row 592 cells (register row 594)

Written 2026-12-15 19:25 ET, before any outcome of these windows is read. Family / claim `release_windows_20261215`. Script `scripts/edge_plan/release_windows.py` (reuses `release_grid.py`, hr-022).

## The ask

The user, 2026-12-15 evening: "Analyze it well before the announcement, during the announcement, after the announcement, just analyze all those patterns".

## Population (unchanged from row 592, so nothing is re-chosen)

The 66 report x market cells kept by row 592's volume step (`scratch/edge_plan/release_grid/clock.json`, after Amendment 1), their kept dates, the same bars, the same full-session ADR20, the same costs (`release_grid.SPECS`), the same periods (PICK to 2021-12-31, CHECK 2022-01-01 to 2025-05-16; nothing later is read). Clock c = the report's New York release time. Prices: "price at t" = close of the bar that starts at t - 1 min, at most 5 min old; "entry at t" = open of the bar that starts at t.

## The six windows (d = report date; prev / next = the market's previous / next session date)

| Window | Signal (sets the side) | Trade |
|---|---|---|
| DAY_BEFORE | none (long or short) | prev 09:30 entry -> prev 15:55 |
| PRE_2H | none (long or short) | entry c-120 -> c-5 |
| DURING | price at c+1 minus price at c (the first minute) | entry c+1 -> c+5 |
| UNWIND | price at c minus price at c-60 (the hour before) | entry c+5 -> c+60 |
| REST_OF_DAY | price at c+60 minus price at c (the report hour) | entry c+60 -> 15:55 |
| NEXT_DAY | price at 16:00 on d minus price at 16:00 on prev (the report day) | next 09:30 entry -> next 15:55 |

Two candidates a cell and window: WITH / AGAINST the signal (or LONG / SHORT where there is none). x = side x (exit - entry) / ADR20.

DURING enters one minute after the release, inside the spike: if it shows anything it is described as a fill question first (no seat without a fill check on ticks; the user does not trade on speed).

## The test (row 592's machinery, unchanged)

- Effect = mean x on report days minus mean x on ordinary days at the same clock. **New for this row:** ordinary days are limited to the weekdays the report uses (a weekday holding at least 10% of its kept dates), so Friday payrolls are compared with ordinary Fridays and the day before Thursday claims with ordinary Wednesdays.
- PICK chooses the direction with the larger Welch t; CHECK scores it. Luck check: 1,000 random-date grids (one draw a report, from that report's ordinary weekday pool, shared by every market and window), the whole pick-then-check redone; null of the largest CHECK t over all cells x windows, and of the count with t >= 2.
- **PASS** a cell: CHECK t beyond the null's 90th percentile of the largest t, both CHECK halves positive, dollars a trade after cost above zero. **LEAN** the grid: count of t >= 2 beyond the null's 90th percentile. Else NOT SHOWN.
- **Trial book, declared now (the user's standing ask for every positive result):** every cell with CHECK dollars above zero after cost, both CHECK halves positive and CHECK t >= 1 goes on the forward paper log; prop-tradeable ones (NQ, ES, RTY) are offered as Sim1 trial seats. These are trial candidates, not passes.
- Described beside: per window, the share of cells positive; the three context splits (VIX9D / VIX, VXN, release-minute relative volume) for any PASS or trial cell.

## Odds before the look

About 400 cells; the family bar will sit near t 3.3-3.5. My estimate: about 1 in 5 that a cell passes, and that the trial rule finds 15-30 cells (most of them luck: a fair grid gives about 1 in 7 cells a t >= 1 with both halves positive, so roughly 40 cells by chance alone; the number found is printed next to that chance count).

## What each outcome leads to

PASS: paper log + Sim1 trial offer (index markets). Trial cells: forward paper log, each read on its own forward days. NOT SHOWN with no trial cells: parked (null 1).

## Result (2026-12-15 19:26 ET, look 1599): PASS on one cell

- **NQ long in the two hours before CPI** (entry 06:30, exit 08:25, out before the number): CHECK t 4.12 against the family bar 3.56; 1% of random-date grids have a cell that good. Both halves positive. +$27.91 a trade on one MNQ after cost, 41 mornings 2022-01 to 2025-05, 66% winners. Ordinary same-weekday mornings over the same hours: -$6.56.
- Second-method rebuild from the raw bars: equal to the cent. The S&P (+$13.98, 71% winners) and the Russell (+$10.77, 73%) show the same, every year 2022-25 positive.
- 2016-21: nothing (NQ -$1.15). Like row 593, report days became tradeable from 2022.
- The rest of the grid: cells with CHECK t >= 1 number 54 against 56 expected by chance, so the 39 trial-rule cells are mostly luck; they go on a paper log and are judged forward only.
