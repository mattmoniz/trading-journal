# Cumulative bought-at-ask versus sold-at-bid before a break

Family / claim `cum_before_break_20261204`, register row 293. Runner `scripts/edge_plan/cum_before_break.py`. Drafted 2026-12-04 19:49 ET;
FROZEN at the commit that adds this file, before any outcome of this family is read.

The user (2026-12-04), after row 292's one-day window showed nothing and the next step offered was a different signal: "No we need to
follow up on it. Look at it cumulatively all the cumulative aggregate bid size vs ask sizes before it breaks. Something".

## 1. What is different from what has been run

- Row 292 read a fixed clock window (the previous day) at the session open. The user's picture is anchored on the BREAK: add up
  everything bought at the ask and sold at the bid over the whole build-up, and look at it just before it goes.
- What has already been seen on these breaks (row 284's wake-up triggers), so nobody is fooled by a re-read:
  - row 289: the side of the net flow over the 60 minutes before the burst matched the break 51.3% (RTH) / 50.9% (Globex); in the
    most one-sided third (a pooled, untested cut) 55.5% (N 400) / 58.2% (N 165);
  - row 291: graded 30-second pushes over the prior hour: "who moved it easily" matched 56.6% / 60.1%, "who got nowhere" 47.1% / 48.0%.
- Not yet looked at: the LONGER cumulative totals (two hours, four hours, the whole trade date so far), one-sidedness judged by a
  rolling rule, the quiet build-ups on their own, and a trade that acts on the cumulative total before anything has broken.
- Because the 60-minute version has been seen and the longer windows contain it, a pass on this history is a lead to confirm on fresh
  data (the sealed year has ticks; the user's go), not a finding on its own.

## 2. Data

- Row 284's minute frame with row 290's per-minute sums of contracts bought at the ask and sold at the bid (`ease_asym.frame`,
  unchanged). **Explore only: 2016-09-09..2025-05-16.** Sealed year not read. NQ primary, ES replication.
- Breaks: `quiet_wakeup.triggers`, unchanged (a 15-minute move in the top 1 percent for the current noise and unusually straight; one
  per 60 minutes), with their direction, origin (QUIET / MID / BUSY by the quiet ratio) and burst size.

## 3. Readings (data up to the read time only; selftest S2)

- Read time for a break = the close of the bar 15 minutes before its trigger bar: before the burst's own 15-minute window began.
- **CD** over a lookback ending there = (contracts bought at the ask - contracts sold at the bid) / (both): the cumulative aggregate, as
  a share of everything traded. Lookbacks: 60, 120 and 240 minutes by the clock (they run across the Globex / RTH boundary; a window
  needs half its minutes), and **the whole trade date so far** (since the 18:00 reopen; at least 60 minutes).
- **ONE-SIDED** = |CD| at or above the 66.7th percentile of the prior 20 sessions' minute-by-minute readings for that lookback in the
  same part (hr-003).
- PX = price change over the same lookback in ADR20 (was price already going that way, or was the flow absorbed).

## 4. Tests (ONE explore look, tests = 6, two-sided, Holm 0.10)

- **H240_RTH, H240_GLX, HSES_RTH, HSES_GLX: does the build-up call the break?** Among breaks whose 240-minute (H240) or
  trade-date-so-far (HSES) reading is ONE-SIDED: how often CD's side equals the break's direction, against 50 percent.
  PASS = Holm p < 0.10 AND |hit - 50%| >= 3 points AND the same side in each era (2016-19, 2020-22, 2023-25) AND ES.
- **RIDE_RTH, RIDE_GLX: a trade before anything has broken.** Any minute where the 240-minute CD is at or above the 99th / at or below
  the 1st percentile of the prior 20 sessions (same part) AND the market is QUIET (row 284's quiet ratio at or below the 33.3rd
  percentile of the prior 20 sessions): ride CD's side at the next bar's open, row 284's ride (+-0.25 ADR20 first passage, 120 minutes,
  1 tick each side + Lucid fee); one event per 120 minutes per (trade date, part). Effect = mean ride.
  LEAD = Holm p < 0.10 AND |effect| >= 0.05 AND the same sign in each era AND ES AND $/trade > 0 after costs in the effect's direction.
- p = the larger of the day-block and the month-block bootstrap (10,000).
- Reported (no p): every lookback (60 / 120 / 240 / trade date), for all breaks and for the one-sided third; by origin (out of a QUIET,
  MID or BUSY market); the largest third of bursts against the rest; whether price had already gone the flow's way or the flow had been
  absorbed; up-breaks against down-breaks; the RIDE in a BUSY market (comparison), by side, and by whether price had gone with the flow.
- A picture (descriptive): the average cumulative bought-minus-sold and the average price path over the four hours before a break,
  signed toward the way it broke, for all breaks, quiet-origin breaks, one-sided build-ups and the largest bursts.
- Globex is tested from scratch (hr-039).

**What to expect (stated before looking).** About 1,300 RTH and 550 Globex breaks have readings; if a third are one-sided the H tests
can see a hit rate of about 57 percent in RTH and about 60 percent overnight. The 60-minute hint was 55-58 percent, so this is at the
edge of what the history can show. Knowing the side of a break only pays if you are positioned before it; that is what RIDE tests, and
its cousins so far (rows 286, 289) rode about +0.02 to +0.04, below costs.

## 5. Next-step tree (co-022)

- **H PASS**: one sealed-year confirmation on the user's go (ticks exist), then the cumulative side becomes the direction input of the
  quiet wake-up logger and the big-day forecasts, forward.
- **RIDE LEAD**: live SHADOW logger from the tick feed (cumulative totals are cheap to keep live), tournament slot, forward only.
- **NOT SHOWN**: parked with its MDE. What is left of "something builds before it breaks" is then outside trade flow: resting orders
  (about 100 order-book sessions), positioning, and the user's Market Profile structure (rows 81-83).
- Retire rule (co-025): a second pre-registered null of the same power on the cumulative-side call retires it.

## 6. Selftests (synthetic only, before any real read)

S1 cumulative totals and price change exact against a brute-force recount. S2 no reading at t moves when later bars change. S3 random
flow: one-sided breaks matched 37.5% (N 40), quiet rides -0.312 (N 32), inside 3.5 standard errors; six more seeds pooled: matched 47.2%
(N 218, se 3.4), rides -0.047 (N 193, se 0.058): no built-in bias. S4 planted (four quiet hours of one-sided flow that price does not
follow, then a burst that way): matched 100% (N 110), quiet rides +0.979 (N 47, p 0.0002), average build-up +18 percent of volume. 4/4.
