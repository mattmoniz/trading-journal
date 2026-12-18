# Overnight order-flow trade: get out at 09:30 if it is behind (register row 640)

Frozen 2026-12-17 10:43 ET, before any 09:30 outcome is computed. Explore on 10 years (sealed window never loaded). Family / claim `ovn_flow_930_cut_20261217`.
The user 10:43: "You can do the 9:30 cutoff for the trade" (my offer after row 636: 16 of 29 paper trades were behind at 09:30 and lost -$8,168; hindsight).

## Trade (same rebuild as row 638, scripts/edge_plan/ovn_flow_side_10y.py, nights.parquet)
- Side: 6-9pm ET ask share of volume > 0.5 long, else short. Entry: open of the first 500V bar starting at or after 00:00 ET.
- Stop: 0.46 x ADR20 from entry (the live 400 pt / today's ADR20 872). Filled at the stop, or at the bar's open if it opens beyond it (cv-030). Checked bar by bar on 500V high / low.
- HOLD arm: out at the close of the last bar starting before 14:30 ET (live exit).
- CUT arm: identical, except at the open of the first bar starting at or after 09:30 ET, if the trade is still open and the price is on the losing side of entry, exit there.
- Money: ADR20 units x 872.1 x $2, minus $2 a trade (same in both arms). Nights 2016-09..2025-05-16 (10 years) and 2026-06-15..12-11 (described).

## The one counted read
D = CUT minus HOLD per night, 10 years, nights resampled (90% CI). PASS = mean D > 0 with the CI above 0, AND D > 0 in both halves (2016-09..2020-12, 2021-01..2025-05).
Also reported: CUT and HOLD $/night on their own, share of nights cut, what the cut nights did from 09:30 to 14:30, no-stop version, 2026-06..12, VIX9D/VIX and relative-volume splits (described).

## What follows
- PASS and CUT itself > 0: the cut goes on the SHADOW detector as a documented exit change (own build + review), judged on the forward paper log. Sim1 only on the user's word.
- PASS but CUT still <= 0: the cut reduces the loss but the trade still doesn't pay; stays a paper log.
- NOT SHOWN: no cut; the losing-at-09:30 split in row 636 was hindsight.

## Result (look 1722, 2026-12-17 10:44)
**NOT SHOWN.** 10 years (2,149 nights): CUT minus HOLD +$1.40 a night (90% -13.51..+15.74); halves -7.24 / +9.66 (opposite in sign). HOLD +$4.70 a night, CUT +$6.10, both ranges wide across 0. The cut fires on 39% of nights; those nights' 09:30-14:30 leg averaged -$19 (2016-20 +$14, 2021-25 -$52, 2026-06..12 +$56): sometimes they keep sinking, sometimes they come back, with no steady pattern. No stop: -$0.74. 2026-06..12: the cut would have COST $25 a night (HOLD +$192, CUT +$167). By year the cut's effect swings from -$9.5k (2018) to +$11.0k (2023).
Described only: high evening relative volume +$29 (+3..+54), VIX9D/VIX high third +$16 (-5..+38); 6 cells, not counted.
Parity with the live paper log: 26 of 29 live nights matched, side agrees on 92%; on the 24 agreeing nights live -$791 vs rebuild HOLD -$1,525 (live uses a fixed 400 pt stop, the rebuild 0.46 ADR20).
No cut. The row 636 'behind at 09:30' split was hindsight on 29 trades.
