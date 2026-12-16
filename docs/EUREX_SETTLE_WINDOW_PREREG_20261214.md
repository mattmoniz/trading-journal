# ES over the Eurex EURO STOXX 50 final-settlement window (register row 550)

Frozen 2026-12-14, before any outcome is read. Family / claim `eurex_settle_window_20261214`. Script `scripts/edge_plan/eurex_settle_window.py`. Scan item 3 of `docs/OVERNIGHT_FORCED_CLOCKS_SCAN_20261214.md`.

## Mechanism (primary source)
- Eurex EURO STOXX 50 futures page (read 2026-12-14): final settlement day = the third Friday of the maturity month if an exchange day, else the exchange day before; trading in the maturing futures closes 12:00 CET; the final settlement price is the average of the index values calculated between 11:50 and 12:00 CET.
- Holders unwinding expiring futures / options and arbitrageurs concentrate in that ten minutes. Forced flow, written rule.
- The test is on ES at the same clock (US index futures at 05:50-06:00 ET, ordinarily). A footprint on ES is indirect: this cannot say what Euro Stoxx itself does.
- DST: 11:50 CET is 05:50 ET normally, but 06:50 ET in the 1-3 weeks when the US is on summer time and Europe is not. The clock is read in Europe/Berlin, never a fixed ET.

## Dates
- Event: the third Friday of each month that is an XETR session (`exchange_calendars`). A third Friday that is closed (Good Friday) is NOT moved to the Thursday; that month is left out (Eurex's own shift to Thursday is not tested).
- Control: every other XETR Friday.
- Quarterly = Mar / Jun / Sep / Dec (futures + options); other months = monthly options only.

## Measure (one counted test)
- y = (P[12:00 CET] - P[11:50 CET]) / ADR20 on ES. P[T] is the close of the bar that started at T-1 (`clock_step.table`, Europe/Berlin clock). ADR20 is `gold_clock_times.adr20`.
- PICK 2016-09-12..2020-12-31, described: D = sign(mean y on expiry Fridays minus mean y on other XETR Fridays).
- CHECK 2021-01-01..2025-05-16, counted: D x (mean_event - mean_control) > 0 with a one-sided Welch p <= 0.05. One test.

## Beside (described, never counted)
- The 10 minutes before (11:40 -> 11:50) and after (12:00 -> 12:30), same split.
- Quarterly vs monthly-only expiries. NQ the same way. By year. Context splits: stress, iv (VIX), relative volume.
- The trade: 1 MES in direction D, 11:50 -> 12:00 CET, dollars net of $3.50 (2 ticks + fees, `contract_specs.json` ES micro; the cost formula copies `stage_ab.spec`, which has no ES row).
- Non-US-expiry check: the third Friday is also US monthly expiry. US third Fridays with Europe closed in the check window: none (counts block), so the same-window check cannot separate Eurex from US expiry; reported as such. Quarterly vs monthly is the only partial separation (US triple-witching is quarterly).

## Verdict, next steps
- PASS: Leads card + paper log; a Sim1 seat only on the user's word; ask whether Euro Stoxx data is wanted for the direct read.
- NOT SHOWN: no ES footprint; the European index itself stays untested.

## Counts (unsigned, before the look)
- Pick: 50 expiry Fridays / 165 other XETR Fridays. Check: 51 / 170. sd about 0.037 ADR20 (check). Counted MDE (80% power, one-sided 0.05) = 0.0143 ADR20 (pick 0.020); median ES ADR20 in the check window 60 points, so about 0.9 points. Under the co-025 0.015 bar.
- Quarterly: 17 in each window. DST-mismatch events (06:50 ET): 4 in pick, 5 in check.

## RESULT 2026-12-14 14:23 ET (look 1471): NOT SHOWN
- Pick: -0.0007, so D = down. Check: +0.002 (51 vs 170, p 0.36; MDE 0.014).
- Before the window +0.0007; after it +0.0097. NQ +0.0036.
- No step in the settlement window. Parked.
