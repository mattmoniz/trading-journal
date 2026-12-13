# Prereg (EXPLORE stage): does a LULL in the Activity pane mark a turn? (register row 441, 2026-12-10)

Asked by the user 2026-12-10, watching the TapeLens Activity pane on the 500-volume chart: "when there is a lull of shorter bars that seems to be somewhat of a turning point for price; it's a lull followed by a myriad of 2-3 tall bars, and maybe more lulls if price is trending down". Written before any outcome was read.

## Mechanism (who is forced, and when)
A run is fed by traders who must keep trading in its direction (momentum and stop-outs). When the bars slow to a crawl, that forced flow has dried up. The side that was waiting can then take over: a turn. In a down-move, a lull may instead be only a pause before the next fast leg, which fits the user's own read that down-moves are fast and up-moves grind.

## Events (NQ 500-volume bars, `scripts/tape_state/states.py`)
- **Lull:** 3 or more consecutive closed bars with Activity at or below 25. Activity is the bar-speed percentile against the same time of day, which is the dotted 25 line in the pane.
- **Event:** the lull's last bar. Entry is the next bar's open. One event per lull.
- **Prior run:** the price change over the 60 minutes before the lull began. Its sign is the run's direction.
- **Sessions:** RTH (09:35-15:45 ET event bars) and Globex (18:00-09:25), reported separately.

## Measure (raw move, no stop or target)
- **Move:** in the prior run's direction, from the next open to the close 10 and 20 bars later. RTH ends at 16:00.
  - Negative means price turned.
- **Baseline:** every non-lull bar on the same days, with the same 60-minute prior run and the same forward measure. That captures how a 60-minute run normally carries on.
- **Main number:** lull minus baseline, per day, with a day-blocked 90% CI (`block_ci`).
- **Also reported:**
  - Size of the next move (abs) against baseline, to check the "tall bars after" part.
  - Up runs vs down runs, split.
  - Prior-run size, by terciles.

## Windows and what a result means
- **EXPLORE:** the 97 classified days, 2026-07-24..2026-12-09. Pure ticks would do (Activity needs no book), but these days are already built.
- **A lean:** lull minus baseline at H 10 with abs(t) of at least 2, the same sign at H 20, and the same sign in both halves of the window. That earns ONE frozen confirm on tick-store days this test never read, chosen and frozen before running. Nothing trades on the explore result.
- **Nothing:** parked, with the numbers.
- **My odds:** about 1 in 4 for a lean at the explore stage. Turning points are the hardest thing to time; the move-size half ("tall bars after") is more likely to show up, since busy and quiet stretches alternate.
