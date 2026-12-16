# The day-margin cutoff: does NQ move with or against the day in 16:45-16:59 New York? (register row 495)

Frozen 2026-12-13 16:58 ET, before any signed outcome was read. Script `scripts/edge_plan/day_margin_cutoff.py` (sha256 adf13589defce55a, self-test 8 of 8; built on row 494's kit).
Family / claim `day_margin_cutoff_20261213`. One look, history only (2016-10..2025-05-16).

## 1. Where this came from
The user, 2026-12-13: edge "tends to be hidden in nondescript" places. This is the top find of Claude's search of exchange, clearing and broker documents: a clock time
at which small accounts are forced out, every session, written in brokers' own margin pages. The 16:00-17:00 hour was never tested here (register searched).

## 2. The mechanism (who is forced to trade, and when)
Read first-hand by the search agent (broker pages; quotes in its report, not re-read by Claude):
- NinjaTrader margin page: "Intraday margin rates are effective from the product open until 15 minutes prior to the session close"; its table: 15:45 Chicago for ES / MES (16:45 New York).
- StoneX day-trading margins (updated 2026-12-11): End Time 15:45 Central; a position not offset "prior to 3:45 pm CT" may be liquidated.
- Optimus Futures: "closing all day trading positions by 3:45 PM CST/4:45 PM EDT"; positions "may be liquidated".
- Tradovate liquidation policy (2022-12-09): "15 minutes prior to the session close"; "The entire position may be liquidated & closed." In June 2021 its help text said reduced day margin ran to 4:00 PM ET: its cutoff moved from 16:00 to 16:45 at an unknown date between mid-2021 and end-2022.
- Evaluation and funded accounts must also be flat before the 17:00 close (Lucid: no hold across the break).
- **What the rule does not say:** which side the forced accounts hold. Losers held to the deadline would push WITH the day's move when closed; winners held to the deadline would push AGAINST it. So the test is two-sided.
- **Outcome-free fingerprint (counts stage):** NQ volume in 16:45-16:59 against 16:30-16:44: 0.82 before the micros, 0.80 in 2019-2021, 1.01 since 2022. The last quarter hour got about a quarter busier, relative to the one before it, in the years of today's rule.

## 3. The test, frozen
- **Bars:** NQ 1-minute (`V.frame('NQ','calib')`, to 2025-05-16), one-contract sessions with the window present: 2,106 sessions.
- **Day's move:** from the 09:30 open to the close of the bar ending 16:44, as a share of ADR20. Weight w = move / the median |move| of the prior 60 sessions, held to [-2, +2].
- **Outcome:** NQ from the open of the 16:45 bar to the close of the 16:58 bar (out by 16:59, as Lucid requires), as a share of ADR20.
- **Primary (the one counted test):** mean of w x outcome, TWO-SIDED, stationary bootstrap.
- **Verdict:** two-sided p <= 0.05 with both halves on the primary's side: SHOWN ON THESE YEARS if one MNQ in the found direction (days of at least typical size, 1,053 trades) is above zero after a 4-dollar round trip; REAL BUT UNDER THE COST if not. p <= 0.20, halves agree, money above zero: LEAN. Otherwise NOT SHOWN.
- The direction is learned from the same data, so even SHOWN is not a trade until it holds on years it never saw.

## 4. Described beside it (same pass)
The same hold 15 minutes earlier (16:30 -> 16:44, signal to 16:29) and main minus earlier; the three eras (before the micros / 2019-21 / since 2022); up and down days; size thirds; weekdays; the plain 16:45-16:59 move; money at 0 / 4 / 6 dollars a round trip and in the last era.

## 5. Power and the odds, said before the look
- Spread of the weighted measure 0.053; the test finds 0.002 of ADR20 per typical day (about half a point) 4 times in 5.
- The cost is far bigger than that: 4 dollars on one MNQ = 2 points = 0.009 of ADR20 at the era's median range (217 points). The cost itself is ASSUMED (2 ticks a side in a thin quarter hour), not measured.
- So the test will see even an effect too small to trade; an effect big enough to pay would be seen almost surely.
- **Claude's odds:** some effect at p <= 0.05: about 25 in 100. Big enough to pay after cost: about 7 in 100. Nothing: about 70.
- If nothing: this is a powered null (finds 0.002, bar 0.015), the first of the two co-025 needs.

## 6. What each outcome leads to
- **SHOWN ON THESE YEARS:** measure the real 16:45-17:00 spread on MNQ from ticks; then one look at years never opened for it (2010-2016 on the user's go); only then paper.
- **REAL BUT UNDER THE COST:** parked as a fact about that quarter hour (useful for exits of our own trades held late), no trade.
- **LEAN:** parked with the era split read for whether it grew since 2022.
- **NOT SHOWN:** parked, one powered null toward retirement.

## 7. Result (post-freeze; nothing above was changed)
Look 1376, 2026-12-13 about 16:59 ET (`scratch/edge_plan/day_margin_cutoff/result.json`). Re-derived by Claude with the other bar loader (look 1377): primary +0.00146
against +0.00144; the earlier hold +0.00825 against +0.00853.

**NOT SHOWN: nothing in 16:45-16:59. A powered null (the test finds 0.002; the bar for a powered null is 0.015).**
- Primary: +0.0014 of ADR20 per typical day (t 1.24, two-sided p 0.21), halves +0.0027 / +0.0002. In the years of today's rule (2022-01..2025-05): -0.0005 (t -0.4).
- Money on one MNQ in the (in-sample) direction: +0.08 dollars a trade before cost, -3.92 after a 4-dollar round trip (1,053 trades).
- Against the odds said before: "nothing" was given about 70 in 100.

**After the fact (a described control; a lead about the quarter hour BEFORE the cutoff, not a result):**
- The same hold 15 minutes earlier (16:30 -> 16:44, with the day's move to 16:29): +0.0085 (t 5.2) on all years. Most of that is the old trading halt: until 2021-06-25 futures stopped 16:15-16:30 and the entry was the reopen (+0.0130, t 4.8, on 2016-10..2020-10). That structure is gone.
- In the years without the halt (2021-06-28..2025-05, 970 sessions): +0.0046 per typical day (t 2.35). It builds into the cutoff and stops at it: 16:30-16:34 +0.0003, 16:35-16:39 +0.0018 (t 1.9), 16:40-16:44 +0.0020 (t 2.3), 16:45-16:59 -0.0005. That shape fits accounts closing losing positions before the day-margin deadline.
- It is under the cost: one MNQ with the day on days of at least typical size, 471 trades: +1.4 points, +2.78 dollars before cost, -0.22 after 3 dollars, -1.22 after 4. Largest third of days +0.0054 (t 2.0).
- (The audit's 16:00-16:29 pieces are not reported: the signal itself is measured through 16:29, so those overlap it.)

**Next step:** parked. No trade. The 16:35-16:44 push is kept as a fact for anything held past the cash close (nothing on the roster is). A reopening would need: the real MNQ spread in that quarter hour from ticks, a frozen 16:35 -> 16:44 rule, and years it has not seen (2025-05-17 on), on the user's go. Not recommended at this size.
