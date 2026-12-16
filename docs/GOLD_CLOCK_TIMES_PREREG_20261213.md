# Gold around its written clock times: prereg (register row 497)

Frozen 2026-12-13 17:40 ET, before any signed outcome was read. Family / claim `gold_clock_times_20261213`. Script `scripts/gold_crude/gold_clock_times.py` (self-test 9/9).

## 1. Why (who is forced to trade, when)
From the dull-documents sweep (user 2026-12-13: edge "tends to be hidden in nondescript" places): gold has three written clock times at which someone must trade or mark.
- London gold auctions, 10:30 and 15:00 London time (LBMA Gold Price since 2015-03-20, the phone "fixing" at the same times before). Producers, refiners, ETFs and central banks transact at the benchmark; dealers hedge the imbalance in futures around it.
- COMEX gold settlement: the settlement price is the volume-weighted price of 13:29:00-13:30:00 New York time (CME rulebook). Funds are marked to it; "trade at settlement" orders are hedged into it.

## 2. Data
GC 1-minute stitched bars, gold DISCOVERY years only: 2011-03-01..2018-12-31 (ADR20 warm-up from 2010-12). The CONFIRM years 2019-01..2025-05-16 are NOT read here. Clock times are taken in their own time zone (London / New York), so daylight-saving gap weeks are handled. A price = last trade before the instant, at most 5 minutes old; days without one are dropped. Moves in ADR20 (mean of the 20 prior sessions' ranges).

## 3. Counted descriptions (9 = 3 clocks x 3)
For each clock T: (a) mean move T-30..T, (b) mean move T..T+30, (c) the "against" trade: at T take the side opposite to the T-15..T move, out at T+15. Two control clocks with no written event (12:30 London, 11:45 New York) get the same three numbers. Also shown, not counted: 5-minute profile T-60..T+60, both halves (2011-14, 2015-18), the against trade on the larger half of prior moves.

## 4. Unsigned counts and power (read before freezing)
About 2,020 days per clock (1,962 for settlement). Median ADR20 17.2 points. Median 15-minute move after the clock: 0.031 ADR (10:30 London), 0.062 (15:00 London), 0.032 (13:30 New York), controls 0.036-0.038. Smallest average effect the sample finds 80% of the time: 0.004-0.008 ADR. Cost of one micro gold (MGC) round trip, 2 ticks + fees = 3.60 USD = 0.021 ADR. So the sample can see effects far smaller than the cost: a tradable result needs a 15-minute edge of a third to two thirds of the typical move. Stated odds before the look: about 1 in 10 for a tradable rule, about 1 in 3 for a real but sub-cost pattern.

## 5. What happens next
- Any description with |t| >= 3 in the whole period AND the same sign in both halves AND clearly bigger than both controls: freeze ONE rule from it and spend ONE look on 2019-01..2025-05-16 (one-sided, after 3.60 USD cost).
- Nothing like that: NOT SHOWN on discovery; park with the profile on file (the confirm years stay unspent).
- Retire rule (co-025): none on this look alone.

## 6. Result (2026-12-13 17:36 ET, look 1380, discovery years only; not re-derived by a second method)
Real patterns at all three clocks, every one smaller than the 3.60 USD cost of a market-order round trip in one micro gold. NOT TRADABLE WITH MARKET ORDERS; parked; the confirm years stay unspent.
- **10:30 London auction:** gold slips in the 30 minutes before, -0.0081 ADR20 (t -4.8; 2011-14 -0.0116, 2015-18 -0.0048), almost all in the last 10 minutes (5-minute steps t -4.5 and t -6.3), then a partial bounce 5 to 15 minutes after (t +2.9, +2.7). Size: the last 5 minutes are about 0.005 ADR20 = 0.08 point, under one tick (0.10).
- **15:00 London auction:** the same shape: -0.0100 before (t -2.8; both halves), last 5 minutes t -4.3, +0.0082 in the 30 minutes after (t +2.4; mostly 2011-14).
- **13:30 New York settlement:** no drift either way; the 15 minutes after undo part of the 15 minutes before: against trade +0.0074 ADR20 (t +5.0; halves +0.0054 / +0.0094), 55% wins, +0.11 point = +1.14 USD before cost, **-2.46 USD after**. The 12:30 London control shows a weaker version (+0.0040, t +2.6), so part of it is gold's ordinary 15-minute give-back.
- Controls: no drift at either control clock.
- Reading: the same picture as the euro at 08:00 New York (row 493 addendum): a benchmark clock pushes price about one tick and it comes back. That is income for a resting order, not for an order that pays the spread. Section 5's bar (|t| >= 3, both halves, beyond controls) is met by the 10:30 slip, but a rule that loses after cost on discovery does not earn the one confirm look; deviation from section 5 recorded here.
- Next step tree: (a) if a resting-order (limit) entry is ever built for gold, test "rest a buy one tick under the market in the last 2 minutes before 10:30 / 15:00 London" on gold TICKS with a queue-honest fill model, discovery first; (b) the live gold rule can use it for free: when it must buy near these clocks, waiting for the auction minute costs nothing; (c) otherwise leave parked.
- **Size split (look 1381, 12 cells, discovery only):** after a push into settlement of 0.06 ADR20 or more (738 days) the give-back wins 60-61% over 15 minutes (t about +3), but still nets -$0.97 to -$1.70 a trade after cost on 1 MGC; no size band and no hold (15 / 30 / 60 min) clears cost in either half. Nothing to freeze; confirm years stay unspent.
