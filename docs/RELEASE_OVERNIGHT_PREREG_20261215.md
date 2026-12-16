# Overnight into the announcement: every report x every instrument (register row 601)

Written 2026-12-15 evening before the window's outcome is read. Family / claim `release_overnight_20261215`. Script `scripts/edge_plan/release_windows.py run_overnight` (row 595 machinery, `windows=['OVERNIGHT']`; selftest 13/13 incl. 3 OVERNIGHT checks).

**Why:** Gemini's review (pasted by the user 2026-12-15; the user asked "Did you finish these"): rows 594-595 had no window covering the overnight run into a release (the pre-FOMC drift lives there; row 264 tested only a 24-hour ES / MES long before the Fed).

**Window:** LONG or SHORT (PICK chooses) from the open of the report day's own session (18:00 ET the evening before; Sunday 18:00 for a Monday) to the price 5 minutes before the release (FOMC: 13:55). Deviation from Gemini's "prev 16:00" (hr-035): the session open keeps the hold inside one trading session, which the prop account requires (flat by 16:59).

**Cells:** 15 reports + ISM manufacturing / services (rule dates) x 9 instruments = 153 cells, every listed date, weekday-matched ordinary days, PICK to 2021 chooses the side, CHECK 2022-01..2025-05-16, 1,000 random-date grids (seed tag 601), PASS / trial rules as row 595. The held-back months stay unread.

**Odds before the look:** about 1 in 4 that a cell passes (153 cells, bar near t 3.3). Trial cells go to the paper log.
