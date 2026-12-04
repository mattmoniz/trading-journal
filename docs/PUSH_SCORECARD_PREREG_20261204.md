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
