# Does the break trade earn more after a down week? Plan written before any result (register row 345)

Written 2026-12-06, after 09:25 ET. Family `break_after_down_week_20261206`. Script `scripts/edge_plan/break_after_down_week.py`.
User, 2026-12-06, after "the test I would run next is whether the break trade earns more after a down week": "So what you think is best".

## 1. Question

Row 342: after a down week NQ's days are more one-way (10 of 10 years) and bigger. Row 344: the size forecast already knows "bigger";
nothing uses "more one-way". The break trade (row 325: go with the first cash-hours break of the overnight range or of the first hour,
small stop, let it run) is paid by one-way days: 16% of its trades reach the target and carry the result. Does it earn more a trade
after a down week?

## 2. Data

- The signal bench's own trade table (`scratch/edge_plan/signal_bench_b1/pooled.parquet`): row 325's break trades, NQ + ES + RTY,
  2016-10-07..2025-05-16, 11,592 trades, result as the bench counts it (share of ADR20 after 1 point of cost at today's range; today's
  dollars = one MNQ at ADR20 910.4). Nothing after 2025-05-16, nothing of 2010-2016.
- Flag (rows 342 / 344, unchanged): NQ's prior calendar week (4 or more sessions) closed lower. The same flag is used for ES and RTY.
- This is input number 80 tried on this trade's history (the picker's 31 and the bench's 79 came first, none passed). The bar is set
  for that.

## 3. Test (ledger tests = 1)

- Outcome with side, market and side-by-market taken out (the bench's own controls, so the long bias and market levels cannot pass
  as news). Raw dollars are reported beside it.
