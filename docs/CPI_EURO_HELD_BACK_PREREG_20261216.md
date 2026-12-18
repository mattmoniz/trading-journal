# CPI morning euro long, one full 6E: the ONE read of the held-back year (2025-05-17..2026-06-14) — FROZEN 2026-12-16 13:50 ET, before any outcome there is read

Family `cpi_euro_overnight_20261216` (one cell of row 601, family release_overnight_20261215; register row 615). Script `scripts/edge_plan/cpi_euro_sealed.py`.
The user (2026-12-16 ~13:49): "You have my permission" (to: read the held-back year for the CPI euro trade, and build a Sim1 seat for one full 6E).

## The trade (row 601's frozen cell, unchanged; row 601's own window code, scripts/edge_plan/release_windows.py window_values, hr-022)
LONG one full 6E at the open of the CPI day's own session (the 18:00 ET bar the calendar evening before; Sunday 18:00 for a Monday), out at the price 5 minutes
before the 08:30 release (close of the newest bar complete by 08:25). Dollars = points x 125,000 minus $17.30 (2 ticks of 0.00005 = $12.50 + $4.80 fee, Lucid $2.40 a side).
On 2022-01..2025-05-16 (row 601 CHECK, look 1607; re-read as described in look 1652): 41 trades, +$153.3 a trade net, median +$145, 71% winners, every year positive.

## The held-back dates (from event_calendar, before reading any price): 12 CPI mornings
2025-06-11, 07-15, 08-12, 09-11, 10-24 (the shutdown-delayed September report; October 2025 CPI never released), 12-18, 2026-01-13, 02-13, 03-11, 04-10, 05-12, 06-10.
A date whose 18:00 bar or 08:25 price is missing is dropped and named (not replaced).

## Verdict words (fixed now)
- HELD: mean net per trade > 0.   FAILED: mean net <= 0.   Printed beside: each trade, winners, median, worst, t, both halves (first 6 / last 6 dates).
- Power, said first: per-trade spread about $330 -> standard error about $95 on 12 trades. If the trade is as good as 2022-25 ($150), HELD about 94 in 100;
  if it is worth nothing, HELD still about 50 in 100. This read can catch a trade that has turned clearly bad; it cannot prove a good one on its own.
- What follows: HELD -> the Sim1 seat goes ON as built (user's word given), judged forward by its paper log (row 601 cells) at its prereg'd read.
  FAILED -> the seat is built but switched OFF, the user is told plainly, and the forward paper log decides (no second look at this window for this cell).
## Rehearsal first (cv-111), its own command: the same script on 2022-01-01..2025-05-16 must reproduce 41 trades and +$153.3 a trade.

## Result (SEALED look 1653, 2026-12-16 ~13:52 ET): FAILED
Rehearsal (2022-01..2025-05-16, row 601 code): 41 trades, +$153.28, matches look 1652's separate rebuild. Held-back year: 12 of 12 dates present (one contract per session,
1,309-1,371 bars, prices checked): mean -$133.96 a trade on one full 6E, median -$136.05, winners 3 of 12, t -2.53, halves -$97.51 / -$170.42, worst -$567.30 (2026-05-12), best +$107.71.
Trades: 06-11 +83, 07-15 +20, 08-12 -186, 09-11 -286, 10-24 -99, 12-18 -117, 01-13 -224, 02-13 -155, 03-11 -180, 04-10 +108, 05-12 -567, 06-10 -5.
Autopsy: the euro rose into CPI through the 2022-24 inflation scare (dollar sold ahead of the number); from mid-2025 the same hours fell. An era trade, not a standing one.
DEVIATION (hr-035): the prereg said 'FAILED -> seat built but OFF'. Not built: a seat for a trade with t -2.5 on its newest year only adds order-path risk;
it is built only if the forward paper log turns positive and the user asks. The paper log (row 601 cells) keeps running; first forward CPI 2027-01-13.
