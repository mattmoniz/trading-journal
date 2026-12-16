# Gold's last five minutes before the London morning auction: the one held-back look (register row 536)

Frozen 2026-12-14 10:58 ET, before any held-back gold bar was read for this lead's result. The user's go, 2026-12-14: "Go ahead on the heldback looks" (decision `gold_auction_last5_held_back_go_20261214`). Script `scripts/gold_crude/gold_auction_held_back.py` (sha 222df6a77b6a17df), family / claim `gold_auction_last5_held_back_20261214`. This carries out section 5 of `docs/GOLD_AUCTION_LAST5_FORWARD_PREREG_20261214.md`, unchanged.

## Trade and value
- Row 514's trade: short 1 MGC at 10:25 London, buy back at 10:30 London.
- x = (price 10:25 − price 10:30) / ADR20; positive = gold slipped.
- Prices and ADR20 come from the forward logger's own `build_rows` (row 497's `table` / `adr20`).

## Window
- Trade dates 2025-05-17..2026-12-11, end pinned. The study's gold store ends 2026-12-08, so the last days are absent. Bars from 2025-03-01 serve ADR20 only.
- The sealed year (2025-05-17..2026-06-14) is spent once (`spendSealedLook`). The months after are a second look, read together as one result.

## Counted (1 test)
Mean x above zero, one-sided stationary-bootstrap p (`validate.stationary_boot_p`).
- **HELD UP ON ITS OWN:** p <= 0.05 and mean > 0.
- Otherwise, in this order:
  - **CLEARLY NEGATIVE:** the 90% block CI is wholly below 0.
  - **WEAKER THAN ITS HISTORY:** the 90% CI is wholly below row 513's +0.00443 (read from its saved result).
  - Else **NOT TOLD APART**.

## Beside (no verdict)
- Dollars on 1 MGC:
  - gross;
  - net of the house cost $3.60;
  - net of the measured cost (b): the day's median spread in ticks from the front contract's tick file x $1, + $1 slippage, + $1.60 fees.
- The 10-minute version.
- The sealed year vs the months after; by quarter.
- Context (described): stress (VIX9D/VIX), VIX level, relative volume of the 15 minutes before 10:25 London.

## Check stage (cv-111), run before the spend
Look 1447, the code path on row 513's years 2019-01..2025-05-16:
- **Equality:** 1,645 days, mean x +0.00443, equal to row 513's saved step.
- **Power on the held-back window:** about 402 days, standard error 0.00165 ADR20. Chance of HELD UP if the step is as measured / half / none: **85% / 38% / 5%**.

## What each outcome leads to (section 6 of the forward plan, unchanged)
- **HELD UP and positive after the measured cost:** a design note for a Sim1 gold seat (1 MGC, time exit 10:30 London, hard stop), then critique, review, and the user's word before any order.
- **HELD UP but under the cost:** parked as "real, still under the cost"; the paper log runs to its read.
- **Otherwise:** parked; the paper log runs to its read. Two pre-registered nulls retire it (co-025).

## Amendment before the spend (2026-12-14 11:03 ET; nothing held-back read)
After the review-only pass (gold: safe to spend, one nit), the whole spend computation (spreads, context, result) now sits in one `evaluate()` that the `check` stage also runs on one old year (2024-06..2025-05: 247 days, measured cost on all 247). The look file is written right after the sealed look. The rule, the test and the verdicts are unchanged. Check rerun, passed. New script sha b779553eb8459eff.

## RESULT (2026-12-14 11:06 ET; sealed look 1450, post-sealed 1451; `scratch/gold_crude/auction_held_back/result.json`)
**HELD UP ON ITS OWN.**
- **Counted:** mean x +0.0119 ADR20 (n 403, stationary-bootstrap p 0.0005, HAC t 8.1, CI 0.0097 to 0.0140), 67% winners.
- **Size against history:** nearly 3x row 513's +0.0044. In points about ten times as large (1.16 points a day), because gold's range rose from a median of 26 to 93 points.
- **Both parts and every quarter positive:**
  - sealed year +0.0118 (n 276), months after +0.0120 (n 127);
  - by quarter: 2025Q2 +0.0035, Q3 +0.0145, Q4 +0.0102, 2026Q1 +0.0111, Q2 +0.0156, Q3 +0.0153, Q4 (to 12-08) +0.0072.
- **The 10-minute version:** +0.0158 (t 8.8).
- **Dollars per MGC:**
  - gross +$11.57;
  - net of the house $3.60: +$7.97 (t 5.0);
  - net of the measured cost (median spread 2 ticks, 401 days): +$6.27.
- **Second method (Claude, the raw GC tick files, audit only):** prices equal to the bars on 99% of days; tick mean 1.155 points. Executable (sell the bid at 10:25, buy the ask at 10:30, full GC spread) +0.846 points = +$8.46 per MGC before fees, 65% winners, t 6.4.
- **Context (described; all cells positive):** stress high +$6.39 / low +$9.09; VIX high +$10.17 / low +$6.07; volume before the window high +$5.87 / low +$10.57.
- **Size (described; executable points, fees, plus 1 tick for the micro's thinner book; resampled 2025-26 days, so it assumes the edge and the book hold):**
  - per MGC: +$5.86 a day, SD $26, worst day −$75;
  - alone against the 50K rules over 63 sessions: 5 MGC pass 16% / bust 0%; 10 MGC 70% / 8%; 20 MGC 72% / 28%.
- **What follows (section 6 of the forward plan):** a design note for a Sim1 gold seat (MGC, short 10:25 London, out 10:30 London, hard stop), then critique and review. **The user's word comes before any order.** The paper log keeps running.
- **Caveats:**
  - The effect grew with gold's 2025-26 range and may shrink with it.
  - MGC's own book at 05:25 New York has not been measured.
  - 2026Q4 is the weakest quarter so far.
