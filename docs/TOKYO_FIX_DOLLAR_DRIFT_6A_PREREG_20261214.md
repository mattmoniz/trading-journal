# The dollar into the 09:55 Tokyo fix on EVERY Tokyo day, confirmed on the Australian dollar (6A) (register row 559)

Frozen 2026-12-14 18:02 ET, before any 6A file exists on this machine (none downloaded). Family / claim `tokyo_fix_dollar_drift_6a_20261214`. Script `scripts/edge_plan/tokyo_fix_dollar_drift_6a.py`, written after this freeze, must implement exactly this.

## Where the idea came from (found post hoc, so it cannot count where it was found)
- Row 555 (euro, look 1476) and row 558 (yen, look 1487) both tested the GOTOBI-day effect and both were NOT SHOWN as counted.
- Beside, both showed the same thing on ORDINARY days: the dollar rises 09:00 -> 09:55 JST into the Tokyo fix (yen +0.0177 ADR20, t 5.0, both halves alike; euro +0.0061, t 2.5), is flat in the hour before (08:00 -> 08:55: yen -0.0035, euro -0.0016), and gives back after (10:00 -> 10:55: yen -0.0121 t -3.6, euro -0.0058 t -2.9).
- Mechanism: Japanese banks set the day's customer dollar rate at 09:55 and fill dollar demand from importers, life insurers and funds every business day, not only on gotobi; dealers pre-hedge into the fix and unwind after.
- Two currencies were looked at, so a third, unseen one is the fair check. The Australian dollar trades heavily in Tokyo hours; if the effect is the dollar (not the yen), 6A should FALL into the fix too.

## Measure (one counted test)
- Tokyo sessions from `gotobi_tokyo_fix.tokyo_sessions()` (all of them, gotobi and not), unchanged.
- x = -(P[09:55 JST] - P[09:00 JST]) / ADR20 on 6A (`clock_step.table`, Asia/Tokyo clock, fire_off 0; `gold_clock_times.adr20`, earlier days only). Positive = dollar up = 6A down. Direction fixed by the two earlier currencies; nothing picked from 6A.
- COUNTED over 2016-09-12..2025-05-16 (the same window as rows 555 / 558): mean x > 0, one-sided p <= 0.05 by `clock_step.stat` (stationary bootstrap; HAC t reported).
- If the 6A history starts after 2016-06-01, the counted window starts on the first day with a full ADR20 (amendment from file dates only, before any price is read).
- Held back, not read: after 2025-05-16 (on 6A, 6E and 6J alike).

## Beside (described, never counted)
- Placebo windows 08:00 -> 08:55 and 10:00 -> 10:55 JST (the effect should be fix-specific).
- After the fix, 09:55 -> 11:00 JST (the give-back, x with the opposite sign).
- Each half (2016-20, 2021-25); by year; gotobi vs other days.
- Dollars: full 6A (100,000 AUD, tick 0.00005 = $5) and micro M6A (10,000 AUD, tick 0.0001 = $1); cost 2 ticks + $2.40 a side ASSUMED (the 6E Lucid fee, not confirmed for 6A) = $14.80 full. Whether 6A / M6A is on the user's Lucid list is not known: ask before any seat.
- Context splits (standing rule): stress, VIX, relative volume (`clock_step.context`).

## Arrival checks (outcome-blind, before the look)
- Contracts per year, price scale (6A plausible 0.5 - 1.2 dollars an AUD; add `'6A': (0.5, 1.2)` to ingest_scid PLAUSIBLE), house `roll.py`, sessions per year, a 09:00 and 09:55 JST price on at least 95% of Tokyo sessions.

## Power
- At yen-like spread (sd about 0.16 ADR20) and about 2,100 days, the one-sided 0.05 MDE at 80% power is about 0.009 ADR20. The yen showed 0.018 and the euro 0.006: a pass is likely if the 6A effect is yen-sized, about a coin flip if euro-sized.

## Verdict, next steps
- PASS: the every-day dollar drift into the Tokyo fix is real across currencies: leads card + a forward paper log (6J / 6E / 6A) the same session; held-back looks and any seat only on the user's word, and only if a version clears cost.
- NOT SHOWN: the drift is a yen / euro matter only; parked with the yen / euro description kept.
