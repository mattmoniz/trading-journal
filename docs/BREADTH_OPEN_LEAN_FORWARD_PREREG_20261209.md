# Open-window breadth lean: forward PAPER WATCH LOG (register row 408; family / claim `breadth_open_lean_forward_20261209`)

Registered 2026-12-09 before the 09:50 ET bar of that session. No orders, no Sim1, not a gate. Script
`scripts/edge_plan/breadth_open_lean_forward.py` (parity | log | read).

## Why (the user, 2026-12-09)
"I wanna do it like the pros do, but I can't trade on speed, so don't be too strict on me. I just don't wanna believe in a lie."
- No speed trades: the seconds-level TICK-leads-NQ look is DROPPED (never run).
- Two bars from here on, the way a desk that cannot trade on speed carries a small lean:
  - WATCH bar (paper, free): right sign on data the search never touched at about t 2, a plateau across nearby holding times (not one
    spike), and it is never called an edge. Passing it earns a paper log, nothing more.
  - MONEY bar (orders, even Sim1): the strict family-wise bar (row 407's Holm), or forward evidence under this prereg.
- The lean's size is carried at HALF of what history shows (the standard haircut for a searched signal).

## Evidence to date (row 407, `docs/BREADTH_DEEP_SCAN_PREREG_20261209.md`); a LEAN, not an edge
- Search half 2016-10..2020-12: t -3.89 at 30 minutes; same sign at 15 minutes (-2.73) and 60 minutes (-3.31), gone by the close (+0.10).
- Untouched half 2021-01..2025-05: t -2.05, one-sided p 0.020 (the strict bar was 0.007), placebo p 0.020; flat 2021-01..2023-02,
  present 2023-03..2025-05. Plain rule +12.09 dollars a trade on 277 trades, but the top 5 trades exceed the whole total.
- In day-range units by year: 8 of 10 years positive, two of those (2020, 2023) about zero; 2019 and 2022 negative (2016 +0.19, 2017 +0.06, 2018 +0.06, 2019 -0.03, 2020 +0.01, 2021 +0.04,
  2022 -0.02, 2023 +0.00, 2024 +0.06, 2025 +0.10 of ADR20 a trade, before cost).
- Who leads (2016-2020): breadth does not lead NQ at one minute; this lean is about the first 20 minutes' cumulative TICK, a slower reading.

## The frozen rule (cell #1 of row 407, unchanged)
At 09:50 ET: cumulative sum of Nasdaq TICK's minute averages since 09:30 (rows known by 09:50, 3-minute staleness cap), as a same-clock
robust z against the prior 20 sessions (median / MAD, at least 10), divided by the frozen discovery scale 1.2727532037118272 = x.
x <= -1: LONG. x >= +1: SHORT. Otherwise no trade. Entry = open of the 09:50 bar; exit = close of the 10:19 bar; contract of the RTH open.
One MNQ, 2 dollars a point, 4 dollars a round trip. Result unit: (points - 2) / ADR20 (prior 20 sessions' RTH range).
About one trade every four sessions (0.25 a session on 2021-2025), so about 60 a year.

## Wiring (outcome-blind, before registration)
`parity`: this file's reading against the frozen feature file through the real `BF.asof_join` / `BF.same_clock_z` on 2025-03-10..2025-05-16:
49 of 49 sessions equal (max difference 1e-15), sides equal, ADR20 equal to `breadth_xray.session_levels`. The live tail (Sierra TICK-NQ file,
still recording; NQ stitched bars) produces a reading for every session 2026-11-23..2026-12-08.

## What counts
Sessions from 2026-12-09 on. The log is rebuilt from the Sierra file and the stitched bars after each close (`log`, by hand, prints COUNTS
ONLY). Dollars stay hidden until a read. Blind stream: status reports give counts only.

## Reads, odds first (per-trade strength 0.123 from the untouched half; simulation, 200,000 runs)
| if the lean is | 60 trades: confirm / continue / fail | 120 trades: confirm / continue / fail |
|---|---|---|
| real at the size seen | 35% / 48% / 17% | 49% / 42% / 9% |
| real at half that (the honest carry) | 19% / 49% / 32% | 25% / 50% / 25% |
| nothing | 9% / 41% / 50% | 9% / 41% / 50% |
- 30 trades (about 6 months): TRACKING read only, no verdict.
- 60 trades (about a year) and 120 trades: verdict reads. A FORWARD look is logged before each read.
- This log cannot prove the lean quickly: its job is to catch a clear run or a clear break, at no cost.

## Next-step tree
- CONFIRM (mean > 0 net of cost, one-sided p <= 0.10, both halves of the read positive): propose a one-MNQ Sim1 trial to the user (their
  call; judged with the other open-window trades, `docs/TRADE_PREVENTION_REGISTER.md` untouched until then).
- CONTINUE (mean > 0, not confirmed): keep logging to the next read.
- FAIL (mean <= 0 at a verdict read): PARK the lean; the log stops being reported. Two FAILs (60 and 120) end it unless the user revives it.
- Failure autopsy (register row 408): by year in ADR units, long against short, and whether Sierra's 2026-09-03 TICK calculation change
  moved the reading's distribution (the z is relative to the prior 20 sessions, so a level change washes out; a change in shape does not).

## Scope notes
- Cash session only: breadth prints 09:30-16:00 ET, so the rule does not exist in Globex (hr-002: recorded, not an untested gap).
- A faster answer exists but needs the user's go and is not taken here: one look at the held-back months 2025-05-17..2026-12-08 (about 100
  trades; about 1 in 3 to show at p <= 0.05 if the lean is real at the size seen, 1 in 7 at half, 1 in 20 if nothing).
- The reading `x` is logged for EVERY session (also when flat) so other logs can join it by date as a context tag.
