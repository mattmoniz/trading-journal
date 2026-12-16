# Gold's drift by time of day: prereg (register row 499)

Frozen 2026-12-13 17:47 ET, before any signed outcome was read. Family / claim `gold_session_blocks_20261213`. Script `scripts/gold_crude/gold_session_blocks.py` (self-test 5/5).

## 1. Why (who trades, when)
A long-documented pattern: gold tends to rise while Asia is open (physical buyers in China and India price and buy in their own hours; the Shanghai exchange opens in the New York evening) and to fall between the two London auctions (producers and Western funds sell in theirs). It would be a DAILY trade and legal in the prop account (open after 18:00, flat before 16:59 New York). The first gold study (row 392) measured bin-to-bin carry and ranges, never the signed drift of each block.

## 2. Data and blocks
GC 1-minute bars, gold DISCOVERY years only (2011-03-01..2018-12-31; gold fell over these years, about 1,430 to 1,280). The 2019-2025 years are NOT read: the gold study's own frozen plan allows no further look there. Blocks, New York time unless said: A 18:02 to 03:00 (Asia), B 03:00 to 08:20 (Europe), C 08:20 to 13:30 (pit), D 13:30 to 16:55, E 10:30 London to 15:00 London (auction to auction). Price = last trade before the instant, at most 5 minutes old. Moves in ADR20.

## 3. Counted
The mean signed move of each block: 5 two-sided tests, Holm 0.10. Shown beside: both halves, by weekday, by year, dollars on one micro gold before and after the 3.60 USD round trip.

## 4. Unsigned counts and power
1,959 to 2,022 days a block. The test finds a mean of 0.014 to 0.030 ADR20 (two-sided, 80%); the cost is 0.021 ADR20 at these years' prices. So a find here is about cost-sized at 2011-18 prices; cost is fixed in ticks, so at a higher gold price and range the same percentage drift is worth more against it (to be sized from the forward store only if something is found). Stated odds: a block with Holm p <= 0.10 and both halves agreeing about 1 in 4.

## 5. Next steps
- A block passes (Holm <= 0.10, same sign both halves): it cannot be confirmed on 2019-2025 (barred). Routes: a forward paper log from the gold forward bar store (about 20 trades a month, so 40 to 60 trades in 2 to 3 months), and, on the user's go only, one look at the held-back months 2025-05-17 onward.
- Nothing passes: NOT SHOWN on discovery, parked (one null).

## 6. Result (2026-12-13 17:48 ET, look 1384, discovery years only; not re-derived)
**NOT SHOWN.** No block passes (Holm 0.10) and none agrees across the halves at a tradable size.
- Asia 18:02-03:00: +0.0058 ADR20 (t +0.9), +1.48 USD a day long before costs, -2.12 after. Halves +0.002 / +0.010.
- Europe 03:00-08:20: -0.0128 (t -2.0, p 0.050, Holm 0.25): all of it 2011-14 (-0.028; 2013's fall), +0.002 in 2015-18.
- Pit -0.0060 (t -0.6); after the pit +0.0014 (t +0.3); auction to auction -0.0085 (t -1.0).
- Seen beside, 1 of 25 weekday cells, not a find: after the pit on Fridays +0.051 (halves +0.058 / +0.045).
- Reading: in a falling gold market the Asian-hours lift was about a dollar and a half a day on one micro, under the cost. Parked (one null; MDE 0.018 > 0.015, so not a retirement). The pattern may be larger at today's price and range; that can only be read from the forward store or, on the user's go, the held-back months.
