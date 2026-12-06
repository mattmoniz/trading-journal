# The Brk reading: how it behaves at 100 and at its low, and whether it helps the two proven trades. Plan written before any result (register row 355)

Written 2026-12-06, after 15:20 ET. Family / claim `brk_behaviour_20261206`. Script `scripts/edge_plan/brk_behaviour.py`.

User, 2026-12-06, after row 354 found nothing that tells bad days ahead: "Could the brk indicator help us? How long it spends at
100? Does it retrace back offen to 100... how does it behave at the low poing?"

## 1. What Brk is, and what is already known

- Brk on the phone = register row 249: the chance that the next 2 hours trade beyond the high or low made so far in the current
  part of the session (cash hours 09:30-16:00, or the night 18:00-09:29). A frozen formula (`break_inside_frozen.json`, model B)
  of four things: how far price is from that high, how far from that low, how wide the range is so far, the hour, plus the 2-hour
  move-size forecast. A new reading is made at each of the model's decision points (about 40 a day), and the phone shows the last
  one until the next. No reading is made with under 2 hours left in the part (after 14:00 in cash hours).
- Row 249 (look 787): on history the reading is honest (it sorted break from no-break, AUC 0.87; usual rate 78% in cash hours,
  65% at night). It says nothing about direction beyond "the nearer edge usually goes first". Its live forward read (at 1,000
  live points) is not touched here.
- So Brk reads 100 when price is sitting at the high or low of the day so far. Break and run enters exactly there (a first break
  of the night's or first hour's range is a new cash-hours high or low), so at its entry Brk should read about 100 every time.
  That is checked in the counts step, not assumed.
- Row 354: a bad day of the break trade is a two-way day (both breaks failed). Rows 337-339: break trades that were under water
  earned on history when held; exits have not been where the edge is.

## 2. Questions

1. Described: how long does Brk stay at 100, how often does it come back to 100 after leaving, and how does it behave at its low
   point of the day?
2. Counted: does a Brk reading help either trade: at the strong open's entry, and as a signal to get out of an open break trade
   when Brk falls away from 100?

## 3. Data

Every historical Brk reading on NQ up to 2025-05-16, rebuilt by the research script's own functions (`t5a_break_inside.load`,
`population`, `design`) and scored with the frozen model B exactly as the phone does; a sample is checked against the live
scoring function. The move-size forecasts exist from 2021, so the window is about 2021-01..2025-05-16. Rows after 2025-05-16 are
dropped before anything is computed. The two saved trade books on the same window, one MNQ, today's dollars (ADR20 910.4).

Limit, said now: the formula's weights were fitted on a window that includes these years (fit through 2026-11-30). For
describing how the reading behaves that does not matter. For the counted tests it means the reading is slightly better tuned to
these years than it would have been live.

## 4. Definitions (frozen)

- **At 100** = the reading rounds to 100 on the phone (0.995 or more). **Under the usual rate** = below the part's base rate
  (cash hours 0.783, night 0.646), the phone's amber / blue line.
- **Shown time**: a reading is shown from its decision time to the next reading of the same part, the last one until the
  2-hours-left cut-off.
- **A spell at 100** = consecutive readings at 100; it ends at the first later reading under 100 (or is cut off).
- **Coming back** = after a spell ends, the next reading at 100 in the same part.
- **The low point** = the lowest reading of the part that day.
- **While a break trade is open** = readings made on bars from the entry bar up to the bar before the exit bar, on the trade's
  own contract.

## 5. Described (question 1; the 2-hour outcome labels of row 249 are read for one table)

Cash hours and night apart: readings a day; share of readings and of shown time at 100; spells at 100 a day and how long they
last (median, upper quartile, 90th percentile); after a spell ends, how often Brk is back at 100 within 30 / 60 / 120 minutes and
at all before the cut-off, and the typical wait; the day's low point (its value, its clock time, how often Brk is back at 100
within 60 / 120 minutes after it); and what the market really did in the next 2 hours at each level of the reading (broke / stayed
inside). Also: the latest reading at each trade's entry (share at 100).

## 6. Counted tests (one EXPLORE look, Holm across those that qualify, two-sided)

A test is counted only if the counts step (no outcome) finds enough cases; otherwise it is reported as "not testable" with the
count.

1. **Strong open, at the entry.** Session dollars when the latest cash-hours reading at or before the 09:59 entry is at 100,
   minus when it is under 100. Counted if each group has at least 100 trades.
2. **Break and run, Brk leaves 100.** For trades with a reading under 100 while open: the dollars the trade went on to make from
   that first reading to its own exit (positive = holding paid, negative = getting out there would have been better), against
   zero. Counted if at least 200 trades.
3. **Break and run, Brk falls under the usual rate.** The same from the first reading under the usual rate while open. Counted if
   at least 200 trades.

