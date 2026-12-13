# Inside-the-tussle, 10:00-10:59 entries: does the NQ result repeat on ES? (prereg, row 469)

**Frozen 2026-12-12 08:08 EST**, before any ES box, trade or outcome exists. Nothing in this test has been computed on ES.

## The user's words
- "What would pnl look like just trading from 10-11?" then "Are there any timeframes or ideas we can compound off this?" then "Yes write them up" (2026-12-12).

## What was seen before this freeze (NQ only, so this test cannot use NQ)
- Row 467's inside-the-tussle entry, as tested (stop past the far side, target 0.30 ADR20, held to 15:58), NQ RTH 2016-2026 minus sealed and picker days: 313 trades, +2.96 pts a trade.
- Split by entry hour (looks 1312, 1313; seven hours compared AFTER looking): entries 10:00-10:59 made +21.0 pts a trade (n 53, day-blocked 90% CI +6.6 to +34.6; 2016-22 +12.7, n 37; 2023-26 +40.3, n 16). Every other hour combined made -0.72.
- Because the hour was chosen as the best of seven, the NQ number is biased upward. Expect a true effect of about half, if any.

## Why it could be real (who is forced to trade, and when)
1. **Scheduled news at 10:00 ET** (ISM, JOLTS, consumer confidence, home sales). A tussle formed just before a release is traders waiting; the number forces someone to move.
2. **The morning sets the day.** By 10:00 the opening half hour has shown its hand, and a tussle resolving then picks the day's direction with most of the day's range still ahead (user 2026-12-11: big drive mornings are done by 11:00-11:30).
3. **The first real fight after the open** tends to land near 10:00 (row 469 cannot separate this; it is tested separately if this passes).
All three predict the same thing on ES, which carries the same news and the same morning: the 10:00 hour should pay on ES too.

## Data and build (fixed; no outcome used in any definition)
- **ES ticks**: `scratch/stat_model/ticks/ES` (2016-09..2022-12) and `scratch/msm/ticks/ES` (2023-03..2026-12), the stores row 453 already reads for its ES companion features.
- **Boxes**: the row-453 v2 builder (`scripts/tape_state/back_break.py`) run with ES as the main market and NQ as the companion (a `--sym ES` switch; the NQ run must stay byte-identical, checked by its selftest and a re-run parity check of one NQ month).
  - Every parameter stays as frozen in row 453 except the one in NQ points: the minimum box height `MIN_H` (2.0 NQ pts) is multiplied by that day's prior-20-session ES / NQ range ratio (both known before the session).
  - Same windows; the sealed window 2025-05-17..2026-06-14 and replay-picker days are left out.
- **Entry rule (row 467, unchanged)**: the first in-box minute where `OI_EP`, `ROUNDS` and `EDGE` agree in sign and each |value| is in the top third of its own ES distribution (RTH in-box rows, both windows pooled, features only). Enter at the next minute's open on the read side, only if that open is still inside the box. RTH only.
- **Bracket (as tested on NQ)**: stop past the far side of the box (by the row-453 buffer), target 0.30 x ES ADR20, held to the 15:58 bar. The walk is `tussle_scaled_bracket.walk` (stop checked first; a bar opening past a level fills at its open).
- **Costs (MES)**: 1 tick (0.25) entry slippage + $2 round trip at $5 a point = 0.40 pt.
- **The hour**: entry minute (the next minute's open) from 10:00:00 to 10:59 ET.

## Tests (one look, logged before the build reads any outcome)
- **P1 (primary)**: mean net ES points a trade of the 10:00-10:59 entries > 0. Day-block bootstrap (mean block 5 days, 4000 reps, seed 20261212), one-sided, **pass at p <= 0.05**.
- **P2 (secondary, Holm with P1 at 0.10)**: 10:00-hour mean minus the mean of all other RTH hours > 0, same bootstrap.
- **Described only**: the same in ADR20 units next to NQ's (+0.07 ADR); each window's sign; every hour's mean; the top-5-trade share; the base bracket (target 0.10 ADR, same stop).

## Power (stated before running)
- NQ per trade: sd about 55 pts = 0.18 ADR20. If ES gives about 50 trades in the hour, the standard error is about 0.026 ADR.
- If the true ES effect equals NQ's (+0.07 ADR): P1 passes about 85% of the time.
- At half that (+0.035 ADR, the likely true size after the best-of-seven pick): about 38%.
- If ES gives far fewer trades than 40, the result is reported as UNDERPOWERED, not as a failure.

## What each outcome means (next-step tree)
- **P1 PASSES**: the 10:00 effect is not NQ luck. Next: (a) a paper forward log of the 10:00-10:59 inside entry on NQ and ES together (about 10 trades a year, judged by the anytime-valid outcome gate); (b) row 470's news-minute test on ES too; (c) idea 3, the first tussle after the open at any clock time.
- **P1 FAILS with the ES mean at or below 0**: treat the NQ 10:00 hour as a best-of-seven artifact; park the hour idea and do not build on it. Row 470 still runs, because it asks about a mechanism, not the hour.
- **ES mean positive but P1 not passed**: NOT SHOWN, underpowered. Keep it as a lead; combine with row 470's evidence before deciding.
- **Retire rule**: this test cannot reach the house retire bar (MDE <= 0.015 ADR20, co-025); a null here parks the idea, it never retires it.

## Known limits
- ES and NQ move together, so ES is not a fully independent market; a pass says the effect is not NQ-specific noise, not that it is a law.
- The box builder's ES companion features (`ES_REL`) become NQ features in the ES run; the three entry reads use only the main market's own ticks.

## Amendment log
- (none)

## Result (look 1314; `scratch/tape_state/tussle_10am_es/result.json`)
- Build: ES boxes for 941 (2023-26) + 1,606 (2016-22) sessions. NQ builder output unchanged (24-day rebuild, 0 difference). The runner first reproduced NQ exactly (313 trades, +2.96; 10:00 hour 53 trades, +21.01, = +0.058 ADR, slightly under the 0.07 used for power).
- **ES 10:00-10:59 entries: 43 trades, +1.12 ES pts a trade (+$5.6 on 1 MES), 44% won, +0.003 ADR20.** Day-blocked 90% -1.16 to +3.70; **P1 one-sided p 0.237: not passed.** The top 5 trades are 206% of the total (without them the hour loses).
- P2 (hour minus the rest): +2.28 pts, p 0.115, not passed under Holm 0.10.
- All ES inside entries: 383 trades, -0.91 pts (-0.028 ADR). As on NQ, 10:00 is the best hour on ES (the others run -2.24 to +0.03), but its edge is about 1/20 of NQ's in ADR units.
- Per window: 2016-22 +1.01 pts (n 33, -0.012 ADR); 2023-26 +1.48 (n 10, +0.055 ADR).
- Base bracket (target 0.10 ADR): +0.33 pts, 65% won.
- **Frozen verdict: NOT SHOWN (ES mean positive, P1 not passed), kept as a lead per the tree, to be read with row 470.** Row 470 found the 10:00 hour is not driven by news shocks. Together: the NQ +21 a trade is mostly the best-of-seven pick; ES shows at most a sliver of it. The 10:00 hour is **parked as a money idea** (no forward log). What survives as a note: 10:00 was the best hour on both markets.
