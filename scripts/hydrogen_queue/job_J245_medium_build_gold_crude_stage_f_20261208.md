# J245 (Hydrogen Medium, worker build): gold and crude stage F, announcement windows. Build, run, report. Described only.

Plan: docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md, section 11 (stage F) is the frozen definition; sections 9 and 12 are context. Do not add cuts, do not drop any. Claude audits every number. IMPORT from your audited `scripts/gold_crude/stage_c.py` (`load_bars`, `build_grid`, `win_move`, `ci90`, `HALVES`, `C2_BLOCKS`, `D_REP`) and `stage_ab` (`sessions`, `spec`, `off`, `clock`); do not copy, do not edit existing files.

## Hard rules (same as J243 / J244)
- Shell commands start with `cd /home/mmoniz/trading-journal &&`. Runs: `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_f.py <stage>`, FOREGROUND with a timeout, one at a time, one market in memory.
- DISCOVERY only: bars only through `stage_c.load_bars` (<= 2018-12-31); reported events on trade dates 2011-03-01..2018-12-31. No tick files. From the Fed calendar file use only rows dated <= 2018-12-31.
- `run` starts with `assert os.path.exists('scratch/gold_crude/stage_f_look.txt')`; store its content as `look`. No database, no network, no git add / commit / stash, no other agents, no background jobs, never `--help` on a repo script.
- 90% ranges only through `stage_c.ci90` on a per-trade-date series in date order.
- If something cannot be done as written, or the data looks wrong, say so; do not guess.

## Events (minute T on the stage C grid; usable trade dates)
- `CL_Wed_1030`: every Wednesday, T = 10:30 ET.
- `GC_0830`, `GC_1000`, `CL_0830`: every usable date at that clock, split into RELEASE days and OTHER days. RELEASE = the range of minute T itself (high - low of the bar that starts at T; 0 if no bar) is >= the 2/3 quantile of the same minute's range over the previous 60 usable trade dates (at least 40, strictly earlier dates). Known at the close of minute T.
- `GC_Fed`: scheduled Fed decision days from `scripts/quant/data/fomc_scheduled_2010_2025.csv` (read its header; use the file's own release time for each date, converted to ET if it is not already; say which column you used). About 64 events: report, with the count.

## F1, break of the pre-announcement range
R_hi = max high, R_lo = min low over minutes T-30..T-1 (need at least 10 bars there, else drop and count), mid = (R_hi + R_lo) / 2. For each wait w in (0, 2, 5): scan minutes m = T+w .. T+45 in order; the first m that HAS a bar and whose close `P[m]` is > R_hi (side +1) or < R_lo (side -1) is the entry, at `P[m]`. No such m: no trade (count). Exit: the first minute n in m+1 .. T+60 whose close is back past mid (side +1: `P[n] < mid`; side -1: `P[n] > mid`), at `P[n]`; else at `P[T+60]`. Drop events with T+60 > 1379. Dollars = side * (exit - entry) * dollars a point on one micro (MGC 10, MCL 100).
Per event group and w: events, trades, share of events with a trade, mean dollars gross, net at each cost level (MGC 3.60 / 6 / 9, MCL 3.00 / 6 / 9) AND at 12 (a release-cost level), share of trades > 0, median minutes held, share stopped at mid, 90% range of the gross mean by trade date, and the two halves' gross means. Groups: `CL_Wed_1030`; RELEASE and OTHER for each of `GC_0830`, `GC_1000`, `CL_0830`; `GC_Fed`.

## F2, volatility as a filter
ACTIVE date = the mean full-date range (high - low over minutes 0..1379) of the previous 5 usable trade dates is above the median of the previous 60 usable trade dates' full-date range (at least 40; strictly earlier dates). QUIET = the rest.
(a) F1 at w = 2, every group, split ACTIVE / QUIET (same columns). (b) Stage C's pit-hours 30-minute carry (`x = sign(move of bin i) * move of bin i+1`, both bins inside the pit block, bins aligned to 18:00 as in stage C), split ACTIVE / QUIET: pairs, mean dollars gross, 90% range, halves.

## Write
- `scripts/gold_crude/stage_f.py` (`selftest`, `run`; under 300 lines). `selftest`: the range and entry on a hand-made series for w = 0 and w = 5 (a break in minute T+1 is taken at w = 0 and missed at w = 5 unless a later minute also closes beyond); the mid exit; no bar after the exit minute changes a trade; the RELEASE flag and the ACTIVE flag use earlier dates only.
- `reports/gold_crude_stage_f_2026-12-08.json` (every number, `look`) and `.md` (tables; at most 250 words of prose; no word on tradability).

## Report back (at most 250 words)
Paths; selftest; counts per group; the 8 rows with the largest |gross mean| / half-width, as plain numbers; anything wrong, unsure or not done. About 40 cuts: about 4 will exclude zero by chance; call nothing a finding.
