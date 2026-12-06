# The two proven trades at different target ratios: plan written before any new result (register row 349)

Written 2026-12-06, after 12:54 ET. Family `target_ratio_sweep_20261206`. Script `scripts/edge_plan/target_ratio_sweep.py`.

User, 2026-12-06, after row 348 (the 1.5x extender passed its test on break and run): "Test it at different target ratios".

## 1. Question

Row 348 moved the target of fast trades to 1.5 times its distance. What do other ratios do? Extending EVERY trade's target to m times
the distance is the same thing as trading with a target of m from the start, so one sweep answers both "which extender ratio" and
"which risk to reward".

## 2. What is already known on these years (row 348, look 991)

Break and run: fast touches extended to 1.5x +82.5 dollars an extended trade (passed), every touch +64.8, no cap after a fast touch
+101.8 but carried by a few very large days. Strong open: fast +19.9 (not shown), every touch +29.8. So the 1.5 cells and part of
"no cap" have been seen; this sweep adds the other ratios around them. Row 348's line "no other multiplier on these years" was my
own guard against hunting for a best cell; the user asked for the sweep, so it is run in the open with the guard moved to section 6.

## 3. The sweep (frozen)

NQ, the two saved books, 2016-11-18..2025-05-16 (`opening_half_hour_vault.frame('NQ', 'calib')`; nothing after 2025-05-16, no
2010-2016 file). Dollars on one MNQ at ADR20 910.4 after a 1-point round trip.

- **Ratios m:** 0.5, 0.75, 1 (the trade as it is), 1.25, 1.5, 2, 2.5, 3, and no target.
- **Break and run:** target = m x D beyond the entry (tick grid, away from the entry); stop a quarter of D as in the book; out at the
  15:59 close. Risk to reward 1 to 4m.
- **Strong open:** target = m x 0.25 ADR20 from the 09:58 close; stop 0.25 ADR20; out at 11:59. Risk to reward 1 to m.
- Fills as in the break book: the barrier, or the bar's open when it opened beyond it; stop and target inside one bar = the stop.
  At m = 1 the walker must reproduce each saved book (printed).
- **Fast-only extender** (row 348's rule, same FAST flags, same touches): extension to 1.25, 1.5, 2, 2.5, 3 and no cap.

## 4. What is reported for every ratio

Dollars a trade over ALL trades with a 90% band; the paired difference against the trade as it is (m = 1) with its house p; the two
halves and 2023-25; how trades end (target / stop / time); without the best 20; the book's reward per unit of swing a year and its
deepest drawdown. For the fast-only extender: dollars an extended trade and the book's dollars a trade.

## 5. Counted cells (one EXPLORE look, ledger tests = 26)

- 16 cells: the paired difference against m = 1 is above zero, for each of the 8 other ratios on each trade.
- 10 cells: the fast-only extension leg is above zero at 1.25, 2, 2.5, 3 and no cap on each trade (1.5 was counted in row 348).

Holm across the 26. A cell BEATS the current target with Holm p < 0.05, both halves above zero and 2023-25 above zero; LEAN = raw
p < 0.05 and both halves; else NOT SHOWN.

## 6. The guard against picking the best cell

The whole curve is reported, not its top. If one ratio is carried to years it has not seen, it is 1.5 (registered in row 348 before
any result) UNLESS another ratio (a) beats 1.5 on the paired difference with raw p < 0.05 in both halves, and (b) the ratios on both
sides of it are also at or above 1.5. A lone spike is not carried. The choice is written down before 2010-2016 is opened.

## 7. Power and what I expect, said before the read

4,007 break trades and 926 strong-open trades; the paired differences are zero for most trades, so the bands are tighter than the
trade's own (row 348: every touch at 1.5 adds +9.95 a trade over the book with p 0.001 on the touches). A difference of about 4 to 5
dollars a trade is found 4 times in 5 on break and run, about 10 on the strong open.

My expectation: targets BELOW the current one earn less on break and run (about 3 in 4: holding has paid in every exit test here);
2x is not better than 1.5x by more than noise (about 2 in 3); "no target" has the highest average and the worst concentration (about
2 in 3). Strong open: a flat curve, no cell beats (about 2 in 3).

This is a sweep on the years both trades were chosen on. Whatever it shows is a description of those years until 2010-2016 or
forward data reads one frozen choice.

## 8. What each outcome means (next-step tree)

- **A plateau of ratios beats the current target:** the ratio chosen by section 6 is put to the user for ONE look at 2010-2016 (their
  explicit go; power stated first). Sim1's target changes only after that holds and the user says go.
- **Only 1.5 or a lone cell:** 1.5 stays the candidate, as row 348 left it.
- **Nothing beats, or smaller targets win:** reported as it is; the current targets stay.

## 9. Amendment log

- 2026-12-06, before the run (`probe`: m = 1 only). Self-test 12 of 12 on made-up bars (each fill rule by hand, the short mirror, a
  rewrite that agrees on 2,400 made-up trades, and a driftless walk that earns nothing at ratios 0.5, 1, 2 and no target). At m = 1
  the walker equals the saved break book on 4,007 of 4,007 trades and the saved strong-open book on 926 of 926.
