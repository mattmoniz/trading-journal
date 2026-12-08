# Worker brief: gold and crude, stages A (data check) and B (range against cost). Build and run. No result is read.

Plan: docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md (read it first). You build ONE script, run it, and write ONE report. Claude audits everything you produce.

## Hard rules
- Python: `scratch/.venv/bin/python -I -W ignore`. Every run goes through `scripts/msm/guard.sh 2000 ...` (a free-memory floor). One root at a time in memory; read only the columns you need; never load a whole .scid into memory (memory-map and chunk, as scripts/stat_model/ingest_scid.py does: import its `open_records`, `REC_DTYPE`, `detect_scale`, `EPOCH_SHIFT_US`; do not copy them).
- DATES: read NOTHING dated after 2025-05-16. Apply `filters=[('trade_date','<=',pd.Timestamp('2025-05-16'))]` in every `pd.read_parquet`, and print the min and max trade date right after each load. For tick files use only contracts whose two-digit year is 11 to 18.
- No database. No network. No git commit, no git stash, no git add. Do not edit any existing file. Do not start agents. Never run a repo script with `--help` (many run for real): read the code.
- No direction, no trade, no forward return anywhere: this job measures data quality and the SIZE of moves only.
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`.

## Inputs (already built)
- `scratch/stat_model/stitched_1m_GC.parquet`, `stitched_1m_CL.parquet`, `stitched_1m_NQ.parquet`: front-month one-minute bars, index `ts_utc` (bar START, UTC), columns contract, open, high, low, close, volume, bid_volume, ask_volume, trades, trade_date (a trade date runs 18:00 ET to 17:00 ET and is named for the day it ends), roll (first session of a new contract). Raw prices, no back-adjustment.
- `scratch/stat_model/roll_GC.parquet`, `roll_CL.parquet` (+ `.summary.json`): trade_date -> contract, thin_front, front_has_bars, roll.
- Tick files: `/mnt/c/SierraChart-DTC/Data/GC<month><yy>.scid`, `CL<month><yy>.scid` (format notes at the top of ingest_scid.py: a record with Open == 0 is one trade, Close = trade price, High = ask, Low = bid).

## Write
- `scripts/gold_crude/stage_ab.py` (stages `a`, `b`, `spread`; under 300 lines; a `selftest` stage with 3-5 synthetic checks of your binning and range code that must pass before the real stages run).
- `reports/gold_crude_stage_ab_2026-12-08.json` (every number) and `reports/gold_crude_stage_ab_2026-12-08.md` (tables, at most 500 words of prose).

## Stage A, per root (GC, CL), sessions through 2025-05-16
1. First and last trade date, sessions, rolls per calendar year, thin_front sessions, sessions without front bars (from the roll files).
2. Bars per session: median by year; list sessions with fewer than half the year's median (count per year, and the 15 worst).
3. Gaps: minutes missing between consecutive bars inside a trade date, longer than 30 minutes (count per year; the 15 longest with timestamps in ET).
4. Bad prices: bars with high < low, open or close outside [low, high], price <= 0 (list all; crude 2020-04-20 is expected), and one-minute close-to-close moves larger than 25 times the trailing 1,000-bar median absolute move (count per year, the 20 largest with timestamps, and whether the next bar reverses it by more than half = a bad print).
5. At-bid / at-ask completeness: per year, share of volume where bid_volume + ask_volume equals volume, and the share of bars where both are zero while volume > 0.
6. Volume by half-hour of the ET clock (share of the day's volume, 48 slots), for 2011-2014, 2015-2018, 2019-2022, 2023-2025.
8. Empty minutes: share of clock minutes with no bar, by session block and year (the blocks of stage B).
9. Which close: per year, the median and 90th percentile of |close at 16:59 ET minus the last trade in the settlement minute (GC 13:30 ET, CL 14:30 ET)| in ticks.
10. Roll sessions: for each, the new contract's own last price on the day before (from `scratch/stat_model/bars_1m/<contract>.parquet`) minus the old contract's (the jump the stitched series hides); median and largest by year.
11. Per contract (from `scratch/stat_model/bars_1m/<contract>.meta.json`): `non_tick_records`, and (bid_volume + ask_volume) / volume; list contracts where either is off (these are excluded from later order-flow work).
7. Usable sessions: not thin_front, front_has_bars, not a roll session, at least half the year's median bars. Count per year. Stage B uses only these.

## Stage B, per root (GC, CL, and NQ beside them from 2016-09 on), usable sessions
Clock-aligned bins inside one trade date (a bin never spans two trade dates): 5, 15, 30, 60, 240 minutes; sessions Asia 18:00-03:00 ET, Europe 03:00-08:20, New York pit (GC 08:20-13:30, CL 09:00-14:30 with 08:20-09:00 as its own block, NQ 09:30-16:00), after settlement (GC 13:30-17:00, CL 14:30-17:00, NQ 16:00-17:00); the whole trade date; the week (Monday-Friday trade dates of one ISO week, high minus low across them, only weeks without a roll).
For each: range (high - low) 25th / 50th / 75th percentile and the median absolute open-to-close move, in points and in dollars on ONE MICRO (MGC 10 dollars a point, MCL 100 dollars a point, MNQ 2 dollars a point), for the periods 2011-2014, 2015-2018, 2019-2022, 2023-2025-05, and for New York pit hours only vs all hours at 5 / 15 / 30 / 60 minutes.
Also the median 30-minute range by half-hour slot of the ET clock (48 slots), 2015-2018 and 2023-2025.
Contract sizes and fees: read them from `scripts/quant/contract_specs.json` (`outside_panel_specs` GC / CL -> micro, `roots` NQ -> micro, `prop_lucid` fees per side), do not type them: MGC 10 oz, tick 0.10 = 1 dollar (10 dollars a point), 0.80 a side; MCL 100 barrels, tick 0.01 = 1 dollar (100 dollars a point), 0.50 a side; MNQ 2 dollars a point, 0.50 a side. Cost line (the spread and slippage part is an ASSUMPTION, say so in the report): round trip = 2 ticks (one of spread, one of slippage) + the fee both sides: MGC 3.60, MCL 3.00, MNQ 2.00. Report median range / cost and median absolute move / cost for every timeframe and period, at THREE cost levels for the two micros: the cost line above, then 6 and 9 dollars a round trip (thinner micro books; MNQ at its cost line and at 3).
Every range is ALSO reported as a share of the trailing 20-session average daily range (mean of the 20 trade dates before, full-session high minus low), because prices differ several-fold across these years. Use medians and point moves only, never percentage returns; show crude both with and without 2020-03-01..2020-05-31.

## Stage spread (ticks, a sample only)
For 6 contracts per root spread over 2011-2018 (pick the March and September contract of 2012, 2015, 2018 for GC use J / Q if H / U do not exist or are tiny; say which), memory-mapped in chunks: for single-trade records, ask minus bid in ticks. Report by ET hour (24 rows): median, 75th and 95th percentile spread in ticks, and the share of records with spread <= 1 tick; drop records with ask <= bid or spread > 50 ticks and report how many were dropped.

## Report back (your final message, at most 350 words)
The paths you wrote; the selftest result; the 8 most important numbers; every place the data looked wrong or you were unsure; anything in this brief you could not do and why. Do not interpret whether these markets are tradable: that is Claude's job.

## Known before you start (Claude, 2026-12-08 09:10)
- The GC / CL stitched files were built with `roll.py --skip-thin-prior` after a first build chose the wrong front month for most of 2012 (stray weekend prints). Per-year medians now look sane (GC about 1,370 bars and 110-250 thousand contracts a session; CL 12 rolls a year). Re-check this independently in stage A item 2 and say if any year still looks wrong.
- 132 of the 320 contract files hold some bar-type records (`non_tick_records` > 0 in the meta files), and 2009-2010 are bar records only: item 11 must show which years have a trustworthy at-bid / at-ask split.
- The NQ file at `scratch/stat_model/stitched_1m_NQ.parquet` starts 2016-09-09; use it only from there.
