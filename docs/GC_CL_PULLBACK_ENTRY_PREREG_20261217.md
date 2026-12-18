# Gold and crude: after the big moment, get in on the pullback instead of chasing (row 681, FROZEN 2026-12-17 evening, before any outcome)

- **Why:** the user (12-17): 'how does one hop on that trend without getting on too late?'. Row 679: chasing the day's big moment (entry right after the burst) earned gold -0.027 / crude +0.020 R, stopped 41-43%. The anatomy book (look 1795, 2016-2025, descriptive): the median pullback in the next hour is about 60% of the burst. A trader waits for that pullback: better price, and the bursts that come all the way back are mostly stopped before (or without) a fill... the question is whether the ones that DO pull back half-way and then hold carry on.
- **Family / claim:** `gc_cl_pullback_entry_20261217`; script `scripts/edge_plan/gc_cl_pullback_entry.py` (imports row 679's moment code unchanged: `gc_cl_big_moment_ride.load / readings / events`).
- **The moment:** row 679's, unchanged (first 5-minute move of the day above the 80th percentile of the prior 60 sessions' biggest, pit hours, at least 30 minutes before the close). Burst start P0 = the close 6 bars before the entry bar, burst end P1 = the close of the last finished bar.
- **The entry:** a resting limit WITH the move at half the burst back: L = P1 - side x 0.5 x |P1 - P0|, snapped to the tick toward the trade's favour, live from the next bar for 60 minutes. Filled only when a bar trades THROUGH L by at least one tick (cv-070); fill price L. Not filled in 60 minutes = no trade.
- **Stop / exit:** stop at P0 (the burst's start) from the fill bar on; a bar that reaches both the fill and the stop is counted as filled then stopped at P0; a stop the market opens past fills at that bar's open (cv-030). No target: out at the close of the pit session's last bar.
- **Cost:** MGC 0.36, MCL 0.03 points; net R = (points - cost) / pit ADR20.
- **Window:** 2011-03-01 .. 2016-09-08 only (the anatomy's pullback description came from 2016-2025; these years are untouched by it). Nothing later.
- **The ONE counted test:** gold and crude POOLED, net R a filled trade > 0, centred stationary bootstrap p (trades in date order) <= 0.05, and both markets' means >= 0. Halves 2011-03..2013-12 / 2014-01..2016-09 described.
- **Beside, described:** each market alone; the chase entry (row 679's) on the SAME days, both all days and only the days the limit filled; fill rate; stop share; long / short; by year.
- **Power, stated before the run:** about 270 moments a market in these years, about 55% filling, so about 300 pooled trades; at the row-679-sized spread of 0.5 R a trade, an effect of +0.05 R is found about 1 time in 2, +0.03 R about 1 in 4.
- **Prior:** Claude's odds of a pass about 1 in 5 (the burst is 50/50 to carry on anyway; a better price is worth about 0.5 x burst / ADR20 ~ +0.03-0.05 R if direction stays a coin flip, minus the bursts that pull back further).
- **What a pass means:** a lead for a 2019-2025 look and a forward paper log; no live trading (COMEX / NYMEX data delayed).

## Result (look 1797, run once 2026-12-17 evening): NOT SHOWN, and worse than chasing

- Pooled: -0.047 R a filled trade (276 trades, p 0.98, 90% CI [-0.083, -0.009], halves -0.050 / -0.042).
- Gold: -0.071 R (145, $-7.74 a trade, 50% of moments filled, 66% of fills stopped). Crude: -0.020 R (131, $-2.43, 47% filled, 64% stopped).
- Beside: chasing on ALL moment days in these years: gold +0.004, crude +0.053 R; chasing on the days the pullback limit filled: gold -0.331, crude -0.222 R.
- **Reading:** in gold and crude a half-way pullback after a big burst is a sign the move is failing: two thirds of those fills go on to hit the burst's start. The moves that carry on mostly never come back to let you in cheaper. Waiting for the dip selects the failures.
- Post-hoc only (not a lead): the mirror image, 'still no half-way pullback after N minutes, then join', is an idea for its own prereg; it is not tested here.
