# J247 (Hydrogen Medium, worker build): gold and crude stage H, weekly and monthly levels touched intraday. Build, run, report. Described only.

Plan: docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md, section 13 (stage H) is the frozen definition; section 12 is context. Do not add cuts, do not drop any. Claude audits every number. IMPORT from the audited `scripts/gold_crude/stage_d.py` (`find_touch`, `round_tick`, `summarize_series`, `flat_row`, `ROUND_STEP`), `stage_c.py` (`load_bars`, `build_grid`, `ci90`, `HALVES`, `C2_BLOCKS`, `D_REP`) and `stage_ab.py` (`sessions`, `spec`, `off`, `clock`); do not copy, do not edit existing files.

## Hard rules
- Follow COMMON.md's worktree rule as J246 did (own worktree and branch, commit ONLY your three new files there, nothing else); read all data from the MAIN tree by absolute path (`/home/mmoniz/trading-journal/scratch/...`); the look marker is `/home/mmoniz/trading-journal/scratch/gold_crude/stage_h_look.txt` (`run` asserts it exists, stores its content as `look`).
- Runs: `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_h.py <stage>` (use the main tree's guard.sh and venv by absolute path if your worktree lacks them), FOREGROUND with a timeout, one at a time, one market in memory.
- DISCOVERY only. Stitched bars only through `stage_c.load_bars` (<= 2018-12-31). Per-contract bars `scratch/stat_model/bars_1m/<contract>.parquet` (columns contract, open, high, low, close, volume, bid_volume, ask_volume, trades, records, ts_utc = bar START in UTC): read with `filters=[('ts_utc','<',pd.Timestamp('2019-01-01', tz='UTC'))]`, assert the max, and only contracts whose two-digit year is 10 to 19. Touches reported on trade dates 2011-03-01..2018-12-31. No tick files, no database, no network, no other agents, no background jobs, never `--help` on a repo script.
- 90% ranges only through `stage_c.ci90` on per-trade-date series in date order. If something cannot be done as written or looks wrong, say so; do not guess.

## Levels (for a usable trade date d whose front contract is K, from the stitched `contract` column)
From K's OWN per-contract bars (trade date of a bar = the date of its ET time plus 6 hours; minute offset from 18:00 ET as `stage_ab.clock`; drop minutes 17:00-18:00):
- Prior calendar week W-1 (ISO week before d's week; trade dates Monday-Friday): need at least 3 trade dates with 300+ bars of K, else no weekly levels for d (count). H, L = high and low over those dates; C = the close of the last bar starting before the settlement time (GC 13:30, CL 14:30 ET) on the LAST trade date of that week with 300+ bars. `WP` = (H+L+C)/3, `WR1` = 2P-L, `WS1` = 2P-H, `WR2` = P+(H-L), `WS2` = P-(H-L), `PWH` = H, `PWL` = L; rounded to the tick.
- Prior calendar month (by trade date): need at least 12 trade dates with 300+ bars of K; the same seven: `MP`, `MR1`, `MS1`, `MR2`, `MS2`, `PMH`, `PML`.
A week (month) in which the front contract changes: levels are recomputed for the dates on the new contract from the new contract's own bars; "first touch in the week" is then tracked per (week, contract).

## Touches and outcomes
- First touch of a level in its week (month): scan the usable trade dates of that week (month) in order, pit hours only (`C2_BLOCKS` pit), `stage_d.find_touch` rule (the bar's low-to-high contains the level, previous carried price exists and differs, approach side s); the FIRST such bar in the week (month) is the event; flag `touched_outside_pit_before` if any earlier bar of the week (month), any hour, already contained the level. Re-touches (first touch of the same level on each LATER usable date of the week / month) are collected separately as context.
- `rej_h = -s * (P[k+h] - P[k])` for h = 30, 60; `rej_close = -s * (P[pit1-1] - P[k])`; drop the event for a horizon that passes pit1-1 (30 / 60) and count; `rej_next = -s * (P_next[pit1-1] - P[k])` with the NEXT usable trade date's pit close, only when that date has the same contract (context row).
- Pseudo-levels: for each (week or month, level) 10 copies shifted by `sign * u * adr20`, u uniform in [0.25, 0.9], adr20 of the first usable date of the week (month); `np.random.default_rng(int(first date YYYYMMDD) * 1000 + 10 * level_index + j)`; dropped if within `0.1 * adr20` of any real weekly or monthly level in force, or within 3 ticks of a round number. Same first-touch rule. Excess = real minus the mean of pseudo touches of the same family (weekly / monthly) in the same (ET clock hour, approach side) cell; a cell under 30 pseudo touches: drop the real touch, count it.

## Tables per market (rows: events, trade dates, mean dollars gross on one micro, share > 0, 90% range, the two halves' means; beside each excess row the raw real and raw pseudo means)
- H1 weekly: excess at 30, 60, close for: all seven pooled; pivots (WP, WR1, WS1, WR2, WS2) pooled; PWH; PWL; each of the five pivots; pooled by approach side; pooled with `touched_outside_pit_before` False.
- H2 monthly: the same rows for the monthly seven (pooled rows first; single-level rows only where events >= 40).
- H3 context: `rej_next` excess for weekly pooled and monthly pooled; re-touches: excess at 60 and close, weekly pooled.
- Counts: weeks / months with levels and without (why), first touches per level, pseudo kept / dropped, thin-cell drops.

## Write
- `scripts/gold_crude/stage_h.py` (`selftest`, `run`; under 340 lines). `selftest`: the seven weekly levels from a hand-made week; the week's close taken before the settlement time of its last full date; a touch on Tuesday blocks a "first touch" on Thursday of the same week (Thursday goes to re-touches); `rej_close` sign; no bar after the horizon changes an outcome; levels for a date come only from bars dated before that date's week (month).
- `reports/gold_crude_stage_h_2026-12-08.json` (every number, `look`) and `.md` (tables; at most 250 words of prose; no word on tradability).

## Report back (at most 250 words)
Paths; selftest; counts; the 8 rows with the largest |mean| / half-width with dollars and both halves; anything wrong, unsure or not done. About 45 rows: about 4 will exclude zero by chance; call nothing a finding.
