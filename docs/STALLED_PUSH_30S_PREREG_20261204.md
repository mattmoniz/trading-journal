# Stalled push in 30 seconds: the article's absorption ratio and tape-speed exhaustion, tested

Family / claim `stalled_push_30s_20261204`, register row 288. Runner `scripts/edge_plan/stalled_push.py`. Drafted 2026-12-04 17:01 ET;
FROZEN at the commit that adds this file, before any outcome of this family is read AND before row 286's result file (written 17:00 by the
queued run) is opened, so that result cannot shape this plan.

The user (2026-12-04): "I also came across this article which I found interesting and might help us find aggressors in tick data"
(https://www.susanpotter.net/quant/order-flow-quantitative-methods/), then "Did you read the article I sent to you and take any ideas from
that?" None of its ideas were in rows 285-287 (all designed before it was read). This row is the article's trade-level ideas, tested.

## 1. What the article gives, and what is taken

The article assumes each trade already carries its aggressor side (ours does) and gives no test results; its thresholds are the author's
starting points from watching ES. Taken here, because they need only trades and so can use all 10 years:
- **Absorption ratio**: aggressive contracts per tick of price movement over 15-30 seconds (large one-sided volume, little displacement).
- **Tape velocity and exhaustion**: trades per second against the trailing 20 minutes; net buying still steep while price has stalled.
Not taken here (they need the order book, ~90 sessions of `.depth`): book imbalance, weighted mid price, iceberg reloads, pull rate.
Row 286 asks the absorption question over 30 MINUTES; the article says the scale is 15-30 SECONDS, which a 30-minute window cannot see.

## 2. Data

- Every NQ / ES trade (price, size, aggressor side) from the 10-year tick store, cached outcome-free to 10-second buckets (`buckets`
  stage: open, high, low, last, volume, net aggressor volume, trade count; calendar dates 2025-05-17..2026-06-13 are never bucketed).
- **Explore only: trade dates 2016-09-09..2025-05-16.** Sealed year not read. No tick vault: a pass can only be confirmed forward.
- Grid: every minute of row 284's stitched frame x 6 buckets. A minute whose tick file is another contract (or missing) gives no reading;
  an empty bucket inside a good minute is zero flow. Parts (RTH / Globex) and ADR20: row 284's functions (hr-022).

## 3. Readings (rows <= t only; selftest S2)

At the end of every 10-second bucket, over the trailing 30 seconds (3 consecutive buckets, one part, one contract), each relative to the
20 minutes (120 buckets, at least 60 with a value) that end BEFORE the window:
- `relnet` = |net aggressor contracts| / mean |net| (how one-sided and large the push is against the recent tape);
- `dn` = push side x (last price - last price 30 s earlier) / mean |30-s price change| (the progress the push got; negative = price went
  against the push);
- `speed` = trades / mean trades (the article's tape velocity).

## 4. Events (no fixed numbers, hr-003)

- **BIG PUSH**: `relnet` at or above the 99th percentile of the prior 20 sessions' readings in the same part (at least 10 sessions).
- **STALLED** (kind F): a big push whose `dn` is at or below the 10th percentile of the prior 20 sessions' BIG pushes in the same part.
- **CONTROL** (kind C): a big push whose `dn` is between their 40th and 60th percentile (same flow, ordinary progress).
- One event per 5 minutes per (trade date, part, kind).
- Direction: **fade the pushed side** (buyers stalled -> short; sellers stalled -> long). The control is faded the same way.
- Entry: open of the first traded bucket that starts at least 10 seconds after the event is known (within 70 s, else no trade).
- Exit: last traded price 5 minutes after entry, same part (no bracket, so no stop / target numbers to choose).
- Effect = fade return / ADR20. Dollars = MNQ $2 per point after 2 ticks + Lucid fee (`quiet_wakeup.COST`, 1.0 NQ point).

## 5. Tests (ONE explore look, tests = 4, Holm 0.10)

- T1_RTH, T1_GLX: mean fade return of stalled pushes > 0.
- T2_RTH, T2_GLX: stalled minus control > 0 (the fade must belong to the STALL, not to "fade any big push").
- Event-weighted, day-block bootstrap (10,000); T1 also reports the month-block p.
- **LEAD** = Holm p < 0.10 AND effect > 0 in each era (2016-19, 2020-22, 2023-25) AND ES same sign AND money (T1: $/trade > 0 after
  costs; T2: stalled $/trade > control $/trade). A T2 lead without T1 money is a reading, not a trade.
- Reported, no p: 1- and 15-minute exits, by pushed side, with / without a tape-speed surge (`speed` at or above its prior-20-session
  90th percentile: the article's exhaustion), N and $/trade per kind, MDE, 90 percent interval.
- One-sided by design (the article's claim is reversal). An interval wholly below zero means the PUSH wins after a stall; that would be
  reported as an observation and need its own registered test before any use.
- Globex is tested from scratch, not assumed to follow RTH (hr-039).

## 6. Next-step tree (co-022)

- **LEAD**: live SHADOW logger from the tick feed the server already tails (events table, SHADOW rows, own tournament slot), judged
  forward only.
- **NOT SHOWN**: parked with its MDE. Next = the article's order-book readings on the ~90 `.depth` sessions (iceberg reloads, pull rate
  as price approaches, book imbalance), which ask whether the absorbing side was visibly resting. Retire rule (co-025): this would be
  powered null #1 for the seconds-scale stalled-push fade if its MDE <= 0.015 ADR20; a second pre-registered null of that power retires it.

## 7. Selftests (synthetic only, before any real read)

S1 trades -> 10-second buckets -> grid exact on a hand-built tape; another contract's minute gives no reading. S2 no reading at t moves
when later rows change. S3 random flow with ordinary impact: fade of stalled +0.11 pt (p 0.27, N 252), controls +0.27 pt (N 501).
S4 planted stalls (30 s of heavy buying while price slips, then a 5-minute fall): found, 91 percent buyer-side, fade +6.87 pt, p 0.0001.
S5 the same events whether a frame starts 65 sessions earlier or at the start of history (year-by-year processing is safe). 5/5.
