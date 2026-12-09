# The closing-auction minute: does the 15:50 jolt in the stocks say where NQ / ES finish? (register row 409; family / claim `breadth_close_auction_20261209`)

The user, 2026-12-09: "I downloaded a lot of data for you to decipher ... Let's find some edge, baby. Any edge, entry, exit, hang onto a
trade something, some mathematical concept that works for us." Written BEFORE any outcome is read. Script
`scripts/edge_plan/breadth_close_auction.py`.

## Mechanism (why here)
Row 407 found breadth is a mirror of NQ, with one exception: the open, where the information starts in the stock market (the opening
auction). The other time that is true is the close: at 15:50 ET the exchanges publish the closing-auction imbalances, and the orders
behind them must trade by 16:00. Row 407's grid stopped at 15:35, so this window was never asked. Outcome-blind check (breadth only): the
NYSE TICK's minute-to-minute change at 15:50 is 1.2-1.5 times its 15:41-15:47 level in every year 2016-2025 (and at 15:45 in 2016-2018);
the Nasdaq TICK shows no such jolt. Entry is 60 seconds after the publication and the hold is 9 minutes: not a speed trade.
Not the same as row 361 (the day's direction into the last ten minutes) or row 400 (volatility-control selling, known the night before).

## Hypotheses (pre-specified)
- H1: the NYSE TICK jolt in the 15:50 minute (its minute average minus the average of 15:45-15:49, as a robust z against the same minute
  of the prior 20 sessions) -> NQ from the 15:51 open to the 15:59 close, in ADR20, after NQ's own 15:50-minute return, its 15:45-15:49
  return and its day return.
- H2 (the plain baseline, same pass): NQ's OWN 15:50-minute return (same z) -> the same outcome, after the 15:45-15:49 and day returns.
- H3: H1's reading -> ES.
Two-sided at discovery (drift with the imbalance, or a snap back, are both possible).

## Method
- Discovery half 2016-10-03..2020-12-31 (full cash sessions only), one row a day: 72 cells shown (event minutes 15:45 / 15:50 / 15:55,
  placebo minutes 15:30 / 15:35 / 15:40 with no publication, readings NYSE jolt / Nasdaq jolt / own, NQ / ES, raw / controlled). Slope
  with a heteroskedasticity-robust t.
- Freeze (mechanical): a pre-specified cell is frozen only if |t| >= 2.5 on the discovery half and both parts (split 2019-01-01) have its
  sign with |t| >= 1. Only H1 / H2 / H3 can be frozen; the other cells are context (do the placebo minutes look the same?).
- Confirmation: ONE look at 2021-01-01..2025-05-16, one-sided in the frozen sign, Holm over the frozen cells at 0.05, a 2,000-permutation
  different-session placebo (p < 0.05) and both parts (split 2023-03-01) the same sign. `confirm --dry` must reproduce discovery first.
- Dollars (descriptive): |z| >= 1, one MNQ, 4 dollars a round trip, with the total without its five best trades and by year.

## Power and odds, before the look
About 1,045 discovery and 1,100 confirmation sessions. Detectable correlation at 80% power (one-sided 0.05): about 0.075. To clear costs
at |z| >= 1 the link must be about 0.10 or more. My odds that a cell freezes AND confirms at a size worth trading: about 15%
(the imbalance feed itself is public at 15:50 and fast traders read it directly; what is left a minute later may be small). If nothing
freezes on the discovery half, the 2021-2025 half is NOT read.

## Next-step tree
- PASS: paper log from the next session beside the volatility-control close seat (same window), counts only; then a Sim1 proposal to the
  user. Check first whether it and the volatility-control side agree or conflict.
- LEAN (right sign, p <= 0.05 uncorrected, misses Holm or a part): WATCH bar, paper log only (the user's two bars, 2026-12-09).
- FAIL / nothing frozen: NOT SHOWN with numbers; autopsy = the placebo-minute table (is 15:50 different from 15:35 at all?).
Globex: does not apply (the auction is a cash-session event; hr-002 recorded).
