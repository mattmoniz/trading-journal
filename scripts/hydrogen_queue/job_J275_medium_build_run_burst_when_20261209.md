# J275 (Hydrogen Medium, worker build + one run): the 500-volume burst by time of day and by relative volume (register row 420). Build, check, run ONCE, report.

The spec is FROZEN in `docs/TAPE_BURST_PREREG_20261209.md`, section "Addendum, row 420". Read that section, `scripts/edge_plan/tape_burst.py` (`signals`, `events`, `mean_test`, `log_look`, `adr20`, constants `FIRST`, `LAST`, `GAP_S`, `RTH_A`, `RTH_B`, `CLOSE_S`, `BARS`, `OUTD`) and your own J274 script `scripts/edge_plan/tape_burst_levels.py` for the loop shape. Do not change the spec; where it is ambiguous take the most literal reading and SAY SO in the report.

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`; Python `scratch/.venv/bin/python -I -W ignore`; data runs via `scripts/msm/guard.sh 2000 ...`, FOREGROUND, with a timeout. No other agents, no background jobs, never `--help` on a repo script.
- Data: ONLY `scratch/tape_burst/bars500.parquet` (dates 2016-10-03..2025-05-16, all of it) and `T.adr20()`. Nothing dated after 2025-05-16. Never touch `scratch/edge_plan/edge_rotation_vault` or `.depth` files.
- Do not edit `tape_burst.py`, `tape_burst_levels.py`, the prereg, the register or any DB table. Do not commit. Do not run any other script's `run` / `confirm` stage.
- Reuse (hr-022): `import tape_burst as T`; `T.signals`, `T.mean_test`, `T.log_look`, `T.adr20`, `T.V.holm`. Process `T.signals` in ONE call over the whole window (it is per-session inside) under guard.sh.
- No lookahead: RVOL at a burst uses only bars closed by the burst's own `sec` today and, for the reference, the SAME `sec` in the 20 sessions strictly before today. The HIGH / LOW cut points use bursts from strictly earlier dates only. Entry = o[i+1].
- Session clock: `sec` counts from 18:00 ET the evening before; 09:30 = 55800, 10:00 = 57600, 11:00 = 61200, 12:30 = 66600, 14:00 = 72000, 15:00 = 75600, 15:59 = 79140 (`T.CLOSE_S`).

## Build `scripts/edge_plan/tape_burst_when.py`
1. Bursts: `fast & lop & ok`; `sec` in [57600, 75600] for the tests (and [56100, 57600) = 09:35-10:00 kept separately as description); one event per `T.GAP_S` seconds in time order within a session (the same gap rule as `T.events`); need bar i+20 and the 15:59 bar to exist after i+1.
2. Outcomes, signed with `d`, / ADR20: y20 = c[i+20] - o[i+1]; yclose = c[jc] - o[i+1], jc = the last bar with sec <= 79140.
3. RVOL: n_today = number of bars in today's session with 55800 <= sec <= sec[i]; for each of the prior 20 sessions (by date order in the bar file) the same count at the same sec[i]; RVOL = n_today / median of those (need at least 10; else NaN, the event stays in the time-of-day tests and drops out of the RVOL tests). Cut points: the 1/3 and 2/3 quantiles of RVOL over all test-window bursts in the previous 120 sessions (strictly earlier dates, at least 40 sessions with bursts; else NaN). HIGH = RVOL > the 2/3 point, LOW = RVOL < the 1/3 point, else MID.
4. Tests (two-sided p = 2 x min(p, 1 - p) from the one-sided p):
   - TOD_1..TOD_4: `T.mean_test(bucket, 'yclose', 1.0)` for 10:00-11:00, 11:00-12:30, 12:30-14:00, 14:00-15:00.
   - RVOL_y20, RVOL_yclose: per-session means of y within HIGH and within LOW, then `scipy.stats.ttest_ind(high_session_means, low_session_means, equal_var=False)`; report both means, the difference, t, two-sided p.
   - Holm over the six with `T.V.holm`. For each test also the same statistic on each half (date < 2021-01-01, >= 2021-01-01) and a `passes` flag exactly per the prereg's pass rule.
5. Description (means and counts only): y20 by time bucket; MID third; time bucket x RVOL third (mean yclose, n); by direction d; mean abs(yclose) by RVOL third; the 09:35-10:00 bucket's yclose and y20.
6. Stages: `counts` (OUTCOME-BLIND: events per time bucket, per RVOL third, per half; RVOL median and its 5% / 95% points; no y), `null`, `handcheck`, `run` (logs its look FIRST: `T.log_look(6, 'row 420 burst by time of day and relative volume: one pass', '2016-10-03..2025-05-16')`; refuses to run if `scratch/tape_burst/result_when.json` exists; writes that and `scratch/tape_burst/when_events.parquet`).

## Checks BEFORE the run (print all, in this order)
- `counts`. If any time bucket or RVOL third has fewer than 300 events, STOP and report.
- `null`: build the event table WITHOUT outcomes, then 200 times replace y20 and yclose with seeded standard-normal noise x 0.1 and run the six tests; print for each test how many of 200 give two-sided p < 0.05. Expect 4-18 each. Outside 2-22 for any test: STOP and report.
- `handcheck`: print 5 events from 2019 with date, sec, n_today, the 20 reference counts, RVOL, the cut points and the third, so RVOL can be checked by eye.

## Then
Run `run` ONCE. No reruns, no variants, nothing changed after seeing the result.

## Report (`scratch/hydrogen_queue_reports/J275.md`)
Counts; the null numbers; the hand-check events; the full result JSON; every spec interpretation; anything that looked wrong. Plain numbers; verdict words only as the prereg's pass rule gives them.
