# Overnight busy push -> long NQ for two hours: ONE frozen check on 2021-01..2025-05-16 (register row 613) — FROZEN 2026-12-16 ~13:32 ET, before the check window is read

Family `overnight_busy_push_20261216` (the map that found it: `busy_push_map_20261216`, look 1648, docs/BUSY_PUSH_MAP_EXPLORE_20261216.md).
Script `scripts/edge_plan/busy_push_map.py` stages `rehearse` and `check`. Bucket PROP (MNQ, inside the 18:00-16:59 trading day; MES replication).

## Where it came from (explore 2016-09..2020-12, described, found by slicing: a LEAD)
At overnight half-hour boundaries (18:00-02:30 ET), when the last 30 minutes moved more than 80% of the same half-hour's last 250 sessions AND traded at
least about twice its usual volume for that half-hour, NQ rose over the next two hours by +0.0122 ADR20 MORE than the same half-hour's average two-hour move
(se 0.0044; ES +0.0124, se 0.0050); after up pushes and down pushes alike; both halves (+0.0033 / +0.0092 at 60 min); quiet pushes of the same size ~0.
Without the 5 worst days it got stronger. Reason on the record: the overnight drift (Boyarchenko, Larsen, Whelan, "The Overnight Drift"): dealers who
took the day's customer selling lay it off overnight; a burst of overnight volume is that inventory moving, and buyers absorb it.
The US-hours mirror (busy -> next hour down) is NOT this test: its NQ / ES result rested on 5 crash days.

## The frozen rule
- Decision at each half-hour boundary with ET clock >= 18:00 or < 03:00 (bars stamped at their start; price = close of the bar stamped one minute before, cv-118).
- Push m = (price now - price 30 min ago) / ADR20 (prior 20 sessions' full-session range). BIG: |m| above the prior 250 sessions' 80th percentile at the same half-hour.
- BUSY: the 30 minutes' volume / median of the prior 20 sessions' volume at the same half-hour > the explore's frozen upper-third cut: NQ 1.977, ES 2.022.
- Trade: LONG at the boundary price, out 120 minutes later, same contract (no stop: a described hold; a stop is a later step).
- Rolling references (ADR20, the 250-session quantile, the 20-session volume median) use bars before each decision only; the 2019-2020 bars feed them as predictors.

## The one check (window 2021-01-04..2025-05-16; never read for this question; row 276 read NQ/ES RTH CUSUM events in it, a different decision set)
- x = p120 - (the same half-hour's average p120 over ALL check-window nights), in ADR20 (hr-041: the drift baseline in the same pass). Session series = mean x of that session's signals.
- CONFIRMED needs all of: (1) NQ stationary-bootstrap one-sided p <= 0.05 on the session series (scripts/quant/validate.py); (2) NQ raw long net of cost > 0
  (p120 - 2 ticks - $1 fee, in ADR20); (3) both halves of NQ x above zero (split 2023-01-01); (4) ES x above zero. Printed beside, not deciding:
  ES p, the circular-shift placebo, 60-minute results, by-year, the 5-worst-days check, up vs down pushes, the volatility context (VIX9D/VIX, relative volume).
- Power said first: explore se 0.0044 over ~4.3 years; the check window is ~4.4 years -> se ~0.0045. If the effect is as seen (0.0122): found ~85 in 100.
  If half (0.006): ~35 in 100. My odds of CONFIRMED: about 1 in 3 (slicing-found leads shrink; rows 350 / 352 / 404 / 612).
- Rehearsal first, as its own command (cv-111): the check code on the EXPLORE window must reproduce the map's +0.0122 / +0.0124.

## Outcomes
- CONFIRMED: forward paper log the same day; a Sim1 seat (MNQ, overnight) only on the user's word.
- POSITIVE BUT NOT SHOWN (x > 0, p > 0.05): forward paper log as a watch; no order.
- NOT CONFIRMED (x <= 0): parked with the size the check could have seen; no paper log (user 12-16: a lead that failed its check gets no log).
No second cut of 2021-2025 for this question after the read; the sealed year and 2010-2016 are not touched.

## Addendum before the check (2026-12-16, after the rehearsal; the rule is unchanged)
The rehearsal (check code on the explore window) reproduces the map exactly (NQ x120 +0.0122, ES +0.0124). It also prints the explore halves AT 120 MINUTES:
NQ -0.0004 / +0.0248, ES -0.0058 / +0.0310: at the two-hour hold the gain is all 2019-2020 (the 'both halves' above was the 60-minute figure). ES net of
cost is negative on the explore window (-0.0086: a 2016-20 ES range of ~30 points makes 2 ticks + fee about 0.02 ADR20); ES is required only to have x > 0.
My odds of CONFIRMED lowered to about 1 in 4.

## Result (look 1649, 2026-12-16 ~13:33 ET): NOT CONFIRMED
| | NQ (the rule's market) | ES (replication) |
|---|---|---|
| signals / sessions | 1,179 / 466 | 1,176 / 436 |
| x120 above the same half-hour drift, pooled | -0.0011 | +0.0105 |
| session-weighted, bootstrap p | +0.007, p 0.046 | +0.012, p 0.008 |
| net of cost (raw long, ADR20) | -0.0028 | -0.0005 |
| halves 2021-22 / 2023-25 | -0.0106 / +0.0088 | -0.0006 / +0.0199 |
| placebo p | 0.61 | 0.006 |
| VIX9D/VIX high / low | +0.001 / -0.006 | +0.019 / -0.011 |
Conditions 2 (NQ net > 0) and 3 (both halves) fail. Autopsy: the NQ pooled mean is negative because nights with many signals (busy, volatile nights) lost while
single-signal nights gained (session-weighted +0.007). ES kept the effect and beat its placebo, but at MES size the gain (about 1 ES point) is eaten by 2 ticks + fee.
Same in both windows and both markets: better when VIX9D/VIX is above its median, and only in the later half of each window. Parked, no paper log, no new cut of 2021-25.
