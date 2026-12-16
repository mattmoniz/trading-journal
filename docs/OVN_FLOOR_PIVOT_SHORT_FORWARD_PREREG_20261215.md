# Overnight floor-pivot shorts (pivot, R1, R2): forward paper log (row 590, FROZEN 2026-12-15 17:56 ET)

**Where it came from:** the overnight level scan of 2026-12-15 (look 1591), asked for by the user ("see if we can find a similar lead"). Found after looking, so it is a LEAN, not a result: three setup types the system already fires as SHADOW rows.

**The trade as it already fires:** overnight (18:00 to 09:30), price comes up to the day's floor pivot, R1 or R2; sell at the level with the setup's stored stop and target (medians about 31 / 60 points at the pivot, 45 / 90 at R1); one MNQ.

**What the lean rests on** (tick replay, LIVE band, fires 2026-10-12 to 2026-12-15; written by `ovn_floor_pivot_short_forward.py insample` to `scratch/edge_plan/ovn_floor_pivot_short/result.json`): about +$30 a trade on about 116 trades over 8 weeks, positive on nights that rose as well as nights that fell, all three types positive.

**Why it may not be real:** 8 weeks in one regime (range about double, nights drifting down, which helps any short); the pivot type's gain is mostly three nights; three types picked out of 53 overnight types after looking (the per-type scan as a whole did not beat its shuffle null).

**Forward log:** every filled, cluster-primary fire of the three types with session date from 2026-12-16, priced by the nightly tick replay. Counts only (no dollars) go to `public/forward_shadow_counts.json` key `ovnFloorPivotShortPaper` each night. No orders, no setup change.

**The ONE read:** at 100 forward trades or on 2027-03-12, whichever is first (`... read`, logs a FORWARD look first). Statistic: dollars a trade, day-clustered, one-sided.
- PASS: mean > 0 and p < 0.10. Then the question of a Sim1 seat goes to the user.
- NOT TOLD APART: mean > 0, p >= 0.10: keep logging to a second read at 200 trades.
- NEGATIVE: mean <= 0: closed, autopsy in the register (was it the falling-night regime ending?).

**Power:** at 100 trades the standard error is about $15 a trade. If the true gain is the $30 seen, the read passes about 4 times in 5; if it is half that, about 2 times in 5.

**Pass odds:** not moved by a lean. It would matter only after a PASS and a seat: it fills the overnight slot the order roster does not have.

## Note added 2026-12-15 18:09 ET: withdrawn as a lean the same evening (the forward count and its one read stand)

- **Ten years already tested the idea** (register row 310, cell FLOOR_O, NQ 2016-10 to 2025-05): selling the floor pivot, R1 or R2 at an overnight touch made -0.22 points a trade on 1,618 trades (90% -1.43 to +0.99), 47% winners. No level and no year is clear of zero. In the top fifth of ADR20: +2.5 points (-1.9 to +7.0).
- **The 8 weeks sit inside a one-way market:** NQ fell about 4,600 points from 2026-10-13 to 2026-12-15, and every short setup paid in that stretch.
- **Blind streams:** FLOOR_PIVOT_FADE_SHORT_OVERNIGHT and FLOOR_R1_FADE_SHORT_OVERNIGHT are registered hidden-result Sim1 forward tests (row 85, prereg A30b / A30d). Their results were read by mistake in the scans of 2026-12-15. No decision about those two streams may rest on that look; their own frozen rule (the 2027-01-04 count-only sorting) is unchanged.
- Off the Leads card. The forward count from 2026-12-16 and its one read (100 trades or 2027-03-12) stay as the parked next step.
