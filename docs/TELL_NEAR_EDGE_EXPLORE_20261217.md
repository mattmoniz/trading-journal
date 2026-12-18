# Row 635: the tell, near-edge fires only (EXPLORE map, frozen 2026-12-17 10:23 ET before any outcome of this split)

The user, 2026-12-17: "There is something about the tell that works but its just a sharp knife that cuts both ways"; then, after the plan was laid out: "Ok sounds good".
Basis (explore 2023-2025, PREREG_FIRST_BREAK_SIDE): first range break on the tell's side 86% when the tell points to the NEARER range edge (plain price 85%),
29% when it points to the FARTHER edge (plain price 20%). Hit rates near an edge are geometry (cv-137): this map judges MONEY against a no-tell baseline.

## Definitions (all known at the signal bar's close; code: scripts/amt_vbars/tell_near_far_10y.py, the live engine trade.py / core.replay unchanged)
- Range edges = `trade.boundary(ctx, sig, +1 / -1)`: overnight high / low, widened by the first-hour high / low once 10:30 has passed (the tell's own range).
- NEAR = the tell's direction points to the edge closer to the signal bar's close (long and the high is closer, short and the low is closer); FAR otherwise.
- Trades: the live V1 book (tell-fade exit after a break) and V3 (hold to the 15:55 flatten after a break), 500V split bars, 10:00-14:30, one position at a time.
- BASELINE (no tell): in the same sessions, a bar in the same window where the three direction-free tell parts are all on (busy pace, delta flipping, close
  reversals) but no tell fires either way, price inside the range; direction = toward the NEARER edge; stop = the same second-node stop rule (`stop_price(.., 2)`);
  same engine and exits; one position at a time, separate from the tell book.
- Money: today's dollars = points / the session's full-session ADR20 x 872.1 x $2 - $2 (one MNQ). Days are the unit for t and the 90% stationary-block CI.
- Window: the 10-year 500V cache 2016-10-07..2026-12-01; the sealed window 2025-05-17..2026-06-14 is never loaded (the baseline then restarts ~20 sessions later).

## Map and bar (EXPLORE; look logged first)
Rows: ALL / NEAR / FAR tell trades and the NEAR baseline, for V1 and V3, each with n, days, $/trade, win %, t, CI, halves (2016-2020 / 2021-2026), longs and shorts,
rising / falling 20-session market, and the VIX9D/VIX split (described).
A CANDIDATE needs, on V1 or V3 (both reported, the better is named as such): NEAR $/trade > 0 with the 90% block CI lower bound > 0, NEAR minus the NEAR baseline > 0
with its CI lower bound > 0, same sign in both halves, and NEAR > ALL. A candidate then gets a frozen forward paper watch (no orders); Sim1 only on the user's word.

## Result (look 1717, read 2026-12-17)
**NOT SHOWN on both books.** Per-trade money (sum / N, 90% CI from resampling days; hr-062). The script's printed `ci90` / `t` are for the per-DAY mean, which is not $/trade here: days with many fires lose and one-fire days win, so the day mean runs far above the trade mean. They were not used to judge; scratchpad tell_nf_check.py recomputed them.
- V1: NEAR +$0.57 a trade (90% -8.77..+10.34, n 2,691), halves -17.57 / +12.95; FAR -6.17; ALL -3.42; NEAR baseline (no tell) -11.86. NEAR minus baseline +16.76 (+7.51..+26.50).
- V3: NEAR +$3.97 (-11.65..+19.78, n 2,636), halves -14.36 / +16.12; FAR -6.30; ALL -1.20; baseline -6.36. NEAR minus baseline +21.41 (+8.89..+33.91).
- Fails the bar: NEAR CI not above 0 and halves opposite in sign (beats the baseline and ALL, but the baseline itself loses).
- Described: V3 money by fires that day: 1 fire +$264 a trade, 2 +$33, 3 -$51, 4+ -$67 (known only at day end); the first fire of the day alone is -$4.96 (V3) / -$10.74 (V1). Not usable.
- Conclusion: pointing at the near edge sharpens the tell against plain busy bars, but not into money. The tell stays a paper log.
