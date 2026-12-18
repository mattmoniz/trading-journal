# US hours: after a big, busy half-hour push, short crude (MCL) and Russell (M2K) for the next hour — ONE frozen check on 2021-01..2025-05-16 (register row 619)

Frozen 2026-12-16 14:16 ET, before any 2021-25 outcome of these cells was read. Family / claim `us_busy_push_down_20261216`. Script `scripts/edge_plan/us_busy_push_down.py` (reuses busy_push_map.py load / boundaries / adr20 / build; hr-022).

## Where it comes from
Row 613's map (look 1648, 2016-09..2020-12, described): after a BIG (|30-min move| > its clock's prior-250-session 80th percentile) and BUSY (30-min volume / prior-20-session same-clock
median above the market's frozen upper-third cut) push in US hours (boundaries 09:30..15:30 ET), price fell over the next 60 minutes in NQ / ES / RTY / CL whatever the push's side.
NQ / ES rested on 5 crash days (and their 2021-25 years were read in row 276's family), so they are NOT counted here. Map numbers (ADR20, next-60 price move, + = up):
CL -0.0199 (n 864, t ~2.8; without crash months -0.0188; without its 5 worst days -0.0093; years 2016-19 negative, 2020 +0.019; busy-DOWN pushes -0.035, busy-UP -0.000).
RTY -0.0276 (n 395, t ~1.7; without crash months -0.0279; without its 5 worst days -0.0062).
Mechanism (named before the check): a big busy push in US hours is forced or crowded flow (stops, margin, CTA / producer hedging in crude); the selling side has more of it left
to do in the next hour than the buying side. Who: liquidating longs (crude: macro funds and CTAs; Russell: leveraged small-cap holders).

## Rule (frozen; cuts from the map, not re-fitted)
- Market CL (one MCL) and RTY (one M2K); every US half-hour boundary t (clock 09:30..15:30 ET), stitched front month, same contract only.
- Signal at t: |m| > q80 and busy > cut (CL 1.838, RTY 1.933; map.json busy_cuts[1]). Either push side.
- Trade: SHORT at the boundary price (close of the bar stamped t-1, cv-118), out at the price 60 minutes later. Overlapping signals all count (day-clustered SEs).
- Cost: 2 ticks + $1 round-trip fee: CL 0.03 pt (MCL $100 a point -> $3), RTY 0.4 pt (M2K $5 a point -> $2).

## Counted (2 tests, Holm 0.10, one-sided)
Per market: net short return in ADR20, day-clustered t (session means), p = normal one-sided.
CONFIRMED = Holm p <= 0.10 AND net > 0 AND both halves (2021-22 / 2023-25) net > 0 AND net > 0 without the 5 best days. LEAN = net > 0, raw p <= 0.10. Else NOT CONFIRMED.
Beside (counted 0): same-clock drift of all US half-hours (the excess over it), busy-DOWN vs busy-UP pushes, 30 / 120 min, NQ / ES, years, VIX9D/VIX context split.

## Power (from the map's spread)
CL: session-mean SE ~0.007 at the map's n; at ~1,000 2021-25 signals the check finds ~0.017 net of cost (cost ~0.012 ADR20 at a $2.50 CL ADR20). RTY finds ~0.035. Odds of a CONFIRMED, if the map's size is real: CL about 1 in 3, RTY about 1 in 5.

## Next steps
CONFIRMED -> forward paper log + the held-back year on the user's go; anything else -> parked, no paper log (user rule 2026-12-16).

## Result
RUN 2026-12-16 14:16 ET (look 1659). Rehearsal on 2016-20 reproduced the map exactly (CL 864 / -0.0199, RTY 395 / -0.0276). **NOT CONFIRMED, both markets.**
- CL: n 656 (379 days); price fell -0.0153 ADR20 over the next hour, but net of cost +0.0018 (t 0.22, Holm 0.71), +$0.62 a MCL; halves -0.0105 / +0.0138; without the 5 best days -0.0104;
  excess over the clock drift +0.014; after down pushes +0.019, after up pushes +0.010; by year 2021 -0.015, 2022 -0.005, 2023 -0.008, 2024 +0.028, 2025 +0.033.
- RTY: n 651 (318 days); raw -0.0144, net +0.0046 (t 0.37, Holm 0.71), +$0.20 a M2K; halves -0.0024 / +0.0094; without the 5 best days -0.0126; 120 min -0.012 (the other way).
- The sign held from 2016-20 into 2021-25 in both markets, but the size shrank to about one trade's cost. Parked; no paper log.
