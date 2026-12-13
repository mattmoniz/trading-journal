# Row 462: fixed take-profit at +50 / +100 (and the full curve) on the fight trade, vs HOLD

**Frozen 2026-12-11 16:22 EST (from `date`), before any take-profit outcome other than the +20 figure (look 1284) was computed.**

## Why
User, 2026-12-11 ~16:20: "if 20 points doesn't get it done, then let's do 50 points or 100 points. I want to get to a point where we have a winning strategy and then build it from there."
Look 1284 showed that a +20 take-profit loses (RTH -1.36 a trade vs HOLD +0.44). The cause: +20 also caps the 23% of trades that run to a median of +110.
+50 and +100 cap fewer of those trades but bank fewer round trips. This test asks which effect wins.

## Population (fixed, same as row 460)
- The row 457 S entries, LEARN 2023-04..2025-06: 14,547 trades (RTH and Globex).
- Each entry is the open of the minute after the fight resolves, WITH the move out of the fight. The stop is the original stop (`stop_pts`).
- Costs: 1.0 pt fee + 0.25 slip on every exit.
- Script: `scripts/tape_state/take_profit_grid.py`. It reuses `managed_exits.walk_exits` conventions: the stop is checked first in each bar, and a gap through the stop fills at the open (cv-030).

## Exits
- **HOLD**: the stop or the session cut (RTH 15:58, Globex 09:29). This is row 460's E0.
- **TP(T)**: a resting limit at entry + T.
  - It fills at T only when a bar trades at least 1 tick beyond T.
  - It fills on a bar only if the stop was not hit in that same bar; when both are hit in one bar, the stop wins (conservative).
  - A gap open beyond T fills at T (no credit for the gap).
