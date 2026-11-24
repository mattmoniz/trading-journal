# Door 4B: VIX repricing beyond NQ's move (beta-residual VX surprise) (prereg, 2026-11-24)

Family: `vx_resid_impulse_20261124`. Script: `scripts/vx_flow/vx_thin_4b.py --part 4B`. Program door 4B (Hydrogen J68 'what Claude is missing').
Signal at decision minute t (every 15 min, RTH 09:45..15:30, Globex 18:30..09:00): e_vx = VX 30-min change [t-L-31, t-L-1] minus beta x NQ 30-min return over the same window, beta = trailing-20-session OLS slope of VX 30-min change on NQ 30-min return (per session type, decision points only, causal). Positive e_vx = options pricing more fear than NQ's move explains.
Outcomes: O1 = next-60-min NQ close range / trailing-20-session median for that clock hour, modelled WITH DAY FIXED EFFECTS (within-day, door 1a lesson); O2 = vol-normalised NQ 30-min return (as 5A).
Primaries (Holm 0.10 over 4): L15 RTH / Globex on O1 (expected > 0) and O2 (expected < 0). Controls: raw VX 30-min change, NQ 30-min return, VX level. Lag 0 secondary. Gatekeeper per program for any sealed spend.

## Result (look 530): NOT SHOWN
Implementation fix before the first readable output: bootstrap days with zero weight dropped before the within-day demeaning (the first attempt crashed, no output). L15: RTH O1 (day FE) -0.003 (CI90 -0.086..0.056), O2 +0.060 (p 0.35); Globex O1 0.000, O2 -0.052 (p 0.33). Lag 0 null. None Holm. Parked.

## Amendment 1 (2026-11-24, Hydrogen J69 audit, verified by Claude): the first run did NOT test the hypothesis
e_vx = dvx30 - beta x rnq30 was regressed together with dvx30 and rnq30, which cancels e_vx (it then only measured day-to-day drift in beta). Rerun: O1 ~ e_vx + VX level (day fixed effects); O2 ~ e_vx + VX level (+ NQ return since the VX window at L15). Same windows, sessions, primaries and Holm. This is a specification-error fix, logged as its own look.
Amendment 1 result (look 532): L15 O1 (day FE) RTH +0.011 (CI90 -0.034..0.039, p 0.70), Globex -0.008 (p 0.55); O2 RTH +0.011 (p 0.72), Globex -0.021 (p 0.41); lag 0 null. NOT SHOWN, now validly tested. (A first attempt at the rerun dropped the O1 cells because an inline comment swallowed the rest of the line; fixed before reading O1.)
