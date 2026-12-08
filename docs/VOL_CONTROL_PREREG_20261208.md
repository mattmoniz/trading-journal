# Volatility-control selling: Idea A of the forced-trader plan (register row 400, family `vol_control_20261208`). FROZEN 2026-12-08 before any outcome is read.

The user (2026-12-08): "If we're capitalizing on forced traders... why is this probability low" -> "Try both with and without raised odds." So two designs, one look, Holm over the two.

## Mechanism (written first)
Volatility-target funds hold (target vol / recent realized vol). A big day raises recent vol, so they must cut exposure whatever the price, after big UP days too, mostly near the close, spread over a few days. When the vol estimate falls they must add (buy). The size of the forced trade each day is roughly 1 - (vol before the day / vol after the day).

## Data
- Trigger / predictor: ES daily closes from `scratch/day_cards/cards.parquet` (session close, known by 17:00 on day t), 2016-10..2025-05-16. No return across a contract change.
- Outcome: NQ 1-minute bars, `V.frame('NQ','calib')`, through 2025-05-16 only; nothing later, no vault. ADR20 = `break_run_move_position.adr20_table` (prior 20 sessions). Bars stamped at their start; a window "15:00-16:00" = open of the 15:00 bar to close of the 15:59 bar. A window crossing a contract change is dropped.
- Dollars on one MNQ at today's size: (points / ADR20) x 2 x 941.4 - 3.

## Design 1 (as first written in docs/PLAN_20261208.md)
- Trigger day t: |ES return| / (std of the 20 prior returns) in the top 5 % of the prior 250 days' values (rolling cutoff). 114 days, 72 episodes (triggers within 5 trading days chain into one episode); counted from the trigger only.
- Trade: SHORT NQ 15:00-16:00 on each of the 3 NQ sessions after t ("follow days"; a day following two triggers counts once, in the earlier episode).
- Statistic: mean short return on follow days minus the mean short return in the same window on all other days, in ADR20 units. Bootstrap 4,000: follow days resampled by episode, other days by 10-day blocks; two-sided p.
- Sensitivity (computed before reading): about 0.1 daily sigma.

## Design 2 (raised odds)
- Every day t: forced cut X_t = 1 - sd20(before t) / sd20(including t), from ES returns (positive = must sell, negative = may buy).
- Outcome Y_t: mean over NQ sessions t+1..t+3 of the LONG return over the 15:50-15:59 bars (the last 10 minutes before the cash close; chosen as the funds' likely trading time, a hypothesis, not a checked fact about how they execute), in ADR20 units.
- Statistic: correlation of X and Y (prediction: negative). Moving-block bootstrap, 20-day blocks, 4,000 resamples; two-sided p.
- Sensitivity: about 2,150 days, about 1,075 effective with the overlapping 3-day outcome, detects a correlation of about 0.085 at 80 % power.

## Decision
Holm over the two primaries at 0.05. A design counts as SHOWN only if its Holm p < 0.05, its sign is the mechanism's, AND both chronological halves agree in sign.

## Also reported (description, no test)
Design 1: up triggers alone vs down triggers alone; the 15:50-15:59 window on follow days; a 1-3 day short hold (15:59 close t to 15:59 close t+3); the buy-back (long 15:00-16:00 on sessions t+21..t+23). Design 2: the hour window; Y by X fifths.

## Next steps
- Either SHOWN: forward paper log (trigger days flagged nightly from the day cards); Sim1 only on the user's go after forward trades.
- Neither: say what could not be seen (each design's difference and CI); park (co-025); Idea B next (week of 12-14).

## The one look at the held-back months (added 2026-12-08 about 16:30 ET, before it is read; the user: "Do the one more look")
- Window: 2025-05-17..2026-12-07 (the sealed year and the months after; end pinned, cv-021). Spent once for family vol_control_20261208; no variant on this window after.
- Rule frozen as in look 1086 (no change): pending forced cut S = mean ES X over the 3 prior sessions; short NQ 15:50-15:59 when S is above the prior 250 days' 80th percentile, long below the 20th; $3 a trade; ES daily closes from the stitched minutes (the check stage must equal the day-card closes and reproduce look 1086's 813 trades / +25.2 exactly before the spend, cv-111).
- Primary: the rule's dollars a trade on the window, one-sided (> 0) day-blocked bootstrap, 0.05. Also: correlation X vs the next-3-session last-10-minute return (prediction negative), and the history's +25.2 inside or outside the 90 % interval.
- Odds before looking: about 150 trades; if the true value is the history's +25, about 1 in 3 that it clears the bar; if it is a third to a half of history (this program's own record), less.
- Outcomes: clears -> forward paper log, Sim1 trial on the user's go. Positive but not clear -> forward paper log decides. Zero or negative -> park the rule (the history result stays a lead from older years only).

## Other markets (added 2026-12-08 evening, before reading; the user: "would these strategies have worked better on other instruments")
- The SAME frozen rule (side from ES closes, 15:50-15:59, rolling fifths, 3 dollars) on ES (MES, 5 dollars a point) and RTY (M2K, 5 dollars a point), 2016-10..2025-05-16 only (RTY from 2017-06), nothing later. No tuning.
- Two tests (ES, RTY), Holm at 0.05, one-sided > 0 day-blocked bootstrap of dollars a trade; halves reported. Also max drawdown. Dollars at each market's ADR20 of the last 20 sessions through 2026-12-07 (RTY 12-02, its feed is off).
- Sensitivity: about 800 trades each, the same as NQ (NQ's interval was about +-13 dollars around +25 at NQ's size).

## MES held-back look (added 2026-12-08 about 18:45 ET, before reading; the user: "Yes on mes")
- The SAME frozen rule on ES (MES, 5 dollars a point, 3 dollars costs), dollars at ES's ADR20 of the last 20 sessions through 2026-12-07 (152.5 points, as look 1091). Window 2025-05-17..2026-12-07, ONE look, split sealed year (to 2026-06-14) / months after.
- One test, one-sided > 0, day-blocked bootstrap of dollars a trade, alpha 0.05. Explore said +13.7 a trade (809 trades); expect about 150 trades here, so the 90 percent interval is about +-20 dollars: a pass needs the result to hold near its history size. Power about one in three if the true value is half of history.
- Verdict words: SHOWN (p < 0.05), POSITIVE BUT NOT SHOWN (mean > 0), NOT SHOWN (mean <= 0). No variant after reading. Script `scripts/edge_plan/vol_control_held_es.py` (check reproduces look 1091 first, as its own command).
