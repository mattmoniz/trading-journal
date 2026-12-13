# Prereg (EXPLORE stage): the turn signs only where the market turned before (register row 444, 2026-12-10)

The user, 2026-12-10, after rows 442/443:
- "I just feel like these are negative because you're firing them too much too often. Same with the exhaustion and delta flip"
- On what makes a setup worth taking: "looking at turning points where the market is pausing or turned there before (a pivot or defended level)"

Earlier the same evening: "if you get exhaustion followed by a delta flip a few bars later at a known market level, that's a nice setup".

Written before any outcome was read.

## Mechanism (who is forced, and when)
A price where the market turned before holds resting orders and stops from the people who traded that turn.
- When price comes back there and the push runs out, the late aggressors are trapped at a defended price and have to unwind:
  - exhaustion: an outsized bar into the level,
  - then a delta flip: the other side takes over,
  - or a lull: nobody left pushing.
- A level that has turned price more than once should hold more often.

How this differs from what was tried:
- Rows 144 and 427 used reference levels (IB, VWAPs, prior day) and a delta-only exhaustion.
- This uses the market's own prior turning points, an outsized PRICE bar as the exhaustion, and a dose-response test on how many times the level turned price before.

## Definitions (NQ 500-volume bars, all causal)
- **Pivot:** a swing high is a bar whose high is the highest of the 10 bars on each side; a swing low is the mirror.
  - A pivot is known only 10 bars after it, and is usable from then on.
  - Pivots come from the current trade date and the previous 2.
- **Zone:** pivot price ± a band, where the band = 0.25 x the average true range of the last 20 bars at the time of the touch.
  - Resistance = prior swing highs (price coming up into them). Support = prior swing lows (price coming down into them).
- **Defended count:** the number of distinct prior pivots of that type inside the zone: 1, or 2 or more.
- **Touch episode:** from the first bar that enters a zone, for up to 10 bars, while price stays within 2 bands of the pivot. Then 30 minutes pass before that zone can be touched again.
- **Signs inside the episode:**
  - **EXH:** a bar moving INTO the zone whose range is at least the mean + 2 standard deviations of the last 100 bars' ranges.
  - **FLIP:** within 1-5 bars after the EXH bar, a bar whose delta (ask volume minus bid volume) has the opposite sign, with one-sidedness at or above the 50th percentile.
  - **LULL:** 5 consecutive bars with a mean Activity at or below 25.
- **Groups:**
  - EXH+FLIP (the user's setup).
  - LULL.
  - NONE: touches with no sign. This is the control. Its entry is at the close of the episode's 3rd bar.

## Trade (identical for every group)
- **Entry:** the next bar's open after the sign completes (or the control's 3rd bar), AWAY from the zone (short at resistance, long at support), 1 tick worse.
- **Stop:** 1 tick beyond the furthest price the episode reached beyond the pivot.
- **Exit:** 60 minutes, RTH by 15:59:59, walked on the tick store (cv-030).
- **Costs:** MNQ $2 per point, $2 round trip.
- **Position limit:** one open position per group.
- **Placebo:** the same moment and stop distance, on the other side.

## What is reported (RTH and Globex separately)
- Per group, and per group by defended count (1 vs 2 or more):
  - trades per day, $ per trade, win %, % stopped,
  - the day-blocked 90% CI (`block_ci`),
  - the placebo share,
  - both halves.
- **Main comparison:** EXH+FLIP minus NONE (per day, day-blocked CI), RTH.

## What a result means
- **A lean (watch bar):**
  - EXH+FLIP or LULL makes money AND beats NONE, each with t of at least 2, in both halves.
  - It must ALSO line up: 2+ defended does better than 1 defended, which does better than NONE.
  - Then ONE frozen confirm on unread tick-store days (2025-01..2026-07; everything here needs only trades), frozen before running, then paper.
- **Nothing:** parked, with the numbers.
- **My odds:** about 1 in 5 that the user's setup clears the watch bar here. Reversal-at-a-level trades have repeatedly come out flat before costs; the prior-pivot location and the dose-response are what is new.
