# J243 (Hydrogen Medium, worker build): gold and crude stage C, the 30-minute rhythm. Build, run, report. Described only.

Plan: docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md. Read sections 6, 7 and 8 first: section 8 is the frozen definition of this job; do not add cuts to it and do not drop any. Claude audits every number.

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`. Python: `scratch/.venv/bin/python -I -W ignore`. Every data run: `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_c.py <stage>`, FOREGROUND with a timeout, ONE run at a time, one market in memory at a time.
- DATES: DISCOVERY only. Every `pd.read_parquet` carries `filters=[('trade_date','>=',pd.Timestamp('2010-12-01')),('trade_date','<=',pd.Timestamp('2018-12-31'))]` (the months before 2011-03-01 are read ONLY to seed the trailing 20-session range and the trailing 60-session ranks); every reported number uses trade dates 2011-03-01..2018-12-31. Print the min and max trade date after each load and assert max <= 2018-12-31. Nothing later is read, by any route.
- The look is already logged by Claude: the `run` stage must start with `assert os.path.exists('scratch/gold_crude/stage_c_look.txt')` and put that file's content in the json as `look`. Do not write to the database. No network. No git add / commit / stash. Do not edit any existing file. No other agents, no background jobs. Never run a repo script with `--help`.
- Statistics: import `scripts/quant/validate.py` (`block_ci(x, level=0.90)` on a PER-TRADE-DATE series, in date order). Do not write your own bootstrap.
- Reuse, do not copy: import from `scripts/gold_crude/stage_ab.py` whatever it already has for the usable-session list, the ET clock, the session blocks, the trailing 20-session average daily range and the cost levels (read that file first; if a needed piece is not importable as a function, say so and write the smallest new function).
- Do NOT call `stage_ab.load()` (it reads bars through 2025-05-16): write your own two-line loader with the date filters above. `stage_ab.sessions()`, `spec()`, `clock()`, `off()`, `block_ids()` are fine to import; if `sessions()` needs a bar frame, pass it only the frame you loaded.
- If something cannot be done as written or the data looks wrong, say so in the report. Do not guess, do not work around it silently.

## Inputs
`scratch/stat_model/stitched_1m_GC.parquet`, `stitched_1m_CL.parquet` (index `ts_utc` = bar START in UTC; columns contract, open, high, low, close, volume, bid_volume, ask_volume, trades, trade_date, roll; a trade date runs 18:00 ET to 17:00 ET and is named for the day it ends). Specs and fees: `scripts/quant/contract_specs.json` (as stage_ab.py reads them). One micro: MGC 10 dollars a point, MCL 100 dollars a point. Cost levels a round trip: MGC 3.60 / 6 / 9, MCL 3.00 / 6 / 9.

## The price grid (the rule that prevents lookahead)
Per usable trade date: 1,380 clock minutes, 18:00 ET (minute 0) to 16:59 ET. `P[k]` = the close of the last bar that STARTED at or before minute k (carried forward inside the trade date; before the first bar of the date: no price, the window is dropped). A window covering minutes a..b-1 has move `P[b-1] - P[a-1]` (for a = 0 use the first bar's open) and range = max high - min low of its bars (no bar: range 0, counted). A decision taken "at the end of a window" uses `P[b-1]` and trades at `P[b-1]`: never a later bar.
Units: every move is reported (i) as a share of the trailing 20-session average daily range (mean full-date high minus low of the 20 usable trade dates before, same contract series), (ii) in dollars on one micro.

## C1, by half-hour (46 slots, 18:00..16:30 ET), per market
Median range (ADR share), share of the date's volume, at-ask minus at-bid volume over their sum (GC only trade dates from 2012-01-01, CL from 2013-01-01), mean signed move (ADR share) with its 90% range from `block_ci` on the per-date values.

## C2, carry or reverse, per market
Bins of 5, 15, 30, 60, 240 minutes aligned to 18:00 ET (a 240-minute bin that would pass 17:00 is dropped). For each pair of consecutive bins in the same trade date: `x = sign(move of bin i) * move of bin i+1`; pairs with a zero move in bin i are skipped (count them). Scopes: all pairs; and pairs where BOTH bins lie fully inside one block: Asia 18:00-03:00, Europe 03:00-08:20, pit (GC 08:20-13:30, CL 09:00-14:30), after settlement (GC 13:30-17:00, CL 14:30-17:00). For 240 minutes only the "all" scope.
Per cell report: pairs, trade dates, mean x in dollars a trade (gross), and net of each cost level (x in dollars minus the cost, every pair pays one round trip), share of pairs with x > 0, and the 90% range of the gross mean from `block_ci` on the per-date mean of x; the same for the two halves 2011-03..2014-12 and 2015-01..2018-12.
Second table, same cells: only pairs where |move of bin i| is in the top third of the SAME clock slot's |move| over the 60 usable trade dates before (at least 40 present; strictly prior dates only).

## C3, the clocks, per market
Event minute T (ET unless said): GC 08:30, 09:30, 10:00, 13:30, 14:00, and the London fixes at 10:30 and 15:00 LONDON time (convert each trade date with zoneinfo 'Europe/London' -> 'America/New_York'; the two countries change clocks on different weekends). CL 09:00, 09:30, 10:00, 14:30; Wednesday 10:30 (only Wednesdays; tag a week as a HOLIDAY WEEK when the Monday, Tuesday or Wednesday calendar date of that week has no usable trade date, report the two groups separately) and Thursday 11:00 in those tagged weeks; Tuesday 16:30.
For each clock: (a) median range of minutes T..T+4 and T..T+29 as ADR share, beside the median 30-minute range of all 30-minute bins of that market; (b) `sign(P[T+4] - P[T-1]) * (P[T+29] - P[T+4])` and the same to T+59; (c) `sign(P[T-1] - P[T-31]) * (P[T+29] - P[T-1])`. For (b) and (c): events, mean dollars gross and net of each cost level, share > 0, 90% range by `block_ci` on the per-date values, and the two halves.

## Write
- `scripts/gold_crude/stage_c.py`: stages `selftest`, `run`. Under 320 lines. `selftest` (must pass before `run`): the grid carry-forward and the a = 0 case; a bin pair's x on a hand-made series; no bar after a window's end changes that window's numbers (change later bars, same answer); the London 15:00 fix lands at 10:00 ET on 2017-06-15 and 11:00 ET on 2017-03-20; the top-third rank uses prior dates only.
- `reports/gold_crude_stage_c_2026-12-08.json` (every number, plus `look`) and `reports/gold_crude_stage_c_2026-12-08.md` (the tables; at most 300 words of prose; no word on whether anything is tradable).

## Report back (final message, at most 300 words)
Paths; selftest result; the counts (trade dates used per market, pairs per bin size, events per clock); the 8 cells with the largest |gross mean| / half-width of the 90% range, as plain numbers; every place the data looked wrong or you were unsure; anything you could not do. With about 150 cuts, about 15 will have a 90% range that excludes zero by chance: do not call any cell a finding.
