# Nuances of the closing-auction minute: ES, the Russell, and the stock-market jolt as a noise filter (register row 410; family / claim `close_auction_nuances_20261209`)

The user, 2026-12-09: "Please keep testing and rolling with the market statistic stuff, looking for little nuances. trying to silence the
noise to find the right signals." Written BEFORE any outcome of these tests is read, with one exception stated below. Script
`scripts/edge_plan/close_auction_nuances.py`. Parent: row 409 (`docs/BREADTH_CLOSE_AUCTION_PREREG_20261209.md`), confirmed on NQ for
2021-01..2025-05.

## What the breadth data says about WHEN (outcome-blind, breadth only)
A map of every minute 09:35-15:55: the 15:50 minute is the ONLY one where the NYSE TICK is jolted (at least 1.2 times its neighbours) in at
least 8 of the 10 years 2016-2025 (it is in all 10: 1.33-1.56). Next come 15:00 (1.24), 15:55 (1.19) and 14:00 (1.18); the Nasdaq TICK has
no such minute. So the closing-imbalance publication is the one scheduled moment each day when the stock market is hit first.

## Hypotheses (one-sided: continuation, the row 409 mechanism)
- N1 (ES / MES): ES's own 15:50-minute return (robust z against the same minute of the prior 20 sessions) -> ES from the 15:51 open to the
  15:59 close, after its 15:45-15:49 and day returns. ALREADY SEEN on the discovery half inside row 409's table (t +3.23): not a new
  discovery, a pre-specified confirmation.
- N2 (Russell / M2K): the same on RTY (history from 2017-06-08). Not seen.
- N3 (the noise filter, NQ): NQ's continuation slope is LARGER on days the NYSE TICK was jolted at 15:50 (|jolt z| >= 1, either direction:
  an imbalance was published and it was big) than on days it was not (NQ's 15:50 move without a stock-market jolt = noise). Tested as the
  interaction of NQ's own z with the jolt flag. Row 409's H1 asked whether the jolt's DIRECTION adds (no); this asks whether its SIZE says
  when NQ's own move is information. Not seen.

## Method
- Discovery half 2016-10-03..2020-12-31, one row a day, slope with a heteroskedasticity-robust t (row 409's statistic).
- Freeze (mechanical): N1 / N2 need t >= 2.5 and both parts (split 2019-01-01) positive with t >= 1; N3 (an interaction, weaker by
  nature) needs t >= 2.0 and both parts positive.
- Confirmation: ONE look at 2021-01-01..2025-05-16, Holm over the frozen tests at 0.05, a 2,000-permutation different-session placebo
  (p < 0.05; for N3 the jolt flag is permuted) and both parts (split 2023-03-01) positive. `confirm --dry` must reproduce discovery first.
- Dollars (descriptive): |z| >= 1; one MES (5 dollars a point, 7 dollars a round trip), one M2K (5 dollars a point, 4 dollars, contract
  values provisional), one MNQ (2 dollars a point, 4 dollars): 2 dollars commission + 2 ticks each way.

## Odds, before the look
N1: about 75% (NQ confirmed on the same days; ES and NQ move together). N2: about 50% (small caps carry large closing-auction flows, but
the Russell future is thinner). N3: about 20% (an interaction needs far more data than a main effect: detectable difference in slope about
0.6 of the main slope).
NQ's row 409 confirmation and N1 are not independent: a pass on ES is the same edge on a second contract, not a second edge.

## Next-step tree
- N1 / N2 PASS: add the contract to the paper log (`close_auction_forward.py`), then the Sim1 seat proposal covers it (MES seat exists).
- N3 PASS: the jolt flag becomes the take / skip filter of the paper log (logged both ways first); needs the live TICK-NYSE feed (recording).
- LEAN (p <= 0.05 uncorrected, misses a gate): WATCH bar, logged only. FAIL: NOT SHOWN with numbers.
Globex: does not apply (a cash-session event; hr-002 recorded).

## Discovery result and FREEZE (look 1124, 2016-10-03..2020-12-31; candidates.json sha256 `8f42466fd5e627e59e9354851f8cda91622d5e38a1308a9f84c2f3baee9b35b3`)
- N1 (ES): t +3.23 (parts +3.00 / +1.91). FROZEN (Holm over 1). Dollars on one MES at 7 dollars cost: -2.39 a trade on 384 trades, winners
  34%: at 2016-2020 ranges ES's nine minutes do not cover an MES round trip.
- N2 (Russell): t +1.55 (parts +0.56 / +1.55). NOT frozen: NOT SHOWN on the discovery half; 2021-2025 is not read for it.
- N3 (the jolt as a noise filter): interaction t -0.40 (parts -1.56 / +0.65); jolted days +1.86 a trade (188), quiet days +3.46 (201).
  NOT frozen: the size of the stock-market jolt does not say when NQ's own 15:50 move is information.
`confirm --dry` reproduced N1's t exactly.
