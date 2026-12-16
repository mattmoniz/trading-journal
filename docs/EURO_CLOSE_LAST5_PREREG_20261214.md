# The S&P in the five minutes before Europe's closing auctions (register row 538)

Frozen 2026-12-14 11:37 ET, before any outcome was read. Scripts `scripts/edge_plan/euro_close_last5.py` + `scripts/edge_plan/clock_step.py` (combined sha f74ac26f5c77c157, selftest 9/9), family / claim `euro_close_last5_20261214`, ONE EXPLORE look, 1 counted test.

## Why
Xetra (Frankfurt), Euronext (Paris) and the London Stock Exchange all start their closing auction call at the same instant: 17:30 Frankfurt = 16:30 London, about 11:30 New York. A large share of European cash volume trades in those auctions (search summaries put it near a fifth, and 30-40% on rebalance and month-end days; not re-read first-hand, hr-027 noted). Trackers and funds marked to the close must trade there, and anyone hedging that through US index futures does so in the minutes before. Gold showed this shape before its own London auction (rows 514 / 536). The side is not known in advance. The midday slot is EMPTY in the book. Row 377 tested a 2-hour continuation after the London close, not the five minutes into it; nothing has read this clock.

## Rule (all causal)
- P[T] = close of the bar that started at T-1 minute (row 497's `price_at`, at most 5 minutes old); ADR20 = row 497's `adr20` (earlier days only).
- step = (P[17:30] - P[17:25]) / ADR20 on ES, Frankfurt wall clock (so the US/Europe daylight-saving gap weeks move it to 10:30 or 12:30 New York).
- **PICK (described):** 2016-11-01..2020-12-31. Side = sign of the mean ES step.
- **CHECK (the 1 counted test):** ES, 2021-01-01..2025-05-16. x = side x step. PASS = mean x > 0 and one-sided stationary-bootstrap p <= 0.05.
- Money: 1 MES = $5 a point; cost $3.50 a round trip (2 ticks + $0.50 a side). At the check period's median range that is 0.0113 ADR20.

## Beside (described, no verdict)
- NQ with the same side (MNQ, $2 a round trip).
- The auction call itself (17:30 -> 17:36); the step profile from 17:15 to 18:00.
- Index-review Fridays (third Friday of March / June / September / December; 17 in the check) and month-ends (53).
- Controls 16:25 -> 16:30 and 18:25 -> 18:30 Frankfurt; by year.
- Context splits (standing rule): stress = VIX9D/VIX vs its trailing-250 median; iv level = VIX (ES) / VXN (NQ) vs its trailing-250 median; relative volume = the 15 minutes before 17:25 vs the previous 20 sessions.

## Unsigned counts (read before freezing)
- ES: pick 1,074 days, check 1,127 days; median |step| 0.030 ADR20, SD 0.057.
- The check detects 0.0042 ADR20 at 80% power (one-sided 0.05); the cost is 0.0113.

## Odds and what happens next
About 20% for a statistical PASS; under 5% that it clears the cost on an every-day basis. The rebalance-day subset is the likelier money version, and it is beside only.
- **PASS:** a forward paper log; the Leads card; held-back months only on the user's word. If only the rebalance days are big, that is a new prereg on data not yet read.
- **NOT SHOWN:** parked (null 1).

## RESULT (2026-12-14 11:37 ET, look 1453, `scratch/edge_plan/euro_close_last5/result.json`)
- **Pick (2016-11..2020-12, 1,074 days):** no step. ES +0.0006 ADR20 (t 0.37), so LONG by sign only.
- **CHECK (ES 2021-01..2025-05-16, 1,127 days): NOT SHOWN.** −0.0004 ADR20 (t −0.23, p 0.59). NQ −0.0013 (t −0.76).
- Money: ES −$0.73 gross a micro, −$4.23 net.
- Beside:
  - the auction call 17:30 -> 17:36: +0.0027 (t 1.5) on ES and NQ alike, under the cost;
  - controls: 16:25 −0.0020, 18:25 +0.0011;
  - index-review Fridays: −0.0048 (n 17);
  - by year: 2021 −0.0016, 2022 +0.0012, 2023 +0.0072, 2024 −0.0006, 2025 −0.0219.
- Context (described): stress high −0.0025 / low +0.0018; VIX high −0.0047 / low +0.0027; volume high −0.0007 / low −0.0005. No cell comes near the 0.0113 cost.
- Post hoc, noted only: ES month-ends −0.017 ADR20 (n 53, t −2.5). The S&P slipped into Europe's month-end close. One cell among many, and row 492's month-end rebalancing signal was not shown. It would need fresh data and its own plan.
- **Verdict:** parked (null 1). Europe's close leaves no mark in US index futures' last five minutes.
