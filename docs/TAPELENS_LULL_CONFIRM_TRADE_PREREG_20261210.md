# Prereg (EXPLORE stage): the lull as a warning, the trade only after a confirmed direction (register row 443, 2026-12-10)

From the user's trading read, 2026-12-10, after row 442:
- "if lulls are happening that's the sign ... I know that moves happen during ordinary stretches ... but there is no sign there"
- "I would say wait for a confirmed change [of] direction or at least a few attempts with progress and then put on a trade"

Written before any outcome was read.

## Mechanism (who is forced, and when)
A long lull means almost nobody is trading aggressively. Row 442 found that a lull's box breaks within the hour in every RTH case, but the first break's side is a coin flip (decided by where price sits). The user's edge claim is about what comes AFTER: once one side starts making repeated progress out of the quiet, the traders who sat out (and any stops beyond the box) are forced to join, so a confirmed move out of a lull should carry further than the same confirmation at an ordinary time.

## Events
- **Lull:** row 442's events (`scripts/tape_state/long_lull.py` `find_events`).
  - Main: the mean Activity of the last 15 NQ 500-volume bars is at or below 25.
  - Reported: 10 and 20 bars.
- **The box:** the lull's high H, low L and midpoint M.
- **Sessions:** RTH events 09:35-15:30 ET (exits by 15:59:59) and Globex events, reported separately.

## Entry rules (both reported; whichever direction confirms first, one trade per lull, confirmation must come within 90 minutes)
- **A, "confirmed change of direction": break, hold, progress.**
  1. Price trades beyond the box (above H, say).
  2. It pulls back without closing back below M.
  3. It then trades above its post-break high.
  - Entry: a buy stop 1 tick above that high, filled 1 tick worse.
  - Stop: 1 tick below the pullback low.
  - Mirror image for down.
  - A close back past M cancels that side's attempt; the other side can still confirm.
- **B, "a few attempts with progress":** after the break, 3 separate bars each make a new post-break extreme, with no close back inside the box.
  - Entry: the next bar's open, 1 tick worse.
  - Stop: 1 tick beyond M.
- **Exit:** 60 minutes after entry, or the stop, walked on the tick store (a stop fills 1 tick worse, or at the print if worse; cv-030).
- **Costs:** one MNQ, $2 per point, $2 round trip.

## Comparisons
- **Control, the "no sign" case:** the same rules A and B on ORDINARY boxes. These are 15-bar windows whose mean Activity first rises to 40-60 (one per episode, same session windows), scored in three box-height bands set by the lull boxes' own height terciles. This way a lull box is only compared with an ordinary box of the same size.
- **Placebo, the direction:** the same entry moment and stop distance on the opposite side (cv-029).
- **Main number:** lull minus control, $ per trade, RTH, rule A, 15 bars.
  - A day-blocked 90% CI on the per-day means (`block_ci`).
  - Also reported: lull alone ($ per trade, day CI), the placebo share, and both halves.

## What a result means
- **A lean:** the lull trade is above $0 per trade AND above the control, each with t of at least 2. It holds in both halves and at 10 and 20 bars.
  - A lean earns ONE frozen confirm on tick-store days this test never read: Activity needs only trades, so 2025-01..2026-07 can be rebuilt from ticks. Frozen before running.
  - Only after that: a paper log.
- **Nothing:** parked, with the numbers.
- **My odds:** about 1 in 5 for the lull trade to beat the control. Confirmation entries give up part of the move, and the control should catch the same breakouts.
