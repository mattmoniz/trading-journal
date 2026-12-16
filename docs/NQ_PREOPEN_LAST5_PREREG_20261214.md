# NQ in the five minutes before the 09:30 opening auction, with or against the overnight move (register row 554)

Frozen 2026-12-14 15:01 ET, before any outcome is read. Family / claim `nq_preopen_last5_20261214`. Script `scripts/edge_plan/nq_preopen_last5.py`.

## Mechanism
- The one daily winner so far is gold's last five minutes before the London auction (rows 514 / 536). Price moves into a fixed auction as dealers trade ahead of the orders they will meet in it.
- The US equivalent is the 09:30 opening auction of the NYSE and Nasdaq. Market-on-open orders are published as imbalances from 09:00 (NYSE) and 09:28 (Nasdaq), and they lean with the overnight news. Dealers and arbitrageurs hedge the cross in the futures before 09:30.
- Tested: NQ from 09:25 to 09:30 goes with (or against) the overnight move, more than chance.
- Not tested before: rows 307 (the strong-open recipe at 08:30) and 64 (session hand-offs) are other clocks.

## Measure (one counted test)
- g = sign(P[09:25] - P[16:00 of the previous session]); the overnight move. P[T] = close of the bar that started at T-1 (`gold_clock_times.price_at`).
- y = g x (P[09:30] - P[09:25]) / ADR20 on NQ (ADR20 = `gold_clock_times.adr20`, earlier days only). Days with g = 0 dropped. Sessions only (XNYS), with the previous session from the same calendar.
- PICK 2016-09-12..2020-12-31, described: D = +1 (with the overnight move) if mean y > 0, else -1.
- CHECK 2021-01-01..2025-05-16, counted: mean D x y > 0, one-sided p <= 0.05 (`clock_step.stat`, HAC).
- Trade: 1 MNQ at 09:25, out at 09:29:59 (before the app's 09:30-09:35 dead zone).

## Beside (described, never counted)
- Unconditional: P[09:30] - P[09:25] with no side (is there a plain drift?).
- Placebo clock: the same rule 09:15 -> 09:20.
- ES the same way.
- Gap-size halves.
- Dollars per MNQ net of $2.00.
- By year. Context splits: stress, iv (VXN), relative volume.

## Verdict, next steps
- PASS: Leads card + paper log; the held-back look and a Sim1 seat on the user's word.
- NOT SHOWN: parked.

## Counts (unsigned, before the look)
- Pick 1,052 mornings; check 1,091.
- sd 0.043 ADR20. Counted MDE 0.0033 (strong). The check-period cost is 0.0036 ADR20, so a pass at the MDE would still be about break-even.

## RESULT 2026-12-14 15:01 ET (look 1475): NOT SHOWN, a faded effect
- Pick (2016-20): AGAINST the overnight move, +0.0066 (t 4.85).
- Check (2021-25): +0.0015 (t 1.04, p 0.14). That is +$0.55 gross / -$1.45 net a micro.
- Beside: a plain dip into the open -0.0028 (t -1.9); the 09:15 placebo +0.0016; ES +0.0005; the small-gap half +0.0036.
- Real once, now under the cost. Parked. The plain dip into the open is described only. With a resting limit order instead of a market order it might clear the cost; that would be a new prereg, on the held-back months only, on the user's word.
