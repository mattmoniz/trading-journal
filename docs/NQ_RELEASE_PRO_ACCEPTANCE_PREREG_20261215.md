# NQ after the 08:30 reports, the fuller "pro" acceptance read: an HOUR outside + VOLUME building outside + a HELD RETEST -> with it; probe rejected on volume -> against it (pre-registration)

Frozen 2026-12-15 09:50 ET, before any outcome of this rule was read. Asked by the user at 09:48 ("run the fuller acceptance test now"), after row 575.

Row 575 read acceptance at 08:45, 15 minutes after the report. There, "outside at 08:45" REVERSED by 10:30 in 2021-25 (-$36.83 a trade). Auction traders don't call a move accepted after 15 minutes. They want three things: time spent outside the old range, volume trading outside (value building there), and a pullback to the old edge that holds. This test asks whether THAT fuller read, known at 09:25, goes on.

## Days
- Release days: 08:30 ET CPI, NFP and PPI, the same calendars as row 575 (`gold_ppi_reaction.events()`, `event_calendar_2016_2022.csv` + DB NFP).
- CONTROL days: weekdays with none of CPI / NFP / PPI / FOMC. The same rule is run at the same clock times.

## Data
- NQ `stitched_1m_NQ.parquet` with `gold_clock_times.price_at` (causal).
- ADR20 from `gold_clock_times.adr20` (same functions as row 575, hr-022).

## Rule
Information used: only bars starting 08:00..09:24 ET, known by 09:25.

- R = pre-report range = high / low of the bars starting 08:00..08:29.
- W = the 55 bars starting 08:30..09:24.
- e = 0.05 x ADR20 (a "near the edge" tolerance).
- Volume beyond an edge: each W bar's volume is spread evenly over its high-low range (hr-021). A bar's share beyond the edge = the fraction of its range beyond it. If high == low, it is all-or-nothing by price.

**PRO ACCEPT, side S (up if c = P(09:25) > R.high, down if c < R.low). All three must hold:**
1. Time: at least 60% of W's closes are beyond the edge on side S.
2. Volume: at least 50% of W's volume traded beyond the edge on side S.
3. Held retest: after the first W close beyond the edge, some later bar came back to within e of the edge (up: low <= R.high + e). From that bar onward, no close was more than e back inside R (up: every close >= R.high - e).
   - Then -> trade WITH S.

**PRO REJECT.**
- Some W bar traded at least e beyond an edge (a real probe).
- c is inside R.
- At least 60% of W's volume traded inside R.
  - Then -> trade AGAINST the probed side. If both sides were probed by e, take the larger excursion.

Every other day: no trade.

**Trade terms**
- Entry: P(09:26) (before the 09:30-09:34 dead zone).
- Stop: 0.25 x ADR20 from the entry, walked on minute high / low; a stop exit is AT the stop price.
- Exit: P(10:30) ET.
- Outcome: x = side x (exit - entry) / ADR20. Dollars = x x ADR20 x $2 - $2 a round trip on 1 MNQ.

## Windows
- D (described first): 2016-10-01..2020-12-31.
- C (COUNTED, one look): 2021-01-01..2025-05-16.
- Nothing after 2025-05-16 is read here.

## Counted tests (TWO, Holm at 0.10, one-sided)
- PRO ACCEPT, release days, window C: mean x > 0 (HAC), AND above PRO ACCEPT on control days.
- PRO REJECT, release days, window C: mean x > 0, AND above PRO REJECT on control days.

Verdicts per arm:
- PASS = Holm-adjusted p < 0.10 and above control.
- LEAN = same sign, not significant.
- NOT SHOWN = otherwise.

Any PASS also needs:
- the top-5-day share printed;
- the mean WITHOUT the top 5 days;
- the median.

Row 575 passed on 5 days, so a PASS carried by fewer than 6 days is reported as "thin, carried by N days", not as a trade.

## Described beside (not counted)
- The ladder, to see which piece adds anything:
  - time only (1);
  - time + volume (1+2);
  - full (1+2+3);
  - row-575-style "outside at 09:25" with no conditions.
- Exits at 12:00 and 15:55.
- By report type.
- Halves.
- Share of days stopped.
- How many days each arm fires.
- The opposite-sign read (if PRO ACCEPT is negative, how negative).
- Context splits (house rule): VIX9D / VIX stress, VXN level, relative volume of W vs the previous 20 release days; all prior-day / causal.
- Power (MDE at 80%) from window D, printed before C.

## Session (hr-002)
- The rule's reading window 08:30-09:25 is Globex hours. The trade runs into RTH.
- Evening releases are not in scope. Recorded as 'the 08:30 reports only'.

## After
- PASS (not thin): paper log + watch-list tracker; a Sim1 seat only on the user's word.
- LEAN: watch-list tracker.
- NOT SHOWN: parked (one null), next step named.
