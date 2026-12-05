# Slow build-up: does the ease-of-movement ratio over the last day say which way the next session breaks?

Family / claim `slow_buildup_20261204`, register row 292. Runner `scripts/edge_plan/slow_buildup.py`. Drafted 2026-12-04 19:40 ET; FROZEN at
the commit that adds this file, before any outcome of this family is read.

The user (2026-12-04): "It was a huge break, so I don't understand how huge breaks like that just sort of come out of nowhere. There had to
be some sort of I don't know."; "I do think that the ratio makes sense and we should keep that lead warm because it might be cumulative to
the next one"; then, on the slow build-up study proposed after rows 286-291: "Do the slow build up. It might be related".

## 1. Why this, and why it is different

- Rows 285 C and 289 C looked 15-45 minutes ahead (minute bars, then every trade): a break is not visible beyond "how active is it and
  what time is it". Rows 286 / 288 / 291: a push that gets nowhere says nothing about what comes next; "moves easily" continues a little.
- None of that looked at HOURS TO DAYS. Earlier day-level tests used price only: session hand-offs (row 64: direction is not handed on,
  size is; its stated next step was a hand-off test with signed flow as the state), overnight inventory (row 14, not shown), and the
  bigger-picture daily lean (rows 238 / 279: small, replicated on the vault). No test has asked whether the FLOW over the last day or
  days, read the way the user reads it (how far price moved per contract on each side), tells the side of the next session's move.
- The stakes are different at this scale: a session's move is tens to hundreds of points, so even a modest edge on direction is worth
  many times costs, where the seconds-to-hours results (about $3 a trade) were not.
- The user kept the ease ratio warm (row 290) and expects it to stack with this idea, so the ratio is the build-up reading here and the
  stack is a test of its own (T3).

## 2. Data

- Row 284's minute frame joined with row 290's per-minute by-side sums of every NQ / ES trade (`ease_asym.frame`, unchanged; 99.6
  percent of minutes). **Explore only: 2016-09-09..2025-05-16.** Sealed year not read. No tick vault.
- T3 re-uses row 290's stored ER events and their rides (look 853) with a new causal split; that re-read is part of this look.

## 3. Decisions, windows, trade (one decision per session part; flat by 16:59)

| | read at | window read | enter | exit |
|---|---|---|---|---|
| RTH | 09:30 (through the 09:29 bar) | from 09:30 the day before (1 day) / three days before (3 days) | 09:35 bar open | 16:00 close (last RTH bar on a short day) |
| Globex | the 18:00 reopen (through the prior 16:59 bar) | the whole previous trade date (1 day) / previous three (3 days) | 18:05 bar open | 09:30 close |

A window needs at least 600 (1 day) or 1,800 (3 days) minutes with trade sums. The entry and exit bars must exist and be the same
contract. Return = (exit - entry) / ADR20; dollars = MNQ $2 per point after 1.0 point of costs (`quiet_wakeup.COST`). No stop or target:
this measures direction over the session part; a prop-account form with a stop would be a later, separate plan.

## 4. Readings (data up to the read time only; selftest S2)

Over the window, from sums of 10-second pieces of every trade (dp = change of the last price; price jumps across a gap of over a minute
are not counted, so the 17:00-18:00 halt and weekends do not enter):
- **ER, the user's ratio**: log((total upward movement / contracts bought at the ask) / (total downward movement / contracts sold at the
  bid)). `ER1` over 1 day (primary), `ER3` over 3 days. Positive = up has been the cheaper side.
- Its two halves, reported so we can see which one speaks (ER is almost exactly 2 x (EFF - IMB)): `EFF1` = (up movement - down movement)
  / (up + down), how straight price went; `IMB1` = (bought at ask - sold at bid) / (both), who was the aggressor. Over 30 minutes ER is
  mostly EFF (price running); over a day the two halves are of similar size, so the slow ratio leans toward "the aggressor pushed and
  price did not follow", the absorption picture at a slow scale. The test, not the algebra, decides which side wins.
