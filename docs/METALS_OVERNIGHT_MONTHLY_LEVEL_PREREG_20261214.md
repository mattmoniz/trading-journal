# Metals overnight: a fresh monthly level first touched OVERNIGHT, held to the pit open (register row 562)

Frozen 2026-12-14 18:39 ET, before any overnight-touch outcome is computed on any market. Family / claim `metals_overnight_monthly_level_20261214`; script `scripts/gold_crude/stage_on_metals.py`. Research only. The overnight slot (18:00-08:20) is empty in the challenge's slot map.

## Why
- Gold (row 392) and silver (row 560): the first PIT-HOURS touch of a month's fresh level runs WITH the move to the settlement. The pit-hours rule excludes, by construction, levels first touched overnight (18:00 to the pit open) - about half of all first touches. What happens to those has never been computed.
- Two stories, opposite sides: (a) WITH: the same monthly breakout traders / stops act overnight (Asia / London metals desks), the move carries to the pit open; (b) AGAINST: a break in thin overnight liquidity fails and comes back before New York. So the side is NOT fixed by the mechanism: it is picked on gold's discovery years, then counted on silver's later years.

## The rule (stage M / stage H functions unchanged; only the touch window moves)
- Levels and freshness exactly as rows 392 / 560 (stage M `first_touches`, bars tick-snapped, levels from the front contract's prior-month bars with the settlement close: gold 13:30, silver 13:25).
- Event: a level's FIRST touch of the month inside 18:00 ET -> the pit open (gold 08:20, silver 08:25), kept as FRESH when the level had not traded at any hour earlier in the month (stage H `scan_touches` with the window set to the overnight hours).
- Trade: entry at the touch minute's close, exit at the close of the last minute before the pit open (gold 08:19, silver 08:24), same session. Side = the side picked below.
- Costs: gold one MGC $3.60 (house), silver one SIL $11.60 (row 560; fee unconfirmed).

## Stage 1: the side, on gold's discovery years (already read; DESCRIBED, never counted)
- Gold 2011-03..2018-12 (stage C's discovery window): the mean gross WITH-the-move points of the fresh overnight touches. Side = WITH if that mean is >= 0, else AGAINST. No other choice is made here (no level subset, no hour subset, no exit).

## Stage 2: the counted test (one), silver 2019-01..2025-05-16
- Silver, fresh overnight touches, traded on the side from stage 1: stage E's `test` (mean day-summed net dollars, one-sided above zero, stationary bootstrap). PASS = p <= 0.05; FRAGILE = net a day without its 3 best days <= 0.
- Why silver 2019-25: outside gold's discovery years (the two metals break the same way 88 of 89 shared days, so silver 2011-18 is not independent of the pick), and gold's own 2019-25 window may not carry a variant (stage E prereg). Held back 2025-05-17..2026-06-14 not read.

## Described beside
- Silver 2011-18 on the picked side; both sides' gross on gold discovery; halves; by year; the level-already-traded complement; the overlap with gold's overnight touches; context splits (VIX9D/VIX, VIX, relative volume); 2026-08..latest.

## Power
- Stage 1 (look 1490, 18:40, described): side = **WITH**, but barely: gold's fresh overnight touches carried +$0.97 gross a MGC (116 trades; net -2.63; halves +8.2 / -16.0). From `check` (18:40): about 94 event days on silver 2019-25; pass odds 55% at gold's pit-hours effect size, 22% at half. Given the near-zero pick, my odds of a PASS: about 1 in 8.

## Next-step tree
- PASS: leads card + paper log (no order); the overnight slot gets a metals candidate; held-back look / seat on the user's word (and live COMEX data first).
- NOT SHOWN: parked (one null); the overnight slot stays empty.

## RESULT (2026-12-14 18:40 ET, look 1491, `scratch/gold_crude/stage_on_metals/result.json`)
- **NOT SHOWN.** Silver 2019-01..2025-05-16, fresh overnight first touches WITH the move to the 08:24 pit open: 102 trades (16.1 a year), gross +$7.89, net -$3.71 a SIL; day-sum mean -3.90 (90% -61..+56), one-sided p 0.547. Halves -43.4 / +34.5; four of seven years negative; level-already-traded -31.06. Silver 2011-18 (described): -72.55 a trade.
- Described: positive on high-stress / high-VIX nights (+51 / +60 a trade), negative on calm ones; not counted, noted only.
- Autopsy: the metals monthly-level effect lives in the main session (rows 392 / 560); a first break overnight does not carry to New York. The overnight slot stays empty. Parked (one null).
