# ISM manufacturing and services x every instrument x eight windows (register row 596)

Written 2026-12-15 19:38 ET before any price outcome on ISM dates is read. Family / claim `release_ism_20261215`. Script `scripts/edge_plan/release_ism.py run` (calls `release_windows.run_all` with ISM rows added; row 595 defaults unchanged, selftest 10/10 after the change).

## Why
Gemini's review (pasted by the user 2026-12-15 evening): ISM was named in the row 592 plan (row 112's list) but never tested, because the St. Louis Fed archive does not carry ISM dates.

## Dates
ISM's published rule: Manufacturing on the 1st business day of the month, Services on the 3rd, 10:00 ET (business day = Mon-Fri not a US federal holiday). A wrong rule date only dilutes the effect. Volume-only check before the run (no prices): ES 10:00-minute volume ratio median 1.69 on manufacturing dates and 1.37 on services dates, against 0.94 on ordinary days (job-openings 1.20, sentiment 1.04): the rule dates are release days. ISM days enter the 10:00 listed set, so they leave the ordinary-day pool.

## Test
Exactly row 595: 2 reports x 9 instruments x 8 windows, weekday-matched ordinary days, PICK to 2021 chooses the side, CHECK 2022-01..2025-05-16, 1,000 random-date grids (seed tag 596), PASS = CHECK t above the null's 90th percentile of the max, both halves > 0, $ > 0; trial = $ > 0, both halves > 0, t >= 1. All trial cells join the paper log.

## Odds before the look
144 cells: the bar will sit near t 3.3; about 1 in 4 that a cell passes.
