# NQ after the 13:00 Treasury auction result: go with the first 15-minute reaction into the afternoon (register row 544)

FROZEN 2026-12-14 14:01 ET, before any count or outcome. Family / claim `nq_auction_reaction_20261214`. Script `scripts/edge_plan/nq_auction_reaction.py`.

## Why
- Row 542 passed: scheduled information lands in a thin market and gets an incomplete first reaction. The midday slot is still empty.
- The 10-, 20- and 30-year Treasury auctions close at 13:00 New York. A weak or strong result moves yields at once.
- NQ is in its quietest stretch of the day (lunch to early afternoon). The question: does NQ's first 15-minute reaction to the result get finished by the afternoon flows?
- Row 404 idea 4 compared only NQ's raw 13:00-13:59 move on auction days with other days (NOT SHOWN). Row 528 traded ZN itself. Neither used the direction of the reaction.

## Data and clocks
- NQ stitched 1-minute bars (`clock_step.load('NQ')`). P[T] = close of the bar that STARTED at T-1 minute (`gold_clock_times.price_at`, at most 5 minutes old). ADR20 = `gold_clock_times.adr20` (earlier days only).
- Auction days = `zn_auction_concession.auction_days()` (fiscaldata.treasury.gov; nominal 10 / 20 / 30-year, closing 13:00; 2016-09-12..2025-05-16).
- Reaction r = P[13:15] - P[13:00]. Entry P[13:16]; exit P[15:49], before the close rule's window. r = 0 is dropped.
- y = sign(r) x (P[15:49] - P[13:16]) / ADR20.

## Test (one look, one counted test)
- PICK 2016-09-12..2019-12-31 (described): D = WITH (+1) if mean y > 0, else AGAINST.
- CHECK 2020-01-01..2025-05-16 (counted): mean D x y > 0, one-sided stationary-bootstrap p <= 0.05. PASS / NOT SHOWN.
- Beside, counted 0:
  - placebo: the same clocks on non-auction weekdays, and the auction-minus-placebo difference;
  - reaction thirds;
  - exits at 14:00 and 15:00;
  - by year;
  - dollars per MNQ after cost (`stage_ab.spec('NQ')`);
  - ES the same way;
  - contexts (stress, VXN, relative volume of 12:45-12:59).

## Next steps
- PASS: paper log; a held-back look and Sim1 on the user's word.
- NOT SHOWN: park (null 1).

## RESULT 2026-12-14 14:03 ET (look 1465): NOT SHOWN (the side flipped); a post-hoc lead for WITH since 2020
- Pick 2016-19 chose AGAINST (with = -0.047, t -1.4, n 78).
- Check 2020-25, AGAINST: -0.056 (t -2.37, n 191). That is, WITH earned +0.056 a trade, positive in each year 2020..2025, about +$41 a micro gross.
- Non-auction days at the same clocks: WITH +0.010; auction minus placebo t 1.76.
- ES flipped the same way.
- Plausible reason: stocks trade with rates since 2020-22.
- Not a pass. The lead needs fresh data: the held-back months (about 55 auction days, about 1/3 power) on the user's go, or a forward paper log.
