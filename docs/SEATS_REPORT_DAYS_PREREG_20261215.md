# Do the Sim1 roster seats behave differently on report days? (register row 599)

Written 2026-12-15 evening before the split is read. Family / claim `seats_report_days_20261215`. Script `scripts/edge_plan/seats_on_report_days.py`.

The user asked (2026-12-15) to bring the report-day statistics into "our setups" and trade assumptions. Rows 592-598 tested NEW report trades; this asks whether the EXISTING seats (trend, strong open, close rule, opening-range break, gap reversal; the row 579 book with the live one-MNQ rule) earn more or less on CPI / payrolls / Fed / PPI / retail days.

- Seat results: the row 579 book, unchanged (one_position_rule_book). A session counts for a seat only if the seat traded.
- Report dates: `release_grid.build_calendar()` (dates only), reach extended to the book's last day.
- Control: ordinary days (no listed report) on the weekdays the report uses; Welch t.
- Null: 1,000 draws of the same number of dates a year from the ordinary pool; PASS = |t| above the null's 90th percentile of the max over all 30 cells, with >= 20 report days. Both directions count: a seat that LOSES on a report day is as useful (skip it, via the trade-prevention register, hr-073) as one that earns more (size it).
- A PASS is a lead for a gate / size change, judged on the combined B0 replay before anything changes live.
