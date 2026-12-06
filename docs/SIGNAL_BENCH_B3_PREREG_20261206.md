# The signal bench, batch 3: daylight and seasons, holidays, the 08:30 news footprint, New York weather (register row 333)

Registered 2026-12-06 02:22 ET, before any of the 15 inputs was set against an outcome.
Family / claim `signal_bench_b3_20261206`. Script `scripts/edge_plan/signal_bench_b3.py`. Method: `docs/SIGNAL_BENCH_B1_PREREG_20261205.md`
(why a bench) and `docs/SIGNAL_BENCH_B2_PREREG_20261205.md` section 4 (controls and split), unchanged.

## 1. Why this batch

The user (2026-12-05, about 23:12, after the Renaissance notes on "ghost" signals such as morning weather): "Weather and major news events? First
day of spring?" These are the user's own ideas, tested as asked. Batches 1 and 2 (rows 330, 331) leaned without passing; the one look at
2010-2016 (row 332) confirmed nothing and left two leans (the near-half rule, speed into the break).

## 2. The trades

Batch 1's table: row 325's break trades on NQ, ES and RTY, 2016-09-09..2025-05-16; the test uses the 8,697 rule-true trades. No bar after
2025-05-16 and none of 2010-2016 is opened.

## 3. The 15 inputs (frozen)

"Turned to the side" = multiplied by +1 for a long, -1 for a short. Each plain input also enters turned to the side where a direction makes sense.

| Group | Input | Definition |
|---|---|---|
| Daylight and seasons | `daylen`, `daylenS` | hours of daylight at New York's latitude on the session date (the sun's declination by the usual cosine rule), minus 12 |
| | `lengthening`, `lengtheningS` | 1 while the days are getting longer (winter solstice to summer solstice) |
| | `season_wk` | within two sessions of a season start (the first session on or after 20 March, 21 June, 22 September, 21 December) |
| Holidays | `pre_hol`, `pre_holS` | the next weekday is an exchange holiday (New Year, King, Presidents, Good Friday, Memorial, Juneteenth from 2022, 4 July, Labor, Thanksgiving, Christmas) |
| | `post_hol`, `post_holS` | the previous weekday was one |
| The 08:30 news footprint | `news_spike` | volume of the market's 08:30-08:34 bars, ranked among the same five minutes of the prior 60 sessions, minus one half |
| | `news_moveS` | the price move over those five bars in ADR units, turned to the side |
| New York weather | `rain`, `rainS` | Central Park (NOAA station USW00094728) had 0.10 inch of rain or more, or any snow, that calendar day |
| | `temp_dev`, `temp_devS` | the day's high minus the mean high of the 30 days before, in tens of degrees F |

Why a footprint and not a date list for news: a dated list of CPI and payroll releases is not on hand (one public download was refused), and the
footprint also says whether the number mattered. Scheduled 08:30 releases are an hour old at the first possible break trade. News nobody
scheduled cannot be known ahead by any rule.

Weather file: `scripts/quant/data/nyc_weather_usw00094728_20160601_20250516.csv` (NOAA daily summaries, public; 3,272 days, none missing).

## 4. The test (one, frozen)

Exactly batch 2's: pooled rule-true trades, 9 walk-forward blocks; side, market, side-by-market and the picker's 31 inputs taken out of the
outcome and of every input in each training set; row 327's ridge recipe; HIGH / LOW split at the training median inside each market-and-side cell;
statistic = mean outcome of HIGH minus LOW; one-sided p with days (then months) resampled whole.

Labels: **ADDS TO THE RULE** (gap above zero, p <= 0.05), **LEANS** (above zero, p > 0.05), **NOT SHOWN** (not above zero). The run stage refuses
a second run.

## 5. Described beside it (no verdicts)

- The usual breakdowns, the sized-book figure, each group alone, weights, placebo.
- **Direct readings of dated flags** (flagged trades against the rest; count, sessions, dollars a trade, NQ alone, 2023-25): the first day of
  spring; the four season starts; within two sessions of one; the Monday after a clock change; a holiday date itself; the session before and
  after a holiday; wet days; longs on dry days and shorts on wet days; days lengthening; longs while days lengthen and shorts while they shorten;
  08:30 volume in the top tenth; the trade with the 08:30 move; top-tenth volume with and against that move.

## 6. Power and odds

The inputs are the same for every trade of a session, so the whole-day error of batch 1's power look applies: about 15.7 dollars a trade on the
7,730 forecast trades. A true gap of 26 is found half the time and 39 four times in five. One-day-a-year flags hold about ten sessions each; no
honest reading of them is possible and the table will say so with the counts.

My odds before the run: ADDS about 1 in 10, LEANS about 1 in 2, NOT SHOWN about 2 in 5. This is the third batch-level test on these years; luck
alone passes at least one of three about 1 time in 7.

## 7. What each outcome means

- **ADDS:** a lead only. No clean period is left for break-trade filters (2010-2016 is spent, row 332), so it could be judged only on forward
  trades or on the held-back bars after 2025-05-16 (the user's go). Weather would also need a live forecast source before it could be logged.
- **LEANS / NOT SHOWN:** these inputs are parked for the break trade. Batch 4 would take bond and currency night moves, yesterday's value area
  and tick-level flow.

Retire rule: a batch is not re-run with changed definitions on 2016-2025; the bench stops only on the user's word.

## 8. Limits known before the run

- Weather uses the whole calendar day's rain and high. At 09:30 a trader has only the forecast, so a weather result would flatter what could be
  traded.
- The day-length inputs repeat every year: nine years give nine turns of the cycle, not thousands of independent days.
- The picker's inputs already hold the whole night's move and volume rank; the 08:30 inputs are judged on what they add beyond those.

## 9. Build checks, written 2026-12-06 02:26 ET before the run (look 965)

- Table: 11,592 pooled trades, 8,697 rule-true, 2,142 sessions. Every input has a reading on every rule-true trade except `news_spike` (99.6%: the
  first sessions of the file have fewer than the prior sessions the rank needs).
- Hours of daylight run 9.08 to 14.92. Wet days: 524 of 2,142 sessions (24%).
- Counts of dated flags (sessions / rule-true trades): season starts 34 / 140, of which the first day of spring 9 / 41; within two sessions of a
  season start 170; the session before a holiday 71 / 293; the session after 71 / 309; Mondays after a clock change 17 / 69; wet days 524 / 2,179.
- **A holiday date itself: 0 sessions.** The break trade needs a full cash session, and the exchange is closed on those dates, so "on a holiday"
  cannot be read at all. The sessions before and after stand in for it.
- Wrecked-bars check: with the entry bar and every later bar of the session set to 9e9 on 120 trades, the news inputs did not move (largest
  change 0). The calendar, daylight and weather inputs do not read price bars.
- The first day of spring holds 41 trades over 9 sessions. With a per-trade spread near 490 dollars and three markets sharing each day, its mean
  is known to about plus or minus 130 dollars: it will be printed, and it cannot be judged.
