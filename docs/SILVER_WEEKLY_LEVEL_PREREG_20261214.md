# Silver: the first main-session touch of a FRESH WEEKLY level, with the move to the 13:25 settlement (register row 563)

Frozen 2026-12-14 18:42 ET, before any weekly-level outcome on silver is computed. Family / claim `silver_weekly_level_20261214`; script `scripts/gold_crude/stage_w_si.py`. Research only.

## Why
- The monthly rule passes on gold (row 392) and silver (row 560) but fires about 16-20 times a year a metal: 4-5 trades in a 3-month challenge. The weekly analogue would fire about four times as often.
- Gold's discovery years (stage H, look of row 392, 2011-03..2018-12, already read and reported): the FRESH weekly first pit touches (no touch at any hour earlier that week), with the move to the pit close: 452 events, +$11.92 gross a MGC (all 989 weekly first touches +$4.58). The side (WITH) comes from there. Gold's 2019-25 window may not carry this variant (stage E prereg), so the check is on silver.

## The rule (stage H's weekly branch, through a weekly twin of stage M's composer)
- Levels per ISO week from the front contract's own prior-week bars: stage H `period_hlc(..., is_week=True, min_days=3)`, `calc_seven(..., 'W')` (WP, WR1, WS1, WR2, WS2, PWH, PWL), rounded to SI's tick 0.005; bars tick-snapped (row 482 convention).
- Event: a level's FIRST main-session touch of the week (08:25-13:25 ET; stage H `scan_touches`), FRESH = not traded at any hour earlier that week. Trade WITH the move, entry at the touch minute's close, exit at the 13:24 minute's close.
- One micro SIL, $11.60 a round trip (row 560; fee unconfirmed).
- **Parity before any silver outcome:** the weekly composer, run on gold's discovery window unsnapped, must reproduce stage H's saved H1_weekly `no_outside_pit_before` close row (452 events, +11.92 with the move) exactly; otherwise nothing runs.

## The counted test (one): silver 2019-01..2025-05-16
- Stage E's `test` on the fresh trades (mean day-summed net dollars, one-sided above zero, stationary bootstrap). PASS = p <= 0.05; FRAGILE = net a day without its 3 best days <= 0.
- 2019-25 only, because silver 2011-18 shares gold's discovery years (the metals break together). Held back 2025-05-17..2026-06-14 not read.

## Described beside
- Silver 2011-18; halves; by year; level-already-traded complement; same-day overlap with the monthly rule's silver trades (row 560); nothing of gold's weekly levels on 2019-25 is computed (stage E's no-variant rule); context splits; 2026-08..latest.

## Power
- Parity (18:42): the weekly composer reproduced stage H's saved gold weekly rows exactly (452 fresh / +$11.92 with the move; 989 all / +$4.58). From `check` (18:42): about 368 event days on silver 2019-25; at an effect guide of 0.095 sd an event day (gold's monthly effect scaled by the weekly / monthly gross) the pass odds are 57%; at double, 98%. Cost: $11.60 a SIL against a gross that, gold-scaled, may be about $15-20: a PASS on NET needs silver's weekly move to beat that. My odds of a PASS: about 1 in 4.

## Next-step tree
- PASS: leads card + paper log (beside row 560's); held-back look / seat on the user's word.
- NOT SHOWN: parked (one null); the monthly rule stays the metals' only level rule.

## RESULT (2026-12-14 18:42 ET, look 1492, `scratch/gold_crude/stage_w_si/result.json`)
- **PASS on the statistic (not fragile).** Silver 2019-01..2025-05-16: 338 fresh weekly trades (53 a year), gross +$44.13, net +$32.53 a SIL; day-sum mean +$40.12 (90% +7.41..+77.03), one-sided p 0.040; HAC t 2.02; halves +47.4 / +18.6; six of seven years positive. 2011-18 (described): 454 trades, +$22.97 (p 0.05).
- **What it really is (described, decisive for use):** median +0.9, winners 50%, sign p 0.85, Wilcoxon p 0.35, biggest day 33% of the total. The profit sits on the 72 trades on days the MONTHLY rule (row 560) also fires: +$163.5 a trade; on the other 266, -$2.93 (p 0.57). The weekly rule re-finds the monthly-break days; it adds no frequency.
- Context (described): better on calm (low VIX9D/VIX) days (+68 vs -6) and high relative volume.
- **Deviation from 'save positives regardless' (recorded, not silent):** no separate weekly paper log or card: the days that pay are the monthly-rule days row 560's log already records; the weekly-only days are about zero. Kept as a LEAD claim. The metals' answer stands: one main-session monthly break, gold first, silver as the bigger second leg.
