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

## 8. RESULT (look 869, 2026-12-04 22:44 ET; audit look 870, 22:47; written 22:50): the opening's direction is a two-hour effect; nothing after it is shown, and the gain is not given back

NQ 2016-09-09..2025-05-16: 2,099 sessions with a reading, 926 events (465 up, 461 down; 723 with a same-day evening), outer tenth 486,
middle 1,173. ES: 919 events. Output `scratch/edge_plan/opening_half_hour_after/` (`run.log`, `audit.log`, `after.json`, `after_<ROOT>.parquet`).

**What the look could see** (computed from every session's spread before any event number; 80% of the time, first Holm step):
afternoon 0.044 ADR20 (28 points today), evening 0.025 (16 points), overnight 0.038 (24 points), next day 0.075 (48 points); afternoon
range 8%, evening range 9%, afternoon volume 5%, evening volume 7%.

**Direction** (ADR20, plus = the opening's way; 90% interval; points at today's ADR20 of 638):

| Window | Events | Interval | p (Holm) | Went its way | Points today | Outer tenth | Ordinary openings | Verdict |
|---|---|---|---|---|---|---|---|---|
| The two hours, 09:59 to 11:59 (known) | +0.034 | +0.016, +0.052 | 0.002 | 53.5% | +21 | +0.052 | +0.000 | not a test here |
| **D1 afternoon**, 11:59 to 16:00 | +0.010 | -0.012, +0.032 | 0.44 (1.0) | 53.8% | +7 | +0.002 | +0.012 | NOT SHOWN |
| After the close, 16:00 to 17:00 | +0.006 | -0.002, +0.013 | 0.19 | 52.5% | +4 | +0.003 | +0.003 | no test |
| Across the break, 17:00 to 18:00 | -0.002 | -0.005, +0.002 | 0.45 | 45.5% | -1 | 0.000 | -0.003 | no test |
| **D2 evening**, 18:00 to midnight | +0.003 | -0.010, +0.016 | 0.71 (1.0) | 49.1% | +2 | +0.008 | +0.002 | NOT SHOWN |
| **D3 overnight**, midnight to 09:30 | +0.003 | -0.016, +0.022 | 0.78 (1.0) | 49.7% | +2 | +0.001 | -0.005 | NOT SHOWN |
| **D4 next day's cash session** | -0.019 | -0.054, +0.016 | 0.37 (1.0) | 48.9% | -12 | -0.010 | -0.015 | NOT SHOWN |
| Held to the close, 09:59 to 16:00 | +0.044 | +0.015, +0.072 | 0.010 | 55.1% | +28 | +0.054 | +0.012 | no test |

ES agrees in every row: two hours +0.021, afternoon +0.009 (-0.016, +0.036), evening +0.006 (-0.008, +0.022), overnight +0.003,
next day -0.023 (-0.060, +0.015), held to the close +0.030.

In market direction (points today; "every session" is the ordinary drift of that window in 2016-2025):

| Window | After a one-sided UP opening | After a one-sided DOWN opening | Every session |
|---|---|---|---|
| The two hours | +27 | -16 | +2 |
| Afternoon | +13 | 0 | +7 |
| Held to the close | +39 | -16 | +9 |
| Evening | +6 | +2 | +6 |
| Overnight | +15 | +12 | +10 |
| Next day's cash session | -16 | +8 | +2 |

Share of sessions that close above their 09:59 price: every session 55.7%; after an UP opening 60.4%; after a DOWN opening 50.3%.
So each side moves the odds of the close by about 5 points.

By year (events, NQ): the two hours are above zero in 10 of 10 years (ES 9 of 10); the afternoon in 5 of 10; held to the close 8 of
10; the evening 5 of 10.

**Volume and range** (events against ordinary openings, each against its own prior-20-session normal):

| Window | Range | Volume |
|---|---|---|
| The opening, 09:30-09:58 | +35% (built in: a one-sided opening is a larger move by construction) | +5.6% (+3.6, +7.6) |
| The two hours | -0.7% (-3.8, +2.7) | +3.4% (+1.0, +5.8), p 0.017, not a registered test |
| **Afternoon** | **A1** -1.4% (-5.0, +2.3) NOT SHOWN | **A3** +1.9% (-0.7, +4.6) NOT SHOWN |
| **Evening** | **A2** -2.5% (-6.5, +1.7) NOT SHOWN | **A4** -0.6% (-4.0, +3.0) NOT SHOWN |
| Overnight | -0.3% (-4.1, +3.7) | +0.9% (-2.1, +4.0) |

ES the same: opening volume +6.3%, two-hour volume +3.3%, afternoon and evening not different.

**Day shape** (NQ; events / outer tenth / ordinary). The audit's benchmark is the same days with the later path mirrored around its
starting price, which shows how much of a share is arithmetic:

| | Events | Outer tenth | Ordinary | Mirror benchmark (events) | Real lean |
|---|---|---|---|---|---|
| The extreme against the opening was already in by 09:59 | 59.3% | 66.3% | 36.2% | 55.3% | +3.9 points (+1.7, +6.2); outer tenth +5.1 |
| The afternoon made a new extreme the opening's way | 55.0% | 54.5% | 48.5% | 52.3% | +2.7 points (+0.9, +4.5) |
| The afternoon broke the morning's other extreme | 31.2% | 27.1% | 41.4% | 30.9% | none (+0.3) |
| Closed in the third of the day's range on its side | 46.1% | 49.2% | 39.7% | 42.6% | +3.5 points (+1.0, +6.2); up openings 55%, down 37% |

Largest move from 09:59 to 16:00: 0.40 ADR20 its way (about 257 points today), 0.34 against (about 219 points).

**Audit (before the result was reported).**
- An independent recount from explicit New York timestamps (no session-minute grid) equals the saved cells on every row, NQ and ES
  (two hours, afternoon, held to the close, evening, overnight, next day, "extreme already in"): largest difference 0.
- 444 sessions have no same-day evening: 424 Fridays and 20 around holidays. The 18:00 bar exists for every other session.
- No built-in offset: on 80 extra no-signal synthetic histories the afternoon and evening range comparisons are -0.002 and -0.003
  (standard error 0.007). The opening window's range is +0.34 there too, so the +35% above is arithmetic, not a finding.
- The day-shape shares are mostly arithmetic (the mirror benchmark). Only the "real lean" column is information.

**Reading.**
1. The opening's direction lasts about two hours. It is there in every year on NQ. After 11:59 the afternoon, the evening, the
   overnight and the next day show no carry and no give-back.
2. The gain is kept. Held to the close the average is +0.044 against +0.034 at two hours; the extra +0.010 is not different from
   zero and is positive in 5 years of 10. Nothing here supports holding longer, and nothing says the two-hour exit leaves money.
3. The evening is the sharpest "nothing": its whole interval is inside about 10 points today either way.
4. After 10:00 these days are ordinary in size and activity. The opening itself is about 5% busier and the next two hours about 3%.
5. A one-sided opening's extreme holds for the whole day 59% of the time (66% in the most one-sided tenth), but 55% (61%) would
   hold with a coin-flip afternoon. The real lean is 4 to 5 points.
6. What NOT SHOWN leaves open: an afternoon carry smaller than about 28 points today, and any next-day effect under about 48 points.

**Next (section 6, nothing SHOWN):** the edge is the morning trade. No further variants on this window; no evening rule from this
signal. The registered rule (row 296) is unaffected. The 2011-2016 history was not read for these outcomes and is not needed.

**Correction, 2026-12-05 00:50 ET (look 873):** every "points today" figure in this section converts at ADR20 = 638 points, the median of 2026-06-15..2026-12-03. The rule's own ADR20 for 2026-12-07 is about 910 points, so at the current range multiply those points by about 1.43 (two hours +31, afternoon +9 with an interval of about -11 to +29, evening +3, held to the close +40). The ADR20 figures and every verdict are unaffected.
