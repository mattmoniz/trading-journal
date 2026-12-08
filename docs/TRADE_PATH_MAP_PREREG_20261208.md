# Row 393: the trade-path map for break and run (DESCRIBE ONLY), 2026-12-08

**Asked by the user, 2026-12-08 ~10:30-11:00 ET**, after the ON break long ran +87 points to 26821.5 and fell back to its stop (target 322 points away):
"we should probably have models that study entries targets and exits", "what about exits? early exits like the one we could have just had? volatility? relative volume on a trade? time of year? major events", "yes start the trade path map".

## What this is
A description, not a test. For every break and run trade in the saved book, how far it went for and against, how fast, and what it gave back, tagged with readings known AT ENTRY. It is the groundwork for later exit / target / entry rules (the "refinements" track); it decides nothing and changes nothing live.

## Population (frozen)
- `scratch/edge_plan/break_more_trades/trades_NQ_BASE_with.parquet`, cells `IB_BO` and `ON_BO` (4,063 trades, 2016-10-07..2025-05-16), the book row 386 used. The script must first reproduce every saved trade with `globex_break_run.trades(...)` on `V.frame('NQ', 'calib')` (entry, code, gross equal), as `expand_retest.py` does; no reproduction, no output.
- Nothing after 2025-05-16 (held back; break and run's held-back months are spent, row 358). Nothing before 2016-10 (the 2010-2016 vault is closed to break and run).

## Per-trade path (points and in ADR20 units; `adr` is in the book)
- MFE and MAE over the trade's life to its own exit; the minute of each from entry.
- Max favorable reached BEFORE the trade's exit when the exit is a stop: "ran X then stopped" (today's shape).
- MFE at fixed checkpoints: 5, 15, 30, 60, 120 minutes and at the exit.
- The share of the target distance reached (MFE / target distance).
- Bars are stamped at their start (cv-118): the walk starts at the entry bar the book uses; no bar after the exit.

## Tags known at entry (all causal)
1. Volatility: prior session's close VIX, VIX9D/VIX (from `iv_daily_history`; VIX1D/VIX only from 2022-05-13); ADR20 (book `adr`); the day's range so far before the entry bar / ADR20.
2. Relative volume: NQ volume of the 30 minutes before the entry bar / the median of the same clock window over the prior 20 sessions. Check the volume column for the mid-2025 inflation (hr-070; the book ends 2025-05-16) and report any day with a ratio outside [0.1, 10].
3. Events: CPI, payrolls, Fed day (`scripts/edge_plan/bad_days.py` `release_days()` + the FOMC file it reads).
4. Calendar: month, weekday.
5. Side (long / short), cell (ON / IB), entry minute.

## Output
`scratch/edge_plan/trade_path_map/map.parquet` (one row per trade) and `summary.json`:
- the shape counts: share of trades that reached 25 / 50 / 75 % of the target before stopping out; share that reached target; distribution of MFE in ADR20.
- each tag split into terciles (or yes / no): trade count, mean gross dollars on one MNQ after the $2 round trip, the share that ran 50 % of the target then stopped, median MFE. Described only, no p-values, no verdict. Day-blocked counts (trading days) beside trade counts.

## Ledger
Look logged by the script before it reads any outcome: `kind='EXPLORE'`, `tests=0` (describe-only), family `trade_path_map_20261208`, claim `trade_path_map_20261208`, ref 'register row 393'. Marker file `scratch/edge_plan/trade_path_map/look.txt`. Group `nq_es_10y_2016_2025`.

## Next-step tree
- The map shows a large "ran then stopped" share with one tag separating it clearly: write ONE frozen exit or target question from it, power first, ask the user before its look.
- The shapes look alike across every tag: report that plainly; the target-sizing question (target from the volatility forecast) is still worth a frozen test on its own.
- Reproduction fails: fix it before reading anything.
Failure autopsy goes in the register row.

## Amendment A (2026-12-08, from the J254 Hydrogen High critique; written BEFORE any map output was read)
The user asked Hydrogen to look for missed factors ("where other futures and indices are", "0 DTE volatility"). Added as a second build (J255) on top of J253's `map.parquet`, same look 1066, same population, describe-only:
- Other markets at the break bar: ES (calib, all trades) and RTY (from 2017-06-08) beyond their own same-day ON / IB edge in the trade's direction (yes / no); NQ minus ES session return in ADR units. ZN and 6E 30-minute and session returns. YM and the dollar index: no data.
- Break-bar quality: break bar range / ADR, where it closed in its bar, earlier touches of the same edge that day, the 30 minutes before the break (compression).
- Structure: distance to the prior RTH session's high / low / value area / POC (`computeProfile`-equivalent spread volume, hr-021) in ADR; the overnight gap; RTH VWAP stretch at the break bar.
- Volatility: VX front minus second month and its 30-minute change at the break bar; prior-day GEX (SqueezeMetrics), VXN/VIX. VIX1D/VIX (0DTE) only from 2022-05-13 (about 35 % of trades): reported on that subset only, never split on the whole book.
- Calendar: monthly options expiry, quarterly expiry, month / quarter end, NQ roll week.
- Plan fixes: every summary split by cell (ON / IB); minutes left to 16:00 recorded, checkpoint MFE only where that much time was left; R-scale milestones (0.5 / 1 / 1.5 / 2 / 3 R) and MAE-before-MFE; `rvol30` as a same-clock-minute ratio with the window not crossing 09:30.
- Waits: the 2-hour forecast (needs re-running the frozen model at break bars), gold / crude (need a roll build), options data (none).
Every intraday tag uses bars stamped at or before the break bar (`E.ns`); every daily tag the latest date strictly before the trade date.
