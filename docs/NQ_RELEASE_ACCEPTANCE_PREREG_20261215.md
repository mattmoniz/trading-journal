# NQ after the 08:30 reports: ACCEPTED outside the pre-report range -> go with it; REJECTED back inside -> go against it (pre-registration)

Frozen 2026-12-15 09:37 ET, before any outcome of this rule was read. Asked by the user at about 09:33 ("Can you test it now after the gap reversal check"), after Claude described how futures traders trade news: watch whether the market ACCEPTS the move (holds outside its pre-news range) or REJECTS it (spikes and falls back inside).

Different from row 115, which traded the first minutes blindly, and from row 315 (ZN confirmation). This rule uses where price STANDS 15 minutes after the report, relative to the range it held before.

## Days
- 08:30 ET CPI, NFP and PPI release days.
  - CPI / NFP: `scripts/stat_model/data/event_calendar_2016_2022.csv` + DB `event_calendar`.
  - PPI: `scripts/gold_crude/data/ppi_release_dates.csv`.
- CONTROL days: weekdays with none of CPI / NFP / PPI / FOMC.

## Data
- NQ `stitched_1m_NQ.parquet` (stat_model), with `gold_clock_times.price_at` (causal: a bar's close is known 1 minute after its start).
- ADR20 = mean of the prior 20 full-session ranges (`gold_clock_times.adr20`, same function).

## Rule
- Pre-report range: high / low of the bars starting 08:00..08:29 ET.
- The test reads only information known by 08:45:
  - c = P(08:45), the last close known at 08:45.
  - Whether any bar starting 08:30..08:44 traded outside the pre-range.
- Arms:
  - ACCEPT: c > pre-high -> LONG; c < pre-low -> SHORT.
  - REJECT: c is inside the pre-range BUT a bar starting 08:30..08:44 traded outside it -> go AGAINST the side that was broken. If both sides were broken, take the side with the larger excursion.
  - Other days: no trade.
- Entry: P(08:46).
- Stop: 0.25 x ADR20 from the entry, walked on minute high / low; a stop exit is AT the stop price.
- Exit: P(10:30) ET.
- Outcome: x = side x (exit - entry) / ADR20. Dollars = x x ADR20 x $2 - $2 a round trip on 1 MNQ.

## Windows
- D (described first): 2016-10-01..2020-12-31.
- C (COUNTED, one look): 2021-01-01..2025-05-16.
- Nothing after 2025-05-16 is read here.

## Counted tests (TWO, Holm at 0.10, one-sided)
- ACCEPT arm, release days, window C: mean x > 0 (HAC), AND above the ACCEPT arm on control days (the same rule at the same clock).
- REJECT arm, release days, window C: mean x > 0, AND above the REJECT arm on control days.

Verdicts per arm:
- PASS = Holm-adjusted p < 0.10 and above control.
- LEAN = same sign, not significant.
- NOT SHOWN = otherwise.

## Described beside
- Exits at 09:30 and 12:00.
- By report type.
- Halves.
- Share of days stopped.
- How many days each arm fires.
- Context splits (house rule): VIX9D / VIX stress, VXN level, relative volume of the 08:30-08:45 window vs the previous 20 release days, all prior-day / causal.
- Power (MDE at 80%) from window D printed before C.

## After
- PASS: paper log + watch-list tracker; a Sim1 seat only on the user's word.
- LEAN: watch-list tracker.
- NOT SHOWN: parked (one null).
