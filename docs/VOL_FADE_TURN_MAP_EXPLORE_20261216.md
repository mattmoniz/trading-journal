# When a burst of volatility fades, does price turn? A nine-market MAP of the fade's depth and speed (EXPLORE, described only) — 2026-12-16

Family `vol_fade_turn_map_20261216`. Script `scripts/edge_plan/vol_fade_turn_map.py`. Written BEFORE any outcome is read.

## Why (the user, 2026-12-16)
"as volatility starts to drop, it almost seems like that's the point at which things turn ... the bars height shortening, kind of look like size was being lifted
or pulled, allowing a shift in buyers or sellers ... It's just a matter of how big that low is or how quick or how the dynamics of that ... if we can identify a proper way to view that shift."
Not yet tested: rows 415 / 416 read the BURST (no turn in the next 10-20 bars after it); row 288 a 30-second stall; row 284 quiet -> burst. Nobody read the moment the burst's
bars shrink, by how far and how fast they shrink.

## What is mapped (no counted test, no verdict)
- Markets NQ ES RTY ZN 6E 6J GC CL SI, stitched front-month 1-minute bars (scratch/stat_model), 2016-09-09..2020-12-31 only; 2021-01..2025-05-16 kept for a check.
- Bar speed r = the 1-minute bar's high-low / ADR20. Speed now v = mean r of the last 5 closed bars. Normal speed = the median over the prior 20 sessions of the
  per-session mean r in the same 5-minute clock slot (causal). Ratio q = v / normal.
- BURST starts at the first bar with q >= 3 AND the 15-minute move >= 0.08 ADR20 (its side = the burst's side); one burst per 60 minutes per market.
- From the start the running peak P = max q so far (causal). The FADE to depth k (k = 0.6, 0.4, 0.25 of the peak) = the first later bar with q <= k x P, within 90 minutes.
- At the fade bar's close: how quick (minutes from the peak to the fade: <= 5, 6-15, 16-45, 46-90), how far price went on the burst's side from the start to the fade
  (extension, ADR20), and the outcome = the move over the next 30 / 60 / 120 minutes AGAINST the burst (+ = it turned), same contract.
- Beside it: the same bursts read at fixed times after the start (10 / 20 / 40 minutes) whatever the speed did, and the clock-block drift.
- Day-clustered standard errors; both halves (2016-18 / 2019-20); the 5 worst days dropped; crash months (2018-02, 2018-10..12, 2020-02..04) dropped.

## What would make it a lead
A depth x speed cell where the turn is clearly larger than the fixed-time reading of the same bursts, in several markets, both halves, surviving the crash / worst-day checks,
with a reason (size pulled: the fast side stops getting paid). Then one frozen check on 2021-01..2025-05-16.

## Result: see register row 614 (map look 1650; euro check look 1651 NOT CONFIRMED). Claims vol_fade_turn_map_20261216, euro_burst_fade_20261216.
