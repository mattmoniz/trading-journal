# The ratio built up to the break, and stacked with the cumulative total

Family / claim `ratio_stack_20261204`, register row 294. Runner `scripts/edge_plan/ratio_stack.py`. Drafted 2026-12-04 20:28 ET;
FROZEN at the commit that adds this file, before any outcome of this family is read.

The user (2026-12-04 20:05 ET, after row 293): "There is something to that ratio idea. Im telling you". Earlier the same day, on row
290's ratio: "I do think that the ratio makes sense and we should keep that lead warm because it might be cumulative to the next one".

## 1. What is different from what has been run

- Row 290: the ratio (how far price rose per contract bought at the ask against how far it fell per contract sold at the bid) over 30
  minutes, at its extremes, anywhere in the session, traded for two hours: +0.043 in the US session (every era, ES), under the size
  bar, no better than plain momentum; overnight nothing.
- Row 291: 30-second pushes graded and counted over the hour before a break. Row 292: the ratio over the previous day as the next
  session's direction: nothing.
- Row 293: the cumulative TOTAL (who traded more) before a break called the overnight side 61-62%; in the US session an extreme
  total in a quiet market rode +0.095.
- Not yet asked:
  - **R**: the RATIO itself cumulated over the build-up and read before the break, next to the total and the price's own travel in
    the same pass (hr-041).
  - **STACK**: the ratio and the total together as a trade: the user's "cumulative to the next one".
  - **BRK**: the trade at the break, with or against the build-up: the step that would turn row 293's side call into a trade.
- Already seen on these events, so nobody is fooled by a re-read: row 290's ratio events rode +0.043 (RTH, N 2,409) and about 0
  (Globex); row 292's stack of those events with the one-day ratio added +0.004; row 293's extreme 240-minute total in a quiet RTH
  market rode +0.095 (N 317; positive in 33 of 36 neighbouring settings); the wake-up ride of row 284 was +0.086 / +0.128 out of a
  quiet market on this history and failed on the sealed year. A result here is a lead to confirm on fresh data, not a finding.

## 2. A measurement flaw found before any read, and the fix

