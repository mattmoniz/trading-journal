# Euro: a burst in European hours whose speed fades fast -> trade against it for two hours. ONE frozen check on 2021-01..2025-05-16 (register row 614)

FROZEN 2026-12-16 before the check window is read. Family `euro_burst_fade_20261216` (from the map `vol_fade_turn_map_20261216`, look 1650,
docs/VOL_FADE_TURN_MAP_EXPLORE_20261216.md). Script `scripts/edge_plan/vol_fade_turn_map.py` stages `rehearse` / `check`.
Market: 6E FULL size (the prop account's only euro contract, $6.25 a tick, $2.40 a side; the micro M6E is not approved).

## Where it came from (explore 2016-09..2020-12, found by slicing 9 markets x 3 clock blocks x 3 depths x 4 speeds: a LEAD)
The user (12-16): turns come when volatility starts to drop; "how big that low is or how quick". The map: no general turn at the fade; US-hours stock bursts that
fade SLOWLY keep going, the rare ones that die within 5 minutes turned, but 5 days carry 85% of that (not a lead). The clear cell: 6E bursts starting 03:00-09:30 ET
turn against themselves: depth 0.4 fade +0.025 ADR20 at 60 min, +0.036 at 120 (both halves), quick fades (<= 15 min peak -> 40%) stronger (+0.041 / +0.030 at 60);
strongest 07:00-08:59 ET (ECB / US data) but +0.017 without those hours (both halves). Silver in European hours the same sign (+0.015 at 60). Reason on the record:
a news burst in the euro overshoots while European dealers are at work; when the fast traders stop getting paid (the bars shrink fast) the overshoot comes back.
Counter-evidence: the same bursts read at a fixed +10 minutes already show +0.028: the fade timing adds little beyond "European-hours euro bursts come back".

## The frozen rule (all readings causal, bars stamped at their start, decision at the fade bar's close)
- Bar speed q = mean 1-minute high-low over the last 5 bars / ADR20, over the median of the prior 20 sessions in the same 5-minute slot. BURST: q >= 3 and the
  15-minute move >= 0.08 ADR20, starting 03:00-09:29 ET; one burst per 60 minutes. FADE: the first bar within 90 minutes where q <= 0.4 x the running peak,
  reached within 15 minutes of that peak. TRADE: against the burst at the fade bar's close, out 120 minutes later (same contract; no stop in this check).
- Cost: 2 ticks (0.0001) + $4.80 fee on one 6E (0.0000384) = 0.0001384 in price, divided by ADR20.

## The one check (2021-01-04..2025-05-16; the euro never read there for this question; the sealed year and later never load)
CONFIRMED needs all of: (1) 6E net of cost > 0 with stationary-bootstrap one-sided p <= 0.05 on the session series (scripts/quant/validate.py); (2) both halves
(split 2023-01-01) net > 0; (3) silver, the same rule (its own ADR20, gross), above zero. Printed beside: gross, 60-minute, by ET hour, without 07:00-08:59,
fixed +10-minute reading of the same bursts, up vs down bursts, by year, 5 best days dropped, VIX9D/VIX context, dollars on one 6E at today's range.
Power: explore n ~475 in 4.3 years, se at 120 min ~0.015 -> found ~75 in 100 if the effect is as seen, ~30 in 100 if half. My odds of CONFIRMED: about 1 in 3.
Rehearsal first as its own command (cv-111): the check code on 2016-2020 must reproduce the explore number it prints into this file below before the check runs.

## Outcomes
CONFIRMED: paper log of 6E (full size) the same day; a Sim1 seat only on the user's word. POSITIVE BUT NOT SHOWN: paper watch. NOT CONFIRMED: parked, no paper log.

## Rehearsal (check code on 2016-09..2020-12, before the check): reproduces the map
6E n 475, gross +0.0479 ADR20, net of one-6E cost +0.0278 (p 0.026), halves net +0.039 / +0.013 (the later half a third of the first). SI gross +0.0059 (halves -0.010 / +0.025).
At today's euro range (median day $744 on one 6E) the explore net is about +$21 a trade: below the user's $50 a contract even if it holds.

## Result (look 1651, 2026-12-16 ~13:42 ET): NOT CONFIRMED
6E n 411 (352 sessions): gross -0.0111 ADR20, net of one-6E cost -0.0303 (90% -0.058..+0.002, p 0.94); halves -0.051 / -0.016; 60 min -0.016; the same bursts at a fixed
+10 min -0.014; 07:00-08:59 -0.093 / -0.028, without those hours -0.017; up bursts -0.042, down -0.019; years 2021 -0.059, 2022 -0.046, 2023 -0.093, 2024 +0.048, 2025 +0.004.
Silver gross -0.025 (both halves <= 0). Autopsy: the 2016-20 turn did not persist; on 2021-25 European-hours bursts in the euro and silver kept going slightly.
Parked, no paper log (user rule 12-16).
