# Crude oil's last five minutes before the NYMEX settlement window (register row 537)

Frozen 2026-12-14 11:34 ET, before any outcome was read. Script `scripts/gold_crude/crude_settle_last5.py` (sha 218815e733996923, selftest 9/9), family / claim `crude_settle_last5_20261214`, ONE EXPLORE look, 1 counted test.

## Why
Gold slips in the five minutes before its 10:30 London auction, and that held up on the held-back months (row 536, t 8). Crude has its own benchmark clock: the front month settles to the volume-weighted price of trades 14:28:00-14:30:00 New York (CME settlement procedures; first-hand wording not re-read, hr-027 noted). Settlement-referenced business (trade-at-settlement orders, swaps, fund marks) must trade or hedge into that window, so a dealer who knows the flow can lean ahead of it. The side is not known in advance. Stage C (2026-12-08) described this clock on 2011-18 only in 5-to-30 and 30-to-30 cuts, never the last five minutes before the window, and never on 2019 onward. Crude micros (MCL) are on the prop list. The 14:23 slot is empty in the book.

## Rule (all causal)
- P[T] = close of the CL bar that started at T-1 minute (row 497's `price_at`, at most 5 minutes old); ADR20 from earlier days only (row 497's `adr20` on CL).
- step = (P[14:28] - P[14:23]) / ADR20, New York wall clock; a missing price drops the day.
- **PICK (described, not counted):** 2011-03-01..2018-12-31 (the years stage C already read for this clock). Side = sign of the mean step.
- **CHECK (the 1 counted test):** 2019-01-01..2025-05-16, never read at this clock. x = side x step. PASS = mean x > 0 and one-sided stationary-bootstrap p <= 0.05.
- Money: 1 MCL = $100 a point, cost $3.00 a round trip (`stage_ab.spec('CL')`: 2 ticks + $0.50 a side). Cost in ADR20 terms at the check period's median range: 0.0143.

## Beside (described, no verdict)
- The 5-minute step profile from 14:13 to 14:58 (pick and check).
- Into the window end (14:23 -> 14:30); after the window (14:30 -> 14:43).
- The same side at control clocks 13:23 -> 13:28 and 11:23 -> 11:28.
- $ per MCL gross and net; by year.
- Context splits (standing rule): stress = VIX9D/VIX vs its trailing-250 median; iv level = VIX vs its trailing-250 median; relative volume = the 15 minutes before 14:23 vs the previous 20 sessions.

## Unsigned counts (read before freezing)
- Pick 1,962 days, check 1,595 days; median |step| 0.039 ADR20 in the check, SD 0.067.
- The check detects 0.0042 ADR20 at 80% power (one-sided 0.05); the cost is 0.0143. Gold's confirmed step was 0.012.

## Odds and what happens next
About 25% for a statistical PASS; under 5% that it also clears the $3 cost.
- **PASS and clears cost:** forward paper log the same session; Leads card; held-back months (2025-05-17 on) only on the user's word.
- **PASS under cost:** noted like row 497; would pay only a resting order.
- **NOT SHOWN:** parked (null 1).

## RESULT (2026-12-14 11:35 ET, look 1452, `scratch/gold_crude/crude_settle_last5/result.json`)
- **Pick (2011-03..2018-12, 1,962 days):** LONG. Price rises into the window, +0.0067 ADR20 (t 3.8), then gives some back after 14:30 (14:30 -> 14:33 −0.0060).
- **CHECK (2019-01..2025-05-16, 1,595 days): NOT SHOWN.** +0.0014 ADR20 (t 0.83, bootstrap p 0.21, CI −0.0013 to +0.0041), 49% winners.
- By year: 2019 +0.0071, 2020 +0.0091, 2021 +0.0038, 2022 +0.0007, 2023 −0.0092, 2024 −0.0003, 2025 −0.0066. Whatever it was, it is gone.
- Money: gross +$0.14 per MCL, net −$2.86 after the $3 cost.
- Beside: into 14:30 +0.0022 (t 1.1); after the window +0.0018 (t 1.1); controls 13:23 +0.0003, 11:23 +0.0007.
- Context (described): stress low +0.0044 (n 801) vs high −0.0016 (n 794); VIX high +0.0012 vs low +0.0015; volume low +0.0031 vs high −0.0005. No cell would clear the cost.
- **Verdict:** parked (null 1). Gold's pre-auction slip is gold's own (as with row 482, the gold monthly rule).