- A break (row 284's trigger) is the FIRST bar whose 15-minute move is extreme. Had the minutes just before that window gone the same
  way, the rule would have fired earlier; so those minutes lean AGAINST the burst by construction. Rows 289, 291 and 293 read the
  build-up at the start of the burst's window (t-15), which includes those minutes.
- Found on synthetic no-signal data while building this row's selftest (24 seeds): read at t-15 the ratio's side and the burst's
  direction were related by -0.113 (se 0.027; travel -0.116, flow -0.071), and row 293's one-sided total "matched" 45.6% of breaks;
  read at t-30: -0.023 (se 0.023; travel -0.028, flow +0.017) and 50.9%. Only returns after t-30 enter the selection.
- **Fix: every before-the-break reading in this row is taken at the close of the bar 30 minutes before the trigger bar.** Row 293's H
  tests are re-read the same way under its own amendment A1 (its section 8), in a separate look.
- STACK and BRK score a ride that starts after the event; a ride is not affected (no-signal seeds, section 7).

## 3. Data

- Row 284's minute frame with row 290's per-minute sums from every trade (`ease_asym.frame`, unchanged): up movement, down movement,
  contracts bought at the ask, contracts sold at the bid. **Explore only: 2016-09-09..2025-05-16.** Sealed year not read. NQ primary,
  ES replication.
- Breaks: `quiet_wakeup.triggers`, unchanged. Ratio events: `ease_asym.events`, kind ER, unchanged (30-minute ratio at or above its
  99th / at or below its 1st percentile of the prior 20 sessions, same part; one per 60 minutes). Cumulative total and its one-sided
  rule: `cum_before_break.cum_readings`, unchanged. Ride: row 284's (+-0.25 ADR20 first passage, 120 minutes, 1 tick each side + fee).

## 4. Readings (data up to the read time only; selftest S2)

- Over 60, 120 and 240 minutes by the clock and the trade date so far (row 293's windows and coverage rule):
  - **ER** = log((up movement / contracts bought at the ask) / (down movement / contracts sold at the bid)): the user's ratio, cumulative.
  - Its halves, ER = MV - FL: **MV** = log(up movement / down movement), which way price travelled more; **FL** = log(bought / sold),
    who traded more (row 293's total in log form).
- **SIDE** of a reading = up when it is at or above the 83.3rd percentile of the prior 20 sessions' minute-by-minute readings for that
  lookback in the same part, down when at or below the 16.7th (a third in all, centred on its own recent level; hr-003).
- What the four-hour ratio is made of (outcome-free, NQ): in the US session it is mostly the price's own travel (rank correlation
  0.90 with MV, +0.25 with FL; FL is less than half MV's size). Overnight the two halves are the same size and the ratio is a different
  reading (0.43 with MV, -0.27 with FL); on ES overnight it is mostly the total turned around (-0.61 with FL).
- At the breaks (outcome-free counts, NQ): the 240-minute ratio has a side at 423 of 1,325 RTH breaks (200 up) and 218 of 569 Globex
  breaks (111 up). Where the ratio and row 293's total are both one-sided they agree at 120 of 158 RTH breaks but only **21 of 100
  Globex breaks** (ES: 71 of 178 and 2 of 115). Overnight the ratio and the total mostly point opposite ways.

## 5. Tests (ONE explore look, tests = 6, two-sided, Holm 0.10)

- **R240_RTH, R240_GLX: does the ratio's side go with the break?** Among breaks whose 240-minute ratio has a side: the share of
  up-breaks when the ratio says up minus the share when it says down. (This is 0 for an unrelated reading whatever share of breaks
  are down, selftest S5; "matched vs a coin" is reported beside it.) PASS = Holm p < 0.10 AND |effect| >= 6 points AND the same sign in
  each era (2016-19, 2020-22, 2023-25) AND ES. Two-sided: a significant negative effect is reported as "it breaks against the ratio".
- **STACK_RTH, STACK_GLX: the ratio event with the total behind it.** Row 290's ratio events whose bar has row 293's 240-minute total
  ONE-SIDED THE SAME WAY (its rule, unchanged): ride the event's side at the next bar's open. Effect = mean ride.
  LEAD = Holm p < 0.10 AND |effect| >= 0.05 AND the same sign in each era AND ES AND $/trade > 0 after costs.
  ADDS (needed before calling it cumulative) = stacked ride minus the ride of all other ratio events, 90% interval above zero.
- **BRK_RTH, BRK_GLX: the trade at the break.** Row 284's ride of the break itself, all origins: breaks that went WITH the side (sign)
  of the 240-minute total read 30 minutes before the trigger bar, minus breaks that went AGAINST it.
  PASS = Holm p < 0.10 AND the same sign in each era AND ES.
- p = the larger of the day-block and the month-block bootstrap (10,000).
- Reported (no p): every reading (ratio, travel, flow, price change, total) at 240 minutes and the trade date so far and the ratio
  at every lookback, under the same side rule; the same at t-15 (the size of section 2's bias on real data); up-break shares by the
  ratio's side; the four cells ratio x total; by origin; up-break (0 / 1) on the ranks of travel and flow together (the ratio idea
  says flow enters negatively once travel is held fixed; flow leading says positively). STACK: all three arms, ES arms, by side,
  clock, market state, whether price had gone that way, the total leaning the same way at any size, and the stack the other way round
  (row 293's quiet-market ride events by the 30-minute ratio's sign). BRK: both arms, the one-sided third, by origin, up- and
  down-breaks, and the split by the trade-date total, the ratio's side and the price change instead.
- Globex is tested from scratch (hr-039).

**What to expect (stated before looking).**
- R240_RTH can see an association of about 14 points (7 points of hit rate), R240_GLX about 20. In the US session the ratio is nearly
  the price's own travel, so R240_RTH asks whether breaks go with the last four hours' travel. Overnight it is a head-to-head: the
  ratio and the total disagree at most breaks, so if row 293's side call is real the ratio should lean the WRONG way there (it breaks
  toward the side that traded more even though that side needed more contracts per point).
- STACK_RTH has 728 stacked events (207 against, 1,485 neutral) and can show a ride of about +0.08 and a lift of about +0.055;
  STACK_GLX has 893 (1,030 / 3,967). The ratio events rode +0.043 and the extreme totals +0.095 in RTH, so +0.05 to +0.09 is the
  plausible range; the bar is +0.05 AND a lift above zero.
- BRK can see a difference of about 0.12 (RTH, 1,323 breaks) and 0.18 (Globex, 551): only a large difference will show.

## 6. Next-step tree (co-022)

- **R PASS with the ratio**: the ratio joins the total as a direction input before a break; one sealed-year look for both families on
  the user's go. **R significant against the ratio**: reported as "the side that had to work harder breaks it"; same path.
- **STACK LEAD and ADDS**: the stacked rule replaces the plain ratio event on the Leads to watch card; forward SHADOW log; sealed-year
  look on the user's go. **LEAD without ADDS**: the ratio events ride no better with the total behind them; row 293's RIDE stays the lead.
- **BRK PASS**: a "with the build-up only" challenger for the wake-up forward slot (B8), forward only.
- **NOT SHOWN**: parked with its MDE; rows 290 and 293 stay on the card as they are.
- Retire rule (co-025): a second pre-registered null with MDE <= 0.015 ADR20-equivalent retires the stacked ride; otherwise park.

## 7. Selftests (synthetic only, before any real read)

S1 the ratio and its halves exact against a brute-force recount; ER = MV - FL; FL equals row 293's total in log form; read at t-15
reproduces row 293's table exactly; read at t-30 lands on the right bar. S2 no reading at t moves when later bars change. S3 no signal:
ratio side vs break -0.011 (N 60, se 0.131); rides inside 3.5 standard errors. S4a planted ratio (one side cheap for four hours while
the other trades more and price goes nowhere, then a burst toward the cheap side): +0.908 (N 87, p 0.0010), matched 95.4%, and the
total reads -0.960 there, so the test separates the ratio from the total. S4b planted stack (a 30-minute ratio extreme carries on only
with four hours of flow behind it): stacked +0.859 (N 71) vs +0.205 (N 44), lift 90% [+0.417, +0.894]. S4c planted break trade (bursts
with the four-hour flow carry on, bursts against it come back): +0.885 (N 61) vs -0.893 (N 56), p 0.0002. S5 base rates: an unrelated
reading "matches" 55.7% of lopsided breaks yet its association is -0.003 (p 0.90); a real link reads +0.293 (p 0.0010). 5/5.
Pooled no-signal seeds (final code): the 240-minute ratio's side against the burst, read at t-30: -0.023 (24 seeds, se 0.023) and +0.056
(8 other seeds, N 447, se 0.047); read at t-15: -0.113 (se 0.027). Rides, 8 seeds pooled, day-clustered: stacked -0.003 (se 0.046,
N 355), other ratio events -0.009 (se 0.020, N 1,818), breaks with the total -0.003 (se 0.033, N 626), against -0.008 (se 0.033,
N 648). No built-in bias at the read time used.
