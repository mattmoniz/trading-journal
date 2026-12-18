# Busy pushes come back, quiet pushes keep going? A nine-market MAP (EXPLORE, described only) — 2026-12-16

Family `busy_push_map_20261216`. Script `scripts/edge_plan/busy_push_map.py`. Written BEFORE any outcome is read.

## Why
The user (2026-12-16): "I feel like you dismiss things a little too quickly ... lean on the volatility speed idea ... bigger picture items and smaller picture items".
The same sign has now shown three times, each parked alone as a small pass/fail:
- Row 276 (look 834, NQ/ES 2019-12..2025-05): busy + persistent CUSUM moves REVERSED over 120 min (-0.0076 ADR20 gross), quiet + choppy moves CONTINUED (+0.0081), both markets.
- Row 277 (look 835, 2026-06..11): the busy cell reversed again (-0.0089); weak power.
- Pull-flurry explore today (look 1639): flurries with no quiet after = 1.25x size, 38% went its way; with quiet = 57%.
Mechanism to look for: a busy push is late, crowded or forced traders arriving all at once (stops, margin, a fund's clock) — the move overshoots and gives back;
a quiet push is patient size moving price without a crowd — it keeps going. Volatility is the big-picture input; the push's busyness is the small-picture input.

## What is mapped (no counted test, no verdict)
- Nine markets, stitched front month 1-minute (scratch/stat_model): NQ ES RTY ZN 6E 6J GC CL SI. Window 2016-09-09..2020-12-31 ONLY (RTY from 2017-06).
  2021-01..2025-05-16 is kept for a later registered check (NQ / ES there were already read in row 276's related family; the other seven are fresh).
  The sealed year and everything after 2025-05-16 never load.
- Decision points: every half-hour boundary (bars stamped at their start, cv-118: the price at boundary t is the close of the bar stamped t-1).
- Push m = (price at t - price at t-30) / ADR20 (prior 20 sessions' mean full-session range, causal). A push is BIG when |m| is above the 80th percentile of
  the prior 250 sessions at the same half-hour (causal), VERY BIG above the 95th.
- Busyness b = volume in the push's 30 minutes / median of the prior 20 sessions' volume at the same half-hour (causal). Thirds of b are cut per market
  on its own big pushes (descriptive).
- Outcome: the move over the next 30 / 60 / 120 minutes signed by the push (+ = kept going), in ADR20, same contract, gross; each market's 2-tick
  round-trip cost in ADR20 is printed beside it. Day-clustered standard errors (one mean per session first).
- Split by ET clock block: Asia 18:00-03:00, Europe 03:00-09:30, US 09:30-16:00 (16:00-18:00 dropped).
- Controls printed beside: all half-hours (no size filter) by busyness third.

## What would make it a lead worth a registered test
The busy-minus-quiet gap negative in most markets (not just NQ/ES), in both 2016-18 and 2019-20, with a reason for where it is strongest.
Then: one frozen rule on 2021-01..2025-05-16 for the markets not read there, and paper log. If it is NOT there: say where it was nearest and what size the data could have seen.

## Result: see register row 613 (map look 1648; check look 1649 NOT CONFIRMED). Claims busy_push_map_20261216, overnight_busy_push_20261216.
