# The ratio over the opening half hour

Family / claim `opening_half_hour_20261204`, register row 295. Runner `scripts/edge_plan/opening_half_hour.py`. Drafted 2026-12-04 20:52 ET;
FROZEN at the commit that adds this file, before any outcome of this family is read.

The user (2026-12-04 20:05 ET): "There is something to that ratio idea. Im telling you".

## 1. Why this test, and what has already been seen

- Three looks at the same history found, each after the fact, that the ratio's money sits at its FIRST reading of the US session:
  - row 290: 96 ratio events at 09:59 rode +0.208 (the other 2,300 about +0.04);
  - row 293: 130 of its 317 extreme-total rides fell in the 10 o'clock hour (+0.146, about $19 a trade);
  - row 294: all ratio events at 09:59-10:00, N 115: +0.183, +$25.73 a trade, targets 53 / stops 32 / neither 30, long +0.143, short
    +0.244, no year below zero, ES +0.234 (N 107).
- That is ONE observation seen three times, on events picked by an extreme rule (the 30-minute ratio in the top / bottom 1 percent
  of ALL recent readings), about 13 days a year. It has never been a registered test.
- The registered question, asked on the days NOT in that set: when the opening half hour is one-sided by the user's ratio, judged
  against other OPENING half hours, do the next two hours go the same way?
- Not independent of what has been seen: the test days share their history with rows 290-294, and some carry later-morning events of
  those rows. A result here is a lead to confirm on fresh data (the sealed year has about 95 such days; the user's go).
- What the opening ratio is made of (outcome-free): in the US session it is the price's own travel (rank correlation 0.97 with
  travel, 0.96 with the price change, 0.51 with who traded more). A pass therefore reads "a one-sided opening half hour carries on",
  an opening-drive effect measured through the ratio, not "ease of movement". At the 18:00 reopen the ratio is a different reading
  (0.70 with travel, -0.13 with who traded more).
- Related, already tested: row 259 (the open-to-10:00 direction traded into the last half hour: slightly negative) and the
  opening-range breakout stream ODTE_ORB (blind, forward). Neither asks about 10:00 to 12:00.

## 2. Data

- Row 284's minute frame with row 290's per-minute sums from every trade (`ease_asym.frame`, unchanged). **Explore only:
  2016-09-09..2025-05-16.** Sealed year not read. NQ primary, ES replication.

## 3. Readings (data up to the read time only; selftest S2)

- One decision per session part, at the close of its 30th bar: **10:00 ET** (bars 09:30-09:59) and **18:30 ET** (bars 18:00-18:29).
  All 30 bars in one contract with trade sums.
- **er** = log((up movement / contracts bought at the ask) / (down movement / contracts sold at the bid)) over those 30 bars: row
  290's reading at that bar (`ease_asym.readings`, unchanged). Halves mv = log(up / down movement), fl = log(bought / sold);
  px = close of the 30th bar minus the open of the first, in ADR20.
- Each reading's **percentile among the prior 60 opening readings of the same part** (at least 30; hr-003).
- **Event** = the ratio in its top fifth (long) or bottom fifth (short).
- **SEEN days** = a row 290 ratio event fired at the first or second reading of that session part (09:59 / 10:00; 18:30 / 18:31).
  They are left out of the tests and reported apart.
- Counts (outcome-free), NQ: US session 2,149 sessions, 927 in a fifth, 114 seen, **813 test events** (392 long, 421 short; about
  95 a year). Reopen: 1,900 sessions, 814 in a fifth, 137 seen, **680 test events**. ES: 818 and 733.

## 4. Tests (ONE explore look, tests = 2, two-sided, Holm 0.10)

- **OPEN_RTH, OPEN_GLX.** Test events: enter at the next bar's open (the 10:00 / 18:30 bar) on the ratio's side; row 284's ride
  (+-0.25 ADR20 first passage, 120 minutes, 1 tick each side + fee). Effect = mean ride.
  LEAD = Holm p < 0.10 AND |effect| >= 0.05 AND the same sign in each era (2016-19, 2020-22, 2023-25) AND ES AND $/trade > 0 after
  costs in the effect's direction.
- p = the larger of the day-block and the month-block bootstrap (10,000).
- Reported (no p): the seen days (known), the whole fifth, the outer tenth / next tenth / middle three fifths (does it grow with how
  one-sided the opening was), long and short, by year, barrier mix, the 5 best days; on the unseen days the same trade taken from
  travel, from who traded more and from the price change instead of the ratio; the ratio with and without the total / the price
  change in the same fifth.
- Globex is tested from scratch (hr-039).

**What to expect (stated before looking).** The test can show a ride of about +0.06 to +0.08 in the US session (813 events) and
about +0.05 at the reopen (680). The extreme 5 percent of openings rode +0.18. If the effect simply scales with how one-sided the
opening was, the rest of the top / bottom fifth should ride roughly +0.05 to +0.08, right at the edge of what this can show; if
it lives only in the extreme tail, this will read near zero and the lead stays a 13-days-a-year one.

## 5. Next-step tree (co-022)

- **OPEN_RTH LEAD**: a pre-registered PROP-form plan (one decision a day at 10:00, flat by noon) and one sealed-year look on the
  user's go (about 95 events there); live SHADOW logger; tournament slot, forward.
- **NOT SHOWN, seen days still strong**: the lead is the extreme opening only (about 13 days a year): forward log, no sealed look
  (about 14 events there cannot decide anything).
- **OPEN_GLX**: a lead goes the same way as RTH; not shown = recorded as "does not apply at the reopen" (hr-002).
- Retire rule (co-025): a second pre-registered null with MDE <= 0.015 ADR20-equivalent retires the opening-ratio ride; otherwise park.

## 6. Selftests (synthetic only, before any real read)

S1 the opening readings exact against a brute-force recount (bars 09:30-09:59, read at 10:00, entry at the 10:00 bar's open) and the
percentile against the prior 60 openings exact. S2 nothing after 10:00 moves a reading. S3 no signal, 24 seeds pooled, the test
statistic itself: ride of the test events -0.026 (N 964, se 0.030): no built-in bias. S4 planted (one side cheap in the opening half
hour, then 90 minutes that way): 38 test events ride +0.658 (p 0.0002), the middle three fifths +0.074. S5 side bookkeeping. 5/5.
