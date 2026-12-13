# Prereg (LEARN then CHECK): what separates turns that work from turns that fail at prior pivots (register row 445, 2026-12-10)

The user, 2026-12-10 ~21:05, after row 444 (exhaustion + flip at prior pivots, NOT SHOWN):
- "these are real patterns but we need to figure out the proper shapes"
- "I want you to compare the pattern when it works vs when it doesn't and figure out what's different and how to make it work based on all the factors we know"

Written before any outcome was read. Row 444's results (look 1197) were read only as group averages, not by feature.

## Candidates (NQ 500-volume bars, the 97 replayed days 2026-07-24..12-09)
- **Touches:** every touch episode of a prior 10-bar swing pivot, with the same definitions as row 444 (`scripts/tape_state/pivot_turn.py`: zone ± 0.25 x ATR20, 30-minute zone cooldown).
- **Two entry kinds, each learned and checked separately:**
  - **TOUCH:** the close of the episode's 3rd bar, for every episode that lasts 3 bars.
  - **EF:** the bar after a FLIP that follows an EXH (the user's setup).
- **Direction:** the fade is AWAY from the zone. RTH and Globex are kept separate.

## Factors (all measured with bars up to the entry bar only, hr-020)
Each factor is oriented so that + means "should favour the fade".
- **Level:**
  - defended count,
  - pivot age (bars),
  - pivot from today vs earlier days,
  - the poke beyond the pivot (in bands),
  - where the entry close sits relative to the pivot (in bands).
- **Approach (10 bars before the touch):**
  - the size of the push into the level (/ ATR),
  - mean Activity,
  - mean one-sidedness,
  - whether the push runs with or against the prior 60-minute run.
- **Signs inside the episode:**
  - EXH present, and the largest range z-score,
  - FLIP present,
  - TOOK / PULLED bars into the level,
  - ABSORBED-against-the-push bars,
  - a refill dash of the defending side within the zone.
- **Book:**
  - the defending side's resting size vs the other side at entry (log ratio),
  - the Book Fuel flow summed over the episode,
  - the pulled share on big bars into the level.
- **Last 3 bars:** mean Activity, and delta oriented to the fade.
- **Context:** time of day, ATR20 (points).

## Labels (stop-free first, because row 444 showed the fixed stop decides almost everything)
- **Main label:** the fade-direction move from the next open over 30 minutes, in ATR20 units.
- **Also:**
  - 15 and 60 minutes,
  - MAE (the worst move against) before the move reaches +1 ATR,
  - whether +1 ATR came before -1.5 ATR.

## LEARN (first 2/3 of the days, by date) then CHECK (last 1/3, never used for learning)
On LEARN, for each session and entry kind:
1. Each factor's rank correlation with the main label, by quintile. A factor is KEPT only if its correlation has the same sign in both halves of LEARN and |rho| is at least 0.05.
2. **Score** = the sum of the kept factors' percentile ranks (each with its sign), equal weights. No fitted weights, so nothing to overfit beyond the selection itself.
3. **Stop rule from LEARN:** among fades that reached +1 ATR within 60 minutes, the 80th percentile of the adverse move first. That gives the stop distance beyond the entry, in ATR.

On CHECK (frozen recipe):
- The main label by score tercile (top vs bottom, day-blocked).
- A trade on the TOP tercile only: next-open entry, the learned stop, a 60-minute exit, MNQ costs, walked on ticks, with an opposite-side placebo.
- The same trade on ALL candidates, as the baseline.

## What a result means
- **A recipe worth a confirm:** on CHECK, the top tercile beats the bottom (t of at least 2) AND the top-tercile trade is positive after costs (t of at least 1.5, since CHECK is short).
  - Then ONE frozen confirm on unread tick days 2025-01..2026-07, using only the factors that need no book (the book factors exist only on these 97 days, so they are judged forward).
  - Then paper.
- **Nothing:** the factor table still says what differs, and it is reported as description, not a rule.
- **My odds:** about 1 in 4 for a CHECK pass. The danger is that what differs on LEARN is luck, which is exactly what CHECK catches.