- `TR1` = price change over the window / ADR20: plain trend, the comparison.
- Each reading is judged against its own prior 60 sessions in the same part (at least 30; hr-003): its SIDE = above / below their
  median; EXTREME = at or above their 80th / at or below their 20th percentile.

## 5. Tests (ONE explore look, tests = 5, two-sided, Holm 0.10)

- **T1_RTH, T1_GLX, the claim: big moves do not come from nowhere.** BIG session = |return| at or above the 80th percentile of the prior
  250 sessions' |returns| in that part (at least 100). Among big sessions: how often ER1's side matched the direction of the move,
  against 50 percent. PASS = Holm p < 0.10 AND |hit - 50%| >= 3 points AND the same side in each era (2016-19, 2020-22, 2023-25) AND ES.
- **T2_RTH, T2_GLX, the money.** Every session part where ER1 is EXTREME: trade its side (top fifth long, bottom fifth short) for the
  part. Mean return in ADR20. LEAD = Holm p < 0.10 AND the same sign in each era AND ES same sign AND $/trade > 0 after costs for the
  trade in the effect's direction (dollars are computed for both directions).
- **T3_STACK, cumulative with row 290.** Row 290's intraday ratio events in the US session (frozen rule, look 853): mean ride on days when
  the slow ratio's side that morning AGREED with the event minus days when it DISAGREED. PASS = Holm p < 0.10 AND the same sign in
  each era AND ES same sign.
- p = the larger of the day-block and the month-block bootstrap (10,000; slow readings overlap from one day to the next).
- Reported (no p): the same statistics for ER3, EFF1, IMB1 and TR1; rank correlation of ER1 with each; T2 by side, by big / other
  sessions, and by the prior session's range tercile (does the lean pay more after a wide day: the stack with SIZE); the hit rate on
  all sessions; MDE.
- Globex is tested from scratch (hr-039).

