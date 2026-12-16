# Level and mechanics setups: is a volatility-scaled or a tighter stop better than the stored stop? (row 587, FROZEN 2026-12-15 17:45 ET)

**The user (2026-12-15):** "Maybe volatility adjusted stops are better for some setups", and "looking at the shape of the profits versus the shape of the losses to make sure we're giving setups fair looks". Earlier the same day (look 1582) a tighter stop at each type's winners' 90th-percentile dip looked better out of sample, but it was scored on stored excursions that are cut off at the stop. This test replays the ticks.

**Fires:** `scratch/fire_sim/fires.parquet` (real ACTIVE + SHADOW fires), exit model STOP_TARGET_EXPIRY, cluster primaries only, valid geometry, filled in the stored LIVE-band replay. The 16:00-18:00 flood rows before 2026-09-17 are dropped (cv-051).

**Engine:** the house tick replay `scripts/fire_sim/simulate_fires.py` `simulate_fire_by_model`, LIVE band with each fire's stored submit delay. Every arm runs in ONE pass on the same ticks. The entry is identical in every arm (the engine resolves the fill before it looks at the stop), so the arms differ only in the stop. Targets and expiry are the stored ones.

**Gate:** the BASE arm (stored stop) must equal the stored `dollars_LIVE` on at least 99.5% of fires, else nothing is read.

**Families** (the natural split, cv-033): LEVEL_RTH, LEVEL_GLOBEX (kind LEVEL by session), MECH (kind MARKET_MECHANICS or STRUCTURE).

**Arms** (stop distance measured from the level = the stored entry zone):
- BASE: the stored stop.
- FIXED c: c points, c in 15, 20, 25, 30, 40, 50, 60.
- ADR k: k x ADR20, k in 0.03, 0.04, 0.05, 0.06, 0.08, 0.10, 0.125. ADR20 = mean cash-hours range of the 20 sessions before the fire's session (never its own day).
- P90: per setup type, the 90th-percentile dip of that type's fit-window winners (needs 10 winners; floor 2 points).
- Described only: SCALE_STOP (stored distance x ADR20 / the fit window's median ADR20), SCALE_BOTH (stop and target both scaled that way).

**Windows** (hr-061: nothing crosses 2026-10-11/12):
- FIT 2026-10-13..11-13: per family choose k* and c* by total dollars. P90 stops come from here too.
- JUDGE 2026-11-14..12-14: the counted read. Nothing is chosen here.
- EARLY 2026-07-09..10-10: the other side of the boundary, the frozen arms applied backwards. Described; a counted PASS needs the same sign here.

**Counted: 7 tests, Holm 0.10.** For each of the 3 families: (1) ADR k* minus BASE, (2) ADR k* minus FIXED c* (this is the volatility question: a scaled stop against an equally well chosen fixed one). Plus (3) P90 minus BASE pooled over all types.
- Statistic: mean daily sum of the per-fire dollar difference; whole days resampled 2,000 times; one-sided p (difference <= 0); 90% range. Dollars a trade = total / N.
- **PASS needs all of:** difference > 0 on JUDGE; Holm < 0.10; same sign on EARLY; at least half of the JUDGE days with a positive daily difference.

**Power:** unknown before the replay (the day-to-day spread of the differences does not exist yet). The result states the smallest daily gain the JUDGE window could have told from zero. About 21 judge days, so only a large gain can pass.

**Described beside it:** the whole grid on FIT, JUDGE and EARLY (is the chosen cell a plateau or a spike, hr-045); FIXED c* minus BASE; the three thirds of ADR20; a per-type table for types with 20+ judge fires (mechanical types named by the user's question: OPEN_DRIVE_SHORT, STOP_SWEEP_LONG / SHORT, RTH_FLUSH_LONG, A_UP_STRONG, FAILED_SWEEP_REVERSAL_SHORT).

**What a result would do:** these setups are almost all SHADOW. A PASS changes how shadow setups are graded (and the OPTIMAL_STOP job's candidate list), not a live seat; it does not move the pass-odds number by itself. NOT SHOWN closes the tighter-stop lead of look 1582.

**Not done here:** no live stop is changed; no held-back or vault data is read (the fires start 2026-07-09, after the sealed dates).

Script `scripts/edge_plan/level_stop_vol.py` (selftest 5/5 before the run). Output `scratch/edge_plan/level_stop_vol/`.

## Result (2026-12-15 17:57 ET, look 1590): all 7 NOT SHOWN

- Gate: the stored-stop arm matched the stored tick-replay dollars on 11,200 of 11,200 fires.
- **Cash-hours level setups lose at every stop tried**, 15 to 60 points and 0.03 to 0.125 ADR, in all three windows (-$1.5 to -$4.5 a trade). No stop size makes the family positive.
- ADR stop vs the stored stop, judge window: cash +$1.70 a trade (p 0.20), overnight +$1.35 (p 0.39), mechanics +$11.48 (p 0.085, Holm 0.60). Early era: cash -$1.41 and overnight -$2.39 (worse), mechanics +$1.29.
- ADR stop vs an equally chosen fixed stop (the volatility question): +$0.18, +$0.99, +$2.51 a trade (p 0.43, 0.40, 0.17). Scaling by range adds nothing over simply choosing a distance.
- P90 tighter stop: -$0.24 a trade on the judge window (p 0.56), -$1.56 on the early era. The look 1582 lead is closed: it was scored on excursions cut off at the stop.
- What the judge window could have seen: a gain of about $6-7 a trade or more. Smaller real gains would read as not shown.
- Described, mechanical types since 10-13: A_UP_STRONG (+$1,534) and FAILED_SWEEP_REVERSAL_SHORT (+$1,460) are best with their wide stored stops; tighter stops cut them by half or more. OPEN_DRIVE_SHORT and RTH_FLUSH_LONG are negative at every stop. FAILED_AUCTION_LONG, VWAP_RECLAIM_SHORT and BRACKET_BREAKOUT_SHORT (26-30 pt stops, 54-62% stopped out) turn positive with 0.08-0.125 ADR stops since 10-13 but not in the early era.
