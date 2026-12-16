# Crude oil in the five minutes before the Platts market-on-close window ends, 16:30 London (register row 540)

Frozen 2026-12-14 11:47 ET, before any outcome was read. Scripts `scripts/edge_plan/crude_platts_last5.py` + `scripts/edge_plan/clock_step.py` (combined sha 4e95de4c4c67cc17, selftest 7/7), family / claim `crude_platts_last5_20261214`, ONE EXPLORE look, 1 counted test.

## Why
Physical crude is priced off assessments built from the bids, offers and trades in the Platts market-on-close window, which ends at 16:30 London (Dated Brent and the grades priced from it). This is the methodology as generally described; it was not re-read first-hand (hr-027 noted). Traders who need the assessment to land at a level must act inside the window, and the futures carry the hedge. This is gold's shape (rows 514 / 536: a forced benchmark at a fixed London clock). Row 537 showed that crude's NYMEX settlement window has no such push. This is a different benchmark, a different clock and a different party. Stage C never read crude at 16:30 London (about 11:30 New York). The side is not known in advance.

## Rule (all causal)
- P[T] = close of the CL bar that started at T-1 minute (row 497's `price_at`, at most 5 minutes old); ADR20 from earlier days only.
- step = (P[16:30] - P[16:25]) / ADR20, London wall clock; London holidays dropped (`exchange_calendars` XLON: no window).
- **PICK (described):** 2011-03-01..2018-12-31, side = sign of the mean step.
- **CHECK (the 1 counted test):** 2019-01-01..2025-05-16, x = side x step. PASS = mean x > 0 and one-sided stationary-bootstrap p <= 0.05.
- Money: 1 MCL = $100 a point, $3.00 a round trip (0.0143 ADR20 at the check's median range).

## Beside (described)
- The step profile 16:15-16:45 London; 16:30 -> 16:35.
- Controls 15:25 -> 15:30 and 17:25 -> 17:30 London; by year; $ per MCL.
- Context splits (standing rule): stress = VIX9D/VIX vs its trailing-250 median; iv level = VIX vs its trailing-250 median; relative volume = the 15 minutes before 16:25 vs the previous 20 sessions.

## Unsigned counts (read before freezing)
- Pick 1,980 days, check 1,608 days; median |step| 0.039 ADR20, SD 0.068.
- The check finds 0.0042 ADR20 at 80% power; the cost is 0.0143.

## Odds and what happens next
About 20% for a statistical PASS; under 5% that it clears the cost.
- **PASS + clears the cost:** a paper log; the Leads card; held-back months only on the user's word.
- **PASS under the cost:** noted.
- **NOT SHOWN:** parked (null 1).

## RESULT (2026-12-14 11:47 ET, look 1456, `scratch/edge_plan/crude_platts_last5/result.json`)
- **Pick (2011-18, 1,980 days):** no step at all (+0.00003 ADR20, t 0.02); LONG by sign only.
- **CHECK (2019-25, 1,608 days): NOT SHOWN.** −0.0009 ADR20 (t −0.53); −$0.07 gross a micro.
- By year: from −0.0107 (2025) to +0.0043 (2020).
- Controls: 15:25 +0.0002, 17:25 +0.0017 (t 1.6).
- Contexts (stress, VIX, volume): all within ±0.003.
- **Verdict:** parked (null 1). Crude futures show no push into either of crude's benchmark clocks (rows 537, 540). Gold's pre-auction slip stays particular to the LBMA auction.
