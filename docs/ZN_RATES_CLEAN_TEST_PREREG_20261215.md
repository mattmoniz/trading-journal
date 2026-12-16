# ZN (10-Year Treasury Note) Rates Clean Test Preregistration — 2026-12-15

## Purpose
Formally test the two `ZN` (10-Year Treasury Note) setups that survived the 9-year multi-market exploratory scan (Look 1574) on calibration (`2016-09-09..2025-05-16`), and then verify any survivor on the held-back window (`2025-05-17..2026-12-03`).

## Counted Tests (2 tests, Holm-Bonferroni α = 0.10 across both)
1. **`T1_ZN_TOM_LONG`**: On the last trading day of each month and the first 3 trading days of each month, enter LONG at `08:20 ET` pit open, protective stop `0.75 * ADR20` (strictly causal 20-day ADR), exit at `15:00 ET` pit close.
2. **`T2_ZN_PDHL_BREAK_GO`**: During `08:25..14:30 ET`, on the first 1-min bar that closes strictly above prior session's high (`LONG`) or below prior session's low (`SHORT`) on the same contract, enter at bar close, protective stop `0.30 * ADR20`, exit at `15:00 ET` pit close.

## Scoring & Sizing
- Primary test statistic: daily-clustered block-bootstrap (2,000 draws, fixed seed) of net USD per trade on **Full `ZN` (`$1,000/pt`, `$2.50` RT)**.
- Described alongside: **Micro 10Y (`1/10` notional, `$100/pt`, `$2.00` RT)**, `H1 (2016–2020)` vs `H2 (2021–2025-05)`, green years, median win/loss, stop rate, worst day, and Max DD.
- Zero contiguity lookahead; same-contract guard on every bar walk.

## Survival & Wiring Gate
- Calibration survival: Holm `q <= 0.10`, both halves (`2016–2020` and `2021–2025-05`) positive, `>= 6/10` green years.
- Held-back replication (`2025-05-17..2026-12-03`): positive net USD/trade and prop-tolerable drawdown on at least one tradeable size (`ZN` or Micro 10Y). Only setups that pass both gates are wired as benched shadow.
