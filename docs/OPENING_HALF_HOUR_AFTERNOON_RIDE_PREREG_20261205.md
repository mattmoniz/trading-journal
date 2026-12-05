# The afternoon after a one-sided opening half hour, with a stop and a target

Register row 300. Family `opening_half_hour_20261204`. Claim `opening_half_hour_afternoon_ride_20261205`.
Runner `scripts/edge_plan/opening_half_hour_pm_ride.py`. Drafted 2026-12-05 00:35 ET. Sections 1 to 6 are FROZEN at the commit that
adds this file, before the script reads an outcome.

## 1. Why this test, and what it cannot be

Row 299 (look 869) measured the average afternoon move after a one-sided opening: +0.010 ADR20 (-0.012, +0.032), NOT SHOWN.
Reading its saved cells afterwards showed something the average hides: the afternoon went the opening's way on 53.8% of event
days (ordinary openings 51.5%), with a median of +0.032 against the mean of +0.010. So there were more continuations than
reversals, and the reversals were larger. A stop and a target cap the size of both, so the count matters more than the size.

This idea came from looking at that history. So on that history it can be a **lead at most**, never a confirmation. Counting it as
more would need data that has not been read for it (the 2011-2016 history, on the user's go).

## 2. Data

- Stitched one-minute bars, 2016-09-09..2025-05-16 only, NQ (the test) and ES (a condition and reported). The same sessions and
  sides as row 299, from the frozen rule (`opening_half_hour_vault.table(B, 599, 'er')`; hr-022).
- Sessions without a 15:59 bar (half days) are left out.
- Not read: the held-back year (2025-05-17 on) and 2011-2016.

## 3. The one test

- **Events:** the registered rule's events (top or bottom fifth of the opening ratio at 09:59).
- **Trade:** enter at the open of the 11:59 bar in the opening's direction; stop and target 0.25 x ADR20 away (the family's
  barrier, unchanged); out at the close of the 15:59 bar. Scored by the family's own function (`drop_anticipation.first_passage`
  through `opening_half_hour_vault.rides`, delay 120, horizon 241), costs of 1.0 point included.
- **Statistic:** targets minus stops as a share of trades. One-sided for "above zero", the larger p of the day-block and
  month-block bootstraps (`opening_half_hour_vault.p_one`).
- **LEAD (found after looking, same history)** = p under 0.05 AND effect at least +0.05 AND both halves positive (split
  2021-01-01) AND ES positive AND dollars at today's size positive. Otherwise **NOT SHOWN**.

Reported without a verdict: the most one-sided tenth; ordinary openings (the middle three fifths, same trade, signed by their
side); long and short events against "always long" in the same window; by year; by how the morning trade ended (target, stop,
neither); a coin-flip direction on the same events; the morning and afternoon trades added per day.

## 4. Power and odds, stated before the look

About 915 events. A ride's spread is about 0.87, so the standard error is about 0.029.

- If the 53.8% carried straight into targets and stops (about 7 trades in 10 decided), the effect would be near **+0.05**.
- The test finds +0.072 or more 80% of the time. It finds +0.05 only about half the time.
- With no effect a false LEAD is 5% by the arithmetic, and more than that in truth, because the idea was picked from this history.
- A LEAD would then need 2011-2016 (about 595 events, standard error 0.036). A true +0.05 clears the family's bar there about
  4 times in 10; a true +0.09 about 8 in 10.

So even if the afternoon lean is real at the size the count suggests, the chance that it ends as a confirmed second trade is
roughly 1 in 5. The likeliest single outcome of this look is NOT SHOWN.

## 5. Next-step tree (co-022)

- **LEAD:** offer the user one look at 2011-2016 for this exact trade (a new read; their go), with the odds above. No sizing on
  it and no change to the registered rule meanwhile.
- **NOT SHOWN:** the afternoon is closed for this signal, with row 299's D1. No further afternoon variants.
- **Retire rule:** a NOT SHOWN here is not a powered null (the smallest effect found 80% of the time, 0.072 of a 0.25 ADR20
  barrier, is 0.018 ADR20, above co-025's 0.015). The idea is parked, not retired.

## 6. Selftests (synthetic only)

1. The entry bar is the 11:59 bar and the last bar is 15:59, against a brute-force walk on one synthetic day; a half day is left out.
2. No signal, pooled seeds: the test statistic is centred on zero.
3. Planted afternoon carry: LEAD. Planted in the events only, the ordinary openings stay near zero.
4. Long and short scoring and today's dollars.
