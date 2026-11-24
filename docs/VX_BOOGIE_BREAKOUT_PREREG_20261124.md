# "Ready to boogie": VIX bid while NQ is quiet -> expansion + bracket breakout (explore prereg, 2026-11-24)

Family: `vx_boogie_breakout_20261124`. Script: `scripts/vx_flow/vx_boogie_explore.py`.
Origin: user 2026-11-24, after rows 158-159 (VIX gives no direction): "It also tells us when its ready to boogie." Hypothesis: a VIX rise while NQ is still quiet = options pricing a move that has not happened -> NQ range expands next; the break direction supplies the trade direction.

## Data / windows
As rows 158-159: VX front 1-min (last trade carried <= 30 min), NQ 1-min closes (start-stamped). Explore 2026-06-15..2026-11-24, feature-only warm-up 35 days before. Sealed 2026-01-27..2026-06-14 (one look). VX lag L = 15 (delayed feed, PRIMARY), 0 (secondary).

## Event definition (decision minute t, all causal, trailing-20-session thresholds per session type)
- QUIET: NQ 30-min close range (max-min of closes [t-31, t-1]) <= trailing median.
- BOOGIE: QUIET and VX 30-min change (close[t-1-L] - close[t-31-L]) >= trailing P90.
- CONTROL: QUIET and VX 30-min change between trailing P25 and P75.
- Cooldown 60 min per arm per session. Sessions: RTH decisions 10:00-15:00 (60-min outcome ends by 16:00); Globex 19:00-08:30.

## Outcomes
- O1 expansion: NQ close range over [t, t+59] divided by the trailing median of 60-min close ranges. BOOGIE minus CONTROL.
- O2 bracket trade: top/bottom of closes [t-31, t-1]; first 1-min close above top -> long at that close (stop = bottom), below bottom -> short (stop = top); stop checked on closes, exit at the stop-crossing close or at close[t+59]; no break = no trade. Net of 2 pts. Per-event mean (no-break events count 0), BOOGIE minus CONTROL (same mechanics, entry-only control per hr-042).

## Tests
Primary (Holm 0.10): O2 L15 RTH, O2 L15 GLX. Secondary: O1 L15 RTH/GLX, O1+O2 L0 (4). Ledger tests 8. Day-block 90% CIs, thirds.

## Next-step tree
- O2 primary passes (thirds agree, net BOOGIE > 0) -> sealed confirm of that frozen cell, then a SHADOW trigger prereg.
- O1 passes but O2 does not -> VIX times expansion but the naive bracket cannot capture it: next = route existing breakout vs fade setups by BOOGIE state (door 2).
- Neither -> park; doors 2 (fade/follow switch) and 3 (VIX vs VXN) remain.

## Result (look 516): EXPANSION YES, BRACKET TRADE NO
O1 (expansion, delayed feed): RTH boogie minus control +0.098 x median 60-min range (CI90 0.034..0.161, p 0.011; 142 vs 400 events, 85 days); Globex +0.099 (0.057..0.144, p 0.0005; 432 vs 1098). Real-time: Globex +0.086 (p 0.003), RTH +0.032 (n.s.).
O2 (bracket, primary): RTH -2.4 (CI90 -12.4..7.0, p 0.68), Globex -0.3 (-4.0..3.6, p 0.86); both arms lose net (boogie RTH -3.9, Globex -2.4 pts / event); break rate ~98% (the 30-min close range is too tight: whipsaw). Not Holm.
Caveat: the control is quiet + normal VX at other times, not the same day, so part of O1 may be day-level volatility. Next per the tree: door 2 (route fade vs follow setups by boogie state); O1 sealed confirm only with a frozen cell written first.
