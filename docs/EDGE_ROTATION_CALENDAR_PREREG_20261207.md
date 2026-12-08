# Row 382: times of day, times of year, and times of day at times of year

Registered 2026-12-07 19:02 ET, before the saved books were read for this question. Family / claim `edge_rotation_calendar_20261207`, three counted tests. Script `scripts/edge_plan/edge_rotation_calendar.py`.

## 1. The idea (the user's, 2026-12-07, after row 381)

"Times of day at times of year" (added to: "It could be daily, weekly, monthly, annually, hourly at a certain time of day. Who knows").
Row 381 asked whether a rule's RECENT record says anything about its next trades. This asks the calendar form of the rotating-edge idea: **does a rule pay at particular times of day, at particular times of year, or at particular times of day in particular seasons, in a way its own earlier record shows beforehand?** If an edge "comes around again" on the calendar, last year's good season for a rule should be this year's.

## 2. Data

Row 381's library unchanged: the 56 saved per-trade books on NQ 2016-10-07..2025-05-16 (127,953 trades). No bar is loaded, no rule is re-run, the 2010-2016 books are not read.

## 3. Rules (fixed now)

- A trade's result = its gross move per ADR20 divided by its rule's own standard deviation (as row 381).
- **Time-of-day blocks**, by the New York clock of the entry, on boundaries the project already uses: 18:00-01:59 (evening and Asia), 02:00-09:29 (Europe and the pre-open), 09:30-11:29 (cash morning), 11:30-13:29 (midday), 13:30-17:59 (afternoon).
- **TD, time of day.** For a rule with at least two blocks of 100 trades: a block is ON for a day when the rule's mean in that block over every day before is above the rule's own mean over everything before; OFF when below. Needs 30 earlier trades in the block, 60 in the rule, 126 trading days of history.
- **TY, time of year.** A calendar month is ON for a year when the rule's mean in that month over every EARLIER calendar year is above its mean over all its trades in earlier calendar years; OFF when below. Needs the month in at least 2 earlier years, 15 earlier trades in it, 60 in the rule.
- **TDY, time of day at time of year.** A block-and-quarter is ON for a year when the rule's mean there over every earlier calendar year is above its mean in that SAME block over earlier years (every quarter); same floors. This is the season INSIDE a time of day.
- **Gap** per rule = mean of ON trades minus OFF trades (at least 30 of each), pooled with weight n_on x n_off / (n_on + n_off) (row 381's function).
- **Counted (3):** the three pooled gaps, TWO-SIDED (above zero: the rule's own past shows it; below zero: the opposite of its past). p from a block bootstrap over time, every rule resampled together, blocks of 63 trading days, 2,000 draws. Holm over three at 0.10.
- **Verdict:** SHOWN = Holm p <= 0.10 and both halves (split 2021-01-01) the same sign as the gap. LEAN = raw p <= 0.10 and both halves the same sign. NOT SHOWN otherwise.
- **Described:** dollars a trade ON against OFF (one MNQ at today's range after 3 dollars); how many rules sit above and below zero; TY by quarter in place of month; the gaps when the calendar is scrambled with the machinery unchanged (each day's blocks relabelled at random; each year's months / quarters relabelled at random): these must sit at zero.
- Second method: a trade-by-trade recount with explicit sets must equal all three gaps.
- Self-test before the look: no structure reads zero; a planted time-of-day effect is seen by TD only; a planted season by TY; a planted time of day at a season by TDY only; no label uses its own day's or its own year's results.

## 4. Limits and odds, said first

- TY and TDY can only label from 2018-2019 on (two earlier years are needed), and each label rests on 2 to 8 earlier years of one month or quarter: the labels are noisy, so a real but modest seasonal effect will mostly be missed. Rough standard error 0.010 to 0.015; with Holm over three, an effect is found 80% of the time only at about 0.04 of a rule's own spread (about 15 to 20 dollars a trade between ON and OFF).
- TD asks about a STANDING structure (a rule's better hours staying better), not a rotation. It is the likeliest of the three to show.
- My odds before the look: about 1 in 6 that any of the three is SHOWN; TD about 1 in 8, TY and TDY about 1 in 20 each.
- All of it is 2016-2025, the years the library was searched on. A pass is a lead.

## 5. What follows

- SHOWN: that switch is frozen and added as a counted test to row 383's 2010-2016 look by a dated amendment BEFORE that look.
- LEAN: stays a lead; described in row 383 only.
- NOT SHOWN: parked. Not to be re-cut on 2016-2025: other blocks, week-of-month, day-of-week, another reference, another floor.

## 6. Result (look 1045, run 2026-12-07 19:02 ET; written 19:04)

56 rules, 127,953 saved trades, 2,166 trading days. Trades by block: 23,230 / 20,630 / 50,926 / 16,168 / 16,999. Second method (trade by trade, explicit sets): equal on all three. **Nothing SHOWN, and not for lack of data: all three gaps sit at zero.**

| Test | Gap, ON minus OFF (own-spread units) | 90% range | p | Holm | Halves | Rules above / below zero | Verdict |
|---|---|---|---|---|---|---|---|
| TD time of day | -0.002 | -0.015 .. +0.008 | 0.62 | 1.00 | +0.003 / -0.004 | 20 / 24 (44 rules trade in two blocks) | NOT SHOWN |
| TY time of year (month) | -0.004 | -0.020 .. +0.010 | 0.58 | 1.00 | -0.021 / +0.006 | 29 / 27 | NOT SHOWN |
| TDY time of day at time of year | -0.006 | -0.017 .. +0.003 | 0.26 | 0.79 | -0.004 / -0.005 | 22 / 34 | NOT SHOWN |

Described: TY by quarter -0.007 (p 0.27). Dollars a trade, one MNQ at today's range after 3 dollars, ON against OFF: TD -$5.27 / -$3.46; TY -$3.62 / -$1.14; TDY -$3.17 / -$1.17 (the "good" slot was never the better one). Scrambled calendar, machinery unchanged: 0.000 (sd 0.008 / 0.007 / 0.007), as it should be.

**How strong a "no" this is.** The standard errors came out at 0.006 to 0.009, tighter than the 0.010 to 0.015 guessed in section 4. The smallest effect this would have found 80% of the time: TD 0.020, TY 0.027, TDY 0.019 of a rule's own spread, which is 0.004 to 0.005 of ADR20, about 7 to 10 dollars a trade between ON and OFF. Anything larger than that is ruled out on these years as a library-wide effect. This is a first powered null for each of the three (co-025's bar is 0.015 of ADR20).

**Reading.** On 2016-2025, across the library, a rule's better hours did not stay its better hours, its better months did not come round again the next year, and neither did its better hours-in-a-season. The only place a rule's own past said anything about its next trades remains row 381's one-day and one-week "comes back". What this does NOT say: that no single rule has a real time-of-day or seasonal pattern (one rule's pattern would be lost in 56), or that the market itself has no seasons; it says a rule's own calendar record is not a usable switch.

**Next (section 5).** Parked; nothing is added to row 383's 2010-2016 look (the amendment slot stays empty). Not to be re-cut on 2016-2025.
