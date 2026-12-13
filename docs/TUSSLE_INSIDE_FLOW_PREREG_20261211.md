# Order flow INSIDE the tussle: when one side is clearly winning inside, does price leave on that side? (prereg, row 467)

**Frozen 2026-12-11 21:54 EST**, before any outcome below was computed.

## The user's words
- "Where do I get in? This is where I need your order flow ... what is the order flow doing? What's the math? What are my probabilities of this thing taking off?"
- Row 466 option 1, chosen 2026-12-11: "get in while still inside if order flow is clearly one-sided."

## Why now
Row 466 found that when price LEAVES a tussle, order flow agrees with the exit 79-95% of the time, so agreement at the breakout says nothing. Any information has to come earlier, while price is still inside.

Row 453 T1 entered inside the box on a fitted score: it lost in both windows. Its stored diagnostic says the strong read matched the eventual break side only about 21% of the time. That figure was seen BEFORE this prereg. It motivates testing both sides below, and it means a result against the read is NOT independent of row 453 (the same boxes). Such a result would need forward days to count.

## Events (fixed; no outcome used anywhere in the definitions)
- **Boxes**: row-453 contested boxes, the stored in-box minute rows in `scratch/tape_state/back_break/{confirm,discover}_v2_hazard.parquet`.
  - CONFIRM: 2016-09..2022-12.
  - DISCOVER: 2023-03..2026-12 minus the sealed window 2025-05-17..2026-06-14.
  - RTH and Globex are reported separately.
- **"One side clearly winning inside"** at in-box minute t, using up-signed measures computed from ticks before the end of minute t:
  - all three agree in sign: `OI_EP` (who hit harder over the box), `ROUNDS` (staircase of higher lows or lower highs: who is gaining ground), `EDGE` (pressure on the top vs the bottom edge: whose resting orders are being eaten);
  - AND each |value| is at or above the 2/3 quantile of its own |value| over all in-box rows of that session type. The quantiles come from both windows pooled; they are feature-only, with no outcome.
  - The read side is the shared sign.
- **One event per box**: the FIRST qualifying minute.
- **Entry**: the next minute's open, which must still be inside [lo, hi]; otherwise there is no trade. We pay 1 tick of slippage plus 1 pt round trip.

## Primary statistic (P1, direction)
- Among events whose box later breaks: the share that break on the READ side, compared with 50%.
- Day-block bootstrap (mean block 5 days, 4000 reps), two-sided, each session separately.

## Money tests (8, Holm at 0.10, one-sided > 0)
- Side: the READ side, and AGAINST the read (the row-453 clue). 2 sides × 2 brackets × 2 sessions.
- Stop: past the far edge of the box by the box buffer (lo − b for a long, hi + b for a short): "where the other side would have won".
- Target, sized to the day's expected range (E = ADR20 from prior days only):
  - B1 base: entry ± 0.10 E, exit by 90 minutes;
  - B2 gold: entry ± 0.30 E, hold to the session cut.
- **Pass**: Holm-adjusted p ≤ 0.10, mean > 0 in CONFIRM and in DISCOVER separately, and the mean beats the same structure on the other side.
- **Watch**: mean > 0 in both windows but Holm not met. That leads to a forward log only.

## What follows
- A READ-side pass leads to a forward log on live days, then a paper decision.
- An AGAINST-read pass is NOT confirmable on these boxes (it is the row-453 clue). It goes to a forward log only, framed as "the side that looks like it's winning inside is getting trapped".
- A null on both counts as a powered null for "inside-the-tussle flow calls the side", if the MDE is ≤ 0.015 ADR20.

One look. Nothing is wired live.

## Amendment G (2026-12-11 21:56 EST, AFTER the look-1297 result; describe only, look logged)
P1 came out at 74.5% RTH and 73.1% Globex on the read side. cv-137 says a "predicts the side" hit rate can be geometry: price already near the edge it breaks.

The geometry control:
- Over ALL in-box minute rows of both windows (same sessions), take the break-side rate for the side of the box centre that price sits on (POS = close position in the box), in POS deciles.
- Each event's expected "geometry only" rate is the rate of its own signed-POS decile.
- Report the events' observed rate minus the geometry-expected rate, with a day-block CI.

Also described: the RTH B1 read-side money broken into wins, stops and time exits, with average distances.