House tests: `overnight_busy_quiet.diff_test` for the difference, `target_extender.stat` for a mean against zero (days
resampled whole). **SHOWN:** Holm p < 0.05 and both halves (split 2023-01-01) on the same side. **LEAN:** raw p < 0.05 and both
halves on the same side. **NOT SHOWN:** anything else. For tests 2 and 3 the direction matters: only a NEGATIVE remainder would
support getting out on a Brk drop; a positive one says the opposite (hold).

Beside tests 2 and 3, described: how many of those trades saw Brk come back to 100 before their exit, and what the book would
have made a trade with the get-out rule against as it is.

## 7. Power and odds, said before the run

Counts and power go in section 9 from the counts step. Expected: about 2,000 break trades and 470 strong opens in the window;
most break trades stop out within minutes, so far fewer will have a reading under 100 while open.

My odds: test 1 SHOWN about 1 in 12 (the strong open ends its half hour near the extreme, so the reading may hardly vary). Tests
2 and 3: a get-out rule SHOWN to help about 1 in 10; the opposite sign (holding paid) is the more likely reading, because break
trades that were under water earned when held on history (row 337). A lean on any about 1 in 5. Stated for the record: nothing
has sorted the break trade's days so far (80 bench inputs, row 354), and three ideas found on this history failed or added
nothing today (rows 350, 352, 353).

## 8. What each outcome means (next-step tree)

