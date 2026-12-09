# J274 (Hydrogen Medium, worker build + one run): the 500-volume burst at a level the day already marked (register row 418). Build, check, run ONCE, report.

The spec is FROZEN in `docs/TAPE_BURST_PREREG_20261209.md`, section "Addendum, row 418". Read that section and `scripts/edge_plan/tape_burst.py` first (especially `signals`, `bar_events`, `mean_test`, `flip_p`, `log_look`, `adr20`, the constants `DISC`, `SPLIT`, `RTH_A`, `RTH_B`, `BAR_GAP`, `BARS`, `OUTD`). Do not change the spec; if something in it is ambiguous, pick the most literal reading and SAY SO in the report.

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`; Python `scratch/.venv/bin/python -I -W ignore`; data runs via `scripts/msm/guard.sh 2000 ...`, FOREGROUND, with a timeout. No other agents, no background jobs, never `--help` on a repo script.
- Data: ONLY `scratch/tape_burst/bars500.parquet` rows with date 2016-10-03..2020-12-31, and `breadth_xray.session_levels(breadth_xray.nq_raw())` for the levels and ADR20. Do NOT read any bar, tick or event dated after 2020-12-31 for outcomes. Never touch `scratch/edge_plan/edge_rotation_vault`, `.depth` files, or anything dated after 2025-05-16.
- Do not edit `tape_burst.py`, the prereg, the register, or any DB table by hand. Do not commit. Do not run `tape_burst.py` stages (`run`, `runbars`, `runideas`, `confirm`).
- Reuse, never re-implement (hr-022): import `tape_burst as T` and call `T.signals`, `T.mean_test`, `T.flip_p`, `T.log_look`, `T.adr20`; use `validate.holm` via `T.V.holm`.
- No lookahead: levels come from the session row of the burst's own trade date (onh / onl = the overnight before that cash session, pdh / pdl = the previous cash session); the burst is in cash hours so all four are known. Entry = the OPEN of bar i+1; never use bar i+1's high / low / close for the signal.

## Build `scripts/edge_plan/tape_burst_levels.py`
1. `S = T.signals(bars in DISC, T.adr20())`. Bursts = `fast & lop & ok`, `sec` in [RTH_A, RTH_B], one event per `T.BAR_GAP` bars (same loop shape as `T.bar_events`), needing i >= 2 and i + 40 < n.
2. For each burst: s = o[i-2], e = c[i], R = max(h[i-2..i]) - min(l[i-2..i]), d = the `d` column. Classify against onh, onl, pdh, pdl (skip NaN levels) exactly as the prereg says: BREAK (s and e on opposite sides, d through it), else BOUNCE (same side, the burst bars' extreme on the level's side within 0.25 R of the level or pierced, d away from the level), else NO_LEVEL. BREAK wins over BOUNCE. Record which level.
3. Outcomes in ADR20, signed with d, entry o[i+1]: y10 = c[i+10], y20 = c[i+20], y30m = the close of the last bar ending within 1,800 s of sec[i], yclose = the close of the last bar ending by sec 79140.
4. Tests: T1 = `T.mean_test(BREAK, 'y20', 1.0)`, T2 = `T.mean_test(BOUNCE, 'y20', 1.0)`, each with both parts (split `T.SPLIT['disc']`), `T.flip_p`, Holm over the two, the NO_LEVEL mean and the difference. Description: y10 / y30m / yclose means by kind, by level, by direction; the same classification on lopsided-NOT-fast windows (`lop & ~fast`), means only.
5. Stages: `counts` (OUTCOME-BLIND: number of BREAK / BOUNCE / NO_LEVEL bursts, sessions, by level; no y computed), `null` (below), `run` (logs its look FIRST with `T.log_look(2, 'row 418 burst at a level: break / bounce, next 20 bars, search half', '2016-10-03..2020-12-31')`, refuses to run if `scratch/tape_burst/result_levels_disc.json` exists, writes that file and `scratch/tape_burst/level_events_disc.parquet`).

## Checks BEFORE the run (print all, in this order)
- `counts`: print it. If BREAK or BOUNCE has fewer than 150 events, STOP and report (do not run).
- `null`: a fake tape where price is independent of the signal: copy the approach of the fake in the prereg's row 417 addendum (a true random walk inside every bar: 20 sub-steps per bar, o / h / l / c from the path; 250 sessions x 800 bars; durations lognormal; up ~ normal(250, 70) clipped; ADR 100; fake levels = the fake session's first-100-bars high and low as onh / onl, pdh / pdl = NaN). 40 seeds; print how many of 40 give p < 0.05 for T1 and for T2. Expect 0-5. If more than 6, STOP and report (a bug), do not run.
- A hand check: print 3 BREAK and 3 BOUNCE events from 2018 with date, sec, s, e, R, d, the level name and value, so the classification can be read by eye.

## Then
Run `run` ONCE. Do not rerun, do not try variants, do not change anything after seeing the result.

## Report (`scratch/hydrogen_queue_reports/J274.md`)
Counts; the null numbers; the 6 hand-check events; the full result JSON; every place you had to interpret the spec; anything that looked wrong. Plain numbers, no verdict words beyond what the prereg's pass rule gives.
