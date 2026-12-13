# Does heavy volume while price is stuck (a fight) come before a good move? (row 449) — pre-registration

Family / claim: `volume_fight_before_move_20261211`. Script: `scripts/tape_state/volume_fight.py`. Frozen 2026-12-11, before any outcome is read.

User (2026-12-11): "So are you able to pick up on fights before the big move? Like volume spikes, change in volume."

- **Data:** NQ minute bars with volume, the 938 eligible days 2023-04-05..2026-12-10. Good legs and the LEARN / CHECK split
  (first 2/3 / last 1/3 of days) are the same as rows 446 / 448.
- **Readings at minute t** (known at t's close; t's own bar is included, the reading is used from t+1, cv-118):
  - `VR15` = volume over the last 15 minutes / the median volume of those same session minutes over the prior 20 sessions.
  - `RR15` = (high - low) over the last 15 minutes / the median of that over the prior 20 sessions at the same time.
  - Both are relative to the clock, so the busy-open rhythm is removed.
- **Cells (cutpoints = LEARN percentiles per ET hour):**
  - FIGHT: VR15 >= p80 and RR15 <= p50 (heavy trading, price stuck).
  - SPIKE: VR15 >= p80 and RR15 > p50 (heavy trading, price already moving).
  - QUIET: VR15 <= p20.
  - REST: everything else.
- **Outcomes:**
  1. A good leg (>= ADR20 / 3) STARTS in (t, t+30 min].
  2. The next-30-minute range / ADR20.
  3. For FIGHT minutes followed by a leg start: whether the leg's direction matches the sign of the fight's 15-minute delta (buy - sell).
     The same for the 15-minute price change.
- **Test:** sample one reading every 15 minutes (non-overlapping), per session.
  - The FIGHT minus same-hour REST difference in outcome 1, as a day-blocked mean of daily differences.
  - Primary: CHECK part, RTH and Globex separately. SHOWN if CHECK t >= 2 with the same sign as LEARN.
  - Outcome 3 reported with a binomial test vs 50%.
- Describe-first: the event profile of VR / RR from 60 minutes before to 30 after good-leg starts, vs the same clock minutes on other days.
- **Prior:** activity predicts SIZE here (rows 324, 407, T5A). The question is the FIGHT shape (volume without range) and timing. Direction is not expected.
