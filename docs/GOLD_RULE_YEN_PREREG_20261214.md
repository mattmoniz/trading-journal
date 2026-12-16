# Gold's frozen monthly-level rule, unchanged, on the yen (register row 561)

Frozen 2026-12-14 18:37 ET. Yen history (6J, 2016-03-10 on) was loaded today for row 558, which read ONLY prices at 09:00 / 09:55 / 11:00 Tokyo (19:00-22:00 New York) and the 20-day range: no pit-hours level touch, no 15:00 price, nothing of this rule's outcome. Family / claim `gold_rule_yen_20261214`; script `scripts/gold_crude/stage_m_6j.py`. Research only.

## Why
- Gold's rule (row 392) is real; row 560 just confirmed it on silver (PASS, +$31 a micro). Row 482: the stock indexes, the 10-year and the euro did not confirm (the euro about zero: +$0.30 a micro net).
- The mechanism (a new month-to-date extreme in the main session runs to the close: monthly breakout traders and stops) needs a market that trend followers and macro funds trade on monthly breaks. The yen is among the most trend-followed currencies and a haven like gold. Honest odds before the look: about 1 in 6 (the euro, the closest market, was flat).

## The rule (frozen; stage M unchanged, `scripts/gold_crude/stage_m.py`; only the yen's constants are new, set exactly as stage M set the euro's)
- Main session 08:20-15:00 ET (the old CME FX pit hours; 15:00 ET = 14:00 CT, the CME FX daily settlement), as 6E in row 482.
- Dollars: one micro yen (MJY, 1,250,000 yen) = $1,250,000 a dollar of price; micro tick 0.000001 = $1.25; cost = 2 micro ticks + the micro's $2 round trip = $4.50 (stage M's convention, as M6E). Levels round to the full 6J tick 0.0000005. Bars snapped to that tick.
- Window as the euro's in row 482: bars from 2016-09-16, counted from 2016-11-01 to 2025-05-16. Held back 2025-05-17..2026-06-14 not read (stage M's assert).

## The counted test (one)
- Stage E's `test` on the fresh trades: mean day-summed net dollars, one-sided above zero, stationary bootstrap. PASS = p <= 0.05; FRAGILE = net a day without its 3 best days <= 0.

## Described beside
- Stage E's description; same-day overlap with the euro's fresh trades (row 482's saved `scratch/gold_crude/stage_m/trades_6E.parquet`) and with gold's; context splits (VIX9D/VIX stress, VIX level, 15-minute relative volume); 2026-08..latest.
- Dollars on the full 6J ($12,500,000 a dollar; $17.30 a round trip at the assumed Lucid fee) beside the micro.

## Power
- From `stage_m_6j.py check` (18:37, before the look): 2,237 sessions, 36 contracts, about 154 event days. A gold-sized effect passes at 0.05 about 73% of the time; half of gold's about 30%.

## Next-step tree
- PASS: leads card + paper log the same session; held-back look and any seat on the user's word (6J / MJY on the Lucid list unknown).
- NOT SHOWN: parked (one null); the rule stays a metals rule.

## RESULT (2026-12-14 18:37 ET, look 1489, `scratch/gold_crude/stage_m_6j/result.json`)
- **NOT SHOWN.** 97 fresh trades (11.5 a year), one micro MJY: gross -$1.03, net -$5.53 a trade; day-sum mean -5.96 (90% -13.57..+1.26), one-sided p 0.917. Halves -6.8 / -4.2; full 6J net -$27.6. The level-already-traded complement -4.09.
- Described: on the 16 days the euro also broke a fresh level (same side 95%), +3.9; other days -7.4. 2026-08..latest: 6 trades, -5.75.
- Autopsy: there is no move after the yen's fresh monthly break (gross about zero), as with the euro. The rule is a metals rule (gold row 392, silver row 560); seven non-metal markets now null. Parked (one null).
