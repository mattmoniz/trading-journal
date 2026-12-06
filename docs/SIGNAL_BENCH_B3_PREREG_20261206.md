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

## 10. Result, 2026-12-06 02:30 ET (looks 966 the run, 967-969 audit of the described figures)

Dollars a trade on one MNQ at ADR20 910.4. Period 2017-09..2025-05 for the test (7,730 rule-true NQ / ES / RTY break trades with a forecast),
2016-10..2025-05 for the direct readings (8,697). No bar after 2025-05-16 and none of 2010-2016 was opened.

### 10.1 The test: LEANS, not a pass

HIGH +33.92 (n 3,978) vs LOW +10.64 (n 3,752): **gap +23.29 [-1.14, +48.51], one-sided p 0.0591.** NQ +20.3, ES +25.7, RTY +25.3; inside
longs +19.4, inside shorts +28.3; halves -8.9 / +46.3; **2023-25 +27.3**; ahead in 6 of 8 years (2018 and 2019 behind). Sized by the forecast
+5.52 a trade, p 0.25. Placebo 0 of 20 at or above the real gap (largest +21.4).

Third batch-level test on these years, none passed (p 0.29, 0.088, 0.059).

### 10.2 Groups alone (described, no verdict)

| Group | Gap HIGH - LOW | p | 2023-25 | Years ahead |
|---|---|---|---|---|
| Daylight and seasons | -6.62 [-31.73, +19.26] | 0.67 | +14.1 | 3 of 8 |
| Holidays | +13.31 [-9.13, +34.76] | 0.16 | +33.4 | 6 of 8 |
| The 08:30 news footprint | +10.54 [-13.19, +34.51] | 0.23 | +10.1 | 5 of 8 |
| New York weather | +37.39 [+12.42, +62.25] | 0.007 | +32.8 | 7 of 8 |

The batch without weather: +10.0. Without daylight: +41.2 (the daylight group cost the model).

### 10.3 The user's dated ideas, read directly (flagged trades against the rest)

| Reading | Flagged | The rest | Gap | Note |
|---|---|---|---|---|
| The first day of spring | -81.1 (n 41, 9 sessions) | +25.6 | -106.8 [-220.4, +8.0] | nine sessions: cannot be judged |
| The four season starts | +44.2 (n 140, 34 sessions) | +24.8 | +19.3 [-66.9, +111.1] | nothing |
| The Monday after a clock change | +109.6 (n 69, 17 sessions) | +24.4 | +85.2 [-98.3, +287.1] | 17 sessions: cannot be judged |
| The session before a holiday | -23.1 (n 293, 70 sessions) | +26.8 | -49.9 [-102.6, +5.6] | see 10.5 |
| The session after a holiday | -2.9 (n 309, 71 sessions) | +26.2 | -29.0 [-96.6, +45.0] | see 10.5 |
| Wet days in New York | +53.3 (n 2,179, 514 sessions) | +15.7 | +37.6 [+6.6, +68.2] | see 10.4 |
| Longs on dry days, shorts on wet days | +33.4 | +16.0 | +17.4 [-8.5, +43.1] | the sunshine-means-up idea: not seen |
| Longs while days lengthen, shorts while they shorten | +39.3 | +10.7 | +28.6 [+3.8, +54.5] | three years carry it (2018 +93, 2023 +70, 2024 +111; the other seven between -54 and +1): a few half-years, not a season |
| 08:30 volume in the top tenth | +36.8 (n 1,026) | +23.6 | +13.2 [-30.8, +57.9] | nothing; 2023-25 flagged -10.4 |
| Top-tenth 08:30 volume, trade with that move | +50.8 (n 635) | +23.1 | +27.6 [-28.7, +83.9] | nothing firm |
| Top-tenth 08:30 volume, trade against it | +17.5 (n 384) | +25.5 | -8.0 [-80.4, +67.8] | nothing |

A holiday date itself has no session to read (section 9).

### 10.4 Audit of the weather figure (looks 967, 968)

