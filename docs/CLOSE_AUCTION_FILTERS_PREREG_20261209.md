# The closing-auction minute: which days to take it, and whether to hold past the close (register row 411; family / claim `close_auction_filters_20261209`)

The user, 2026-12-09: "Please keep testing and rolling with the market statistic stuff, looking for little nuances. trying to silence the
noise to find the right signals." Written BEFORE any outcome of these four tests is read. Script `scripts/edge_plan/close_auction_filters.py`.
Parent: row 409 (`docs/BREADTH_CLOSE_AUCTION_PREREG_20261209.md`): NQ's own unusually large 15:50-minute move continues from the 15:51
open to the 15:59 close; confirmed on 2021-01..2025-05, history only. Row 410 tried one filter (the SIZE of the NYSE TICK jolt): not shown.

## What is asked
The rule takes every day NQ's 15:50 minute is unusually large. Some of those moves are the closing-auction news, some are noise. Four
things known at 15:51:00 (no speed needed) could tell them apart, each with a reason written down first:

- **F1, volume.** The 15:50 bar's NQ volume is above its usual level for that minute (log volume against the same minute of the prior 20
  sessions, robust z > 0). Reason: when the imbalance news is large, index arbitrage and hedgers trade futures heavily in that minute; a
  big price move on ordinary volume is more likely a thin-book blip. Prediction: the continuation is LARGER on heavy-volume days.
- **F2, the stock market agrees.** The NYSE TICK jolt at 15:50 (row 409's reading) has the same sign as NQ's move. Reason: the same-minute
  correlation of breadth and NQ is +0.5; when the stocks tick the other way, NQ's move is not the auction news. Row 409 asked whether the
  jolt's direction is a signal on its own (no) and row 410 whether its size is a filter (no); agreement of SIGN is a third, separate
  question. Prediction: LARGER when they agree.
- **F3, with the day.** NQ's 15:50 move has the same sign as NQ's move from 09:30 to 15:50. Reason: the forced closing flows that are
  known to scale with the day's move (leveraged-fund rebalancing, option hedging) trade in the day's direction, so a 15:50 move WITH the day
  has that flow behind it. Prediction: LARGER with the day.
- **F4, the hold.** Does the signal say anything about NQ from the 15:59 close to the 16:14 close? Reason both ways: if the nine-minute
  move is temporary price pressure it should give some back once the auction prints at 16:00 (exit at 15:59 is right); if it is
  information it should hold or extend (holding longer is free: the cost is already paid). Two-sided.

## Method (row 409's statistic and population; one row a day, NQ full cash sessions)
- x = NQ's own 15:50-minute return / ADR20 as a robust z against the same minute of the prior 20 sessions, clipped at 6.
  y = 15:51 open to 15:59 close / ADR20. Controls: the 15:45-15:49 move and the day's move to 15:45.
- F1-F3: y on x, the flag g, and x times g; the test is the heteroskedasticity-robust t of x times g (the slope on flagged days minus the
  slope on the others), one-sided in the predicted direction.
- F4: (16:14 close minus 15:59 close) / ADR20 on x with the same controls; two-sided.
- Discovery half 2016-10-03..2020-12-31. Freeze (mechanical, as row 410's interaction rule): F1-F3 need t >= 2.0 and both parts (split
  2019-01-01) positive; F4 needs abs t >= 2.0 and the same sign in both parts.
- Confirmation: ONE look at 2021-01-01..2025-05-16 for the frozen tests only, Holm at 0.05 over them, a 2,000-permutation
  different-session placebo (the flag for F1-F3, the reading for F4, permuted inside 20-session blocks; p < 0.05) and both parts (split
  2023-03-01) with the sign of the whole. `confirm --dry` must reproduce the discovery numbers first.
- Dollars (descriptive, abs z >= 1, one MNQ, 4 dollars a round trip = 2 commission + 2 ticks each way): per trade on flagged against
  unflagged days; for F4 the extra dollars from holding to 16:14.
- Nothing here reads 2021-2025 unless frozen. The 2021-2025 main effect was read in row 409; these four splits of it were not.

## Odds, before the look
An interaction needs far more data than a main effect: on about 1,040 sessions the detectable difference in slope is about 0.6 of the
main slope. Chance each freezes on the discovery half: F1 about 25%, F2 about 20%, F3 about 25%, F4 about 30%. A frozen one then
confirms about half the time (the freeze picks the lucky ones). Chance at least one comes out confirmed: about 25-30%. The likely result
is 'the plain rule is the rule', which is worth knowing before a Sim1 seat is designed.

## Next-step tree
- F1 / F2 / F3 PASS: the flag becomes a tag on the paper log (`close_auction_forward.py`, logged both ways, counts only) and a
  pre-specified split of the row 409 held-back look if the user gives that go. It gates nothing until it also holds forward.
- F4 PASS: the paper log gets a second exit column (16:14) and the Sim1 seat design carries the better exit.
- LEAN (freezes, or p <= 0.05 uncorrected but misses a gate): WATCH bar, logged as a tag only. FAIL / nothing frozen: NOT SHOWN with numbers.
- Retire rule: these four are not re-tested on 2016-2025 in other shapes (thresholds, other minutes); a new variant needs new data.
Globex: does not apply (a cash-session event; hr-002 recorded).

## Discovery result and FREEZE (look 1130, 2016-10-03..2020-12-31, 1,059 sessions; candidates.json sha256 `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` = empty)
Outcome-blind check first: volume flag on 50% of days (71% of the 389 trade days: big 15:50 moves come with volume, correlation 0.44),
the stocks agree on 73% (86% of trade days, so only 54 disagreeing trades), with the day 50%; the three flags are unrelated to each other
(correlations -0.05 to +0.05); the 16:14 bar exists on every session.

| Test | t (parts) | Dollars a trade, one MNQ | Frozen? |
|---|---|---|---|
| F1 heavy volume | -1.23 (-1.15 / -0.45) | heavy +1.19 (275), ordinary +6.29 (114) | No, wrong sign |
| F2 the stocks agree | -1.10 (-0.61 / -1.07) | agree +2.55 (335), disagree +3.50 (54) | No, wrong sign |
| F3 with the day | +0.13 (-0.41 / +0.47) | with +3.61 (198), against +1.67 (190) | No |
| F4 hold to 16:14 | -1.51 (-1.15 / -0.93) | holding costs 1.66 a trade (t -0.99), 43% of trades gain | No (needs 2.0) |

**NOTHING FROZEN. NOT SHOWN on all four (period 2016-10..2020-12, the search half). 2021-2025 was not read; no confirmation look is spent.**
- None of the three filters separates the days the move continues from the days it does not. Two lean the WRONG way (heavy volume and
  agreeing stocks go with LESS continuation), as row 410's jolt-size filter did (t -0.40). Three wrong-way leans, none significant: the
  filter is not flipped either (that would be choosing a rule after seeing the answer).
- The hold: after 15:59 the move gives a little back on average (not significant). Nothing says to hold past the close; the 15:59 exit
  stays.
- Verdict: the plain rule is the rule. Take every day NQ's 15:50 minute is unusually large, out at 15:59.
- By the retire rule in the tree, these four are not re-tested on 2016-2025 in other shapes. Detectable difference in slope was about
  0.6 of the main slope, so a small real filter effect is not excluded; it could only be found on new data (the paper log).
