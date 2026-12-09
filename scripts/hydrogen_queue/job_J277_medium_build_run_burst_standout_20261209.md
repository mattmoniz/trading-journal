# J277 (Hydrogen Medium, worker build + one run): STANDOUT bursts only on the 500-volume tape (register row 422). Build, check, run ONCE, report.

The spec is FROZEN in `docs/TAPE_BURST_PREREG_20261209.md`, section "Addendum, row 422". Read that section, `scripts/edge_plan/tape_burst.py` (`signals`, `bar_events`, `mean_test`, `log_look`, `adr20`, `GAP_S`, `BARS`, `OUTD`) and your own `scripts/edge_plan/tape_burst_when.py` and `tape_burst_globex.py` for the loop shapes. Do not change the spec; where it is ambiguous take the most literal reading and SAY SO.

## Hard rules
- Work DIRECTLY in `/home/mmoniz/trading-journal` (NO worktree this time; every shell command starts with `cd /home/mmoniz/trading-journal &&`). Python `scratch/.venv/bin/python -I -W ignore`; data runs via `scripts/msm/guard.sh 2000 ...`, FOREGROUND, with a timeout. No other agents, no background jobs, never `--help` on a repo script. Do not commit.
- Data: ONLY `scratch/tape_burst/bars500.parquet` (2016-10-03..2025-05-16) and `T.adr20()`. Nothing dated after 2025-05-16. Never touch `scratch/edge_plan/edge_rotation_vault` or `.depth` files.
- Do not edit any existing script, the prereg, the register or any DB table. Do not run any other script's `run` / `confirm` stage.
- Reuse (hr-022): `import tape_burst as T`; `T.signals` (ONE call over the whole window; use its `speed`, `share`, `d`, `ok`, `ctx`, `sec`, `o`, `c`, `adr` columns), `T.mean_test`, `T.log_look`, `T.V.holm`.
- No lookahead: the percentile references use ONLY bars from the 5 sessions strictly before the burst's date. Entry = o[i+1].
- Clock (`sec` from 18:00 ET): overnight segment = sec < 55800; cash segment = 55800 <= sec < 79200. 20:00 = 7200, 09:00 = 54000, 09:30 = 55800, 10:00 = 57600, 15:30 = 77400, 15:59 = 79140.

## Build `scripts/edge_plan/tape_burst_standout.py`
1. `S = T.signals(all bars, T.adr20())`. For each session and each segment (cash / overnight): ref_speed99 = the 0.99 quantile of `speed` and ref_tilt95 = the 0.95 quantile of abs(`share`) over ALL bars (non-NaN) of the SAME segment in the previous 5 sessions present in S (need all 5; else no standouts that session).
2. STANDOUT bar: `ok` and `speed >= ref_speed99` and `abs(share) >= ref_tilt95` and `d != 0`. (Do NOT require `fast` / `lop`.) Cash test window sec in [57600, 77400]; overnight test window sec in [7200, 54000]. One event per `T.GAP_S` seconds within a session and segment.
3. Outcomes signed with `d`, / ADR20, entry o[i+1]: cash: y20 = c[i+20], yclose = c[last bar with sec <= 79140] (need both after i+1); overnight: y20 = c[i+20] with sec[i+20] < 55800, y0930 = c[last bar with sec < 55800].
4. Tests, two-sided p = 2 x min(p, 1 - p) of `T.mean_test(..., 1.0)`: CASH_y20, CASH_yclose, GLX_y20, GLX_y0930. Holm over the four; each with both halves (date < 2021-01-01, >= 2021-01-01) and a `passes` flag per the prereg (Holm p < 0.05, both halves the same sign as the whole, abs(mean) >= 0.012 for y20 or 0.03 for yclose / y0930).
5. Description: per segment: events, events per session, share of sessions with none, the median and 25% / 75% of exp(speed) ("times faster than usual") and of 0.5 + abs(share) ("heavy-side share"); mean y20 by `ctx` and by `d`; the average signed path c[i-30 .. i+40] - c[i] over ADR20 for cash standouts (mean and SE per offset, as `T.run_bars` stores it).
6. Stages: `counts` (OUTCOME-BLIND: item 5's counts / speed / tilt numbers only, by segment and by half), `null`, `handcheck`, `run` (logs its look FIRST: `T.log_look(4, 'row 422 standout bursts only: cash and overnight, one pass', '2016-10-03..2025-05-16')`; refuses if `scratch/tape_burst/result_standout.json` exists; writes that and `scratch/tape_burst/standout_events.parquet`).

## Checks BEFORE the run (print all, in this order)
- `counts`. If cash-hours standouts per session (after the 30-minute rule) are below 0.2 or above 3: STOP, do not run, report the counts.
- `null`: the event tables WITHOUT outcomes; 200 times replace the outcome columns with seeded standard-normal noise x 0.1; for each of the four tests how many of 200 give two-sided p < 0.05. Expect 4-18. Outside 2-22: STOP and report.
- `handcheck`: 5 cash standouts from 2019 with date, sec (and the ET clock time), the three bars' durations in seconds, the usual 3-bar time, exp(speed), up and down tick volume of the three bars, ref_speed99, ref_tilt95.

## Then
Run `run` ONCE. No reruns, no variants, nothing changed after seeing the result.

## Report (`scratch/hydrogen_queue_reports/J277.md`)
Counts; the null numbers; the hand-check events; the full result JSON; every spec interpretation; anything that looked wrong. Plain numbers; verdict words only as the prereg's pass rule gives them.
