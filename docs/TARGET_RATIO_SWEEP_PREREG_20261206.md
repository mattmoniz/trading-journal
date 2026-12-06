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

## 10. Result (look 992, 2026-12-06 after 12:54 ET; after-the-run checks look 993; `scratch/edge_plan/target_ratio_sweep/result.json`, `run.log`, `sweep_*.parquet`)

By the frozen rule: **break and run, every ratio above the current one BEATS it** (1.25, 1.5, 2, 2.5, 3; no target is a LEAN at Holm
0.074); the two smaller targets are worse. **Strong open: no cell beats** (1.5 and 3 are LEANS). By the section 6 guard the ratio
carried forward stays **1.5**. All of this is on the years both trades were chosen on: a lead that met its bar, not a confirmed change.

Dollars a trade on one MNQ at ADR20 910.4: the average over ALL trades, winners and losers together, after costs.

**Break and run (4,007 trades; stop a quarter of D, so risk to reward is 1 to 4m)**

| Target (x D) | $ a trade (90% band) | Halves | 2023-25 | Ends: target / stop / time | Without best 20 | Reward per swing | Deepest drawdown | Against the trade as it is (paired) | p / Holm | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.5 | +18.69 (+9 to +29) | +14 / +23 | +15 | 34% / 62% / 4% | +12.1 | 1.05 | 8,093 | -5.97 (-13.5 to +1.7) | 0.94 / 1 | NOT SHOWN |
| 0.75 | +18.60 (+7 to +31) | +20 / +17 | +14 | 22% / 68% / 9% | +9.7 | 0.87 | 11,895 | -6.05 (-10.5 to -1.4) | 1.00 / 1 | NOT SHOWN |
| **1 (now)** | +24.66 (+11 to +38) | +29 / +21 | +17 | 15% / 70% / 14% | +14.5 | 1.04 | 9,784 | | | |
| 1.25 | +32.58 (+18 to +48) | +37 / +29 | +25 | 11% / 71% / 17% | +20.8 | 1.26 | 9,807 | +7.93 (+4.5 to +11.4); halves +7.9 / +8.0; 2023-25 +8.4 | <0.001 / 0.003 | BEATS |
| 1.5 | +34.60 (+19 to +50) | +37 / +32 | +28 | 8% / 72% / 21% | +21.7 | 1.28 | 11,405 | +9.95 (+5.1 to +14.9); halves +8.2 / +11.6; 2023-25 +11.7 | <0.001 / 0.010 | BEATS |
| 2 | +38.16 (+22 to +55) | +38 / +38 | +32 | 4% / 72% / 24% | +23.5 | 1.34 | 10,203 | +13.50 (+7.4 to +19.8); halves +9.4 / +17.3; 2023-25 +15.3 | <0.001 / 0.005 | BEATS |
| 2.5 | +37.99 (+22 to +55) | +38 / +38 | +32 | 2% / 72% / 26% | +22.8 | 1.31 | 11,342 | +13.34 (+6.8 to +20.3); halves +9.3 / +17.1; 2023-25 +15.7 | 0.001 / 0.014 | BEATS |
| 3 | +37.15 (+21 to +54) | +37 / +37 | +33 | 1% / 72% / 27% | +21.9 | 1.28 | 11,334 | +12.49 (+5.8 to +19.5); halves +8.0 / +16.7; 2023-25 +16.2 | 0.002 / 0.046 | BEATS |
| No target | +36.85 (+20 to +54) | +37 / +36 | +33 | 0% / 72% / 28% | +19.4 | 1.25 | 11,334 | +12.19 (+5.1 to +19.7); halves +8.4 / +15.7; 2023-25 +16.2 | 0.004 / 0.074 | LEAN |

- The curve rises to about 2 and is flat from there (+38.2 / +38.0 / +37.2 / +36.9): a plateau, not a spike. The gain comes from the
  614 trades that got past the old target; the best 5 of them are 17% of the gain at 2x; by year the gain at 2x is above zero in 8 of
  10 (2020 -8, 2025 -17 on a part year), at 1.5x in 7 of 10. Win rate falls from 28% to 26%; the stop is hit as often as before.
- Fast-only extender (row 348's rule; dollars an extended trade, 281 fast touches): 1.25 +66.3; 1.5 +82.5 (row 348); 2 +115.3
  (p 0.005, Holm 0.093); 2.5 +102.3; 3 +96.2; no cap +101.8. All LEANS, none passes Holm; 2.5, 3 and no cap are below zero without
  their best 20 legs. Over the whole book fast-only gives +29.3 to +32.7 a trade: less than moving every trade's target (+32.6 to
  +38.2). Speed to the target is not what earns it; the wider target is.

**Strong open (926 trades; stop 0.25 ADR20, so risk to reward is 1 to m)**

