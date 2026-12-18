# Row 610: price stretched past its VIX1D move by late morning: does it come back? (FROZEN before any outcome was read)

**The user, 2026-12-16:**
- "can we determine or assert that based on the overall day's expected move that we know with the Vicks 1D and then apply based on how much the market has moved already ... we can determine the direction?"
- Then: "Yeah, run it because there might be an angle that we're not necessarily looking at correctly here".

**Prior:** row 483 (12-13) used the stat book's own range, not VIX1D. Going WITH the new extreme once the range passed its mean + 1 SD made NQ +$12 a trade (not shown). So this test expects no comeback. It is run because VIX1D is a different, forward-looking yardstick.

## 1. Rule (ES and NQ 1-minute bars, `scripts/edge_plan/vix1d_stretch.py`)

- **Expected move E (points):**
  - The prior cash close x VIX1D / 100 / sqrt(252).
  - VIX1D = the last close published BEFORE the trade date (`scratch/iv/iv_daily_VIX1D.csv`; its 16:15 close is the next day's forecast). VIX1D is an S&P 500 index, so ES uses it as is.
  - NQ multiplies it by beta = the std of NQ cash close-to-close returns divided by ES's, over the prior 60 sessions (needs 40 or more).
- **Stretch U at decision time t (11:00 and 13:00 ET):** (the open of the t bar minus the 09:30 open) / E. A signed share of the day's whole expected move already travelled.
- **STRETCHED:** |U| >= 1.0 (price has already travelled the full implied one-day move from the open). The cutoff is the idea's own unit: the implied move itself.
- **Trade AGAINST the stretch** (the comeback): short if U >= 1, long if U <= -1.
  - Enter at the t bar's open; exit at the close of the 15:59 bar. No stop and no target: the test measures the rest-of-day move.
  - Cost: NQ 6 ticks, ES 3 ticks.
  - Measured in ADR20 units (full-session ADR20, prior 20 sessions) AND in points at today's range.
  - Old-era ADR units inflate a fixed cost, so the before-cost result is quoted beside the net (cv-147).
- **Control:** the same rest-of-day move, signed against the morning's direction, on days with |U| < 0.5 (calm mornings). EXCESS = stretched minus control.

## 2. Window

- **2022-05-16..2025-05-16:** all VIX1D days before the bars' read limit; the sealed years and later months are not read. One window, no CHECK.
- The window is short, so the result is a lean at most. Power is stated beside it.

## 3. Tests (4, Holm, alpha 0.05)

The four tests are ES 11:00, ES 13:00, NQ 11:00, NQ 13:00. For each:
- (a) the mean net > 0, one-sided p (the larger of the day-block and month-block bootstrap), Holm over the 4;
- (b) the excess over the control > 0, p <= 0.05 (`diff_boot`);
- (c) both calendar halves > 0.

PASS = all three. LEAN = (a) p <= 0.10 unadjusted with (c). Otherwise NOT SHOWN.

## 4. Shown beside (not counted)

- The opposite trade (WITH the stretch).
- A decile table of U against the rest-of-day move (any angle; description only).
- The rest-of-day RANGE against the budget left (E minus the range so far): the size side of the same idea.
- The share of stretched days that made a new extreme after t.
- Context splits (VIX9D/VIX term, relative volume) as available, described only.

## 5. If it passes / if not

- **PASS / LEAN** -> a paper log on the Leads card (no orders).
- **NOT SHOWN** -> parked (an MDE above 0.015 ADR20 does not count toward retirement, co-025).

Family / claim: `vix1d_stretch_20261216`.

## 6. Result (12:18 ET)

RUN 12:18 (look 1642): **NOT SHOWN x4.** Stretched days are rare (ES 16 / 56, NQ 34 / 73 of ~700 at 11:00 / 13:00). Comeback to 15:59 before cost: ES 11:00 +0.104 ADR20 (n 16, one half negative), ES 13:00 -0.024, NQ 11:00 -0.028, NQ 13:00 -0.016; none beats the calm control; MDE 0.10-0.43 ADR20 (far above 0.015, so not a retirement null). U deciles: no monotone direction. New extreme after the decision rises with the stretch (NQ 11:00 67% -> 85%) but that is geometry (price already near the extreme, cv-137): the rest-of-day move with the stretch is ~0. Size side: a used-up VIX1D budget does NOT quiet the day (rest-of-day range 0.53-0.58 ADR20 vs 0.46-0.51 mid budget; most budget left 0.69-0.76): the implied move is not a cap. Parked.
