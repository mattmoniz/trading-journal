# Push scorecard: who keeps getting nowhere, who moves it easily, counted until it breaks

Family / claim `push_scorecard_20261204`, register row 291. Runner `scripts/edge_plan/push_scorecard.py`. Drafted 2026-12-04 18:03 ET;
FROZEN at the commit that adds this file, before any outcome of this family is read and before rows 289 / 290 (queued) have run.

The user (2026-12-04): "it kind of goes side by side with absorption too, like the seller, if the market's moving down and the buyer's
not getting anywhere, but the sellers come in and the market moves in that direction pretty easily, kind of tells you something, and if
it happens 2 3 times, 4 times, eventually it's going to break, and you'll probably be able to identify that moment where it breaks and
what that bid aggression versus sell aggression looks like".

## 1. What is new here

- Row 288 graded single pushes (a stalled push, faded): not shown. Row 290 (queued) compares the two sides in total over 30 minutes.
- Neither counts REPEATS, and neither looks at the break itself. The user's claim is a sequence: one side keeps failing while the other
  keeps moving price easily, and after two, three, four rounds it breaks that way.
- Rows 286 / 288 already hint that "got nowhere" on its own says little (the pushing side continued slightly). So the two halves, "who
  got nowhere" and "who moved it easily", are also reported on their own.

## 2. Data

- Row 288's 10-second grid of every NQ / ES trade and its BIG PUSH definition, unchanged (`stalled_push.events`: 30 seconds of one-sided
  aggressor flow in the top 1 percent against the last 20 minutes and the prior 20 sessions, with the progress `dn` it got in units of
  a typical 30-second move). Minute bars, triggers, ADR20 and the ride: row 284's functions (hr-022).
- **Explore only: 2016-09-09..2025-05-16.** Sealed year not read. No tick vault.

## 3. Episodes, grades, score (rows <= t only; selftest S2)

- **Episode** = a big push at least 30 seconds after the previous episode of the same (trade date, part), so their windows do not overlap.
- **Grade**, against the big pushes of the prior 20 sessions in the same part (hr-003): GOT NOWHERE = progress at or below their 33.3rd
  percentile; MOVED EASILY = at or above their 66.7th.
- **Evidence** e of an episode: buyers got nowhere -1; sellers moved it easily -1; sellers got nowhere +1; buyers moved it easily +1;
  anything else 0.
- **Score** S = sum of e over the episodes of the last 60 minutes in the same part, the current one included. `S_fail` and `S_easy` are
  the same sums for each half on its own.

## 4. Tests (ONE explore look, tests = 4, two-sided, Holm 0.10)

**T1_RTH, T1_GLX: trade the build-up.** Event = the first episode where |S| >= 2 (the pattern has repeated: a count, by definition) AND
|S| is at or above the 95th percentile of the prior 20 sessions' episode readings in the same part; then none for 60 minutes in that
part. Trade the side the score points to (S < 0 short) at the open of the first minute bar after the episode's bucket ends; row 284's
ride (+-0.25 ADR20 first passage, 120 minutes, 1 tick each side + Lucid fee). Effect = mean ride; day-block bootstrap (10,000),
two-sided p; month-block p reported.
LEAD = Holm p < 0.10 AND |effect| >= 0.05 AND the same sign in each era (2016-19, 2020-22, 2023-25) AND ES same sign AND $/trade > 0
after costs for the trade in the effect's direction.

**T2_RTH, T2_GLX: does the score call the break?** For every row 284 wake-up trigger (all origins), the score read from episodes that
had finished before the burst's own 15-minute window began. Among triggers with a non-zero score: share where the score's sign equals
the break's direction, against 50 percent; day-block bootstrap, two-sided.
PASS = Holm p < 0.10 AND |hit - 50%| >= 3 points AND the same side in each era AND ES same side. A T2 pass is a direction reading for
the break forecast (row 289), not a trade on its own.

Reported (no p):
- T1 by side (score points up / down); by whether BOTH halves agree (one side fails AND the other moves it easily, the user's full
  pattern) or only one; entering the first time the score reaches 1, 2, 3 and 4+ (does more repetition help?).
- T2 by count (|S| = 1, 2, 3+); each half on its own (`S_easy`, `S_fail`); and the break moment itself: how often the score at the
  trigger bar matches the break, and the average score toward the break before versus at it (what the aggression looks like when it goes).
- Globex is tested from scratch (hr-039).

## 5. Next-step tree (co-022)

- **T1 LEAD**: live SHADOW logger from the tick feed the server already tails (episodes, score, SHADOW rows, tournament slot), forward
  only; on the user's go one sealed-year confirmation. Live, Sierra's time and sales would add resting bid / ask size at each push.
