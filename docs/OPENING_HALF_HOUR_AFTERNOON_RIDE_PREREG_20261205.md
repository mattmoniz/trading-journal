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

## 7. RESULT (look 871, 2026-12-05 00:36 ET; audit look 872, 00:37; written 00:38): NOT SHOWN, and the small afternoon lean is not specific to one-sided openings

NQ 2016-09-09..2025-05-16: 2,078 sessions with a full afternoon, 917 events. Output `scratch/edge_plan/opening_half_hour_pm_ride/`.

**What the test could see** (from every session's spread, before the split): standard error 0.028; +0.070 found 80% of the time;
a true +0.05 found 55% of the time.

| | N | Targets minus stops | 90% interval | One-sided p | Targets / stops / neither | $ a trade today | Halves | Verdict |
|---|---|---|---|---|---|---|---|---|
| **NQ events (the test)** | 917 | **+0.045** | -0.002, +0.092 | **0.062** | 352 / 311 / 254 | +$19 | +0.025 / +0.063 | **NOT SHOWN** (p above 0.05, effect under +0.05) |
| ES events (reported) | 911 | +0.065 | +0.018, +0.111 | 0.015 | 374 / 315 / 222 | +$22 | +0.070 / +0.060 | not a test |

A coin-flip direction on the same NQ events reaches +0.045 in 6.6% of draws.

**Is it about one-sided openings? No** (audit, from the saved rides; post hoc, no verdict):

| | NQ | ES |
|---|---|---|
| Events | +0.045 (-0.002, +0.092) | +0.065 (+0.018, +0.111) |
| Ordinary openings (same trade, the ratio's side) | +0.040 (-0.005, +0.086) | +0.031 (-0.013, +0.075) |
| Events minus ordinary | +0.005 (-0.059, +0.069) | +0.034 (-0.030, +0.100) |
| The most one-sided tenth | +0.021 | +0.016 |
| Every session pooled | +0.042 (+0.011, +0.073), two-sided p 0.027 | +0.046 (+0.015, +0.077), p 0.016 |

- No dose response: the most one-sided tenth is the weakest band, and the ride by tenth of the ratio's percentile is flat and noisy.
  The morning effect is the opposite (most one-sided tenth +0.13 to +0.15, ordinary openings about zero).
- Every session by year (NQ): 6 of 10 above zero, carried by 2018 (+0.115) and 2022 (+0.142); the other years lie between -0.04
  and +0.05. ES: 7 of 10.
- That is the pattern row 259 found for "the day's direction carries into the close" (present in sell-off years, absent
  otherwise), which was tested on 2026-12-03 and parked (rows 259 and 263). It is not a new lead and no new test is proposed.
- By how the morning trade ended, NQ and ES disagree (NQ: after a morning stop +0.114, after a target +0.040; ES: +0.032 and
  +0.127). No pattern.

**Audit.** An independent recount from explicit New York timestamps (a plain walk over the bars 11:59 to 15:59) gives the same
ride and the same entry price for every one of the 2,078 NQ and 2,066 ES sessions. 21 NQ sessions without a 15:59 bar were left out.

**Reading.**
1. With a stop and a target the afternoon trade after a one-sided opening scored +0.045, about what the 53.8% count suggested.
   The test had about an even chance of finding an effect that size and missed its bar narrowly. By the rule frozen beforehand
   it is NOT SHOWN.
2. More important: ordinary openings score the same. Whatever leans the afternoon, it is not the one-sided opening. The user's
   signal is a morning signal.
3. The all-session lean is small, sits in two sell-off years and matches an idea already tested and parked.

**Next (section 5, NOT SHOWN):** the afternoon is closed for this signal, with row 299's D1. No further afternoon variants.
Parked, not retired. The registered morning rule (row 296) is unaffected.
