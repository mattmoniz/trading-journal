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

## 8. RESULT (look 859, 2026-12-04 20:32 ET; written 20:40): none of the six registered tests passed; what the ratio is made of explains why

| test | N | result | 90% interval | p | Holm | eras 2016-19 / 2020-22 / 2023-25 | ES | verdict |
|---|---|---|---|---|---|---|---|---|
| R240 RTH: ratio's side vs the break | 423 | -0.021 (matched 50.1%) | -0.093, +0.051 | 0.67 | 0.82 | -0.014 / -0.048 / -0.015 | -0.015 | not passed (MDE 0.12) |
| R240 Globex | 218 | +0.057 (matched 52.8%) | -0.058, +0.169 | 0.41 | 0.82 | +0.054 / +0.130 / +0.017 | +0.038 | not passed (MDE 0.19) |
| STACK RTH: ratio event with the total behind it | 724 / 605 days | ride +0.043 (+$4.08) | -0.004, +0.091 | 0.14 | 0.57 | +0.026 / +0.068 / +0.032 | +0.096 | no lead; lift -0.001 [-0.057, +0.055]: adds nothing |
| STACK Globex | 882 / 719 days | ride +0.043 (+$0.93) | +0.012, +0.074 | 0.026 | 0.15 | +0.076 / +0.035 / +0.020 | +0.046 | no lead (under +0.05, Holm); lift +0.038 [+0.005, +0.072]: ADDS |
| BRK RTH: break with the total minus against | 1,323 | +0.070 (with +0.072, against +0.002) | +0.002, +0.138 | 0.10 | 0.50 | +0.060 / +0.137 / +0.005 | +0.020 | not passed |
| BRK Globex | 534 | -0.069 (with +0.089, against +0.157) | -0.165, +0.026 | 0.24 | 0.72 | -0.132 / -0.046 / -0.020 | -0.018 | not passed (the wrong way) |

**The same pass, every reading read 30 minutes before the trigger bar** (side = top / bottom sixth; matched / association; NQ; not tests):

| reading over | RTH | Globex |
|---|---|---|
| ratio, 60 min | **58.2% / +0.122** [+0.048, +0.200] (ES 55.2% / +0.104; eras +0.042 / +0.199 / +0.120) | 47.3% / -0.054 |
| ratio, 120 min | 54.6% / +0.061 | 51.3% / +0.020 |
| ratio, 240 min (the test) | 50.1% / -0.021 | 52.8% / +0.057 |
| ratio, trade date so far | 45.6% / -0.089 | 52.9% / +0.059 |
| travel (which way price went more), 240 min | 49.8% / -0.024 | **65.0% / +0.308** [+0.191, +0.423] (ES 66.5% / +0.333; eras +0.427 / +0.213 / +0.227; no year below 0) |
| price change, 240 min | 49.6% / -0.035 | 64.9% / +0.292 (ES 68.8% / +0.382) |
| flow (who traded more = row 293's total), 240 min | 53.5% / +0.068 | 56.3% / +0.146 (ES 62.3% / +0.249) |
| flow, trade date so far | 48.9% / -0.011 | 60.8% / +0.233 |

Travel and flow together (up-break on the ranks of both over 240 minutes; change in the up-break share from lowest to highest rank,
day-block 90% interval): RTH travel -0.098 [-0.188, -0.011], flow +0.115 [+0.031, +0.211]; Globex travel +0.296 [+0.145, +0.450],
flow +0.075 [-0.078, +0.235]. Overnight up-break share by the signs over four hours (all breaks, 46.6% up): flow up and price up 57.5%
(N 254), both down 35.9% (N 167), flow up / price down 38.2% (N 68), flow down / price up 40.3% (N 62).

**Reading.**
1. Cumulated over four hours, the ratio's side does not go with the break in either session. R not passed (not a powered null: it
   could see 12 / 19 points of association).