- PRIMARY, one-sided: trades after a down week earn more than trades after an up week, all three markets pooled, whole weeks
  resampled (the bench's difference test with the week as the block).
- PASS: p < 0.01, the difference above zero in both periods (to 2022, 2023-2025), and the slid-calendar placebo (the flag of the week
  4 weeks earlier) under half the real difference. LEAN: p < 0.05 and above zero in both periods. Otherwise NOT SHOWN.
- Reported, not gating: NQ alone (what Sim1 trades); trades the plain rule takes; long and short breaks; overnight-range and
  first-hour breaks; by year; the prior week's change in thirds; the flag rebuilt by a second path; the one-way score of the trade
  days by flag.

## 4. Power and odds, said before the read

From the bench's saved power figures (whole days resampled, 7,730 trades, half and half: standard error $15.7), scaled to 11,592
trades split about 42 / 58: a standard error near $13 a trade. PASS needs a difference of about $30 a trade; the trade's average was
+$20 on 2010-2016. If a day that is a quarter bigger adds a quarter to a half to the trade, the true difference is $10 to $20, which
this data sees only as a lean. My odds: PASS about 1 in 8, LEAN about 1 in 4, NOT SHOWN about 5 in 8.

## 5. What each outcome means

- PASS: the break trade's one forward read gets a split by this flag written in before the read (reported, not gating). A size rule
  is worth proposing only if more than one contract is traded; at one MNQ nothing changes. No Sim1 change either way.
- LEAN: recorded with its size; the forward read's split is reported the same way.
- NOT SHOWN: the shape fact of row 342 does not reach the trade's result at a size this history can see. Parked (co-025).

## 6. Amendment log

- 2026-12-06, after 09:25 ET, counts-only step (no result read): 11,592 trades, all carry the flag; 186 down weeks and 264 up weeks;
  trades after a down / up week: NQ 1,692 / 2,371, ES 1,685 / 2,341, RTY 1,486 / 2,017. Nothing changes.
- 2026-12-06, after the look: the register row and the family entry in `scripts/quant/domain_groups.json` were written after the look,
  because the script step that adds them stopped on an error I did not see before running. The plan and the claim were committed
  before the look (3f8fbf04). Nothing in the test changed.

## 7. Result (look 988, 2026-12-06 about 09:28 ET; `scratch/edge_plan/break_after_down_week/result.json`, `audit.json`)

By the frozen rule: a LEAN, not a pass.

| Break trades, today's dollars a trade | After a down week | After an up week | Difference (side and market taken out) |
|---|---|---|---|
| All three markets (4,863 / 6,729 trades; 186 / 264 weeks) | +$27.66 | +$4.55 | +$23.17 (90% band +3.7 to +42.7), p 0.027 |
| To 2022 | +$30.30 | +$11.83 | +$18.56, p 0.107 |
| 2023-2025 | +$21.08 | -$13.53 | +$34.60, p 0.054 |
| NQ alone (what Sim1 trades) | +$40.12 | +$14.26 | +$25.71, p 0.042 |
| ES | +$30.47 | +$0.67 | +$29.79, p 0.033 |
| RTY | +$10.29 | -$2.36 | +$12.65, p 0.235 |
| Trades the plain rule takes | +$42.78 | +$12.48 | +$30.54, p 0.017 |

- The bar for a pass was p < 0.01 because this is input 80 on this trade's history; p is 0.027. Above zero in both periods: a lean.
- Slid calendar (the flag of 4 weeks earlier): -$8.5 (p 0.78). The flag rebuilt by a second path: +$25.9 (p 0.014).
- The prior week's change in thirds, down most to up most: +$26.9, +$11.2, +$4.1 a trade.
- Long breaks +$22.8 (p 0.07), short breaks +$23.6 (p 0.15); overnight-range breaks +$28.7 (p 0.04), first-hour breaks +$17.7 (p 0.12).
- Not a few weeks: without the best 5 / 10 / 20 weeks of each group the difference is +$22.6 / +$20.9 / +$17.4 (p 0.024 / 0.027 /
  0.047); with results capped at the 1st and 99th percentile +$22.7 (p 0.025).
- By week, all three markets: +$723 a week after a down week (median +$250, 57% of weeks up) against +$116 (median -$161, 48% up).
- NQ on one MNQ: 197 trades and +$7,889 a year after down weeks; 276 trades and +$3,929 a year after up weeks. Worst trade -$1,125
  and -$909. By side: longs +$45.8 against +$24.6; shorts +$33.1 against +$2.0 (2023-2025: shorts +$25.9 against -$17.3 on 220 / 305).
- The mechanism is there: the trade days' one-way score is 0.513 after a down week and 0.463 after an up week.
- Against it: by calendar year the down-week trades are ahead in 6 of 10 years (2016, 2019, 2022, 2023, 2024, 2025) and behind in
  2017, 2018, 2020 and 2021; before 2023 the difference alone has p 0.11.

What it is and is not: the tilt was named before the read from a separate fact, it shows in three markets, on both sides, in both
periods, steps across the thirds, and does not come from a few weeks. It is also one of 80 inputs tried, where about two would reach
p 0.03 by luck. My odds that it is real: about even.

Next (section 5, LEAN): no Sim1 change. The break trade's one forward read reports the split by this flag, and long / short inside
it (noted on row 328 before any forward result is read). The short side after an up week is an after-the-fact cut and is only
described here. If the split shows at the forward read, the proposals are size after a down week (needs more than one contract) and
a skip of short breaks after an up week, both judged then.

Correction, 2026-12-06 10:59 ET (the user asked when the forward read comes): the break trade's one forward read is at 60 paper trades
or on 2027-01-18, whichever comes first; the paper log starts 2026-12-07 and at about 1.9 NQ trades a session it will hold about 50
trades by that date (about 20 after down weeks, 30 after up weeks, from about 6 weeks). From this test's own NQ figures (difference
+$25.71 with a standard error near $15 on 1,692 / 2,371 trades) the noise on a difference at 20 / 30 trades is about $130 a trade.
So the forward split CANNOT settle this lean either way: it is described at the read and nothing is concluded from it. A forward
answer on NQ alone as sharp as this history test would need over ten years of trades. The row is parked, not dropped (co-025); the
only look that could add real evidence is older history (2010-2016 was never read for this flag; the user's explicit go).
