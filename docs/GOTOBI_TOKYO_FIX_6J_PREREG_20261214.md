# The yen into the 09:55 Tokyo fix on gotobi days (register row 558)

Frozen 2026-12-14 17:56 ET. The user's yen (6J) download finished at about 17:45. No yen file has been ingested or read for any price. Family / claim `gotobi_tokyo_fix_6j_20261214`. Script `scripts/edge_plan/gotobi_tokyo_fix_6j.py`, to be written after this freeze; it must implement exactly this.

## Mechanism
- Japanese importers buy DOLLARS with yen at the 09:55 Tokyo fix on the 5th / 10th / 15th / 20th / 25th and month-end ("gotobi"; Ito & Yamada, NBER w21518: dollar-yen rises into 09:55 on those days, then gives back).
- Row 548 (NQ) was a clean null; row 555 (the euro) showed the OPPOSITE: no gotobi effect, but a dollar-buying drift into the fix on ORDINARY days. The yen is where the documented effect lives, so this is the direct test.
- 6J is priced in dollars per yen, so dollar buying means 6J FALLS into the fix. The direction is fixed by the mechanism (D = -1). No side is picked from the data.

## Measure (one counted test, row 555's exactly, on 6J)
- Dates and the control exactly as rows 548 / 555: `gotobi_tokyo_fix.gotobi()` / `tokyo_sessions()` and its `welch`, imported unchanged (the 6E script's `GT.tables` too, if it takes the root as data).
- y = (P[09:55 JST] - P[09:00 JST]) / ADR20 on 6J (`clock_step.table`, Asia/Tokyo clock; `gold_clock_times.adr20`, earlier days only).
- COUNTED over 2016-09-12..2025-05-16 (the 6E window; the direction is not picked, so no years are spent on a pick): -(mean gotobi - mean other) > 0, one-sided Welch p <= 0.05.
- If the 6J history starts after 2016-06-01 (warm-up), the counted window starts on the first day with a full ADR20; recorded as an amendment from file dates only, before any price is read.
- Held back, not read: after 2025-05-16.

## Beside (described, never counted)
- The raw gotobi mean and the raw ORDINARY-day mean (does the yen show the euro's every-day drift into the fix? -1 x mean other > 0 is the euro's sign).
- Each half (2016-20, 2021-25); by year; month-end gotobi vs the others.
- After the fix, 09:55 -> 11:00 JST (the documented give-back).
- Dollars per full 6J (12,500,000 yen; tick 0.0000005 = $6.25) net of 2 ticks + $2.40 a side (the 6E Lucid fee, ASSUMED for 6J: not confirmed) = $17.30 a round trip. Whether a micro yen contract exists on the user's list is not known: ask before any seat.
- Context splits (standing rule): stress, VIX level, relative volume, via `clock_step.context`.

## Arrival checks (outcome-blind, before the look)
- Contracts per year, price scale (6J plausible 0.004 - 0.015 dollars a yen), roll with the house `roll.py`, sessions per year, a 09:55 JST price on at least 95% of Tokyo sessions.

## Verdict, next steps
- PASS: leads card + paper log the same session; held-back look and any seat only on the user's word, and only if it clears the cost.
- NOT SHOWN: gotobi is not visible in the yen futures at 09:00-09:55; parked (the euro's ordinary-day drift is described beside either way).

## RESULT (2026-12-14 18:00 ET, look 1487, script `scripts/edge_plan/gotobi_tokyo_fix_6j.py`)
- Arrival: 44 contracts (6JM16..6JH27), one price scale, roll 2,781 sessions from 2016-03-10 (43 rolls); 09:00 and 09:55 prices on 99.2% of Tokyo sessions; window start unchanged (no amendment needed). MDE 0.0197 ADR20; cost 0.023 ADR20.
- COUNTED: **NOT SHOWN.** Gotobi minus other +0.0097 ADR20, t 1.22, one-sided p 0.11 (607 / 1,493).
- Beside: the gotobi extra was there 2016-20 (+0.034, t 2.9) and is gone 2021-25 (-0.014). The dollar rises into 09:55 on EVERY Tokyo day (gotobi +0.025 t 3.5, other +0.015 t 3.6; all days +0.017 / +0.019 in the two halves), flat in the hour before (08:00 -> 08:55 -0.0035), gives back after (09:55 -> 11:00 -0.0215 t -5.8). The euro (row 555) shows the same shape, smaller. About +$14.70 gross a full 6J on all days vs $17.30 assumed cost: under cost. Context: larger on low-stress / low-VIX / low-volume days.
- Next: the every-day drift was found post hoc, so it is tested fresh on the Australian dollar: row 559, `docs/TOKYO_FIX_DOLLAR_DRIFT_6A_PREREG_20261214.md` (needs the user's 6A download).
