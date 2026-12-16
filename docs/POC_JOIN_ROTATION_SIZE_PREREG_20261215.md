# Prereg: POC rotation join at different ROTATION SIZES, scaled to the day's range (register row 582)

Frozen 2026-12-15 12:33 ET, before any run. Family / claim `poc_join_rotation_size_20261215`. Script `scripts/edge_plan/poc_join_rotation_size.py`. 4 counted tests.

## The user's idea (2026-12-15 ~12:32)
"Or you could change ... the set-up itself by maybe extending the rotational size as fits, so maybe we have different types of POC rotation joins, ones of 65, ones whatever point would work."

## Why
- The live detector is `detectSignalEvents(65, 'standard', theta, ..., 'fixed')`: the leg must swing 65 points, whatever the day.
- Row 318 (the live function at 0.22% of price, 10 years): +0.012 per fire on the recipe, under the 0.05 floor. At the live exit it is about $0.50 a trade.
- Row 581 (12:34): no day-context reading separates good fires from bad.
- A rotation scaled to the day's own range ("as fits") keeps the same structure on quiet and wild days.
- A bigger rotation is a bigger auction swing returning to fair value, and may be a different, stronger trade.

## Variants (frozen; nothing else is run)
- The live function `detectSignalEvents` (pocRotationService.js, via `good_list_r2b.poc_events(B, r_of_adr=k)`), 'fixed' mode, with R = k x that session's ADR20.
  - ADR20 = the mean full-session range of the 20 sessions before, so it is known at the session start.
- k in {0.035, 0.07, 0.14, 0.28}, a doubling ladder.
  - At today's full-session ADR20 of about 910 that is about 32 / 64 / 127 / 255 points, so k = 0.07 is today's 65-point setting.
- Theta (tolerance) and everything else as in row 318.

## Outcome and test (row 317 / 318's recipe, unchanged, via `good_list_r2.stat`)
- Entry at the next bar's open, in the setup's own direction, first passage +-0.25 ADR20 within 120 min (`V.rides`).
- Counted: each k two-sided against 0, day-blocked (`V.p_one`), Holm 0.10 over the 4.
- **A k SURVIVES** if all of these hold:
  - Holm < 0.10;
  - |effect| >= 0.05 (row 317's floor);
  - the effect has the same sign in both halves (split at 2021-01-01);
  - dollars > 0 at ADR 637.9.
- Beside (described):
  - the live exit shape (stop 0.04 ADR20, 60 min; `live_exit_each`);
  - a size-matched exit, stop 0.5k ADR20, out at 60 / 120 min;
  - cash vs overnight;
  - fires per session;
  - 2023-25 alone;
  - for the best k, the top-5-days share and three chronological thirds (hr-045).

## If one survives
- Nothing live changes.
- The new size goes on the watch list as a forward paper tracker; the detector's SHADOW logging needs a second R before that.
- Promotion is the user's word.

## Odds, given before the run
- The recipe's floor is 4x row 318's effect, and two days of related tests found nothing on 'when'.
- My estimate is about 1 in 6 that any size survives.
