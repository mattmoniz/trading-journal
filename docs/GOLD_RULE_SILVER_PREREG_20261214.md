# Gold's frozen monthly-level rule, unchanged, on silver (register row 560)

Frozen 2026-12-14 18:31 ET. Silver history (SI, 2011-05-27 on) was loaded today for row 557, which read ONLY prices at 11:55 / 12:00 / 12:05 London (about 06:55-07:05 New York) and the 20-day range: no pit-hours level touch, no pit-close price, nothing of this rule's outcome. Family / claim `gold_rule_silver_20261214`; script `scripts/gold_crude/stage_m_si.py`. Research only: no order, no server change.

## Why (the mechanism, and why silver)
- Row 392: on gold, the first pit-hours touch in a month of one of that month's seven levels, when the month had not traded there before, runs WITH the move into the pit close (stage E, 2019-01..2025-05-16: +$19.31 a micro net, Holm 0.047; robust to the tick snap, row 482 check). Stage H: it is a NEW MONTH-TO-DATE EXTREME IN THE MAIN SESSION, not pivot math.
- Row 482: the same rule failed on NQ, ES, RTY, ZN and the euro. Its write-up: "revived only with a new market whose session and mechanism resemble gold's (e.g. silver, when data exists)". Silver is gold's sibling: the same exchange (COMEX), the same metals dealers and funds, the same morning-to-settlement main session, and it closes five minutes before gold.

## The rule (frozen; stage M's own functions, `scripts/gold_crude/stage_m.py`, imported unchanged; only silver's constants are new)
- Levels per calendar month from the front contract's own prior-month bars (stage H `calc_seven`, `period_hlc`, at least 12 days of 300+ bars), rounded to SI's tick 0.005.
- Event: each level's FIRST pit-hours touch of the month (stage H `scan_touches`), kept as FRESH when the level had not traded at any hour earlier that month.
- Trade WITH the move, entry at the touch minute's close, exit at the last pit minute's close, same day. Bars snapped to the tick grid (row 482's convention).
- **Silver's main session: 08:25-13:25 ET**, the old COMEX silver open-outcry hours; 13:25 ET = the daily settlement minute (CME: the active month settles on the 12:24-12:25 CT volume-weighted price). Gold's is 08:20-13:30.
- **Dollars: one micro silver (SIL, 1,000 oz) = $1,000 a dollar of price; tick 0.005 = $5. Cost = 2 ticks + 2 x $0.80 (gold's house convention, `stage_ab.spec('GC')`) = $11.60 a round trip.** The SIL fee is not confirmed (row 557 used the same assumption).

## The counted test (one)
- Stage E's `test` on the FRESH trades, unchanged: the mean of the day-summed net dollars over event days, one-sided above zero, `validate.stationary_boot_p`; 90% `block_ci`.
- **Window: 2011-07-01 (the month after the first full month of SI bars, June 2011) to 2025-05-16.** Bars read from 2011-05-27 (the first SI session). The held-back window 2025-05-17..2026-06-14 is NOT read (the assert in stage M stays).
- **PASS = one-sided p <= 0.05** (one test, no family to correct). FRAGILE beside a PASS = the net a day without its 3 best days <= 0.

## Described beside (never a second test)
- Stage E's whole description (halves 2011-18 / 2019-25, each year, longs / shorts, without the 3 best, deepest drop, the level-already-traded complement, HAC / sign / Wilcoxon, month sums).
- Same-day overlap with gold's trades (does silver only echo gold's signal?): the share of silver event days that are gold event days, and the silver result on days gold had no event.
- After the held-back window: 2026-08..latest (stage M's recent window), described only.
- Context splits (standing rule): VIX level and the day's relative volume, described.

## Power (before the look)
- Gold's confirm day sums: effect about 0.183 sd an event day (row 482 check). Silver: about 18 event days a year x 13.9 years = about 250 event days. A gold-sized effect passes at 0.05 about 89% of the time; half of gold's about 42% (`stage_m_si.py check`, 250 event days expected, 3,608 sessions, 71 contracts).
- My odds before the look: silver shares gold's session, dealers and the fixing culture, and gold's rule is real; but five unlike markets failed. A PASS: about 1 in 3.

## Next-step tree
- PASS (not fragile): leads card + a forward paper log for silver the same session (saved regardless); the held-back look and any Sim1 seat only on the user's word; SIL on the user's Lucid list to be checked first.
- PASS, FRAGILE: paper log only, no seat talk until 20 forward trades.
- NOT SHOWN: parked (co-025, one null); gold stays a one-market rule.

## RESULT (2026-12-14 18:34 ET, look 1488, `scratch/gold_crude/stage_m_si/result.json`)
- **PASS (not fragile).** 219 fresh trades on 194 days (15.9 a year), one micro SIL: gross +$42.76, **net +$31.16 a trade**; day-sum mean +$35.18 (90% +9.18..+62.09), one-sided p 0.015. HAC t 2.05, sign p 0.049, Wilcoxon p 0.048; 125 months, +$54.6 a month. Halves +37.6 (101) / +25.6 (118); 11 of 15 years positive (2013, 2014, 2022 the losers); without the 3 best days +20.2 a day; best +1,058, worst -672, deepest drop -2,507. The level-already-traded complement: -9.66 (the freshness matters, as in gold).
- **Audit:** six trades (2014-2025, four levels) re-derived from the raw contract bars with separate code: level, freshness, touch minute, entry, exit and points equal on all six.
- **Gold overlap (described, the key fact):** the two metals break the SAME way on the same day (88 of 89 shared days). Silver earns +$115 a trade on days gold also breaks a fresh level, about nothing on silver-only days (2011-18 +74 vs +8; 2019-25 +128 vs -12). Gold works on its own (+$17.65 a micro, p 0.006) and better with silver (+$48.60). Silver is a bigger second leg of gold's signal when the metals break together, not an independent edge.
- **Context (described):** higher on VIX9D/VIX stress days (+39 vs +19) and high relative volume (+48 vs +10), lower at high VIX (+10 vs +50).
- **After the held-back window (2026-08..latest, described):** 3 trades, +$682 each.
- **Next (tree):** leads card + forward paper log the same session (unconditional rule counted; the gold-same-day split logged beside). Held-back look (2025-05-17..2026-06-14) and any Sim1 seat only on the user's word; SIL on the Lucid list unconfirmed; SIL sd $237 a trade, so a seat needs a stop design first. The "metals break together" version is post hoc: it can only be counted on the held-back months or forward.