- **Test 2 or 3 SHOWN negative:** a lead for a get-out rule, found on the window the trade was chosen on and with weights tuned
  to it. It would need its own forward read on the paper log (a hidden column, only on the user's word) before any change. No
  2010-2016 look is possible (the move-size forecast does not exist there).
- **SHOWN positive or NOT SHOWN:** no rule; parked (co-025). The description stays as the answer to how the reading behaves.
- **Test 1 SHOWN:** forward read only, on the user's word.
- Either way: no other threshold, no other reading time and no second cut of these on this history.

## 9. Amendment log

- 2026-12-06 15:29, before the run. Self-test 9 of 9 on made-up data (shown time, spells, comebacks and the low by hand; the
  vector scoring equal to the live scoring function; a made-up break trade and strong open with the readings at the entry and
  while open, and the remainder to the exit by hand). Counts step (`probe`, no outcome):
  - 47,140 readings on 1,364 days, **2019-12-16..2025-05-16** (the forecasts start at the end of 2019, not in 2021 as section 3
    guessed). Cash hours 29,008 readings (a median 19 a day), 20.6% of them at 100; the night 18,132 (10 a day), 6.7% at 100.
    Every cash-hours reading sits on the trade books' own contract and bar; every break entry is the next bar's open.
  - **Section 1 was partly wrong, corrected here.** At the break trade's entry the phone would show 100 on only 44% of trades with
    a reading (2,339 of 2,561; the latest reading is a median 1 minute old, usually made just before the break bar): the readings
    are high (10th percentile 0.88, quarter 0.96, median 0.99) but not pinned at 100. So the reading at the break entry does vary
    a little. It is not added as a counted test (the tests were fixed before the counts); it is described.
  - Qualifying by the rule of section 6: test 1 strong open 418 at 100 against 175 under 100 (593 of 594 have a reading, a median
    5 minutes old); test 2, 1,844 break trades have a reading under 100 while open (a median 11 minutes after the entry; halves
    1,041 / 803); test 3, 1,270 have one under the usual rate (a median 30 minutes after the entry; halves 723 / 547). All three
    are counted; ledger tests = 3.
  - Power, rough, before any outcome: test 1 has a standard error near 36 dollars a session and is found 4 times in 5 at about
    100; tests 2 and 3, if the remainder is as spread as the trade itself (about 450 dollars), have standard errors near 10 and 13
    dollars and are found at about 30 and 35 dollars a trade.
  - Odds of section 7 unchanged.

## 10. Result (look 1006, 2026-12-06 after 15:29 ET; `scratch/edge_plan/brk_behaviour/result.json`, `run.log`, `shape.json`, `shape.log`)

**NOT SHOWN on all three counted tests.** The reading is honest about whether the range will break, most of its movement is the
clock, and getting out of an open break trade when it falls would have cost money, not saved it.

### Question 1, described (NQ cash hours, 1,364 days, 2019-12-16..2025-05-16; 19 readings a day)

- **Time at 100.** 21% of readings and 16% of shown time: a typical day shows 100 for 36 minutes of 268 (quartiles 24 / 52), in
  2.3 spells lasting a median 13 minutes (a quarter 24 or more, one in ten 36 or more). No day is without a reading at 100.
- **Most of that is the open.** The first reading of the day is at 100 on 99% of days, because the day's range is brand new. By
  the clock (median reading; share at 100; share under the usual 78%; share under 40):

| From | Median | At 100 | Under usual | Under 40 |
|---|---|---|---|---|
| 09:30 | 100% | 69% | 0% | 0% |
| 10:00 | 93% | 16% | 10% | 0% |
| 10:30 | 85% | 10% | 34% | 1% |
| 11:00 | 72% | 6% | 59% | 4% |
| 11:30 | 65% | 5% | 67% | 11% |
| 12:00 | 59% | 4% | 71% | 19% |
| 12:30 | 54% | 4% | 74% | 24% |
| 13:00 | 55% | 4% | 75% | 24% |
| 13:30 | 57% | 5% | 73% | 23% |

- **Coming back to 100.** After a spell ends (3,118): back within 30 minutes 36%, 60 minutes 47%, 120 minutes 57%, at all before
  the 14:00 cut-off 59%; typical wait 20 minutes. Split by the clock (added after the result, readings only): spells ending
  before 10:30 come back within 30 / 60 minutes 46% / 58% and at all 73%; spells ending from 10:30 on 15% / 21% and at all 31%.
  69% of days have a reading at 100 from 10:00 on.
- **The low point.** The day's lowest reading is typically 43% (quartiles 34% / 54%), at about 12:52 (quartiles 12:20 / 13:24).
  From the low it is back at 100 before the cut-off on 12% of days (within the hour 8%, among lows with an hour of room).
- **What the market then did (next 2 hours broke the day's high or low):** reading under 40: 31%; 40-60: 50%; 60-80: 72%; 80-95:
  90%; 95-99: 98%; 100: 100%. The night: 25% / 49% / 73% / 89% / 96% / 99%. (Weights fitted on these years.)
- **The night.** 10 readings; at 100 on 9% of shown time (a median 23 minutes; 42% of nights never); a spell lasts a median 51
  minutes (few readings); back at 100 within an hour 8%, at all 28%; the low typically 31%.

### Question 2, counted (one MNQ at ADR20 910.4; two-sided; Holm p 0.18 on each)

| Test | Result | 90% band | p | Halves (to 2022 / 2023-25) | Found 4 in 5 at |
|---|---|---|---|---|---|
| 1. Strong open: reading at the entry at 100 (418) minus under 100 (175) | +73.7 against +9.3 a session: gap **+64.4** | +2 to +125 | 0.090 | +111 / +5 | 104 |
| 2. Break and run: dollars from the first reading under 100 while open to the trade's own exit (1,844 trades, a median 11 minutes in) | **+22.7** a trade | +3 to +43 | 0.060 | +37 / +4 | 34 |
| 3. The same from the first reading under the usual rate (1,270 trades, 30 minutes in) | **+24.0** a trade | -0 to +49 | 0.102 | +37 / +6 | 42 |

- **Tests 2 and 3: the sign is against a get-out rule.** After Brk falls away, the trade goes on to make money on average,
  though only a third of those trades end higher than that point (33%; median -106). The gain sits in the minority where Brk
  comes back to 100 before the exit: 27% of them, which go on to make +314 a trade (the rest -84); for test 3, 14%, +459 (the
  rest -49). Getting out at that reading would have turned the book's +21.53 a trade in this window into +5.18 (test 2) or
  +9.65 (test 3). By year, test 2: 2020 +47.5, 2021 +25.1, 2022 +39.4, 2023 -19.6, 2024 +35.1, 2025 -18.3. Not firm either way
  (p 0.06 and 0.10), and flat in 2023-25 (+4, +6): so "a Brk drop is no reason to get out", not "holding is shown to pay".
- **Test 1.** The strong open did better when the reading at 09:59 was still at 100, but the gap is under the bar (raw p 0.09)
  and all of it is 2020-22 (+111); in 2023-25 it is +5. Not a lead by the rule of section 6.
- **At the break entry (described):** the reading is high but not pinned (10th percentile 0.88, median 0.99; at 100 on 44% of
  trades with a reading), so it cannot choose between breaks: both trades act when Brk is already high.
- **Audit.** 300 readings re-scored by the live scoring function: 0 mismatches; the saved readings equal a fresh build; 300 break
  trades' exit bar and exit sign: 0 mismatches; test 2's remainder recounted for 400 trades by a plain filter on the bars: 0
  mismatches; a second run reproduced the log exactly; self-test 9 of 9.
- **Against section 7.** Test 1 SHOWN 1 in 12: no. A get-out rule shown to help 1 in 10: no; the opposite sign, which I called
  the more likely reading, is what came. Section 1's "about 100 at every break entry" was partly wrong (section 9).

Limits. The window is 5.4 years of the 8.5 both trades were chosen on; the formula's weights were fitted through 2026-11-30;
readings are made at the model's decision points, not every minute. No 2010-2016 check is possible.

Next (section 8): PARKED (co-025). Sim1, the paper logs and the Brk chip are unchanged; row 249's forward read at 1,000 live
points is untouched. No other threshold, reading time or cut of these on this history. What the reading is good for, as an
observation only: saying when a break is unlikely (midday readings under 40 to 60), which is not when these two trades act.