- **T2 PASS only**: the score becomes the direction input of the break forecast (row 289's R arm re-registered with it), forward.
- **NOT SHOWN**: parked with its MDE. If one half works and the other does not, the working half gets its own registered test.
- Retire rule (co-025): a second pre-registered null with MDE <= 0.015 ADR20-equivalent retires the scorecard trade.

## 6. Selftests (synthetic only, before any real read)

S1 score, entry bar and the read before a break exact on hand-built episodes. S2 no episode or score before t changes when later data
change (312 episodes identical). S3 random flow: 230 events, ride -0.022 (bound 0.198). S4 planted (buyers fail and sellers move it,
three rounds, then a fall): 98 down-pointing events, all with both halves, ride +0.939, p 0.0001. 4/4.

## 7. RESULT (look 854, 2026-12-04 18:15 ET; written 18:17): T1 NOT SHOWN, T2 NOT PASSED; the two halves point opposite ways

Episodes NQ: RTH 25,134 on 2,214 days (about 11 a day; 8,782 moved easily, 7,429 got nowhere), Globex 58,332. |score| reaches 2 at 27
percent of episodes, 3 at 8 percent, 4 at 2 percent. T1 events: RTH 1,338 (458 point up, 880 point down; both halves agree in 637),
Globex 3,383 (1,595 / 1,788; 1,429).

**T1: trade the side a repeated, extreme score points to.**

| | N / days | ride | 90% interval | two-sided p | Holm | eras 2016-19 / 2020-22 / 2023-25 | ES | $/trade with / against | MDE |
|---|---|---|---|---|---|---|---|---|---|
| RTH | 1,337 / 982 | +0.016 | -0.013, +0.045 | 0.370 | 0.58 | -0.002 / -0.007 / +0.065 | -0.019 | -$4.90 / +$0.90 | 0.050 |
| Globex | 3,375 / 1,591 | +0.010 | -0.002, +0.023 | 0.175 | 0.58 | +0.018 / 0.000 / +0.013 | +0.013 | -$2.02 / -$1.98 | 0.021 |

NOT SHOWN, powered (MDE 0.050 / 0.021 ride = 0.013 / 0.005 ADR20-equivalent): null #1 for the scorecard trade.
- More repetition does not help. Entering the first time the score reaches 1 / 2 / 3 / 4+: RTH +0.007 (N 7,639) / -0.007 (3,168) /
  +0.010 (1,033) / +0.031 (286, -$10.81); Globex +0.004 / +0.014 / +0.008 / 0.000.
- The user's full pattern (one side fails AND the other moves it easily) vs one half only: RTH +0.030 (N 636) vs +0.004 (701);
  Globex -0.021 (1,426) vs +0.033 (1,949). No consistent advantage.
- By side: RTH points down -> short +0.019 (N 880), points up -> long +0.011 (N 457); Globex +0.027 / -0.009.

**T2: did the score, read before the burst began, point the way it broke?**

| | triggers with a score / all | matched the break | 90% interval vs a coin | two-sided p | Holm | eras | ES | by count 1 / 2 / 3+ |
|---|---|---|---|---|---|---|---|---|
| RTH | 713 / 1,325 | 52.3% | -0.7, +5.4 pts | 0.223 | 0.58 | +1.1 / +1.4 / +5.0 pts | +1.7 pts | 52.0% (513) / 50.0% (144) / 60.7% (56) |
| Globex | 283 / 569 | 54.4% | -0.5, +9.3 pts | 0.145 | 0.58 | +7.0 / -0.6 / +5.4 pts | +1.7 pts | 53.9% (204) / 54.8% (62) / 58.8% (17) |

NOT PASSED. But the two halves, reported on their own (no p), disagree with each other in the same way in both parts:
- **Who moved it easily**: its side matched the break 56.6% in RTH (N 512) and 60.1% overnight (N 178).
- **Who got nowhere**: the side it pointed to matched 47.1% (N 465) and 48.0% (N 196): slightly worse than a coin.
Adding them, as the combined score does, cancels most of the first with the second.

**The break moment itself (descriptive).** At the trigger bar the score points with the break 71.4% of the time in RTH (N 956) and
89.8% overnight (N 430); the average score toward the break goes from +0.05 before the burst to +0.60 at it in RTH, and from +0.06 to
+1.35 overnight. A break shows up in the trades as a cluster of easy pushes one way; that is detection (it is the break), not warning.

**Reading.** The sequence as stated (one side keeps failing, the other keeps winning, count the rounds) does not pay and does not call
the break. The reason is visible in the halves: "the side that moves price easily" carries a little information about where the next
break goes (57-60%), while "the side that gets nowhere" carries none, or slightly the wrong way. That matches every absorption test today
(rows 286, 288, EA in row 290): a push that gets nowhere says nothing about what comes next. It also matches row 290's ER and row 289's
most-one-sided third (55-58%): easy movement tends to continue, a little.

Status: PARKED (T1 powered null #1; T2 not passed). Per section 5 the working half ("who moved it easily", as a call on the break's
direction and as a trade) is the candidate for its own registered test; the explore window has now been seen for that split, so its
honest judge is forward or one sealed-year look (thin: about 60 RTH and 25 Globex breaks with an easy-side score).

