# Pull-flurry audit (EXPLORE, no verdict), 2026-12-16

**What:** before registering the user's pull-flurry setup, look at how often it shows up and what price did next, buyer side and seller side, at levels defended before and elsewhere.

**Pattern (the user's charts of 12-07..12-10):**
1. A flurry of same-colour TapeLens pull triangles: the 3rd same-direction PULLED bar within 10 min, with the other colour at most a third as many.
2. The Activity bars drop: 3 bars at Activity %ile <= 25 within 15 min.
3. Price then leaves.

**Where:**
- AWAY from / THROUGH a defended level: row 607's swing level, 3+ turn-backs on 2+ sessions, made in an earlier session, within ADR20/6 of the price.
- EDGE: the triangles point away from the outer third of the last 2 h range.
- OTHER: everywhere else.

**Window:** the earliest replayed book days, 2026-07-10..2026-08-28. September to December stays unread for the registered test.

**Measured:** from the next bar's open after the quiet (or 15 min after the flurry with no quiet):
- the move in the triangles' direction at 30/60/120 min (ADR20 units and points);
- which of +/-0.25 ADR20 came first within 120 min;
- the drift of random bars as a baseline.

**Status:** description only. No test, no verdict, nothing is promoted from it. It shapes the prereg of the real test.

Script: `scripts/tape_state/pull_flurry_explore.py`. Output: `scratch/tape_state/flurry_explore/`.
