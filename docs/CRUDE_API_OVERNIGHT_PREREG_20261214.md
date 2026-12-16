# Crude oil after the Tuesday 16:30 industry inventory report, held overnight to the government report (register row 542)

FROZEN 2026-12-14 13:15 ET, before any count or outcome. Family / claim `crude_api_overnight_20261214`. Script `scripts/gold_crude/crude_api_overnight.py`.

## Why (who trades, and when)
- The American Petroleum Institute publishes its weekly inventory survey on Tuesdays at 16:30 New York. The government's weekly petroleum report (EIA) follows on Wednesday at 10:30 and measures much of the same storage.
- At 16:30 crude has settled (14:30), most desks are gone, and Globex halts at 17:00. The first reaction happens in a thin 30-minute market.
- Mechanism tested: the thin first reaction is incomplete. The full market (Asia, London, then New York) finishes it overnight, before the government number lands.
- The other sign is also possible: a thin market overshoots and gives back. The side is therefore picked on 2011-18, and only 2019-2025-05 is counted.
- This is the overnight slot (empty in the challenge tracker). The move is many times the cost: 16 hours of crude is about half a day's range, against $3 a round trip on one micro.
- Prop fit: the trade opens at the 18:00 reopen and closes at 10:25 the next day, inside one Lucid trading day.

## Data and clocks
- CL stitched 1-minute bars (`clock_step.load('CL', ...)`). P[T] = close of the bar that STARTED at T-1 minute, at most 5 minutes old (`gold_clock_times.price_at`). ADR20 = `gold_clock_times.adr20` (earlier days only).
- Event day = a Tuesday whose week has Monday, Tuesday, Wednesday and Thursday all as XNYS sessions. This drops holiday weeks, when the reports move.
  - The release clock (16:30) is taken from the API's public schedule. It is checked outcome-blind at the counts stage: median CL volume 16:30-16:34 on event Tuesdays over the same window on Mondays, by year. A ratio under 1.5 in any year is reported, and those years are dropped before the look.
- Reaction r = P[17:00] - P[16:30] on the event Tuesday. Side s = sign(r). Days with r = 0 are dropped and counted.
- Entry P[18:05] Tuesday, after the reopen spread settles. Exit P[10:25] Wednesday, before the government report.
- Outcome y = s × (P[Wed 10:25] - P[Tue 18:05]) / ADR20.

## Test (one look, one counted test)
- PICK, 2011-03-01..2018-12-31 (described): direction D = +1 (go with the reaction) if mean y > 0, else -1 (go against it).
- CHECK, 2019-01-01..2025-05-16 (counted): mean of D × y > 0, one-sided stationary-bootstrap p <= 0.05 (`validate.stationary_boot_p`). Verdict PASS or NOT SHOWN. Held-back months (2025-05-17 on) are not read.
- Beside, counted 0:
  - Placebo, same clocks on Mondays (no report): Monday's 16:30-17:00 move, entry Monday 18:05, exit Tuesday 10:25, signed the same way. Also the event-minus-placebo difference.
  - The reaction's size thirds (cutoffs from the pick years only).
  - By year.
  - Exits at Wednesday 03:00 and 09:30.
  - Through the government report to 10:45.
  - Dollars per micro after the $3.00 cost (`stage_ab.spec('CL')`).
  - The three context splits: stress = VIX9D/VIX; iv = VIX; relative volume = the 15 minutes before 16:30. Described, no verdict.

## Power and odds (stated before the look)
- The counts stage prints the check-period standard deviation of y and the smallest effect findable at 80% power. Break-even is cost / (100 × ADR20 points).

## Next steps
- PASS: a forward paper log from the next Tuesday. Then the held-back look, on the user's go. Sim1 only on the user's word.
- NOT SHOWN: park (null 1). The next step is the government report itself (Wednesday 10:30 reaction held to the close), if the pick shows a raw move.
- The retire rule is the house one (co-025).

