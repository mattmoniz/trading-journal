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

## 7. RESULT (look 860, 2026-12-04 20:53 ET; audit looks 861 / 862; written 21:15): OPEN_RTH is a LEAD on the unseen days; most of its edge arrives in the first two minutes after 10:00 and part of it in the first second; nothing at the reopen

| test | N | ride | 90% interval | p | Holm | eras 2016-19 / 2020-22 / 2023-25 | ES | verdict |
|---|---|---|---|---|---|---|---|---|
| **OPEN_RTH** (10:00) | 813 | **+0.085** (+$10.32 a trade; against -$14.32; median +$16.39) | +0.037, +0.134 | 0.0062 | **0.012** | +0.078 / +0.067 / +0.117 | +0.046 (N 818; eras +0.044 / +0.046 / +0.050) | **LEAD** |
| OPEN_GLX (18:30 reopen) | 680 | +0.004 (-$4.53) | -0.013, +0.022 | 0.75 | 0.75 | +0.010 / -0.011 / +0.019 | -0.007 | not shown (MDE 0.030): does not apply at the reopen (hr-002) |

**US session detail.** Targets 325, stops 256, neither 232. Without the 5 best days +0.079 / +$8.42. Long +0.066 (+$14.12, N 392),
short +0.102 (+$6.78, N 421). By year: 2016 0.00 (N 10), 2017 +0.06, 2018 +0.07, 2019 +0.11, 2020 -0.04, 2021 +0.13, 2022 +0.10,
2023 +0.09, 2024 +0.16, 2025 +0.08; dollars +$0 to +$5 before 2021 (NQ's daily range was smaller), +$10 to +$35 since.
It grows with how one-sided the opening was: outer tenth +0.137 (+$15.31, N 388 unseen), next tenth +0.038 (+$5.76, N 425), middle
three fifths +0.015 (-$3.31, N 1,222); the seen extreme days +0.193 (+$24.32, N 114). Whole fifth, seen and unseen: +0.098, +$12.04
(N 927, about 107 a year).

**Which reading carries it** (unseen days, the same trade taken from each): travel +0.104 (+$11.94, N 808), the price change +0.076
(+$6.74), who traded more +0.074 (+$4.17). Ratio in its fifth while the price change is not: +0.054 (+$9.40, N 167); price change
in its fifth while the ratio is not: +0.012 (-$8.14, N 166). Ratio with the total in the same fifth +0.117 (N 368), without +0.058
(N 445). As section 1 said, this is the opening half hour's own travel; the ratio reads it a little better than the plain price change.

**Audit (look 861, descriptive, `scripts/edge_plan/opening_half_hour_sens.py`).**
- Placebo, a coin-flip direction on the same events, 300 draws: +0.0002 (sd 0.030), -$1.87; none reached the real ride.
- The window's own lean: every unseen session always long -0.056 (-$4.62), always short +0.056 (+$0.62). The rule's longs (+0.066)
  and shorts (+0.102) both beat it.
- Neighbouring settings (not a selection): reference 40 / 60 / 90 openings x top-bottom 10 / 20 / 30 percent: all nine positive,
  +0.054 to +0.154 (+$4.83 to +$15.31), larger for the more one-sided openings. Barrier 0.15 / 0.25 / 0.35 ADR20 x 60 / 120 / 180
  minutes: all nine positive (+0.030 to +0.161; +$3.87 to +$11.08). ES: all eighteen positive (+0.018 to +0.062).
- By weekday: Mon -0.01, Tue +0.10, Wed +0.23, Thu +0.04, Fri +0.09 (N 132-178 each).
- **Entry delay: at 10:00 +0.085 (+$10.32); 1 minute late +0.047 (+$6.26); 2 minutes +0.017 (+$3.57); 5 minutes +0.005 (+$2.87);
  10 minutes +0.007 (+$1.79).** Too fast a decay to leave unexplained (co-004), so it was root-caused:
  - Clock alignment (outcome-free): on 60 sampled days the last trade of each minute equals that minute bar's close in 100.0% of
    63,335 minutes (8% at a one-minute shift); first trade = bar open and trade volume = bar volume, 100%. No timing error.
  - From the raw trades (look 862, `scripts/edge_plan/opening_half_hour_path.py`): mean move in the trade's direction from the first
    trade at 10:00:00.000, NQ points: 0.1 s +0.37, 0.25 s +0.90, 1 s +1.35, 10 s +1.36, 60 s +1.22, 2 min +2.43, 5 min +2.03, 10 min
    +2.01. The last trade before 10:00:00 is at the same price as the first after (-0.01 point). By era the first second is worth
    +0.23 / +1.99 / +1.90 points.
  - That first-second move sits on a tenth of the days. Where the first second moved 6.75 points or more (N 78; the scheduled 10:00
    reports): ride +0.346 (+$50.53), the first second went the trade's way 72% of the time, and those days carry 47% of all the
    dollars. The other 735 events: +0.057, about +$6.05 a trade (the quietest half +0.097 / +$8.47; other days by era +0.082 /
    +0.033 / +0.055; jump days 1 / 28 / 49 events).
- ES: placebo 7% of draws at or above the real ride (ES alone is not significant); first second +0.25 point; no decay from 0 to 1
  minute of delay (+0.046 / +0.048).

**Reading.**
1. On days never looked at, a one-sided opening half hour was followed by more of the same over the next two hours: LEAD by the
   frozen rule, every era, both sides, ES the same way at about half the size, not carried by a few days, growing with one-sidedness.
2. Two different things are inside it. (a) An ordinary continuation, about +0.05 to +0.06 and $6 a trade, which an order placed at
   10:00, or even a minute late, gets. (b) On days with a scheduled 10:00 report the market has usually leaned the right way
   beforehand, and the report's jump lands within a quarter of a second; that part is worth about $4 a trade on average and is
   only there for a position already on before 10:00:00. Drift ahead of scheduled announcements is a documented effect.
3. So the rule as tested (enter at the first trade of 10:00:00) is not what an order sent at 10:00 gets. The two honest versions are
   "in before 10:00, holding through the report" (the tested numbers, with news risk) and "in at 10:00 or a minute after" (about
   +0.05, $6: at the edge of the size bar and not separately tested).
4. Explore history only, and the same history rows 290-294 were read on. The reading can be taken from one-minute bars alone (rank
   correlation 0.966 with the trade-level ratio, 0.996 with travel; 794 of 927 fifth-days agree), so the 2010-2016 history, which
   has no trades, can be asked the same question: about 640 events, enough to confirm or contradict a ride of this size.

**Next (section 5), on the user's go:** one look at the 2010-2016 history with the minute-bar reading, both entry versions
registered first; a forward SHADOW logger at 10:00 (counts only); the sealed year alone (about 95 events) cannot settle a ride of
this size. Not registered here, candidates only: entry before 10:00; news days against other days from a release calendar.

**CORRECTION (row 296, look 863, 2026-12-04 21:40 ET).** Reading 2(b) above is wrong about the cause. Checked against the ISM report days (first and third session
of a month, N 206): there the opening called the first second after 10:00:00 only 53% of the time; on the other 1,943 days 64% (71% when the opening
was one-sided). The first-second move is a clock effect present on ordinary days (smaller pops at 09:45:00, 10:15:00 and 10:30:00), not a report effect,
and "the tenth of days with a first-second move of 6.75 points or more" was a sort by the size of the move, not a marker of scheduled reports. With
exact fills on all 927 event days the ride by entry time is +0.097 one second before 10:00:00, +0.074 one second after, +0.060 a minute after, +0.030
two minutes after. The 2010-2016 look and the in-before form are in `docs/OPENING_HALF_HOUR_VAULT_PREREG_20261204.md` (IN_BEFORE confirmed, +0.098, N 599).