| Target (x 0.25 ADR20) | $ a trade (90% band) | Halves | 2023-25 | Ends: target / stop / time | Without best 20 | Reward per swing | Against the trade as it is (paired) | p / Holm | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| 0.5 | +32.95 (+17 to +49) | +22 / +43 | +30 | 68% / 24% / 8% | +28.7 | 1.17 | -15.35 (-29.0 to -1.4) | 0.97 / 1 | NOT SHOWN |
| 0.75 | +47.06 (+28 to +66) | +40 / +53 | +48 | 54% / 29% / 17% | +40.6 | 1.39 | -1.24 (-11.0 to +8.6) | 0.59 / 1 | NOT SHOWN |
| **1 (now)** | +48.30 (+27 to +69) | +36 / +59 | +55 | 40% / 32% / 28% | +39.4 | 1.27 | | | |
| 1.25 | +55.30 (+32 to +78) | +37 / +72 | +64 | 31% / 33% / 36% | +44.0 | 1.34 | +7.00 (-1.0 to +14.8) | 0.072 / 0.72 | NOT SHOWN |
| 1.5 | +60.34 (+36 to +85) | +48 / +72 | +77 | 24% / 33% / 43% | +46.6 | 1.38 | +12.04 (+1.3 to +22.8); halves +11.1 / +12.9 | 0.034 / 0.52 | LEAN |
| 2 | +62.32 (+36 to +88) | +45 / +78 | +74 | 13% / 34% / 52% | +43.6 | 1.33 | +14.03 (-0.2 to +28.2) | 0.054 / 0.68 | NOT SHOWN |
| 2.5 | +63.88 (+37 to +91) | +44 / +82 | +74 | 7% / 35% / 58% | +40.2 | 1.32 | +15.58 (-0.3 to +31.3) | 0.052 / 0.68 | NOT SHOWN |
| 3 | +66.30 (+39 to +94) | +51 / +81 | +71 | 4% / 35% / 61% | +37.7 | 1.33 | +18.01 (+1.5 to +34.6); halves +14.2 / +21.5 | 0.036 / 0.52 | LEAN |
| No target | +64.34 (+36 to +93) | +41 / +86 | +74 | 0% / 35% / 65% | +27.7 | 1.27 | +16.04 (-1.2 to +33.9) | 0.065 / 0.72 | NOT SHOWN |

- Half the target is clearly worse (-15). Above the current target the average creeps up, the reward per swing does not (1.27 to
  1.38 and back to 1.27), and by 2x most trades simply run to the 11:59 exit. The fast-only extender is NOT SHOWN at every ratio
  (+1 to +40 an extended trade; 2023-25 below zero at 2.5, 3 and no cap).

**The section 6 guard (look 993).** Break and run, paired against 1.5: 2x +3.55 a trade (90% +0.2 to +6.9; p 0.040), first half
+1.22 (p 0.35), second half +5.71 (p 0.015); 2.5x +3.39 (p 0.087); 3x +2.54; no target +2.24; 1.25 -2.02. No ratio beats 1.5 with
p < 0.05 in both halves, so **1.5 stays the ratio carried forward** (2x is the best cell by eye, and that is not a reason). On the
strong open nothing is told apart from 1.5 (p 0.22 to 0.88).

**Audit.** 36,063 of 36,063 break results and 8,334 of 8,334 strong-open results equal a plain recount written from this document;
m = 1 equals each saved book on 100%. Harsher fills (a target counts only when traded one tick through): 1.5x +10.19 against the
trade as it is (p 0.001), 2x +13.57.

**ES, same years (unplanned cross-check, look 993, described only).** The break book rebuilt on ES with the house function (3,972
trades; m = 1 equals it on 100%): wider targets add NOTHING there. Against the trade as it is: 1.25x +0.28 (p 0.45), 1.5x +0.15
(p 0.48), 2x +1.45 (p 0.36), 3x 0.00. The same days, the same rule, the sister market, and the gain is absent. So the wider target
is, so far, an NQ result on 2016-2025 and not a general property of the break trade.

**Against section 7.** Smaller targets earn less on break and run: held. "2x is not better than 1.5x by more than noise": held by
the guard (borderline: raw p 0.040, one half only). "No target has the highest average and the worst concentration": wrong on the
average (2x is highest), right on concentration. Strong open flat, no cell beats: held.

**Process note.** The checks in look 993 (pairs against 1.5, harsher fills, ES) were printed at 13:01 before their ledger look was
written (hr-023 miss); the look was logged at 13:05 with that said in its notes.

Limits. One window, the one the break trade was chosen on; 26 counted cells plus 16 described ones; the ES cross-check does not
agree; deeper dips at 1.5x (deepest drawdown 11,405 against 9,784) matter inside a small loss limit, and a wider target means about
half as many target hits (15% -> 8%) and more trades carried to the close.

Next (section 8, "a plateau beats the current target"): put to the user.
1. ONE look at 2010-2016 for break and run with the target at 1.5 x D on every trade (their explicit go). About 2,950 trades there:
   if the true gain is the +9.95 seen it is confirmed about 9 times in 10; if half of it, about 4 in 10. With the ES null my odds
   that it holds: about even.