- **It belongs to the trade's own day, not to wet spells or seasons.** With the weather calendar slid by a random 30 days or more (2,000 slides),
  the wet-minus-dry gap averages 0.0 with a spread of 17.5; 35 of 2,000 slides reach the real +37.6. The group's model on 40 slid calendars: 0
  of 40 reach +37.4 (largest +27.3). Neighbouring days: the day before -0.3, the day after +21.8. With each year-month's own mean taken out the
  gap is +41.6 [+11.1, +71.5]. Wet and dry days do not differ in volume rank or range (v_cash -0.003 vs +0.002; r_adr 0.223 vs 0.221).
- **It is in all three markets and both sides:** NQ +36.6, ES +55.3, RTY +19.7; longs +28.9, shorts +47.9. On the trades Sim1 takes (NQ, every
  break): wet +53.7 (n 999) vs dry +15.7, gap +38.0 [+5.1, +71.6].
- **It is not there in the recent years.** 2023-25: wet +7.7 (n 551) vs dry +1.7, gap +6.0 [-46.3, +58.9]; NQ every break +22.6 vs +15.0. Before
  2023 the gap is +47.2. By year: 2017 +98, 2018 +41, 2019 +2, 2020 +22, 2021 +57, 2022 +96, 2023 +13, 2024 +17, 2025 -49.
- **More rain is not more gap:** no rain +14.0; a trace +24.5; 0.10 to 0.50 inch +75.5; half an inch or more +29.0; snow days +14.1.
- **It rests on the big days, as the trade itself does:** share of winners 31.0% wet vs 28.2% dry; without the best 10 wet sessions the gap is
  +8.5, without the best 10 wet and the matching share of best dry sessions +33.9.
- **Luck:** one reading in 57 by the slide placebo, but it is the best of this batch's four groups and fifteen dated readings (about 1 chance
  in 4 that the best of those looks this good by luck), and the best of twelve groups over three batches (about 1 in 12 on the model's own p).
- **It could not be traded as built:** the wet flag is the whole calendar day's total; at 09:30 only a forecast exists.

Reading: a described lead for 2017-2022 that has not shown since 2023. Parked; nothing logged or gated.

### 10.5 Audit of the holiday readings (looks 968, 969)

On the trades Sim1 takes (NQ, every break): the session before a holiday -18.5 (n 132) vs +26.5; the session after -42.6 (n 136) vs +27.4;
**either one -30.7 (n 268, 142 sessions) vs +29.0, gap -59.7 [-108.0, -9.7]; 2023-25 -29.1 (n 80) vs +20.1.** The two were joined after both
were seen, so the interval flatters it. Early-close sessions are not in the table (the trade needs a full cash session), so this is not a
half-day effect. It is uneven: six of ten years below zero (2016 +99, 2017 +13, 2021 +85, 2024 +18 above); by holiday, New Year +146, Good
Friday +97 and Christmas +60 are above zero while King / Presidents -112, Memorial -51, Juneteenth / 4 July -118, Labor -83 and Thanksgiving
-32 are below; winners 25.0% vs 28.3%; the worst five sessions hold 62% of the shortfall. About 16 sessions a year.

Reading: a weak described lead (thin sessions next to a holiday may not run). It has a mechanism and still shows in 2023-25, but only the
session after a holiday does there (-73.1, n 43; the session before +22.1, n 37).

### 10.6 What follows

- Label LEANS: by section 7 these inputs are parked for the break trade. Nothing is frozen, logged or gated; Sim1 is unchanged.
- The only clean data for either lead is 2010-2016 (these inputs were never read there; a look needs the user's own go) or forward trades.
  **Power of a 2010-2016 look, stated before any offer:** the holiday flag on NQ would hold about 104 sessions and 190 trades; the error of
  the gap is near 35, so a true shortfall of 60 passes about half the time (53%) and a true 30 about one time in five (22%). My odds of a
  pass: about 1 in 5. Wet days (NQ + ES rule-true, error near 22): a true 37 passes about half the time, a true 20 about one time in four; my
  odds about 1 in 10, and a pass would change nothing traded while 2023-25 shows no gap.
- Batch 4 next: bond and currency night moves, yesterday's value area, tick-level flow at the break.
