# After a one-sided opening half hour: the afternoon, the evening and the next morning (direction, volume, range)

Register row 299. Family `opening_half_hour_20261204` (the same idea as rows 295 to 298). Claim `opening_half_hour_day_evening_20261204`.
Runner `scripts/edge_plan/opening_half_hour_after.py`. Drafted 2026-12-04 22:37 ET. Sections 1 to 7 are FROZEN at the commit that
adds this file, before the script reads an outcome.

The user (2026-12-04, about 22:32 ET, after row 296's report and the pass odds): "So what is the edge and how could we trade it" /
"How have the days and evenings panned out when this happens? How was volume or volatility" / "Direction!".

## 1. The question

Row 296 confirmed one trade: a one-sided opening half hour, entered at 09:59 with its side and held for up to two hours. This look
asks what the rest of that day did, and the evening and morning after it:

- **Direction.** After the two hours end, does price keep going the opening's way, stall, or give it back? In the afternoon, in the
  evening session, overnight, and in the next day's cash session.
- **Volume and range.** Were those afternoons and evenings busier or wider than normal?
- **Day shape.** How often was the day's extreme against the opening already in by 09:59, and where did the day close?

It is a description of history with a small set of tests. It is not a new trading rule.

## 2. Data

- Stitched one-minute bars, **2016-09-09..2025-05-16 only** (the window rows 290 to 296 already read). NQ is the test; ES is reported.
- Not read: the held-back year (2025-05-17 on; the frame asserts it) and the 2011-2016 history (its one look for this idea was
  spent on the registered rule, look 865; new outcomes there need a new go from the user).
- Sessions and sides come from the frozen rule (`opening_half_hour_vault.table(B, 599, 'er')`, hr-022): every session with a
  reading at 09:59, its percentile among the prior 60, its side (above or below the middle).
  - **Events** = top or bottom fifth (the registered rule's trades). **Outer tenth** = the most one-sided tenth on each side.
  - **Middle** = the middle three fifths, signed the same way. It is the comparison: an ordinary opening.

## 3. What is measured

Prices by the bar's start time, New York time. "Close at T" is the close of the last bar that starts at or before T (no more than
10 minutes earlier); "open at T" is the open of the first bar that starts at or after T (no more than 10 minutes later).

**Direction** (each divided by that day's ADR20 and signed by the opening's side, so plus means "the opening's way"):

| Cell | From | To | Test |
|---|---|---|---|
| The two hours (known, row 296) | open of 09:59 | close of 11:58 | no |
| **Afternoon** | close of 11:58 | close of 15:59 | **D1** |
| After the close | close of 15:59 | close of 16:59 | no |
| Across the break | close of 16:59 | open of 18:00 | no |
| **Evening** | open of 18:00 | close of 23:59 | **D2** |
| **Overnight** | close of 23:59 | close of 09:29 next day | **D3** |
| **Next day's cash session** | open of 09:30 next day | close of 15:59 next day | **D4** |
| Held to the close | open of 09:59 | close of 15:59 | no |

The evening, overnight and next-day cells use only days whose evening session opens the same calendar day (Monday to Thursday
events; a Friday has no evening). A price change across a contract change is never used.

**Volume and range** (unsigned). For five windows (the opening 09:30-09:58, the two hours 09:59-11:58, the afternoon 11:59-15:59,
the evening 18:00-23:59, the overnight 00:00-09:29): contracts traded and high minus low, each as the log of its ratio to the median
of the same window over the prior 20 sessions (at least 10; hr-003). The test is events minus middle:

| Test | Window | Measure |
|---|---|---|
| **A1** | afternoon | range |
| **A2** | evening | range |
| **A3** | afternoon | volume |
| **A4** | evening | volume |

**Day shape** (reported, no test; events against middle, signed by side): the extreme against the opening was already in by 09:59;
the close is beyond the 09:59 price the opening's way; the close is in the third of the day's range on the opening's side; the
afternoon made a new extreme the opening's way; the afternoon broke the morning's other extreme; the largest move for and against
between 09:59 and 16:00, in ADR20.

Also reported without a test: long and short events apart (in market direction, with every session's own drift beside them), the
outer tenth, both halves (split 2021-01-01), ES.

## 4. Tests and statistics

- 8 tests in two families of four: direction (D1 to D4, the events' mean against zero) and activity (A1 to A4, events minus middle).
- Each mean and 90% interval comes from 10,000 bootstrap draws, by day and by calendar month; the wider interval and the larger p
  are used. p is two-sided: price could carry on or turn back.
- Holm within each family at 0.05. So the chance of at least one false "shown" across both families is up to about 10%.
- **SHOWN** = Holm-adjusted p under 0.05. Otherwise **NOT SHOWN**, with the interval.

A SHOWN cell is a lead on history the rule was built on. It is not a confirmation of anything.

**Already seen, stated here:** look 863 read the same events' unhedged path from the raw trades: +3.1% of ADR20 by noon and +4.7% by
the close, with no interval. So D1's rough size (about +1.6% of ADR20 from noon to the close) is known before this look. D1 puts an
interval on it; it is not a fresh discovery.

## 5. Power, stated before the look

About 926 events (about 740 with a same-day evening) and about 1,380 middle sessions.

- An afternoon's price change has a spread of roughly 0.35 to 0.45 ADR20, so the events' mean has a standard error near 0.013.
- With four tests, the look finds an afternoon effect of about **0.043 ADR20 (about 27 points today)** 80% of the time.
- The rule's own two-hour drift is +0.031 ADR20. An afternoon carry that large would be SHOWN only about 4 times in 10.
- So this look can show a large carry or a large give-back. It cannot rule out a small one, and NOT SHOWN will not mean "nothing".

The script recomputes these from every session's values (no event split) and prints them before any event number.

## 6. Next-step tree (co-022)

- **D1 SHOWN, carry:** "hold past noon" becomes a registered variant for one test on 2011-2016 (a new read, on the user's go).
- **D1 SHOWN, give-back:** the two-hour exit is doing its job; note it on the rule's card. No new test.
- **D2 or D3 SHOWN (either way):** a candidate evening rule (with or against the morning's side from 18:00). It needs its own
  pre-registration, the 2011-2016 history on the user's go, and a from-scratch Globex evaluation (hr-002, hr-039).
- **D4 SHOWN:** a candidate next-day lean; same path as the evening rule.
- **A1 to A4 SHOWN:** context for sizing and expectations only (for example a card line "after a one-sided opening the afternoon is
  usually quieter"). Not a direction rule.
- **Nothing SHOWN:** the edge is the morning trade and nothing more has been shown after it. No further variants on this window.
  The registered rule is unaffected.
- **Retire rule:** none applies. This is a description; a NOT SHOWN here is not a powered null unless its interval is inside
  +-0.015 ADR20 (co-025).

## 7. Selftests (synthetic only)

1. Every cell equals a brute-force recount from explicit timestamps on one synthetic day, including a Friday (no evening).
2. Flipping the side flips every direction cell and leaves the volume and range cells unchanged; a day whose next session is a
   different contract gets no across-the-break cell.
3. No signal, pooled seeds: each test statistic is centred on zero.
4. Planted: an afternoon carry and an evening give-back are both SHOWN with the right signs; a quieter afternoon on event days is
   SHOWN by A1.
5. Holm and the power arithmetic.
