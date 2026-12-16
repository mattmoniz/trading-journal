# Prereg: WHEN does the POC rotation join work? Day context at the moment it fires (register row 581)

Frozen 2026-12-15 12:30 ET, before any outcome is read. Family / claim `poc_join_day_context_20261215`. Script `scripts/edge_plan/poc_join_day_context.py`. 6 counted tests.

## The user's question (2026-12-15 ~12:20)
"Is there any way we can tell when that set up tends to perform better and fire it on those days? ... with our VIX expected moves ... size of days that are coming, speed ... I feel like it would be successful under certain situation as dictated by how the day pans out."

## What is known
- **Row 318 (look 922):** the live detector's own function (`detectSignalEvents` via node) on NQ 2016-10..2025-05 gave 12,784 fires.
  - Effect +0.012 ADR20 per fire (q 0.025, halves +0.013 / +0.011, 2023-25 +0.012): small but steady.
  - At the live exit shape it is about $1.68 a trade per MNQ at ADR 637.9.
- **Row 116:** the shadow rule is flat without a few trend-night winners. No more target / exit engineering (stop rule met). This test changes only WHEN it trades, never the exit.
- **Live** since 2026-08-31: 449 real-origin rows, +$5.5 a trade. The 36 real Sim1 orders in October lost $1,129.

## Amendment 12:33 ET (before any outcome was read: the run stopped at its gate)
The '$1.68 a trade at the live exit' above was copied from the register summary and is wrong: $1.68 is row 318's recipe outcome converted to dollars. Row 318's own log (`scratch/edge_plan/good_list_r2b/screenB2a.log`) gives the LIVE exit shape as n 12,261, **$+0.50 per MNQ at ADR 637.9**. The gate now checks against that log; the refactored `live_exit_each()` reproduces the original code exactly (both $0.5036). Nothing else changes.

## Population and outcome
- **Fires:** the saved row 318 file `scratch/edge_plan/good_list_r2b/rides_POC_JOIN.parquet` (12,784; entry at the next bar's open).
- **Y (counted), the LIVE exit shape:** stop 0.04 ADR20 from the entry, else out at the close 60 bars later, in ADR20 units. The same arithmetic as row 318's `good_list_r2b.live_exit()`, per fire.
- **Secondary (described):** row 318's `ride` (+-0.25 ADR20 first passage, 120 min).

## The six context readings (each known by the close of the fire bar; frozen)
- **V1 IMPLIED:** the prior close of VXN / 100 / sqrt(252) x entry price, divided by ADR20. The options market's expected day size, against the recent realized size.
- **V2 TERM:** VIX9D / VIX at the prior close. Above 1 means near-term stress.
- **V3 USED:** the session's range so far (CME session from 18:00, through the fire bar) / ADR20. How much of a normal day is already done.
- **V4 SPEED:** the range of the 30 bars ending at the fire bar / ADR20.
- **V5 RELVOL:** the session's volume so far / the mean of the same session-minute cumulative volume over the prior 20 usable sessions.
- **V6 TREND:** |fire bar close - session first open| / session range so far. 0 = rotating around the open, 1 = one-way day so far.

**Terciles are causal.** Each fire's value is ranked against the previous 3,000 fires' values (no future information). The first 1,000 fires (warm-up) are dropped.

## Counted test (6 tests, Holm 0.10)
- Per variable: D = mean Y(top tercile) - mean Y(bottom tercile).
- p: two-sided, from a DAY-blocked bootstrap (2,000 resamples of whole trade dates; all of a day's fires move together).

## A variable earns "switch the setup on by it" only if all of these hold
- (a) It is Holm-significant.
- (b) D has the same sign in 2016-10..2020-12 and 2021-01..2025-05.
- (c) The good tercile's mean Y is > 0 in both halves.
- (d) The good tercile's mean Y is >= 3x the pooled mean Y.

## Beside (described, not counted)
- Every variable split by session (cash 09:30-16:00 vs overnight): cv-033, the setup fires around the clock.
- The middle tercile.
- The row 318 ride outcome.
- The top-5-days share of the good tercile.

## If one passes
- No Sim1 change. The live detector already logs SHADOW rows, so the rule becomes a forward paper switch on those rows (watch-list cohort, judged on forward days only).
- Promotion is the user's word.

## Honest odds, given before the run
The base edge is tiny, so a useful switch needs one tercile about 3x the average. My estimate is about 1 in 4 that one of the six clears every bar.
