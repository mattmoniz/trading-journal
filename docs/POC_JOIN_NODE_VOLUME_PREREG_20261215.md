# POC rotation join: does it fail when there is not enough volume to move the node? (row 586, FROZEN 2026-12-15 16:47 ET)

**The user (2026-12-15):** "it does worse because there's not enough volume to move the node". Memory `user_poc_join_needs_volume_to_move_node_20261215`. Row 581 found no day-level reading (relative volume, speed, trend-ness, implied vol) that picks the good fires. This test asks about the LEG and the NODE at the fire itself.

**Fires:** row 581's saved fires `scratch/edge_plan/poc_join_day_context/fires.parquet`.
- 11,441 POC_JOIN fires, NQ calib years, live signal (row 318, built before the 2026-12-15 14:02 service edit), first 1,000 dropped as warm-up.
- `y` = the live exit in ADR20 (0.04 ADR20 stop from the next bar's open, else out 60 bars later).
- Nothing re-run, no outcome re-derived.

**Measures** (causal: bars of the fire's own session from its 18:00 start through the fire bar; volume spread across each bar's high-low range in 0.25 ticks, hr-021):
- **LEG_SHARE:** volume of the last 60 bars / the session's volume so far. A big share means the recent leg is heavy enough to shape the profile.
- **NODE_DRIFT:** s x (the session's volume median at the fire minus its volume median 60 bars earlier) / ADR20. Positive means the node itself is moving with the trade.
- Fires with fewer than 60 earlier bars in the session are NaN.

**Counted:** 2 readings, the same design as row 581 (`day_boot_diff`, whole trade dates resampled, 2,000 resamples, two-sided p, Holm 0.10 over 2).
- Top vs bottom causal tercile of each reading, ranked against the previous 3,000 fires.
- The user's direction is top better (more volume, node moving with the trade).
- **PASS needs all of:**
  - D > 0;
  - Holm < 0.10;
  - D the same sign in both halves (before / from 2021);
  - the top group positive in both halves;
  - the top group's mean y at least 3x the pooled mean.

**Power:** about 3,800 fires a tercile. The test detects a gap of about 0.0045 ADR20 (about $5.7 a trade at ADR 637.9) 80% of the time.

**Described:**
- cash vs overnight;
- dollars a trade;
- the share of the good group's gain from its best 5 days;
- correlation with row 581's readings;
- the 3 context splits (VIX9D/VIX, implied, the session's relative volume: the D inside each half).

**A PASS** goes on the Leads card with its own forward check on the live paper rows. Nothing changes live on this alone. **NOT SHOWN** = a 2nd null on picking POC join fires (row 581 was the 1st); per co-025 the 'pick the good POC join days' idea is then parked hard.

**Ledger:** family / claim `poc_join_node_volume_20261215`; script `scripts/edge_plan/poc_join_node_volume.py`.

## Result (2026-12-15 16:48, look 1578): BOTH NOT SHOWN
- 10,387 of the 11,441 fires had 60 earlier bars in the session.
- **LEG_SHARE: no difference.** D -0.0002 ADR20 (p 0.93); top / mid / bottom +0.0014 / +0.0026 / +0.0015.
- **NODE_DRIFT: in the user's direction but small and not significant.** D +0.0015 (p 0.50, Holm 0.99); both halves positive (+0.0022 / +0.0011).
  - Cash-hours fires: D +0.0061, top group +0.0032 ADR20 (about $2 a trade after cost at ADR 637.9).
  - Overnight fires: D -0.0023.
  - Described only (a post-hoc split, cv-033): it would need its own pre-registered test.
- Neither reading is the same as row 581's (spearman |r| <= 0.32 with every row 581 reading).
- **Verdict:** a 2nd null on picking POC join fires; row 581 was the 1st. Parked hard (co-025): only a new mechanism or the user revives it. The cash node-drift lean is on record as the one thread left.
