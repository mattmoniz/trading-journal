# VIX triggers for NQ: divergence and spike fade (explore prereg, 2026-11-24)

Family: `vx_triggers_nq_20261124`. Script: `scripts/vx_flow/vx_triggers_explore.py` (reuses `vx_flow_lead_explore.py` VX roll + NQ loader).
Origin: user 2026-11-24 "can we use vix and vix info to gate or trigger some nq trades". Already tested elsewhere (not repeated): VX contango/stress gate (no), VX/VIX1D liquidity-pull filters (no), VX trade-flow lead (row 158, not confirmed).

## Data / windows
VX front 1-min closes (VXF26..VXF27 ticks, causal volume-cross roll); NQ 1-min `price_bars_primary` (start-stamped, cv-118). Explore 2026-06-15..2026-11-24. Sealed (one look via spendSealedLook): 2026-01-27..2026-06-14.
VX lag L: 15 (the user's delayed feed, PRIMARY) and 0 (real-time feed, secondary). At decision minute t, NQ uses closes <= t-1; VX uses closes <= t-1-L. Any window crossing a VX or NQ contract change is skipped.

## T1 VIX divergence
Event: NQ close[t-1] below the min of closes [t-61, t-2] (new 60-min low -> LONG) or above the max (new 60-min high -> SHORT). VX confirmation c = position of VX close[t-1-L] in its own 60-min range [t-61-L, t-1-L] (1 = at the high), mirrored for NQ highs (1 = at the VX low). Terciles of c from the TRAILING 20 sessions' events (causal). DIVERGE = bottom tercile, CONFIRM = top tercile. Cooldown: one event per 30 min per session.
Statistic: mean sign-adjusted NQ points close[t-1] -> close[t+29] minus 2 pts cost, DIVERGE minus CONFIRM (primary), and DIVERGE alone net (reported).

## T2 VIX spike fade
Event: VX 30-min change (close[t-1-L] - close[t-31-L]) at or above the trailing-20-session P95 of that change (same session type) -> LONG NQ; at or below P5 -> SHORT. Cooldown 30 min.
Statistic: mean sign-adjusted NQ 30-min points minus 2 pts cost, minus the same-session unconditional mean of the sign-adjusted move for the same direction mix (drift control). Secondary: minus the matched NQ-only extreme arm (NQ 30-min change beyond its own trailing P5/P95 with no VX spike).

## Tests
Primary (Holm 0.10): T1 L15 RTH, T1 L15 GLX, T2 L15 RTH, T2 L15 GLX. Secondary: L0 of each (4) + T2 vs NQ-only (4). Ledger tests 12. 90% day-block bootstrap CIs; chronological thirds; top-5-days share.

## Next-step tree
- A primary passes (Holm) with thirds agreeing, top-5-days share < 50% and net > 0 -> sealed confirm once (frozen cell, written before the run); then a SHADOW trigger prereg (both sessions).
- Only L0 passes -> the CFE real-time subscription (~$12/mo) becomes a user decision; confirm sealed first.
- Nothing -> park; VX book-ratio test at ~20 depth sessions (row 158) stays the next VIX item.
- Implementation note (before any outcome was printed): VX 1-min closes are forward-filled up to 30 min (last trade price), since VX has minutes with no print, especially in Globex.

## Result (look 515): NOT SHOWN
All 4 primaries null (Holm: none; p 0.36-0.88); lag 0 secondaries null; T2 vs NQ-only null. RTH T1 diverge-minus-confirm -1.4 (CI90 -13.6..10.5); GLX T1 -2.7 (-7.5..2.0), divergence longs/shorts net -3.6 in Globex; T2 RTH drift-adjusted -0.6 (-6.3..5.2), GLX +0.3 (-2.5..3.2). Known reporting glitch: `top5_share_of_total` is meaningless when the arm's total is near zero or negative (printed 49.07 / null); descriptive only, no verdict depends on it. Sealed window NOT spent. Parked.
