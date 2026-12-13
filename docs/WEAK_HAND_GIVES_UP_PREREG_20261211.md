# The weaker hand gives up: a side's volume burst far beyond its own running SD, then done (row 450) — pre-registration

Family / claim: `weak_hand_gives_up_20261211`. Script: `scripts/tape_state/weak_hand.py`. Frozen 2026-12-11 07:45 ET, before any outcome is read.

## The user's read (2026-12-11 ~07:40 ET)
"Take a square root of the variance as you go ... on the volume, to notice a difference in certain ticks, to kind of figure out where they're
about to send this thing over the hill and win the trade, either going up or going down, when the weaker hand is giving up and at which point it's done."

## Data
- NQ ticks 2023-04..2026-12. The eligible days and the LEARN (first 2/3) / CHECK (last 1/3) split are the same as rows 446-449.
- ADR20 and levels from `tug_of_war.load_days()`. VIX1D prepared flag as in row 447.

## Measure (causal)
- Ticks are bucketed into 5-second bars of buy-aggressor and sell-aggressor volume, with high / low / last.
- For each side, an EWMA mean and variance of the 5-second volume (half-life 15 minutes, empty bars count as 0).
  - z = (this bar's side volume - mean) / sqrt(variance), using the values BEFORE this bar.
  - The first 30 minutes of each session are warm-up only.
- **SURGE (sellers, mirror for buyers):** a bar with z_sell >= Z, the sell share of the bar >= 0.6, and a bar close <= its open.
- **DONE:** within the next 2 minutes, the first point where z_sell has been < 1 for 3 consecutive bars (15 s).
  - If that does not happen within 2 minutes, no event.
  - The surge window is from the surge bar to the done bar. `extension` = how far price went beyond the surge bar's low after the surge bar, in ticks.
- **Event:** the done moment. The winner = the other side: sellers gave up -> LONG. One event per side, then 5 minutes of cool-off.
- **Entry:** the first trade at least 250 ms after the done bar ends, + 1 tick.

## Outcomes
- Primary: the stop-free oriented move at +15 minutes / ADR20 (also +5 and +30).
- Trade (reported):
  - Stop = the surge window's extreme - 1 tick (filled no better than 1 tick beyond); exit at 30 minutes or the session cut.
  - No target. MNQ $2/pt, $2 round trip.
  - Placebo = the opposite side with the same stop distance.

## LEARN choice and CHECK
- Grid per session, 3 x 2 x 2 = 12 cells:
  - Z in {3, 4, 6};
  - extension any, or <= 2 ticks (the burst failed to push price further);
  - at a major level (the surge extreme within 0.05 ADR20) any, or required.
- Choose the cell with the highest mean +15 min oriented move, with at least 150 LEARN events. Freeze it, run once on CHECK.
- PASS (WATCH bar), per session: the CHECK mean oriented +15 min move > 0 with day-blocked t >= 2, both CHECK halves > 0, and the trade's $
  mean > 0.
- The continuation reading (the surging side wins) is the same numbers with the sign flipped. If LEARN shows the negative best, that is reported
  as a description, but the frozen test is the user's direction (the other side wins).
- VIX1D prepared vs not, and the hour of day, are reported inside the chosen cell (described only).

## Prior
Fixed-size exhaustion / absorption bars (rows 144, 427, 439, 444) were flat or negative. New here:
- each side scaled by its own running SD at tick resolution;
- the explicit DONE moment.
