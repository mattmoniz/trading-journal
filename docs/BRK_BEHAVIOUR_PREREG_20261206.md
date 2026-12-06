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

## 10. Result
