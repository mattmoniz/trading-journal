# Depth walls on ANY timeframe, distances scaled to the market's speed (crude / gold, then NQ) — explore design — 2026-12-16 15:45 ET

Family `wall_any_tf_20261216`. Builds on row 620 (docs/WALL_AGE_PIVOT_EXPLORE_20261216.md) and row 621 (docs/WALL_RETEST_FORWARD_PREREG_20261216.md, frozen fixed-tick forward rules, untouched by this).
Written BEFORE any outcome of this design is read.

## Why (the user, 2026-12-16)
"this might be something that we have to revisit different timeframes to spot it. I don't trust that it's gonna stay the same time frame all the time." Gold walls only showed on a
30-min chart; crude on 500V / 5-min. A fixed timeframe and fixed-tick distances (row 621) cannot follow a market that speeds up or slows down.

## Design
- WALLS FROM THE USER'S OWN CHARTS: from the 10-second max-size grid (scripts/tape_state/wall_chart_grid.py) rebuild Sierra's Market Depth Historical Graph at 5-min and 30-min
  (and 500V once CL / GC volume bars are built from the local .scid files; no download). A price SHOWS on a timeframe at a bar when its bar-max size >= 60% of the largest bar-max
  over the visible window (the prior 150 bars, the user's screen; brightness rule from the Sierra doc). A wall = a run of bars where it shows (gaps of <= 1 bar allowed); each wall is
  tagged with the set of timeframes it shows on (5 only / 30 only / both / 500V ...) and how many times it re-appeared (flashes).
- DISTANCES IN THE MARKET'S OWN UNITS: U = the median 30-min high-low range over the prior 24 h (causal, 1-s mids). Near = 0.25 U, pull-away = 0.5 U, first passage +/- 0.75 U
  within 2 h. Same entry logic as A3 (approach -> push off the closest point -> enter away from the wall), numbered by test; mirror ghost control (the level the same distance on
  the other side of price, not showing as a wall on any timeframe then).
- DESCRIBED (no carry, no verdict on 4-6 days): wall vs ghost by timeframe set x test number, the speed of the market (U tercile), wall size vs neighbours; crude and gold separately.
  NQ is mapped the same way only as a description beside (its own frozen row 620 check is separate).
- Any lead found here gets its own frozen forward rule on NEW recorded days (as row 621), never judged on these days.

## Amendment A1 (2026-12-16 15:49 ET, after a counts-only dry run, before any outcome)
At >= 60% of the visible max almost nothing qualifies (one giant order sets the scale; crude 141 5-min walls in 3.5 days lasting one bar, 2 entries). The user's own crude box
was DIM lines that lasted. So a price SHOWS when its bar-max is > 10% of the visible max (above the near-black Range 0) and a wall needs >= 3 showing bars in a row; it is live from
the end of the 3rd bar. Everything else unchanged.

## Result (2026-12-16 15:50 ET, look 1666; described, tiny)
U needs a day of history, so crude has 3 days (U 30-39 ticks), gold 2 days (U ~94 ticks). fp = +1 went 0.75 U further first. Wall vs ghost:
- crude all +0.154 (78) vs +0.048 (62); 2nd test +0.200 (10) vs -0.200 (5); walls live on BOTH 5 and 30-min +0.600 (5); 30-min only -0.062 (16); 5-min only +0.175 (57).
- gold all +0.087 (378) vs -0.025 (276); BOTH 5 and 30-min +0.429 (21), 2nd+ test +0.500 (12) vs ghost +0.118 (68); 30-min only -0.145 (110); 3rd+ test -0.125 (32).
- flashes (2nd+ appearance at that price) no better than first appearances (gold first appearance +0.383 (107) vs flashed -0.030 (271)).
Lead to watch: walls showing on BOTH timeframes. Frozen as forward rule M below (registered row 622), judged only on new days.

## Re-run with all 4 days (2026-12-16 15:52 ET, look 1667; speed unit from the stitched 1-min bars, so no day is lost; forward rule M keeps its frozen unit)
- crude (U 33-42 ticks): 1st test -0.096 (157) vs ghost -0.039; 2nd test +0.200 (35) vs -0.333 (15), 3 of 3 days; 3rd+ +0.267 (15) vs -0.333 (6); BOTH timeframes +0.400 (10).
- gold (U 95-156 ticks): BOTH timeframes +0.643 (42) vs ghost -0.108 (575), 3 of 4 days, +$58.74 / MGC; both + 2nd+ test +0.643 (14); 30-min walls +0.218 (197); 5-min-only
  retests -0.234 (94), 0 of 4 days. Same direction as look 1666 for both-timeframe walls; crude retests agree with row 621's fixed-tick version.

## Forward rule M (frozen 15:50 ET, before any day after 2026-12-16 is recorded)
Entries exactly as this script (A1 walls, U-scaled near / push / +/-0.75 U, 2 h) on walls live on BOTH 5-min and 30-min at the entry, any test number, crude and gold; ghosts = all
ghost entries of that market and day. Unit = market-day: wall mean fp minus ghost mean fp (market-days with both). Judge when there are >= 20 such market-days from 2026-12-17:
one-sided t over market-days p <= 0.05 and wall mean $ > 0 -> CONFIRMED (Sim1 on the user's word); p <= 0.10 -> LEAN; else NOT CONFIRMED (no paper log).
Run: scripts/tape_state/wall_any_tf.py --forward (refuses before 20 market-days; logs family wall_any_tf_forward_20261216).
