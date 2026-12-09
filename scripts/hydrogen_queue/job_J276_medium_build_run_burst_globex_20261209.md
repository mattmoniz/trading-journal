# J276 (Hydrogen Medium, worker build + one run): the 500-volume burst OVERNIGHT (Globex): level, window, relative volume, sharpest (register row 421). Build, check, run ONCE, report.

The spec is FROZEN in `docs/TAPE_BURST_PREREG_20261209.md`, section "Addendum, row 421". Read that section, `scripts/edge_plan/tape_burst.py` (`signals`, `events`, `mean_test`, `log_look`, `adr20`, constants `FIRST`, `LAST`, `GAP_S`, `RTH_A`, `RTH_B`, `CLOSE_S`, `BARS`, `OUTD`) and your own J274 script `scripts/edge_plan/tape_burst_levels.py` for the loop shape. Do not change the spec; where it is ambiguous take the most literal reading and SAY SO in the report.

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`; Python `scratch/.venv/bin/python -I -W ignore`; data runs via `scripts/msm/guard.sh 2000 ...`, FOREGROUND, with a timeout. No other agents, no background jobs, never `--help` on a repo script.
- Data: ONLY `scratch/tape_burst/bars500.parquet` (dates 2016-10-03..2025-05-16, all of it) and `T.adr20()`. Nothing dated after 2025-05-16. Never touch `scratch/edge_plan/edge_rotation_vault` or `.depth` files.
- Do not edit `tape_burst.py`, `tape_burst_levels.py`, the prereg, the register or any DB table. Do not commit. Do not run any other script's `run` / `confirm` stage.
- Reuse (hr-022): `import tape_burst as T`; `T.signals`, `T.mean_test`, `T.log_look`, `T.adr20`, `T.V.holm`. Process `T.signals` in ONE call over the whole window (it is per-session inside) under guard.sh.
- No lookahead: RVOL at a burst uses only bars closed by the burst's own `sec` today and, for the reference, the SAME `sec` in the 20 sessions strictly before today. The HIGH / LOW cut points use bursts from strictly earlier dates only. Entry = o[i+1].
- Session clock: `sec` counts from 18:00 ET the evening before; 09:30 = 55800, 10:00 = 57600, 11:00 = 61200, 12:30 = 66600, 14:00 = 72000, 15:00 = 75600, 15:59 = 79140 (`T.CLOSE_S`).

- Also read your own `scripts/edge_plan/tape_burst_when.py` (J275) and `scripts/edge_plan/tape_burst_levels.py` (J274): reuse their functions by import where they fit (`tape_burst_levels.classify_burst` for the level kinds, with a levels dict holding ONLY `pdh` and `pdl` from `breadth_xray.session_levels(breadth_xray.nq_raw())` for the burst's own trade date). Do not edit them. IGNORE the cash-hours clock lines above: this job's clock is below.
- Overnight clock (`sec` from 18:00 ET): 20:00 = 7200, 00:00 = 21600, 03:00 = 32400, 07:00 = 46800, 09:00 = 54000, 09:30 = 55800.

## Build `scripts/edge_plan/tape_burst_globex.py`
1. Bursts: `fast & lop & ok`, `sec` in [7200, 54000], one per `T.GAP_S` seconds within a session; need i >= 2, bar i+20 to exist with sec[i+20] < 55800, and j9 > i+1 where j9 = the last bar with sec < 55800.
2. Outcomes signed with `d`, / ADR20: y20 = c[i+20] - o[i+1]; y0930 = c[j9] - o[i+1].
3. Level kind: `classify_burst(s=o[i-2], e=c[i], hi=max h[i-2..i], lo=min l[i-2..i], d, {pdh, pdl})` -> BREAK / BOUNCE / NO_LEVEL (skip NaN levels).
4. Window: W1 [7200, 21600), W2 [21600, 32400), W3 [32400, 46800), W4 [46800, 54000].
5. RVOL: n_today = bars in today's session with sec <= sec[i] (from the session start, sec >= 0); reference = the same count at the same sec in each of the prior 20 sessions; RVOL = n_today / median (need >= 10). HIGH / LOW cut points = the 2/3 and 1/3 quantiles of RVOL over this job's bursts in the previous 120 sessions (strictly earlier dates, at least 40 sessions with bursts).
6. SHARP: the burst's `speed` value from `T.signals` > the median `speed` of this job's bursts in the previous 120 sessions (strictly earlier dates, at least 40 sessions); else MILD; NaN if no reference.
7. Nine tests, two-sided p = 2 x min(p, 1 - p): LVL_BREAK, LVL_BOUNCE = `T.mean_test(kind, 'y20', 1.0)`; WIN_1..WIN_4 = `T.mean_test(window, 'y0930', 1.0)`; RVOL_y20, RVOL_y0930 = Welch t on per-session means, HIGH against LOW (as in J275); SHARP_y20 = `T.mean_test(SHARP, 'y20', 1.0)` (also report MILD's mean and the difference). Holm over the nine (`T.V.holm`); each with both halves (date < 2021-01-01, >= 2021-01-01) and a `passes` flag per the prereg rule (Holm p < 0.05, both halves the same sign as the whole, size >= 0.03 for y0930 tests or >= 0.012 for y20 tests; for RVOL tests the larger-magnitude third's own mean).
8. Description (means, counts): y20 by window; NO_LEVEL mean; by direction; SHARP x window; median seconds for 20 bars by window.
9. Stages: `counts` (OUTCOME-BLIND: events per kind, window, RVOL third, SHARP / MILD, per half), `null`, `handcheck`, `run` (logs its look FIRST: `T.log_look(9, 'row 421 burst overnight: level, window, relative volume, sharpest: one pass', '2016-10-03..2025-05-16')`; refuses if `scratch/tape_burst/result_globex.json` exists; writes that and `scratch/tape_burst/globex_events.parquet`).

## Checks BEFORE the run (print all, in this order)
- `counts`. A group with fewer than 100 events: keep going but FLAG it in the report as too thin to read (do not drop or merge it).
- `null`: the event table WITHOUT outcomes; 200 times replace y20 and y0930 with seeded standard-normal noise x 0.1; for each of the nine tests how many of 200 give two-sided p < 0.05. Expect 4-18. Outside 2-22 for a test with at least 300 events: STOP and report.
- `handcheck`: 3 BREAK, 3 BOUNCE and 3 SHARP events from 2019 with date, sec, s, e, R, d, level, speed, the speed reference median, RVOL.

## Then
Run `run` ONCE. No reruns, no variants, nothing changed after seeing the result.

## Report (`scratch/hydrogen_queue_reports/J276.md`)
Counts; the null numbers; the hand-check events; the full result JSON; every spec interpretation; anything that looked wrong. Plain numbers; verdict words only as the prereg's pass rule gives them.
