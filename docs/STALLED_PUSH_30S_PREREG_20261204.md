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

## 8. RESULT (look 848, 2026-12-04 17:17 ET; written 17:19): NOT SHOWN; no reversal after a stalled push

Run note. The first attempt (17:06) logged look 848 and was stopped by the memory guard in the outcome pass when the 17:05 nightly
(`forward_nightly.sh`, 4 GB) started; nothing had been saved or read. The runner got an operational resume (reuse the logged look, save
each root as it finishes, free each year's frame); no reading, event, trade or test changed, selftest 5/5 again; the outcome pass re-ran
at 17:15 under look 848 (no second look). Attempt-1 log: `scratch/edge_plan/stalled_push/run_attempt1_killed.log`.

Events NQ: RTH 3,467 stalled pushes on 1,659 days (3,337 with a 5-minute outcome), 7,557 controls; Globex 8,231 / 18,227. Nine in ten
stalled pushes also carry a tape-speed surge. Effect = fade return over 5 minutes in ADR20 (0.001 ADR20 ~ 0.2 NQ points).

| test | effect (ADR20) | 90% interval | p (one-sided, fade > 0) | eras 2016-19 / 2020-22 / 2023-25 | ES | fade points stalled / control | $/trade stalled / control | MDE |
|---|---|---|---|---|---|---|---|---|
| T1 RTH fade | -0.0016 | -0.0032, -0.00003 | 0.954 | -0.0013 / -0.0032 / +0.00001 | -0.0008 | -0.38 / +0.39 | -$2.75 / -$1.23 | 0.0024 |
| T2 RTH vs control | -0.0029 | -0.0046, -0.0011 | 0.996 | -0.0021 / -0.0052 / -0.0010 | -0.0020 | | | 0.0027 |
| T1 Globex fade | +0.00005 | -0.0005, +0.0006 | 0.451 | -0.0004 / +0.0003 / +0.0002 | -0.0001 | +0.04 / -0.02 | -$1.92 / -$2.04 | 0.0009 |
| T2 Globex vs control | +0.0004 | -0.0003, +0.0010 | 0.174 | +0.0011 / +0.0002 / -0.0003 | -0.0003 | | | 0.0010 |

No LEAD (Holm 0.69-1.0; month-block p = day-block p). Other exits (fade points, stalled / control): RTH 1 min -0.10 / -0.10, 15 min
-0.22 / +0.14; Globex 1 min +0.06 / -0.07, 15 min -0.19 / -0.07. Tape-speed surge vs ordinary speed (stalled only): RTH -0.26 (N 3,030)
vs -1.50 (N 307); Globex +0.06 (N 7,254) vs -0.17 (N 821): the article's exhaustion tag does not turn the fade positive.

By pushed side (fade points over 5 minutes; eras descriptive, from the same look):
- RTH sellers stalled -> long: -0.83 (N 1,533; eras -0.16 / -1.98 / -0.36). RTH buyers stalled -> short: +0.01 (N 1,804; -0.19 / +0.10 / +0.20).
- Globex sellers stalled -> long: +0.22 (N 3,875; +0.04 / +0.27 / +0.41). Globex buyers stalled -> short: -0.13 (N 4,200).

Reading. On 10 years of NQ and ES trades, a top-1-percent aggressive push that gets bottom-decile price progress in 30 seconds is NOT
followed by a reversal over the next 1, 5 or 15 minutes. In RTH the opposite holds slightly (the pushed side gains 0.4 point, the T2
interval is wholly below zero), almost all of it heavy SELLING in 2020-22 that had not yet moved price; that matches row 286's
observation at 30 minutes, is far below the 1-point cost, and is not stable by era. Overnight the fade is zero to within 0.1 point.
Every number here is smaller than one round trip of costs, so neither side is a trade.

Status: PARKED. Powered null #1 for the seconds-scale stalled-push fade (MDE 0.0024 / 0.0009 ADR20). Together with row 286 the
absorbed-push FADE has missed at 30 minutes and at 30 seconds; each row's own retire rule counts its own scale, so neither is retired.
Of the article's order-book ideas, pull rate and book imbalance were already tested on the `.depth` sessions (row 255, all NOT SHOWN);
only iceberg reloads are untested. Next per section 6 = that order-book reading, on the user's go.

