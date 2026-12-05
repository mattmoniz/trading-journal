# Which ingredient carries the 09:59 opening rule: price travel, aggressor flow, or the ratio (register row 305)

FROZEN 2026-12-05 before any outcome of this look was read. Family `opening_half_hour_20261204`; claim `opening_half_hour_ingredients_20261205`;
runner `scripts/edge_plan/opening_half_hour_ingredients.py` (selftest 4/4).

User 2026-12-05: "Isnt the edge coming from monitoring cumulative aggressor bid or ask data at a point" / "Do the test".

## 1. Question

The registered rule (row 296, IN_BEFORE) reads at 09:59:00 on bars 09:30-09:58
`er = log((up movement / ask volume) / (down movement / bid volume))`, which is exactly `mv - fl`:
travel `mv = log(up movement / down movement)` minus flow `fl = log(ask volume / bid volume)` (cumulative aggressor flow,
same ranks as (ask - bid) / (ask + bid)). Does the trade come from the aggressor flow, from price travel, or from the ratio?

## 2. Already seen (disclosed)

On this same history, rows 295 / 296 reported travel, flow and price change descriptively: at 10:00 entry travel +0.104,
flow ("who traded more") +0.074 (~$4 a trade), price change +0.076, ratio +0.085; minute-bar 09:59 travel +0.093 vs ratio +0.089
(2011-2016: +0.090 vs +0.098). Row 295: ratio events with the cumulative total the same way +0.117 vs not +0.058.
This look is therefore in-sample: it can describe, not confirm.

## 3. Outcome-free description (describe stage, before the look)

NQ 2016-09..2025-05: rank correlation ratio-travel 0.997, ratio-flow 0.637, flow-delta 0.978, ratio-price change 0.936.
Same position as the ratio on 95.6% of sessions for travel, 62.5% for flow. On the ratio's event days flow is with it 56%.
Among travel events flow is on the same side 820 times and opposite 103 times. ES the same (0.994 / 0.600; 803 / 106).

## 4. Tests (one look, NQ; Holm over three at 0.05)

Every reading uses the rule's clock, percentile (prior 60, >= 30), top / bottom fifth and the registered ride
(enter at the 09:59 bar's open, +-0.25 ADR20, out after 120 minutes).

- **H1 FLOW alone**: mean ride of flow events > 0 (one-sided; day and month block bootstrap, the larger p). Power: se ~0.028 -> MDE ~0.08.
- **H2 RATIO minus TRAVEL**, per session (0 on a session without an event), two-sided. The rules differ on ~4% of sessions:
  only a difference of roughly 0.015 per session (~0.03 per event) is detectable; NOT SHOWN = "the same rule".
- **H3 flow with travel minus flow against travel**, among travel events, two-sided. 103 against-days: MDE ~0.26. Only a large
  effect can show; NOT SHOWN does not mean flow adds nothing.

ES: the same three as a check (not part of the Holm family). Descriptive: each reading's events, interval, halves, sides, tenths,
dollars at ADR20 910 (look 873); plain delta (contracts) and net price change; per-session mean of each rule.

## 5. What each outcome means

- H1 SHOWN and at least as strong as travel: aggressor flow is a separate source -> a flow-led rule gets its own registration and the
  untouched 2011-2016 check on the user's go.
- H1 SHOWN but weaker than travel, H2 / H3 NOT SHOWN: the edge is opening price travel (momentum); flow mostly travels with it.
  The setup is named for what it reads; the rule stays as registered (no re-selection on this history).
- H3 SHOWN: flow changes the trade on top of travel -> a combined rule registered for 2011-2016 on the user's go.
- Nothing changes the registered rule, the Sim1 build or the forward log. No retirement can follow (co-025 needs MDE <= 0.015 ADR20).

## 6. Result (look 880, run 2026-12-05; audit look 881)

NQ 2016-09..2025-05, every reading traded the same way (targets minus stops, 90% interval; dollars on 1 MNQ at ADR20 910):

| Reading | Events | Ride | Interval | $ / trade | ES | Halves | Long / short |
|---|---|---|---|---|---|---|---|
| RATIO (registered) | 926 | +0.089 | +0.042, +0.134 | +48 | +0.051 | +0.072 / +0.104 | +0.086 / +0.091 |
| TRAVEL | 923 | +0.093 | +0.048, +0.139 | +50 | +0.051 | +0.075 / +0.110 | +0.090 / +0.096 |
| PRICE (net change) | 933 | +0.100 | +0.054, +0.147 | +51 | +0.065 | +0.093 / +0.106 | +0.072 / +0.128 |
| DELTA (contracts) | 913 | +0.090 | +0.044, +0.137 | +42 | +0.061 | +0.122 / +0.059 | +0.037 / +0.145 |
| FLOW (delta share) | 898 | +0.062 | +0.016, +0.110 | +31 | +0.030 | +0.094 / +0.032 | +0.013 / +0.112 |

- **H1 flow alone: SHOWN on NQ** (+0.062, p 0.016, Holm 0.047), weaker than travel, NOT on ES (+0.030, p 0.15), fading (halves +0.094 / +0.032), almost all on the short side.
- **H2 ratio minus travel: NOT SHOWN, the same rule** (-0.0025 per session [-0.0084, +0.0031], MDE 0.011; ES +0.000).
- **H3 flow with minus against travel: NOT SHOWN** (+0.177, p 0.053, Holm 0.106; with +0.115 n 820, against -0.062 n 96; ES +0.059 / +0.010).
- Audit (look 881): the net price change recounted from bar timestamps equals the runner on all 2,106 NQ and 2,110 ES sessions. The flow-against
  penalty is 2016-2020 only (travel events: against -0.229 to 2020, +0.104 from 2021; with +0.115 / +0.114); inside the registered rule's own
  events the same (-0.191 to 2020, +0.119 from 2021). Not a filter.

**Reading (section 5, second branch): the edge is the opening's price movement.** The aggressor flow mostly moves with price; on its own it is
weaker, one-sided and fading, and it adds nothing reliable on top of price. The ratio's flow term does not change which days it picks
(same position as travel on 95.6% of sessions). The registered rule stays as it is (the simpler price readings are not re-selected on this
history: +0.100 vs +0.089 is well inside the noise); the setup is named for what it reads.
