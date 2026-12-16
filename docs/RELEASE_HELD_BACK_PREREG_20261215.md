# The one held-back read: pre-CPI NQ long + retail day-before long (register row 598)

Written 2026-12-15 evening, BEFORE the read. The user's go: "Yes, spend the held-back look" (2026-12-15). Family `release_held_back_20261215`, ONE sealed look via `spendSealedLook()` (scripts/msm/log_look.mjs kind SEALED). Script `scripts/edge_plan/release_held_back.py` (explore-check reproduced row 595 to the cent on both code paths: +27.91 n 41; +133.96 / +58.94 / +26.07 n 45).

## Cells (frozen, from rows 594 / 595)
1. CPI / NQ / PRE_2H LONG: buy 06:30 ET open, sell at the 08:25 price, one MNQ, cost $4 (the row 595 PASS).
2-4. RETAIL / NQ, ES, RTY / DAY_BEFORE LONG: buy 09:30 open the session before retail sales, sell at the 15:55 price; one MNQ / MES / M2K, house costs.

## Window
2025-05-17 .. 2026-12-14 (the held-back months; 2026-12-15 onward belongs to the forward paper logs). Dates: CPI from `event_calendar`, retail from the St. Louis Fed archive (`build_calendar()` with its cut moved to 2026-12-14 only inside the sealed read). Bars: `scratch/stat_model/stitched_1m_<root>.parquet` (RTY ends 2026-12-02; no retail date is lost by it).

## Verdict per cell (frozen)
- CONFIRMED: $ a trade > 0 AND t against zero >= 1.645 (one-sided 5%).
- LEAN: $ a trade > 0, t below 1.645.
- NOT CONFIRMED: $ a trade <= 0.
Beside it (not a gate): ordinary same-weekday days in the same window and the t against them, win share.

## Power, stated before the read
At the CHECK means, about 18 events give an expected t of 1.79 (CPI), 1.58 (retail NQ), 1.11 (ES), 0.90 (RTY): odds of CONFIRMED about 55% / 45% / 25% / 20% if the edge is fully real, less if it shrank (it usually does). So LEAN is the likely good outcome for ES / RTY and is NOT a failure; NOT CONFIRMED (money lost over the held-back months) is the real warning.

## What follows
CONFIRMED or LEAN on cell 1 -> the pre-CPI trial seat goes ahead (first 2027-01-13). Same for the retail day-before seat (first 2027-01-14). NOT CONFIRMED -> paper only, no seat. Either way both stay on the forward paper logs and the row 597 matrix fills the gap.
