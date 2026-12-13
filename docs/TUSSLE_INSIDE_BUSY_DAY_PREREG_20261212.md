# Inside-the-tussle entries on busier / more volatile days: help or hurt? (prereg, row 472)

**Frozen 2026-12-12 09:05 EST**, before either day reading was computed for any trade.

## The user's words
- "So if it's a higher RV all day, any more participation does that hurt or help this setup" and then "Can you check if more volatile days are relative higher volume days help or hurt" (2026-12-12).

## Why it could matter (who is forced to trade)
- **Could help:** on a busy, fast day more traders have to act: stops get hit and hedges get adjusted. When a tussle resolves, there is fuel to carry the move to a 0.30 ADR target.
- **Could hurt:** on a fast day the box is noisier. The far-side stop sits in reach of ordinary swings, and the flow readings inside the box are less telling against a big background.
- We don't know which, so the test is two-sided.

## Readings (fixed; known at the signal minute; no outcome used)
"All day" can't be used: at entry you don't know the rest of the day. Both readings use only RTH so far.
- **VOL (how fast the day has been so far):** NQ (or ES) RTH high minus low from 09:30 through the end of the signal minute, divided by the median of the same number at the same clock minute over the prior 20 sessions.
- **PART (how busy the day has been so far):** total RTH volume from 09:30 through the end of the signal minute, all contracts summed (`scratch/stat_model/bars_1m` + `bars_1m_vault`, the stamp-checked cache from row 470), divided by the median of the same number at the same clock minute over the prior 20 sessions.
- **Reference sessions:**
  - The 20 prior sessions must all fall within the previous 45 calendar days, else the trade is left out.
  - Sealed-window days (2025-05-17..2026-06-14) are never used, as a trade or as a reference.
  - Half-day sessions without that clock minute are skipped in the reference.
- **Groups:** thirds of each reading across that market's trades (low / middle / high).

## Trades (as tested, unchanged)
- Row 467's inside entries, RTH, sealed and picker days out: stop past the far side, target 0.30 ADR20, out at 15:58.
- NQ: 313 trades (cost 1 tick + 1.0 pt). ES: 383 trades from row 469's ES boxes (cost 1 tick + 0.40 pt).
- Trades come from `tussle_10am_es.trades`, the function that reproduced the published NQ numbers exactly.

## Tests (one look)
- **P1 (VOL) and P2 (PART), on NQ:** the high third's mean net points minus the low third's.
  - Day-block bootstrap: mean block 5, 4000 reps, seed 20261212.
  - Two-sided. Holm across P1 and P2 at 0.05.
- **Replication on ES (the market it was not found on):** the same two differences in ADR20 units. A reading counts as SHOWN only if NQ passes **and** ES has the same sign.
- **Described only:**
  - Each third's mean, win rate and n, in points and ADR20.
  - VOL by PART (3 x 3 counts and means).
  - Each window (2016-22, 2023-26).
  - The 10:00-10:59 entries inside each third.
  - The NQ breakout set (row 466) split the same way.
  - The correlation of VOL and PART.

## Power (before running)
- About 100 trades per third, sd about 55 pts: the difference's SE is about 7.7 pts.
- 80% power (two-sided 0.05) at a true gap of about 22 pts (0.07 ADR).
- At 10 pts: about 25%.
- **These 313 NQ trades were already looked at** (explorer, rows 467 / 469 / 470), but never split by either reading. The ES side is the clean check.

## What each outcome means
- **SHOWN, high third better:** add "busy so far" as a condition to the row-471 paper log's described columns and propose a forward version of the inside entry restricted to busy days (own prereg).
- **SHOWN, high third worse:** the same, as a skip condition.
- **Not shown:** the setup does not care about the day's pace as measured here. Park; a null with MDE ~0.07 ADR cannot retire it (co-025).

## Amendment log
- (none)

## Result (look 1319; `scratch/tape_state/tussle_inside_busy_day/result.json`)
- NQ: 313 trades, 301 with both readings (VOL and PART correlate 0.50).
  - **VOL (faster day so far):** thirds +1.7 / +4.5 / +4.3 pts (won 39 / 44 / 45%). High minus low +2.6 (90% -4.6 to +9.8), two-sided p 0.58. **Not passed.**
  - **PART (busier day so far):** thirds +2.8 / +5.9 / +1.8. High minus low -1.0 (90% -9.2 to +7.0), p 0.84. **Not passed.**
  - In ADR: VOL +0.016, PART +0.011.
- ES (replication, ADR units): the whole set loses (row 469).
  - VOL thirds -0.007 / -0.030 / -0.051 (won 42 / 32 / 27%); high minus low -0.043 (p 0.014).
  - PART -0.013 / -0.029 / -0.045; high minus low -0.033 (p 0.051).
  - So on ES, faster or busier days are worse, and quiet days are about break-even. NQ does not agree (its VOL sign is the other way).
- 10:00-10:59 NQ entries pay in every third of both readings: VOL +24.9 / +16.5 / +34.8, PART +48.2 / +22.3 / +14.2 (n 11-22 each, too thin to split).
- NQ breakout set: VOL gap -0.1 (p 0.94), PART +1.4 (p 0.35). Nothing.
- **Verdict: VOL NOT SHOWN, PART NOT SHOWN.** On NQ the setup does not care about the day's pace. ES leans "fast / busy hurts" (found on ES; NQ disagrees), a lead only. Parked; cannot retire (MDE ~0.07 ADR).
