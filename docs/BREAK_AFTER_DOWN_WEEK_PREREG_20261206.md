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
