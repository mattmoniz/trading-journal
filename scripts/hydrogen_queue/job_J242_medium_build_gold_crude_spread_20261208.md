# J242 (Hydrogen Medium, worker build): gold and crude quoted spread from ticks, a sample. Build, run, report. No trade, no direction.

Plan: docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md (row 392; read sections 1, 2 and 6). Another worker is building `scripts/gold_crude/stage_ab.py` right now: do NOT open, edit or run that file. Claude audits everything you produce.

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`. Python: `scratch/.venv/bin/python -I -W ignore`. Every data run goes through `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore <script> <stage>`, in the FOREGROUND with a timeout, ONE run at a time.
- Memory: never load a whole .scid file. Memory-map it and work in fixed chunks, the way `scripts/stat_model/ingest_scid.py` does: IMPORT its `open_records`, `REC_DTYPE`, `detect_scale`, `EPOCH_SHIFT_US` (read the code first to see their arguments; do not copy them, do not run the script with `--help`).
- DATES: tick files only for contracts whose two-digit year is 11 to 18. Nothing dated after 2018-12-31 is read in this job.
- No database. No network. No git add / commit / stash. Do not edit any existing file. Do not start other agents or background jobs.
- This job measures the quoted spread only: no direction, no trade, no forward return.
- If something cannot be done or the data looks wrong, say so in the report; do not guess or work around it silently.

## Inputs
- Tick files: `/mnt/c/SierraChart-DTC/Data/GC<month><yy>.scid`, `CL<month><yy>.scid`. Format (notes at the top of ingest_scid.py): 40-byte records; a record with Open == 0 is ONE trade, Close = trade price, High = ask at that trade, Low = bid at that trade. Other records (FIRST / LAST sentinels, or bar-type records with a real Open) are NOT single trades: skip them and count them.
- Per-contract notes: `scratch/stat_model/bars_1m/<contract>.meta.json` (`non_tick_records`, `price_scale`). Use only contracts with `non_tick_records` == 0.
- Tick sizes: read from `scripts/quant/contract_specs.json` -> `outside_panel_specs` (GC tick 0.10, CL tick 0.01). Do not type them.

## Write
- `scripts/gold_crude/stage_spread.py` (stages `selftest`, `run`; under 200 lines). `selftest`: 3 or 4 synthetic checks (spread in ticks from known bid / ask; the drop rules; the ET hour of a known UTC microsecond stamp across a daylight-saving change) that must pass before `run`.
- `reports/gold_crude_spread_2026-12-08.json` (every number) and `reports/gold_crude_spread_2026-12-08.md` (tables, at most 250 words of prose).

## What to compute
1. Contracts: 6 per root spread over 2011-2018. GC: the most active delivery months are G, J, M, Q, Z: take J and Q of 2012, 2015, 2018 (GCJ12, GCQ12, GCJ15, GCQ15, GCJ18, GCQ18). CL: take H and U of 2012, 2015, 2018 (CLH12, CLU12, CLH15, CLU15, CLH18, CLU18). If a file is missing, empty, or has non_tick_records > 0, take the nearest active month of the same year and say which.
2. For each contract use only the 30 calendar days before the file's last record minus 20 days (the weeks when it was the front month; a contract trades thinly for a year before that). Say the exact window used per contract.
3. For single-trade records: spread = (ask - bid) / tick, rounded to the nearest whole tick. Drop records with ask <= bid, or spread > 50 ticks; report how many of each were dropped, and the share of all single-trade records.
4. Tables per root, pooled over its 6 contracts, AND per contract in the json: by ET clock hour (24 rows): records, median, 75th and 95th percentile spread in ticks, the share of records with spread <= 1 tick, the share with spread >= 3 ticks. Convert stamps to America/New_York properly (daylight saving).
5. Also the same five numbers per root for three blocks: Asia 18:00-03:00 ET, Europe 03:00-08:20, New York pit hours (GC 08:20-13:30, CL 09:00-14:30).
6. One caution to state in the report: these are spreads AT TRADE TIMES in the full-size contract; the micro contracts (MGC, MCL) did not exist in most of these years and their books are thinner. Do not estimate the micro spread.

## Report back (final message, at most 250 words)
Paths written; selftest result; the 6 most important numbers; every place the data looked wrong or you were unsure; anything you could not do and why. Do not judge whether these markets are tradable.