**What to expect (stated before looking).** One decision a day per part gives about 2,150 decisions: about 430 big sessions (T1 can see
a hit rate of about 57 percent or better) and about 860 extreme readings (T2 can see about 0.04 ADR20 a trade, roughly 12 points at a
300-point range; smaller effects, like the daily lean's 0.02, are below what nine years can show). A miss here is "not shown at this
size", not "absent".

## 6. Next-step tree (co-022)

- **T2 LEAD**: a PROP-form plan (stop, size, Lucid rules) and a forward SHADOW log from the tick feed, judged forward; on the user's go
  one sealed-year look (ticks exist for it).
- **T1 PASS without T2**: the slow ratio becomes the direction input for big-day forecasts (VIX1D / VIX, T5A size): trade its side only
  when a big day is forecast; its own plan.
- **T3 PASS**: the intraday ratio rule (row 290) is re-registered with the slow agreement as a condition, forward.
- **NOT SHOWN**: parked with its MDE; the halves (EFF / IMB) and the 3-day window say where the next slow reading should look
  (positioning data such as the weekly CFTC report, multi-day value-area migration in the user's Market Profile terms).
- Retire rule (co-025): none on this look alone (not powered to 0.015 ADR20).
- Illustration only, after the run and outside the test: the readings before the 12-03 evening drop.

## 7. Selftests (synthetic only, before any real read)

S1 windows, entry and exit bars exact against a brute-force recount. S2 no decision read before t changes when later data change (154
decisions identical). S3 random flow, 420 sessions: hit 44.3% / 55.0% on about 60 big sessions each, trade -0.013 / +0.058 ADR20, all
inside 3.5 standard errors. S4 planted (the day before, the other side pushes and gets nowhere; the day itself breaks this side): hit
62.1% RTH / 96.8% Globex, trade +0.157 / +0.418 ADR20, p 0.0002. S5 the stack split matches by hand. 5/5.

## 8. RESULT (look 855, 2026-12-04 19:42 ET; written 19:43): NOT SHOWN on all five tests

Decisions NQ: 2,238 per part (2,218 / 2,219 tradable); ER1 in its top / bottom fifth on 457 / 446 RTH and 462 / 456 Globex decisions.

| test | N | result | 90% interval | p | Holm | eras 2016-19 / 2020-22 / 2023-25 | ES | MDE |
|---|---|---|---|---|---|---|---|---|
| T1 RTH: slow ratio's side vs the move, big sessions | 436 | 51.4% | -2.5, +5.3 pts vs a coin | 0.59 | 1.0 | +1.4 / +0.6 / +2.4 pts | +0.8 pts | 6.6 pts |
| T1 Globex | 441 | 47.2% | -6.7, +1.0 pts | 0.25 | 1.0 | -3.2 / +0.3 / -6.2 pts | -1.7 pts | 6.7 pts |
| T2 RTH: trade the top / bottom fifth for the part | 901 | +0.0001 ADR20 | -0.031, +0.032 | 1.00 | 1.0 | -0.014 / +0.012 / +0.003 | -0.008 | 0.054 |
| T2 Globex | 917 | -0.0054 ADR20 | -0.026, +0.015 | 0.66 | 1.0 | -0.008 / +0.017 / -0.031 | -0.008 | 0.035 |
| T3 stack: row 290's events, slow ratio agrees minus disagrees | 1,182 vs 1,215 | +0.004 ride | -0.048, +0.054 | 0.90 | 1.0 | -0.001 / +0.023 / -0.014 | -0.040 | 0.086 |

- T2 dollars per MNQ trade, with / against the ratio: RTH -$3.67 / -$0.33; Globex -$6.31 / +$2.31. By side in RTH: ratio says up
  -> long +0.044 ADR20 (+$13.77, N 456), ratio says down -> short -0.045 (-$21.54, N 445): that is the market's own upward drift on
  both arms, not the ratio. Big sessions vs the rest, and the prior session's range tercile, show no pattern (RTH top / middle / bottom
  -0.001 / 0.000 / +0.007; Globex -0.021 / +0.025 / -0.012).
- T3: the intraday ratio events rode +0.047 when the slow ratio agreed (N 1,182, +$3.90) and +0.043 when it disagreed (N 1,215,
  +$3.12). The intraday result does not depend on the slow reading.
- **What the slow ratio turned out to be.** Rank correlation of ER1 with EFF1 0.80, with plain trend TR1 0.78, with the aggressor
  imbalance IMB1 0.10 (Globex 0.80 / 0.79 / 0.07), with ER3 0.58. Section 4 guessed the two halves would weigh about equally at one day;
  they do not: over a day the ratio is mostly "which way price went", and yesterday's direction does not carry into the next session
  on NQ (TR1 itself: T1 50.7% / 49.2%, T2 -0.014 / -0.006).
- Other readings (no p): big-session hit ER3 50.9% / 48.1%, EFF1 50.7% / 49.7%, IMB1 45.0% / 51.2% (N 436 / 441); T2 for ER3, EFF1,
  IMB1 within +-0.018 ADR20. The one cell away from a coin (the prior day's aggressor side against big RTH moves, 45.0%) is one of ten
  reported cells and is not echoed overnight: noise level.
- **Illustration (one night, readings only, outside the test).** At the 18:00 reopen on 12-03, before that evening's drop, the one-day
  ratio read +0.024 (70th percentile of the prior 60 reopen readings: leaning UP, not extreme), its straightness half +0.010 (72nd),
  the aggressor imbalance -0.002 (43rd), and the three-day ratio +0.027 (83rd). The slow readings pointed mildly up into a 540-point
  fall: no warning that night.

**Reading.** Within what nine years of one decision a day can show (a hit rate of about 57 percent on big sessions, or about 0.04-0.05
ADR20 a trade), the flow of the last one to three days, read through the user's ratio or either of its halves, does not say which way
the next session part goes, on big sessions or otherwise, and it does not improve the intraday ratio. Smaller effects (the size of the
daily lean, 0.02 ADR20) cannot be seen or excluded at this sample.

Status: PARKED with its MDE (no retire: not powered to 0.015 ADR20, section 6). The intraday ratio stays warm as it was (row 290,
unchanged by this). The slow direction lead that exists is still the price-based daily lean (row 279), whose PROP-form plan waits on
the user's Lucid facts; the user's own Market Profile build-up ideas (rows 81-83: the breakout that builds, unfinished business,
defended balance edges) still wait on their definitions.

