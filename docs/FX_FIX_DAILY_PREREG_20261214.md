# Does the euro future give back its push into the daily London 4pm fix? (register row 530)

**Frozen 2026-12-14 10:23 ET, before any signed outcome.** Family / claim `fx_fix_daily_20261214`. Script `scripts/edge_plan/fx_fix_daily.py` (sha256 prefix e2a14b2b4a6bdaac, self-test 21/21; Sonnet worker built it from the audited row 527 template; audited by Claude). Prop-approved market (6E). The challenge; the user 2026-12-14: a portfolio of trades, each in its own part of the day (the 11:00-12:00 ET slot).

## 1. Why

Index funds and corporates trade at the WM/R 4pm London benchmark every day (fix window 15:57:30-16:02:30). Orders queued for a benchmark should push the price into it and give back after, the same shape as rows 527 / 528. Row 498 read only month-ends, with the stock month's sign, as a direction trade.

## 2. Rule (fixed now)

- **Pre-move:** price(15:57 London) - price(15:42 London). Price = the close of the bar starting a minute earlier, at most 5 minutes old.
- **Fire:** |pre-move| above the 75th percentile of the previous 250 days (at least 120 before it).
- **Trade:** AGAINST the push. Entry at the open of the bar starting 16:03 London (11:03 ET; 12:03 ET in the late-March / early-November mismatch weeks). Exit at the close of the bar starting 16:32 London. No stop.
- **Size and cost:** 1 full 6E ($125,000 a point), cost = the prop fee $4.80 plus one tick each way = $17.30 a trade.
- **Window:** 2016-09-16..2025-05-16. Nothing later is read.

## 3. Counted

- **One test,** one-sided HAC on the mean net $ a trade.
- **PASS:** p <= 0.10, mean > 0, both halves (2021-01-01) > 0. Else NOT SHOWN.
- **Shown beside:** the same trade WITH the push; exits at 15 and 60 minutes; month-end days alone and without them (month-ends were seen in row 498); small pushes; a random-side placebo; by year; by the ET clock.

## 4. Unsigned counts

522 tradeable fires (36-93 a year; 51 on month-ends; 484 at 11:03 ET, 38 at 12:03 ET). The median push is $62.5 on 1 6E. The spread of a trade is $133. A true $14.5 a trade net would be found 80% of the time. The cost ($17.30) is about 13% of a trade's spread, a lighter hurdle than gold's or ZN's. Claude's odds before the look: about 1 in 8.

## 5. Next

- **PASS:** Leads card plus a forward paper log in the same session, then pass odds. A Sim1 seat (6E) only on the user's word.
- **NOT SHOWN:** the clock give-back family is closed for the challenge (five markets, all under cost). The search moves to setups whose moves are large next to cost.

## 6. RESULT (look 1441, run 2026-12-14 10:23 ET, exit 0): NOT SHOWN

- **Overall:** -7.21 net a trade on 1 6E (n 522, t -1.19; halves -6.99 / -7.41). Before cost about +10.1 a trade (about 1.6 ticks). The random-side placebo puts 4.85% of draws at or above it, so the give-back is real, but under the $17.30 cost.
- **Same trade with the push:** -27.39.
- **Exits:** 15 minutes -11.85; 60 minutes -7.28.
- **Month-end days:** -24.16 (n 51); without them, -5.37.
- **By the ET clock:** the same at 11:03 and 12:03 ET.
- **Autopsy:** the fifth market with the same answer (gold at COMEX / London row 497, gold at Shanghai row 527, ZN at the Treasury auction row 528, the stock close row 525, the euro at the London fix here). Orders queued for a benchmark push the price and it gives back 1-2 ticks, which is always smaller than a retail round trip. **The clock give-back family is closed for the challenge.** Null 1 here (co-025). It would pay only a resting order that earns the spread, which is not the house's toolset.
