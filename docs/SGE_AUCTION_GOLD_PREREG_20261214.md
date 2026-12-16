# Does COMEX gold give back the push into the Shanghai Gold Benchmark auctions? (register row 527)

**Frozen 2026-12-14 09:34 ET, before any signed outcome.** Family / claim `sge_auction_gold_20261214`. Script `scripts/gold_crude/sge_auction_gold.py` (sha256 prefix 9ab62a5b0c5b475f, self-test 19/19; built by a Sonnet worker, audited by Claude). The challenge; the user 2026-12-14: a portfolio of reliable trades, each in its own part of the day. The overnight slot (21:00-02:00 ET) is empty.

## 1. Why

Since 2016-04-19 the Shanghai Gold Exchange sets a yuan gold benchmark twice a day by auction (10:15 and 14:15 Beijing time), and its members have to take the unmatched balance. This is a known clock where orders queue and clear in one go. It is the same shape as the London auction (row 514, a LEAN) and the COMEX settlement clocks (row 497, real but one tick). If the 15 minutes into the auction are pushed by orders waiting for it, COMEX gold should give some back once the auction clears. Nothing here has read the Shanghai clocks before (forced-flow search 2026-12-14, top untouched candidate).

**Clock source:** second-hand. Several sources and the exchange's benchmark pages say 10:15 / 14:15 Beijing, and none disagree. The exchange's own rules PDF could not be read first-hand: its fonts are encoded and there is no PDF tool here. Beijing keeps no daylight time, so the auctions fall at 21:15 / 01:15 New York in winter and 22:15 / 02:15 in summer. Instants come from a tz-aware conversion, which the self-test checks.

## 2. Rule (fixed now)

- **Signal at auction start t:** pre-move = price(t) - price(t - 15 min). Price = close of the bar starting 1 minute before, at most 5 minutes old (gold_clock_times.price_at; cv-118).
- **Fire:** |pre-move| strictly above the 75th percentile of the previous 250 events of that auction, with at least 120 events before it. That is about the biggest quarter.
- **Trade:** against the pre-move. Entry at the open of the bar starting at t; exit at the close of the bar starting at t + 29 min (the 30-minute price); no stop.
- **Size and cost:** 1 MGC at $10 a point, $3.60 a round trip (stage_ab.spec('GC'), the same as rows 497 / 514).
- **Data:** stitched front-contract GC 1-minute bars, Beijing weekdays 2016-04-19 (benchmark launch) .. 2025-05-16. The held-back months stay unread.
- **Known gap:** there is no Shanghai holiday calendar, so Chinese holidays when COMEX trades count as auction days with no auction. That is about 6% of days, and it dilutes toward zero.

## 3. Counted

- **Two tests:** AM and PM, one-sided, on the mean net dollars a trade (Newey-West), Holm 0.10.
- **PASS:** Holm <= 0.10, mean > 0, and both halves (split 2021-01-01) > 0.
- **LEAN:** raw p <= 0.10 with the same two conditions.
- Else NOT SHOWN.
- **Shown beside, not counted:** the same trade WITH the pre-move, exits at 15 and 60 minutes, small pre-moves (non-firing eligible events), a 2,000-draw random-side placebo, and by year.

## 4. Unsigned counts (counts.json, 09:33)

| | AM | PM |
|---|---|---|
| Eligible events | 2,113 | 2,146 |
| Tradeable fires | 563 | 580 |
| Fires a year | 27-106 (2016: 11) | 35-100 (2016: 7) |
| Spread of a trade | $31.7 | $30.3 |
| Found 80% of the time | $3.33 a trade net | $3.14 a trade net |

The test is well powered: about 0.7 points gross a trade against a $3.60 cost. Claude's odds before the look: about 1 in 10, because overnight gold moves are small next to the cost.

## 5. Next

- **PASS / LEAN:** Leads card plus a forward paper log in the same session, then a pass-odds check. A Sim1 seat (MGC) only on the user's word.
- **NOT SHOWN:** parked with an autopsy (null 1, co-025).

## 6. RESULT (look 1438, run 2026-12-14 09:34 ET, exit 0): NOT SHOWN on both

- **AM:** -1.28 net a trade on 1 MGC (n 563, t -0.92; halves -1.85 / -0.73). Before cost that is about +2.3 a trade. The random-side placebo puts only 2.9% of draws at or above it, so the give-back is real, but it is about 2 ticks against a $3.60 cost. The same trade with the push loses -5.92. Exits at 15 / 60 minutes: -1.42 / -2.06.
- **PM:** -3.51 (n 580, t -2.91). Before cost about +0.1, so there is no effect.
- **By year:** negative in every year except 2020 (AM) and the thin 2016 / 2025 samples.
- **Autopsy:** orders queued for the Shanghai auction push COMEX gold a little at 10:15 Beijing, and it gives back about 2 ticks. That is far under a retail round trip. It is the same answer as the COMEX clocks (row 497): the mechanism is real and the money is cost. Null 1 (co-025). It could pay only for a resting order earning the spread, which is not in the house's toolset.