- **Named targets (primary, the user's):** T = 50 and T = 100 points.
- **Descriptive curve (no pass or fail):** T = 20, 30, 40, 75, 150 and 200 points, and T = 0.10, 0.15, 0.20, 0.30 and 0.40 x ADR20.
- **Two-lot runners (descriptive, row 460 queue item b):** lot A takes TP(T); lot B either (i) holds, or (ii) moves its stop to entry once lot A fills. T = 20 and 50. Reported per lot (the 2-lot total / 2).

## Controls
- **Random direction:** the same entries, the same bar, the same stop distance and the same exits, with the side drawn at random (seed 462). cv-029 requires this, because a take-profit with a stop is an asymmetric bracket.
- **Baseline:** HOLD on the same trades, computed in the same pass (hr-041).

## Tests (LEARN, one look, Holm over 2 x 2 = 4)
- **X1(T), T in {50, 100}:** mean of [TP(T) - HOLD] per trade, day-blocked CI, stationary bootstrap p. Done separately for RTH and for Globex (hr-002). The 4 p-values get Holm at 0.10.
- **X2(T):** [TP(T) - HOLD] minus the same difference on the random-direction arm. The edge has to come from the entry's direction, not from the bracket's shape.
- **Net:** TP(T) on its own, mean per trade with a day-blocked CI.

## Pass marks
- **A named T passes in a session** if all of these hold:
  - X1 Holm p < 0.10 with a positive mean;
  - X2 is positive with p < 0.10;
  - net per trade is > 0 with the CI lower bound > -0.5 pt;
  - both chronological halves of LEARN show net > 0.
- **The gate:** if anything passes, one look on CHECK 2025-07..2026-12-10 (the row 459 gate trades, already reused and declared so), for the single best passing (T, session). That look needs net > 0 and TP - HOLD > 0.
- **If nothing passes:** the curve is reported as the shape of the trade's payoff. The result feeds the departure entry (row queue a), where the pass mark becomes "the entry's own +T hit rate clears the break-even rate at T".

## What would change my mind
If +50 or +100 is positive but HOLD is not, the cap works only because it trims the late round trips; the halves check guards against that being a single-regime effect.
If the random-direction arm shows the same gain, the gain is the bracket's shape, and the trade has no direction in it.

## Results
(appended below after the run, never edited above this line)

### Result, look 1285 (2026-12-11 about 16:24 EST): NOT SHOWN, no gate spent
- HOLD reproduces row 460's E0 exactly on all 14,547 trades (asserted in the script).
- Every fixed target loses about the same, and so does the random-direction control on the same bracket:

| Target | RTH net | RTH random | RTH reach | RTH break-even reach | Globex net |
|---|---|---|---|---|---|
| HOLD | +0.44 | -0.40 | | | -1.97 |
| +20 | -1.50 | -1.69 | 55.9% | 59.2% | -2.06 |
| +30 | -1.56 | -1.71 | 45.4% | 48.2% | -1.78 |
| +50 | -1.55 | -1.54 | 32.2% | 34.3% | -1.92 |
| +75 | -1.72 | -1.72 | 22.2% | 23.9% | -1.90 |
| +100 | -1.51 | -1.37 | 16.4% | 17.6% | -1.87 |
| +150 | -1.29 | -1.21 | 8.5% | 9.3% | -2.55 |
| +200 | -1.15 | -0.97 | 4.9% | 5.5% | -2.23 |

- ADR-sized targets (0.10-0.40 x ADR20): RTH -1.35 to -1.73.
- Named tests:
  - RTH +50 minus HOLD: -1.99 (CI -4.88 to +0.46). RTH +100: -1.95 (CI -4.58 to +0.23).
  - Globex +50 / +100 minus HOLD: +0.05 / +0.10. Net is still -1.92 / -1.87.
  - X2 (vs random) is negative in all four. Nothing passes.
- Two-lot runners, per lot, RTH:
  - +20 lot plus a holding lot: -0.53. +50 lot plus a holding lot: -0.55.
  - Lot B moved to breakeven instead: -1.03 / -1.12.
- **Reading:**
  - The size of the target is not what's losing. At every size the hit rate is 1-3 points under the break-even rate, and a coin-flip direction does the same.
  - These entries carry almost no direction: HOLD beats random by about 0.8 pt in RTH. So any fixed bracket nets about minus the costs.
  - The fix has to come from the entry: the departure test, which is next.

### Describe-only follow-up, look 1287 (`scripts/tape_state/giveback_anatomy.py`): why trades in profit come back
- **The three groups are the same for coin-flip entries.** Real 44.1 / 33.2 / 22.8%; random 44.5 / 32.7 / 22.8%.
- **At the +20 moment, nothing separates the give-backs from the keepers except the clock.**
  - Hour of day: 28% kept in the earliest fifth vs 66% in the latest. Minutes to +20: AUC 0.58.
  - Random entries show both effects too: it is time left before the cut, not direction.
  - With/against the day, room left, volume pace, distance from the open, side, stop size and ADR are all AUC 0.46-0.53.
- **Keepers:**
  - median peak +109.5;
  - median deepest pullback 65 pt;
  - 49% go back below 0 after reaching +20;
  - 69% give back half their peak at some point.
- **Give-backs:** median peak +42; peak at 15 min; stop 24 min later.
- Claim: giveback_anatomy_20261211.

### Erratum (2026-12-11 evening, outside reviews)
- **Limit-target fills were charged twice:** they needed a tick through AND paid the 0.25 exit slip. That is about 0.25 pt too harsh on target fills.
- **The opposite-side comparison** (2 x random - real), RTH:

| | Real | Opposite side |
|---|---|---|
| +20 | -1.50 | -1.88 |
| +50 | -1.55 | -1.54 |
| +100 | -1.51 | -1.24 |
| HOLD | +0.44 | -1.24 |

- **The HOLD gap is the 2023-25 long drift:** longs +0.95 vs the opposite short -4.40; shorts -0.16 vs the opposite long +2.50.
- **Verdict unchanged.**
