# VIX futures as a lead for NQ, on 10 years: flow, volume surges, and who moves first

Family / claim `vx_lead_10y_20261204`, register row 287. Runner `scripts/edge_plan/vx_lead.py`. Drafted 2026-12-04 16:51 ET; FROZEN at the commit
that adds this file, before any outcome of this family is read.

The user (2026-12-04): "Feel free to look at VIX tick data as well or VIX1D versus VIX tick data"; after the 12-03 night read,
"7x normal volume isnt a signal? Compared second for second?"; then "Ok continue with it too".

## 1. Why

- Row 158 asked whether VIX futures aggressor flow leads NQ on 5 months (2026-06..11): one explore cell passed and flipped sign on its
  sealed window. The 10-year VIX futures files (every contract since 2013, with buy / sell volume) only arrived on 11-30; the question
  has never been asked on 2016-2025.
- 12-03 evening (one night, illustration): the VIX futures sat flat for three hours, then traded 7x normal volume at 21:37-21:38, AFTER
  NQ had fallen ~275 points; in 5-second steps NQ moved first (same-step link -0.29, NQ-first-by-5-s -0.20, VIX-first +0.03). The two
  largest VIX bursts were followed by a small NQ bounce. Thin evening market, one night: neither a lead nor a turn signal is shown.

## 2. Data

- VIX futures front month: per-contract 1-minute bars with bid / ask volume (`scratch/quant/bars_1m_all`), front contract per trade date
  from the quant panel (`panel.load('VX', 'daily')`, its own roll; sealed and vault rows dropped by the panel). A minute with no VX
  print = zero VX volume; VX price carried forward at most 30 minutes inside a trade date.
- NQ (primary) and ES (replication): row 284's minute frame, parts, ADR20, ride (hr-022).
- **Explore only: 2016-09-09..2025-05-16.** Sealed year not read. Historical timestamps are exchange time; whether the live VX feed is
  still 15 minutes delayed (rows 158-160) decides live use, not this test.
- VIX index and VIX1D have no usable intraday history on disk (VIX index: Feb-Oct 2025 only; VIX1D: daily only): not tested here.

## 3. Tests (ONE explore look, tests = 4, two-sided, Holm 0.10)

**V1 flow (row 158's frozen primary recipe, lag 0), V1_RTH and V1_GLX.** Decision points every 15 minutes (RTH 09:45..15:30; Globex
18:30..09:00). F15 = (ask volume - bid volume) / (ask + bid) of the VX front over the last 15 minutes. Outcome: forward 30-minute return
of NQ in ADR20 units (the original used points; ADR20 keeps 2016 and 2025 comparable). OLS on z(F15) with controls z(NQ past 15-minute
return) and z(VX price change over the same 15 minutes); the F15 coefficient, day-block bootstrap (2,000).
LEAD = Holm p < 0.10 AND |coefficient| >= 0.005 ADR20 per SD AND the same sign in each era (2016-19, 2020-22, 2023-25) AND ES same sign.

**V2 volume surge, V2_RTH and V2_GLX.** Surge at the close of bar t: VX 5-minute volume / its same-clock median over the prior 20
sessions at or above the 99th percentile of the prior 20 sessions' readings in the same part; 60-minute refractory per (trade date,
part). Trade: ride NQ in the direction of ITS OWN last 15 minutes (sign of row 284's z15), row 284's ride (+-0.25 ADR20, 120 minutes,
costs). Mean ride score: > 0 = the surge marks continuation, < 0 = it marks a turn (the 12-03 hint). Day-block bootstrap (10,000).
LEAD = Holm p < 0.10 AND |effect| >= 0.05 AND the same sign in each era AND ES same sign.
Reported with it (no p): the same ride after an NQ-only volume surge (NQ 5-minute volume in its top 1 percent, VX below its 90th
percentile) and surge minus control with a 90 percent CI: a V2 result that the control shares belongs to NQ's own burst, not to VIX.

**D who moves first (descriptive, no test).** Every 10th explore RTH session: VX front and NQ last prices in 5-second steps from the
tick files; correlation of their changes at lags -30..+30 seconds, by era.

## 4. Next-step tree (co-022)

- **V1 LEAD**: check the live feed delay; if real-time, VX flow joins the failed-push event (row 286) as a pre-registered split, then a
  SHADOW reading. **V1 not shown**: VX flow as an NQ lead has two nulls (rows 158 and 287): retire if this MDE <= 0.015 ADR20
  (co-025), else park.
- **V2 LEAD (continuation)**: a "VIX confirms" tag on row 284 / 286 events, forward. **V2 LEAD (turn)**: an exit / fade reading, its own
  prereg. **V2 not shown or shared by the control**: parked; the VIX futures react, they do not lead.
- **D**: if VIX leads at any lag in RTH, a tick-level version of V1 at that lag gets its own prereg; if NQ leads everywhere, VIX futures
  are closed as a timing input and stay a day-level input (VIX1D / VIX, row 163).
- VIX1D vs VIX at tick level: needs Sierra to record both indices first (user action); revisit after 40 sessions.

## 5. Selftests (synthetic only)

S1 the regression and its day-block bootstrap recover a planted coefficient (0.020 -> 0.0212) and give ~0 on a null. S2 a planted VX
volume surge fires exactly once. S3 no reading at t moves when later bars change. S4 the outcome is the close exactly 30 minutes later,
never across a session end. 4/4.