2. Why, from the same pass: the ratio is travel minus flow. Overnight BOTH lean the way of the break (travel 65%, flow 56%), so taking
   one from the other throws most of it away (53%). In the US session, over four hours, travel leans against the break and flow with
   it; the ratio then leans slightly against (-0.02; -0.09 for the trade date), not enough to show. The idea "the side that moves it
   more easily wins" would need flow to count NEGATIVELY once travel is held fixed; it counts positively in the US session and is not
   negative overnight.
3. Where the ratio itself did show: US session, last 60 minutes: 58.2%, every era, ES 55.2%. One of 24 context readings, unadjusted
   p 0.0125: a lead, not a result.
4. STACK. Overnight the user's "cumulative" holds in direction: with the four-hour total behind it the ratio event rides +0.043,
   against -0.001, neutral +0.006 (ES +0.046 / +0.011 / +0.003), lift interval above zero. But it is under the size bar and about
   break-even in money (+$0.93 a trade on one MNQ, median -$2.00; 5 best days carry more than all of it). US session: no lift
   (+0.043 / +0.019 / +0.047). The stack the other way round (row 293's 317 ride events): ratio agrees +0.100 (N 219), not +0.082 (N 98).
5. BRK. The build-up does not improve the trade at the break. US session: with +0.072 (+$3.55) against +0.002 (-$1.85), ES +0.045 /
   +0.025; overnight the other way (with +0.089, against +0.157). "Take overnight breaks that go with the build-up, skip those
   against it" is answered: no. Descriptive: breaks against the four-hour PRICE drift rode better in both sessions (RTH +0.057 vs
   +0.016, Globex +0.192 vs +0.065).
6. Size of section 2's bias on real data (same readings at t-15): RTH flow 55.5% at t-15 vs 53.5% here; Globex flow 61.3% vs 56.3%,
   travel 66.9% vs 65.0%. On real data the last 15 minutes before the burst's window lean WITH the burst in the flow, more than the
   first-passage effect takes away; either way they are not a clean "before".

**Audit (same look; hr-045).**
- STACK RTH stacked events: targets 232, stops 201, neither 291; median +$6.00; without the 5 best days +0.034 / +$1.37 (those days
  are 67% of the dollars); long +0.071 (N 350), short +0.016 (N 374); by year -0.03 to +0.12 (2024 negative). Before noon +0.079
  (+$10.61, N 390), noon on 0.000 (-$3.54, N 334). Only 83 of the 724 fall within two hours of a row 293 ride event.
- **The first reading of the session (10:00, the ratio over the opening half hour).** All ratio events at that reading, with or
  without the total: N 115, ride +0.183, +$25.73 a trade (median +$31.08), targets 53 / stops 32 / neither 30; without the 5 best
  days +0.164 / +$17.07; long +0.143 (N 70), short +0.244 (N 45); no year below 0 by ride (dollars: 2018 -$1, the rest positive); ES
  +0.234 (N 107). Every other hour: +0.03 to +0.04. No plain-momentum comparison exists at that reading (row 290's noise-scaled
  move is not defined before 10:15), and the by-side impact version at the same reading rode -0.244 (N 45): most likely this is the
  opening half hour's own travel carrying on, not ease. Seen on this history in rows 290, 293 (the 10 o'clock hour) and here: ONE
  observation seen three times, not three confirmations. About 13 events a year.
- STACK Globex stacked: targets 152, stops 114, neither 616; short +0.073, long +0.013; 2023 the one negative year.
- BRK RTH with: 5 best days are 90% of its dollars.

**Verdicts by the next-step tree (section 6).** R not shown -> parked with its MDE. STACK: no lead in either session; overnight
"adds" without being tradeable -> parked; the plain ratio event (row 290) stays on the Leads card as it is. BRK not shown -> no
challenger for B8. Not powered to 0.015 ADR20-equivalent: nothing is retired. Candidate next test, the user's ratio where it has
shown most: the opening half hour, pre-registered with a wider trigger and judged on the part of the history not yet seen.