2. Or a hidden second column on the paper log (about 9 target touches by 2027-01-18: far too few).
3. Sim1's target is unchanged until one of those holds and the user says go. Strong open: no change; its 1.5 lean is recorded.
No further ratio, pace cut or fill variant is read on 2016-2025.

## 11. Addendum, 2026-12-06 after 14:46: what is left after the target is taken (written before its numbers)

User, 2026-12-06: "How much mfe is left on the trade when the profit is taken? And also relative to the whole days move as well".

A description (one EXPLORE look, tests = 0; `scripts/edge_plan/mfe_left.py`), NQ 2016-11-18..2025-05-16, the two saved books, for
the trades that ended at their target. Dollars on one MNQ at ADR20 910.4. For each such trade, from the bar that filled the target:

- **Left, the best point afterwards (hindsight):** the furthest price in the trade's direction after the fill, minus the fill,
  (a) until the trade's own time exit (11:59 strong open, 15:59 break and run) and (b) until the cash close of the day.
- **What holding would have paid (no hindsight):** the price at the trade's own time exit and at the cash close, minus the fill;
  and the same with the original stop kept from the bar after the fill. The share that came back to the entry price.
- **Against the whole day:** the cash session's range (09:30-15:59 high minus low); the trade's gain and what was left as shares of
  that range; where the fill sat inside the day's final range (0 = the far end behind the trade, 1 = the day's extreme in the
  trade's direction); the gain as a share of the whole favourable run from the entry to the day's best point.

Reported: medians, means and quartiles, with 2023-25 beside the whole window. Said before the numbers: the best point afterwards
is a hindsight figure that no exit can collect; it is always at or above zero. What a wider target actually collected is already on
file: more on these years for break and run (row 349), nothing on 2010-2016 (row 350). So this is a description of the window the
trades were chosen on; nothing in it is a rule, and any lead it suggests would need its own look on other years before a build.

**Result (look 1002, 2026-12-06 after 14:46; `scratch/edge_plan/target_ratio_sweep/mfe_left.json`, `mfe_left.log`, `mfe_left_*.parquet`).**
Trades that ended at their target: strong open 374 of 926 (40%), break and run 615 of 4,007 (15%). The walk equals each book on
100%. Dollars on one MNQ at ADR20 910.4; medians unless said.

| | Strong open (374) | Break and run (615) |
|---|---|---|
| Gain banked at the target | 455 | 760 (mean 834) |
| Minutes from entry to the target | 33 | 90 |
| **Best point afterwards (hindsight), to the trade's own time exit** | **281** (quartiles 123 / 542; mean 410) = 0.62 x the gain | **379** (192 / 770; mean 565) = 0.49 x the gain |
| Best point afterwards, to the cash close | 552 (279 / 983; mean 724) = 1.21 x | the same (its time exit is the close) |
| Went at least half the gain further / the whole gain further | 59% / 33% (by the close 60%) | 50% / 24% |
| Almost nothing further (under 5% of the gain) | 4% | 7% |
| **Holding instead (no hindsight): price at the own time exit minus the fill** | **+28, mean +42** (quartiles -194 / +323); above the fill 55% | **+74, mean +73** (-269 / +410); above the fill 56% |
| Same at the cash close | +169, mean +99 (-404 / +627); above 60% | the same |
| Same with the original stop kept | mean +40 | mean +79 |
| Came back to the entry price | 26% by 11:59, 45% by the close | 18% |
| The day's cash range | 1,788 | 1,793 |
| The gain as a share of the day's range | 25% (20% / 32%) | 43% (35% / 50%) |
| The best point afterwards as a share of the day's range | 33% (19% / 45%) | 22% (11% / 37%) |
| Where the fill sat in the day's final range (1 = the day's extreme in the trade's direction) | 67% (55% / 81%) | 78% (63% / 89%) |
| The gain as a share of the whole run from the entry to the day's best point | 45% (32% / 62%) | 67% (51% / 82%) |

- 2023-25 is the same picture: strong open best point 281 to 11:59 and 544 to the close, holding mean +46 / +92; break and run best
  point 420, holding mean +128 (174 trades), came back to the entry 16%.
- **Reading.** After the target there is, with hindsight, a further 0.5 to 0.6 of the gain at the best point (more than the whole
  gain on a third of strong-open winners and a quarter of break winners). Holding collects about a tenth to a seventh of that:
  +42 of 410 (strong open to 11:59), +99 of 724 (to the close), +73 of 565 (break and run), because the price is above the fill
  only 55% to 60% of the time at the exit and 18% to 45% of winners return to the entry. Over all trades the break trade's +73 on
  15% of trades is about +11 a trade: the same extra row 349 found for wider targets on these years, and row 350 did not find it
  on 2010-2016.
- **Against the day.** A strong-open winner banks a quarter of the day's range and leaves at the two-thirds point of the day's
  final range; a break-and-run winner banks 43% of the range and leaves at the 78% point, having taken two thirds of the run
  from its entry to the day's best point.

A description of the window the trades were chosen on. Nothing here is a rule; nothing changes on Sim1.
