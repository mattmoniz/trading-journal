# J248 (Hydrogen Medium, worker build): gold and crude stage I (parts I0, I1, I2), the rotation into a level and its cumulative delta. Minute bars only. Build, run, report. Described only.

Plan: /home/mmoniz/trading-journal/docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md, section 13 (stage I) is the frozen definition; section 14 explains why the headline here is RAW dollars of REAL touches (the pseudo-level baseline of stage G was unfair: trend days throw up many pseudo touches). I3 (ticks) is NOT in this job. Do not add cuts, do not drop any. Claude audits every number. IMPORT from the audited `scripts/gold_crude/stage_g.py` (`compute_levels`, `find_break`, `LEVELS`, `KIND_GROUP`), `stage_d.py` (`find_touch`, `assign_thirds`, `summarize_series`, `summarize_diff`, `flat_row`, `FLOW_START`), `stage_c.py`, `stage_ab.py` exactly as stage G does; do not copy, do not edit existing files.

## Hard rules
- COMMON.md's worktree rule as in J246 / J247 (own worktree and branch, commit ONLY your three new files); read data from the MAIN tree by absolute path; look marker `/home/mmoniz/trading-journal/scratch/gold_crude/stage_i_look.txt` (`run` asserts it exists and stores its content as `look`).
- Runs through the main tree's `scripts/msm/guard.sh 2000` and venv, FOREGROUND with a timeout, one at a time, one market in memory. DISCOVERY only: bars only through `stage_c.load_bars` (<= 2018-12-31), events on trade dates 2011-03-01..2018-12-31; flow readings only on GC dates from 2012-01-01 and CL from 2013-01-01 (`FLOW_START`). No tick files, no database, no network, no other agents, no background jobs, never `--help` on a repo script.
- 90% ranges only through `stage_c.ci90` on per-trade-date series. If something cannot be done as written or looks wrong, say so; do not guess.

## Events for I0 and I1: stage G's REAL touches, rebuilt the same way (seven levels, same scan windows, same touch rule; no pseudo-levels in this job)
For a touch at minute k with approach side s (s = +1 from below):
- Rotation: window = minutes max(0, k-240) .. k of the same trade date. For s = +1 the extreme is the bar with the LOWEST low in the window; for s = -1 the HIGHEST high (ties: the latest). The rotation = the bars after the extreme bar through minute k. Need at least 5 minutes between the extreme and k, else no rotation reading (count).
- `rot_size` = s * (P[k] - extreme price) in points; also in dollars on one micro and as a share of adr20; `rot_len` = minutes from the extreme to k.
- `rot_delta` = s * (sum ask_volume - sum bid_volume) / (sum ask_volume + sum bid_volume) over the rotation's bars (NaN if the denominator is 0).
- `rot_speed` = rot_size / adr20 / rot_len.
- Outcomes: `rej_h` (h = 15, 30, 60) from the touch minute's close, and stage G's break outcome `brk_h` (h = 15, 30, 60) where a break exists (`find_break`).

## Tables per market
- **I0 sizes:** quartiles (25 / 50 / 75%) and the 90th percentile of `rot_size` (points, dollars, adr20 share) and `rot_len`, for all touches and by kind group, and by the periods 2011-03..2014-12 and 2015-01..2018-12.
- **I1 delta:** thirds of `rot_delta` by `assign_thirds` (previous 60 touches with a reading, strictly earlier): for all touches pooled and for each kind group: mean `rej_15 / 30 / 60` and mean `brk_15 / 30 / 60` in the top, middle and bottom third (events, trade dates, mean dollars, share > 0, 90% range, halves) and top minus bottom (`summarize_diff`: per-date means on dates having both). The same split for thirds of `rot_size / adr20` and of `rot_speed` (pooled only).
- **I1b, delta against size:** the 3 x 3 table (thirds of `rot_delta` x thirds of `rot_size / adr20`), pooled: events and mean `rej_30` and `brk_30` in dollars per cell (no ranges).

## I2, swings without a level (pit hours, both markets)
For theta in (0.15, 0.25, 0.40): walk the pit-hours minutes of each usable trade date in order with a zigzag on CLOSES: track the running extreme of the current leg; a reversal is CONFIRMED at the first minute whose close has moved back from that extreme by >= theta * adr20[d]. The walk starts at the pit open with the first close as both candidate extremes (the first confirmed move of theta in either direction sets the first leg). At each confirmation minute c (new leg direction n = +1 up / -1 down): the FINISHED leg ran from the previous confirmed extreme (or the pit open) to the extreme just left; `leg_delta` = (direction of the finished leg) * (ask - bid) / (ask + bid) over the finished leg's bars (extreme bar included); `leg_size` in adr20 shares; `retr_delta` = n * (ask - bid) / (ask + bid) over the bars after the extreme through c. Outcome: `fwd_h = n * (P[c+h] - P[c])`, h = 15, 30, 60 (drop if c+h > 1379).
Per theta: events, trade dates, mean `fwd_h` in dollars for all confirmations (raw: does a confirmed reversal continue), and by thirds of `leg_delta` and of `retr_delta` (`assign_thirds` on a frame sorted by date and minute, columns `u`, `k` = c): top, bottom, top minus bottom; 90% ranges; halves.

## Write
- `scripts/gold_crude/stage_i.py` (`selftest`, `run`; under 340 lines). `selftest`: the rotation extreme, size, length and delta on a hand-made series for both approach sides; a bar after k changes nothing in the rotation readings; the zigzag confirmation minute and the finished leg on a hand-made series for theta = 0.25; `fwd_h` sign; thirds use earlier events only.
- `reports/gold_crude_stage_i_2026-12-08.json` (every number, `look`) and `.md` (tables; at most 250 words of prose; no word on tradability).

## Report back (at most 250 words)
Paths; selftest; counts; the I0 medians; the 8 rows with the largest |mean| / half-width with dollars and both halves; anything wrong, unsure or not done. About 120 rows: about 12 will exclude zero by chance; call nothing a finding.
