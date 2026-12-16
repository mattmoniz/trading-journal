# Every report x every instrument x eight windows, every listed date (register row 595)

Written 2026-12-15 19:28 ET, before any outcome of this run is read. Family / claim `release_windows_all_20261215`. Script `scripts/edge_plan/release_windows.py run_all` (row 594's code, extended).

## The ask

The user, 2026-12-15 evening: "Check it for all instruments. Check all the announcements for all the instruments."

## What changes from row 594

- **No volume screen.** All 15 reports (CPI, NFP, PPI, retail sales, GDP, PCE, jobless claims, housing starts, ADP, industrial production, JOLTS, consumer sentiment, new home sales, factory orders, the Fed decision) x all 9 instruments (NQ, ES, RTY, ZN, 6E, 6J, GC, SI, CL), on every listed release date in `scratch/edge_plan/release_grid/calendar.csv` (some reports carry extra postings, such as GDP revisions; they stay in).
- **Eight windows:** row 594's six (day before, 2 hours before, the first minute, the hour-before unwound, the rest of the day, the next day) plus row 592's two (with / against the first 5 minutes, out at +60 and +120 min; the Fed +60 / +115).
- A cell needs 25 valid PICK dates and 20 valid CHECK dates, else it is listed as "too few dates".
- Everything else as row 594: weekday-matched ordinary days, PICK to 2021 chooses the side, CHECK 2022-01..2025-05-16 scores it, 1,000 random-date grids for the luck check (seed differs), PASS / LEAN / NOT SHOWN rules unchanged, the trial rule (CHECK $ > 0, both halves > 0, t >= 1) declared now, its count printed beside the count chance gives.

## Overlap, stated

Row 594's 380 cells and row 592's cells are inside this grid on fewer dates; a cell that passed there can pass here again. That is the same evidence counted twice, not a replication.

## Odds before the look

About 1,000 cells; the bar will sit near t 3.7-3.9. About 1 in 3 that some cell passes (the pre-CPI long is in the grid on more dates).
