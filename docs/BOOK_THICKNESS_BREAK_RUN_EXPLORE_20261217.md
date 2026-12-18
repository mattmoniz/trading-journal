# Does a thin book at the entry change break and run's trades? (2026-12-17, register row 671; explore, ONE counted test; low power, stated)

**Why:** row 670 (PASS explore): a thin NQ book for the time of day means a bigger next hour. Break and run (on Sim1) needs the break to travel; a bigger hour could mean breaks run further (good) or more stop hits (bad). Predicted, written now: THIN is better for break and run.
**Trades:** the house break-and-run book (break_run_forward.book_trades = row 325's counted trade, ON_BO + IB_BO), NQ 2026-07-23..2026-12-16: 182 trades; 132 entries at 09:45-15:59 ET have a full 15 minutes of book before the entry (the 50 ON_BO entries 09:31-09:44 have none and are left out). Table `scratch/edge_plan/book_thickness_brk/entries.parquet`, built outcome-blind by a worker; trades match the DB forward rows 12-07..12-16 exactly; 4 of 4 depth readings re-derived independently match.
**Reading:** z40 at the entry: log median(b40 + a40) over the 900 seconds before the entry second minus the mean of the same window on the prior 20 depth sessions (>= 10).
**Counted test (one):** dollars a trade on 1 MNQ after a 1-point cost (break_run_forward's units), the thinner half (z40 below its median) minus the thicker half > 0, sessions resampled (2,000), one-sided p <= 0.05, AND the gap > 0 in both date halves. PASS = all.
**Power, stated before the look:** ~66 trades a side; a break-and-run trade's spread is in the hundreds of dollars, so only a very large gap (well over $100 a trade) can pass. A NOT SHOWN here says little; a PASS would be a lead for the forward log only.
**Described:** stop-hit / target / time shares thin vs thick; by cell (ON_BO, IB_BO); by side; the regression slope of dollars on z40; the near book z10.
**Then:** PASS -> add the entry z40 to break and run's forward paper log as a logged column (no gate) and judge it there. NOT SHOWN -> park; the range forecast (row 670) stands on its own.

## Result 2026-12-17 14:47 (look 1754): NOT SHOWN (a lean in the predicted direction)
- Thinner half minus thicker half: **+$115 a trade** (90% +15..+214), p 0.030, but the date halves split **-$41 / +$189**, so the pre-set rule says NOT SHOWN.
- Thin book: 66 trades, +$72 a trade, 61% stops, 20% targets. Thick book: 66 trades, -$43 a trade, 71% stops, 8% targets. All 132: +$15.
- Same sign in both cells (IB_BO +$78 vs -$4; ON_BO +$61 vs -$120), both sides (long +$28 vs -$4; short +$109 vs -$84) and with the near book (+$78 vs -$49). Slope -$130 a trade per unit z.
- Read: a lean that agrees with row 670's mechanism (in a thin book breaks reach the target more often and stop less), carried by the second half; 132 trades with a $318 spread cannot call it. Explore only.
- Forward (no build needed): the per-second depth extract is kept nightly, so z40 at every forward break-and-run entry (DB break_run_forward, from 2026-12-07) can be computed at read time with no lookahead. One read of thin vs thick at 60 forward RTH entries (with 15 min of book), same rule; until then nothing gates or sizes on it.
