# Gold auction short held through the 08:30 reports (pre-registration)

Frozen 2026-12-15 09:18 ET, before any hold-past-05:30 outcome of the auction short was read. Asked by the user at about 09:16 ET: "What if you hung onto the short that fired earlier through the PPI report or other reports? ... Kind of like what happened today" (today's stuck short ran from +$48 at 05:30 to about +$325 after the hot PPI).

## Rule
The auction seat's own short is used unchanged (rows 514 / 536):
- Entry: SHORT at P(10:25 London).
- Stop: S x ADR20 above the entry, walked on minute highs; a stop exit is AT the stop price.
- Exits compared:
  - E0: 10:30 London, the rule as it stands.
  - E1: 08:25 ET, just before the report.
  - E2: 09:30 ET.
  - E3: 10:30 ET.
- Stops: S = 0.10 (the seat's stop) and S = 0.25.
- Outcome: x = -(exit - entry) / ADR20. Dollars = x x ADR20 x $10 - $3.60 on 1 MGC.
- Prices: `gold_clock_times.price_at` / `adr20`, reused unchanged.

## Days
- REPORT days: an 08:30 ET PPI, CPI or NFP release on that date.
  - PPI: `scripts/gold_crude/data/ppi_release_dates.csv`.
  - CPI / NFP: the event calendar, 2016+ only, so 2011-15 report days are PPI only (noted).
- OTHER days: weekdays with none of those and no FOMC.

## Windows
- A: 2011-03..2018-12, described first.
- B: 2019-01..2025-05-16, COUNTED, one look.
- Held-back 2025-05-17+ is not read.

## Counted test (ONE, on B)
- The report-day mean of x for E3 (10:30 ET, S = 0.10) is greater than 0, HAC one-sided p < 0.05.
- AND it beats the same hold on OTHER days. Holding through a report has to add something beyond holding through an ordinary morning.

Verdicts:
- PASS = both conditions.
- LEAN = same sign, not significant.
- NOT SHOWN = otherwise.

Every exit, both stops, PPI-only days, halves and the stopped share are described beside it.

## Mechanism caution, written down before the result
The short's side is fixed by the auction, not by the report. A report is hot or cold about equally often, so a priori holding through it is a bet on the report's sign. Only a gold drift into US hours would pay, and the OTHER-day arm measures exactly that.
