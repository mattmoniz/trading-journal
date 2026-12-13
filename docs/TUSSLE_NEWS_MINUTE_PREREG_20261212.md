# Inside-the-tussle entries after a news shock minute vs on quiet tape (prereg, row 470)

**Frozen 2026-12-12 08:10 EST**, before any news-shock flag was computed on any day. Nothing in this test has been computed.

## The user's words
- "Dang. Are there any timeframes or ideas we can compound off this?" then "Yes write them up" (2026-12-12), after the 10:00-10:59 entries on NQ made +21.0 pts a trade (row 469 explains why that figure is biased).

## The idea (who is forced to trade, and when)
- A scheduled number (10:00 ISM / JOLTS / sentiment, 8:30 CPI / jobs carried into the open, 14:00 FOMC) makes a burst of trading in one minute. Some of it is stops and hedges people *have* to execute. If a tussle then forms, the two sides are arguing over the number's meaning; when one side gives up, the move has a reason to keep going.
- On a quiet day the same tussle is just drift, with nothing forcing either side.
- So: inside-the-tussle entries that come soon after a shock minute should pay more than those on quiet tape. If the 10:00 hour pays only because of 10:00 news, this test shows it at any clock time.

## Why the tape and not a calendar
- The `event_calendar` table holds only FOMC / CPI / NFP from 2023 and nothing at 10:00, so a calendar version could not cover 2016-2022 or the 10:00 releases.
- A volume spike at the release minute is what makes a release matter to this market, and it is known the minute it ends.

## Definitions (fixed; no outcome used anywhere)
- **Clock-minute volume**: NQ volume per RTH minute, from the tick stores (`scratch/stat_model/ticks/NQ` before 2023-03-07, `scratch/msm/ticks/NQ` after), all sessions 2016-09..2026-12 including sealed and picker days (volume only; no outcomes read from them).
- **Shock minute**: an RTH minute starting on :00 or :30, from 09:30 to 15:30, whose volume is at or above the 95th percentile of **that same clock minute** over the prior 250 sessions (the session itself is never in its own reference; with fewer than 120 prior sessions the entry is left out, see Known limits). The 09:30 minute is compared only against other 09:30 minutes, so the open does not count as news by itself.
- **Flag**: an inside entry (row 467, unchanged, both windows, sealed and picker days left out) is **after news** if a shock minute ended within the 60 minutes before its signal minute, and that shock minute started at or after the box's first minute minus 30. Otherwise it is **quiet**.
- Minute bars are stamped at their start (cv-118): the shock minute must have *ended* before the signal minute began.
- **Trades and costs**: row 467's NQ inside trades exactly as published in the explorer (stop past the far side, target 0.30 ADR20, held to 15:58, 1 tick + 1 pt costs), 313 trades.

## Tests (one look, logged before the flag is joined to any outcome)
- **P1 (primary)**: mean net pts a trade of after-news entries minus quiet entries > 0. Day-block bootstrap (mean block 5 days, 4000 reps, seed 20261212), one-sided, **pass at p <= 0.05**.
- **Described only**: each group's mean, win rate, n, and the same in ADR20 units; each window (2016-22, 2023-26); the 10:00-10:59 entries split by flag (does the hour still pay without a shock?); the 09:30 shock minutes split from the rest; the breakout set (row 466) split the same way, as a second view; the ES result if row 469's ES boxes exist by then.

## Power (stated before running)
- A rough guess, before counting: 1 in 5 inside entries flagged, about 60 vs 250. NQ per-trade sd about 55 pts, so the difference's standard error is about 8 pts (0.026 ADR).
- A true gap of 20 pts (about the size of the 10:00 effect): P1 passes about 80% of the time. A gap of 10 pts: about 35%.
- If fewer than 30 entries are flagged the result is reported as UNDERPOWERED. The flag rule stays as frozen; it is not loosened to get more trades.

## What each outcome means (next-step tree)
- **P1 PASSES**: news shocks are the reason, not the clock. Next: a paper forward log of "inside entry after a shock minute" at any time of day (more trades than the 10:00 hour alone), and the same test on ES.
- **P1 FAILS, gap at or below 0**: the 10:00 hour is not about news. If row 469 passed, look at idea 3 (first real tussle of the day); if it failed too, park the 10:00 idea.
- **Gap positive, P1 not passed**: NOT SHOWN, kept as a lead next to row 469.
- **Retire rule**: MDE about 0.07 ADR, far above the house 0.015 ADR bar (co-025); a null parks the idea, never retires it.

## Known limits
- A volume spike on :00 or :30 can be a non-news event (index rebalances, a big order). That noise works against finding a gap; it can't create one.
- The flag uses a trailing reference of up to 250 sessions (at least 120). Entries on a session that has fewer than 120 prior sessions of volume are left out of both groups, never counted as quiet.

## Amendment log
- **A1, 2026-12-12 08:13 EST, before any flag or volume was computed**: clock-minute volume comes from the per-contract 1-minute bar cache `scratch/stat_model/bars_1m/NQ*.parquet` (built from the same Sierra .scid files as the tick stores), **summed over all NQ contracts** for each minute (plus `scratch/stat_model/bars_1m_vault/NQ*.parquet`, the 2010-2016 contracts, so the first months of 2016-09 have a reference). This covers 2016-2026 in one cheap read, and summing keeps a roll day from showing half the volume (the tick stores hold one contract a day). Before use, the script checks that the cache's minute stamps are minute starts: on a sample of tick-store days, the cache's volume at each RTH minute must match the tick store's `store.minute_bars` volume for the front contract at that same start stamp, not the one a minute later. Everything else is unchanged.

## Result (look 1315, run finished before 2026-12-12 08:17 EST; `scratch/tape_state/tussle_news_minute/result.json`)
- Minute-stamp check (A1): PASS, 12 weekday samples, cache vs tick-store minute volume correlation 1.000 at the same start stamp (0.59-0.78 one minute off), volume ratio 1.000.
- Shock minutes: 3,173 across 13 clock minutes (231-257 each, about 5% by construction).
- **Inside entries (P1)**: 313 trades, all with a reference. 24 after a shock, 289 quiet.
  - After a shock: -17.0 pts a trade, 29% won (-0.055 ADR). Quiet: +4.6 pts, 43% won (+0.012 ADR).
  - Gap after minus quiet: **-21.6 pts (day-blocked 90% -34.8 to -10.2), one-sided p 0.999**.
  - **Frozen verdict: UNDERPOWERED** (24 flagged, under the frozen 30). The sign is the opposite of the idea in both windows: 2016-22 -5.1 vs +1.8 (n 16), 2023-26 -40.7 vs +13.3 (n 8). Without the worst trade (-127) the 23 others still average -12.2.
  - 10:00-10:59 entries: 5 after a shock, all lost (-56.9 avg); **48 quiet ones made +29.1 a trade (60% won)**. The NQ 10:00 hour does not come from news shocks as defined here.
- **Breakout set (described)**: 245 after vs 3,021 quiet: -3.4 vs +0.4 a trade (same sign as the inside set); 10:00 hour -2.9 (n 52) vs +1.6 (n 481).
- **Reading (next-step tree)**: the news idea is NOT SHOWN, and it points the wrong way. The 10:00 lead stays alive only as "not news" (row 469 decides it). A post-hoc lead, NOT a finding: *skip* inside entries for an hour after a shock minute. It needs its own prereg and fresh data (forward only), since it was seen here.
