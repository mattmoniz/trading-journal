# Failed push at the trade level: aggressive flow that gets nowhere, faded

Family / claim `failed_push_20261204`, register row 286. Runner `scripts/edge_plan/failed_push.py`. Drafted 2026-12-04 16:45 ET; FROZEN at
the commit that adds this file, before any outcome of this family is read.

The user (2026-12-04), after row 285's minute-bar warning signs added nothing: "I don't think the noise is in one minute bars. I think the
noise is at the tick level", "Do you think hedge funds like Renaissance are looking at minute bars with rocket scientists???"

## 1. Why, and the one-night illustration (not evidence)

Minute bars hide WHO was pushing and how little they got for it. On the 12-03 evening, read from every trade (vs the same clock on the
prior 20 evenings): 20:00-20:30 aggressors bought ~800 contracts net at normal volume while price impact per contract sat in the bottom
0-5 percent; price 27,660 -> 27,730 -> 27,642 by 20:35 (the gain gone); sellers arrived in size at 21:10; the break accelerated at 21:30.
In minute bars that half hour is "normal volume, up 70 and back". The failed push also names a direction (against the side that pushed and
failed), the piece every earlier test lacked. One night: a bottom-5-percent reading occurs by chance about one evening in twenty.

## 2. Data

- Every NQ / ES trade (price, size, aggressor side) from the 10-year tick store `scratch/stat_model/ticks/<ROOT>` (roll contracts), cached
  outcome-free to per-minute flow aggregates (`buckets` stage; calendar dates 2025-05-17..2026-06-13 are never bucketed).
- **Explore only: trade dates 2016-09-09..2025-05-16.** Sealed year not read. The vault has no tick data (store starts 2016-09), so a
  pass can only be confirmed forward.
- Bars, parts, ADR20, entry and ride: row 284's functions, unchanged (hr-022). Tick aggregates join the stitched minute by timestamp; a
  minute whose tick file is another contract, or missing, has no reading.

## 3. Readings (bars <= t only; selftest S2)

Per minute, trailing 30 minutes within the same (trade date, part) group and contract:
- `net30` = buyer-aggressor minus seller-aggressor contracts;
- `lam30` = sum(sv x dp) / sum(sv^2) over 10-second buckets (sv = net aggressor contracts in the bucket, dp = change of the last traded
  price from the previous non-empty bucket): points per net contract (Kyle's lambda);
- `nrel` = |net30| / its median at the same clock minute over the prior 20 sessions (>= 10); `lrel` = lam30 / its same-clock median
  (time of day removed from both).

## 4. Events (no fixed numbers, hr-003)

- **FAILED PUSH** at the close of bar t: `nrel` at or above the 90th percentile AND `lrel` at or below the 10th percentile of the prior
  20 sessions' 1-minute readings in the same part; then no new event in that group for 60 minutes.
- **CONTROL** (same flow bar, ordinary impact): `nrel` at or above its 90th percentile AND `lrel` between its 40th and 60th percentile;
  same 60-minute rule, counted separately.
- Direction: **fade the pushed side** (buyers failed -> short; sellers failed -> long). The control is faded the same way.
- Trade: entry at the next bar's open; first passage of +-0.25 ADR20 within 120 minutes; 1 tick each side + Lucid fee
  (`quiet_wakeup.ride`). `ride_a` = +1 the fade's target first, -1 its stop first, 0 neither.

## 5. Tests (ONE explore look, tests = 4, Holm 0.10)

- T1_RTH, T1_GLX: mean `ride_a` of fading failed pushes > 0.
- T2_RTH, T2_GLX: failed pushes minus controls > 0 (the fade must belong to the ABSORBED push, not to "fade any big flow").
- Event-weighted, day-block bootstrap (10,000); T1 also reports the month-block p (row 285 A2).
- **LEAD** = Holm p < 0.10 AND effect >= 0.05 AND effect > 0 in each era (2016-19, 2020-22, 2023-25) AND ES same sign AND money
  (T1: $/trade > 0 after costs; T2: failed-push $/trade > control $/trade).
- Reported, no p: by pushed side (buyers failed / sellers failed), N and $/trade per kind, MDE.
- Globex is tested from scratch, not assumed to follow RTH (hr-039).

## 6. Next-step tree (co-022)

- **LEAD**: live SHADOW logger from the tick feed the server already tails (same wiring pattern as row 284: events table, SHADOW rows,
  its own tournament slot), forward-judged; and the order-book follow-up (was the absorbing side visibly resting / refilling: ~100
  sessions of `.depth`).
- **NOT SHOWN**: parked with its MDE. Next = the 12-03 pattern's other half (one-sided flow arriving in size, 21:10) as its own reading,
  and the order-book version. Retire rule (co-025): a second pre-registered null with MDE <= 0.015 ADR20-equivalent retires the
  trade-level failed-push fade.

## 7. Selftests (synthetic only, before any real read)

S1 trade -> minute aggregation exact on a hand-built tape. S2 no reading at t moves when later bars change. S3 random flow with ordinary
impact: fade of failed pushes and of controls ~ 0 (-0.065 / 0.000, N 153 / 340). S4 planted failed pushes (heavy buying with zero impact,
then a fall): found, 99 percent buyer-side, fade +0.95, p 0.0001. 4/4.