## RESULT 2026-12-14 13:17 ET (look 1458): PASS
- Counts first:
  - The volume check confirms the 16:30 clock in every year (Tuesday 16:30-16:34 volume is 3-23 times Monday's), so no years were dropped.
  - Smallest effect findable: 0.070 ADR20 (check). Cost 0.014.
- Pick 2011-18: WITH the reaction, +0.032 ADR20 (t 1.5, n 343).
- Check 2019-01..2025-05-16 (counted): **+0.054 ADR20, n 276, HAC t 2.0, one-sided p 0.023, 55% winners.** Re-derived by a separate script straight from raw bars: n 276, mean 0.05403.
- Beside:
  - Monday placebo −0.023 (t −0.7); event minus placebo +0.077 (Welch t 1.85).
  - Reaction thirds: +0.056 / +0.031 / +0.088.
  - Exits: Wednesday 03:00 +0.017, 09:30 +0.061; through the report to 10:45 +0.056.
  - By year: 2019 +0.154, 2020 +0.011, 2021 +0.042, 2022 +0.061, 2023 +0.028, 2024 +0.055, 2025 (16 trades) −0.010.
  - Money per micro, 2019-25: +$10.38 gross, +$7.38 net (t 1.18). At today's ADR20 (3.27 points): about +$14.60 net at the check size, +$7.50 at the pick size. One trade swings about $150.
  - Context, described: stress high +0.086 vs low +0.008; VIX high +0.068 vs low +0.040; relative volume before 16:30 high +0.019 vs low +0.073.
  - 1 of 738 hold windows crosses a contract change.
- Next, per this plan:
  - Forward paper log from Tuesday 2026-12-15, plus the leads card.
  - The held-back look (2025-05-17..2026-12-11, about 75 trades; about 26% power at this size) and any Sim1 seat go to the user.

## Held-back look: plan FROZEN 2026-12-14 13:22 ET (the user, 13:21: "Yes look"), before any held-back bar is read
- Window: 2025-05-17..2026-12-11. The CL store ends 2026-12-08, so the last complete event is Tuesday 2026-12-02. The sealed year (2025-05-17..2026-06-14) is logged as a SEALED look (tests 1); the months after (2026-06-15 on) as an EXPLORE look (tests 0), read together as one result.
- Rule unchanged from row 542: WITH the 16:30-17:00 reaction (fixed, not re-picked), 1 MCL 18:05 -> Wed 10:25, same event-day rule and prices (`crude_api_overnight.table / outcome`, imported).
- Counted (1 test): mean x > 0, one-sided stationary-bootstrap p <= 0.05.
- Verdict labels (as row 536):
  - HELD UP ON ITS OWN: p <= 0.05 and mean > 0;
  - CLEARLY NEGATIVE: the 90% CI is all below 0;
  - WEAKER THAN ITS HISTORY: the CI's top is below 0.054;
  - otherwise NOT TOLD APART.
- Power: about 75 trades. At the measured +0.054 (sd 0.47) the chance of HELD UP is about 26%; most likely the result is NOT TOLD APART even if the edge is real.
- Before the spend (cv-111): a separate `check` stage runs the same code path on 2019-01-01..2025-05-16 and must reproduce row 542's n 276 and mean 0.05403. The spend refuses without a passing check of the same code hash.
- Beside, counted 0:
  - sealed year vs months after;
  - Monday placebo;
  - exits at 03:00, 09:30 and 10:45;
  - dollars per MCL after $3.00;
  - by quarter;
  - the three context splits.
- After:
  - HELD UP: a Sim1 seat design goes to the user (orders only on their word).
  - NOT TOLD APART: the paper log decides.
  - CLEARLY NEGATIVE or WEAKER: the paper log continues, and no seat is offered until it reads.

## HELD-BACK RESULT 2026-12-14 13:23 ET (sealed look 1460 + post-sealed 1461): NOT TOLD APART, the same sign a third time
- Check stage first: the same code reproduced look 1458 exactly (n 276, mean 0.054026).
- Counted: **+0.060 ADR20, n 69, t 1.09, p 0.13, 61% winners, 90% CI −0.035..+0.150.** Power was 26%. The estimate sits above its history (+0.054).
- Sealed year +0.040 (n 46); months after +0.100 (n 23). Every quarter is positive except 2025Q2 (n 4).
- Monday placebo −0.117 (t −2.1).
- Exits: Wednesday 03:00 +0.079 (t 2.1), 09:30 +0.057, 10:45 +0.059.
- Money: +$22.78 gross, +$19.78 net per MCL (t 0.65).
- Context, described: high-stress days carry more again (+0.097 vs +0.022; 2019-25 had +0.086 vs +0.008).
- Three periods that share no day agree in sign: 2011-18 +0.032, 2019-25 +0.054, held-back +0.060.
- Per plan: the paper log decides. A Sim1 seat is offered to the user, and orders go only on their word.
