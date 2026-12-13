# Inside-the-tussle entries on days with a bigger vs smaller expected move (prereg, row 473)

**Frozen 2026-12-12 09:08 EST**, before either reading was joined to any trade.

## The user's words
- "How about those days where we have bigger moves expected versus smaller moves relative to NQ? 400 points is a relative day, but anything more than that six, 800,000 points are higher" (2026-12-12).
- Earlier (2026-12-10): turn signals pay on wide-range days (600-700 pts) and not on slow days.

## Why it could matter (who is forced to trade)
- On a day the market prices as big (high implied vol, wide recent ranges), dealers and hedgers have to trade more, and the 0.30 ADR target has more room. A tussle there may resolve into a real move.
- On a small day the target may simply not be reached.
- The direction is not known, so the test is two-sided.

## Readings (fixed; known before the session opens; no outcome used)
- **IV (what the options market expects):** the prior session's VXN close (VIX for ES), from `scratch/iv/iv_daily_{VXN,VIX}.csv`, divided by its median over the prior 250 sessions. 1.5 means "a 50% bigger move expected than usual this past year".
- **ADR (what recent days delivered):** the trade's ADR20 (mean of the prior 20 full-session ranges, the number the target is sized from), divided by the median ADR20 over the prior 250 sessions.
- **Reference rules:**
  - Sealed-window days (2025-05-17..2026-06-14) are never used.
  - At least 150 reference sessions are needed, all within 400 calendar days; otherwise the trade is left out.
- Relative to the past year because absolute points drift with price (NQ ~5,000 in 2016, ~26,000 now). For the user's own terms, the 2023-26 trades are also described by ADR20 in points.
- **Groups:** thirds of each reading across that market's trades.

## Trades (as tested, unchanged)
- Row 467 inside entries: NQ 313 (1 tick + 1.0 pt), ES 383 (1 tick + 0.40 pt).
- Same function as rows 469 / 472 (`tussle_10am_es.trades`).

## Tests (one look)
- **P1 (IV), P2 (ADR) on NQ:** high third minus low third, mean net pts.
  - Day-block bootstrap: block 5, 4000 reps, seed 20261212.
  - Two-sided, Holm 0.05.
- **ES replication:** same sign required (ADR units). SHOWN = NQ passes and ES agrees.
- **Described:**
  - Thirds' mean / win rate / n.
  - Each window.
  - 10:00-10:59 entries per third.
  - IV by ADR (3 x 3).
  - The 2023-26 NQ trades by ADR20 in points.
  - The breakout set (row 466).
  - Correlation of IV and ADR.
  - How often each third reached the 0.30 ADR target.

## Power
- About 100 trades a third, SE about 7.7 pts: 80% power at a gap of about 22 pts; about 25% at 10 pts.
- The NQ trades were already used in rows 467-472, but never split by these readings. ES is the clean check.

## What each outcome means
- **SHOWN (big days better):** the inside entry gets a big-day condition. Propose a forward version (own prereg) and add the reading to the row-471 log's described columns.
- **SHOWN (big days worse):** the same, as a skip.
- **Not shown:** the expected size of the day does not decide this setup. Park (MDE ~0.07 ADR; cannot retire, co-025).

## Amendment log
- (none)

## Result (look 1320; `scratch/tape_state/tussle_inside_expected_move/result.json`)
- **NQ IV (prior VXN vs its past year):** 310 trades.
  - Thirds +0.6 / +4.5 / +4.3 pts a trade (won 43 / 42 / 42%; reached the target 15 / 17 / 18%).
  - High minus low +3.6 (90% -4.8 to +12.8), two-sided p 0.48. **Not passed.**
- **NQ ADR (ADR20 vs its past year):** 217 trades.
  - Thirds +2.0 / +3.6 / +6.0; gap +3.9 (90% -6.2 to +14.0), p 0.55. **Not passed.**
  - **Design flaw found after the run:** this reading compares ranges IN POINTS with the past year. NQ's price rose most years, so most days look 'bigger than usual' (cuts 1.00 / 1.39). It also leaves out 2016-17 and the second half of 2026 (reference rules).
  - The IV reading (a percent) has neither problem and agrees. A percent-of-price ADR version would be a new look; not run.
- **ES:** IV gap +0.022 ADR (p 0.30); ADR gap -0.009 (p 0.63). Nothing.
- **NQ 2023-26 by ADR20 in points** (the user's terms; ADR20 here is the full-session range):
  - Under 253: +11.6 (n 27).
  - 254-304: -4.9 (n 27).
  - 306-869: +17.6 (n 25).
  - No order.
- **10:00-10:59 entries (described, thin):**
  - NQ IV thirds -1.8 (n 12) / +15.8 (26) / **+60.9 (14)**.
  - NQ ADR thirds +5.7 / +20.7 / +49.7.
  - ES IV thirds -0.045 / -0.015 / +0.044 ADR (same order on both markets).
  - A lead only: a slice of a slice of trades already used.
- **Breakout set:** nothing (gaps -0.2, p 0.90 / 0.91).
- **Verdict: IV NOT SHOWN, ADR NOT SHOWN.** The expected size of the day does not decide the inside entry overall. Parked (MDE ~0.07 ADR).
- **Lead to watch:** the 10:00 entries on high-IV days. It can be added to row 471's paper log as a described column by amendment (user's call).
