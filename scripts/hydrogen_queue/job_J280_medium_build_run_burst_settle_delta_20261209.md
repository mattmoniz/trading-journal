# J280 (Hydrogen Medium, worker build + one run): standout burst, settle, then an anchored delta / VWAP gives the direction (register row 423). Build, check, run ONCE, report.

The spec is FROZEN in `docs/TAPE_BURST_PREREG_20261209.md`, section "Addendum, row 423". Read it, `scripts/edge_plan/tape_burst.py` (`signals`, `mean_test`, `log_look`, `adr20`, `GAP_S`, `BARS`, `OUTD`) and your own `scripts/edge_plan/tape_burst_standout.py` (J277 / J278: the standout rule with `Q_SPEED = 0.95`, `Q_TILT = 0.90` and the 5-session references). Do not change the spec; where it is ambiguous take the most literal reading and SAY SO.

## Hard rules
- Work DIRECTLY in `/home/mmoniz/trading-journal` (NO worktree; every shell command starts with `cd /home/mmoniz/trading-journal &&`). Python `scratch/.venv/bin/python -I -W ignore`; data runs via `scripts/msm/guard.sh 2000 ...`, FOREGROUND, with a timeout. No other agents, no background jobs, never `--help` on a repo script. Do not commit.
- Data: ONLY `scratch/tape_burst/bars500.parquet` (2016-10-03..2025-05-16; columns date, sec, dur, o, h, l, c, up, dn, buy; `buy` = at-ask volume of the bar, every bar is 500 contracts so at-ask minus at-bid = 2 * buy - 500) and `T.adr20()`. Nothing dated after 2025-05-16. Never touch `scratch/edge_plan/edge_rotation_vault` or `.depth` files.
- Do not edit any existing script, the prereg, the register or any DB table. Do not run any other script's `run` / `confirm` stage.
- Reuse (hr-022): `import tape_burst as T`; `T.signals` (ONE call), `T.mean_test`, `T.log_look`, `T.V.holm`; import the standout event selection from `tape_burst_standout` if it is cleanly callable without reading outcomes, otherwise copy its selection logic exactly and say so.
- No lookahead: the settle bar, AD, AV and D use only bars up to and including bar s+K; entry = o[s+K+1].
- Clock (`sec` from 18:00 ET): cash 09:30 = 55800, 10:00 = 57600, 15:30 = 77400, 15:59 = 79140; overnight 20:00 = 7200, 09:00 = 54000, 09:30 = 55800.

## Build `scripts/edge_plan/tape_burst_settle.py`
1. Standout bursts exactly as `tape_burst_standout.py` (cash test window sec in [57600, 77400], one per `T.GAP_S`). For burst bar i: settle bar s = the first j in i+1..i+40 with `speed[j] <= 0` (NaN speed = not settled); none -> skipped (count them).
2. K = 20: AD = sum over bars s+1..s+K of (2 * buy - 500); AV = mean over the same bars of (h + l + c) / 3; D = sign(AD) (0 -> dropped, count). PM = sign(c[s+K] - c[s]). VW = sign(c[s+K] - AV).
3. Entry e = o[s+K+1], required sec[s+K] <= 77400 and the 15:59 bar jc (last bar with sec <= 79140) > s+K+1. yclose = D * (c[jc] - e) / ADR20. Also y40 = D * (c[s+K+40] - e) / ADR20 (NaN if that bar is past jc), mfe / mae = the best and worst excursion in D's direction from e to jc using bar highs / lows, / ADR20.
4. Tests (one-sided, `T.mean_test(.., 'yclose', 1.0)`): R1 all events; R2 events with VW == D; R3 events with PM != 0 and PM != D. Holm over the three (`T.V.holm`); each with both halves (date < 2021-01-01, >= 2021-01-01) and `passes` (Holm p < 0.05, both halves mean > 0, mean >= 0.03).
5. Description (n and means; no tests): y40 for R1 / R2 / R3; median mfe, median mae and their ratio for R1; PRICE-ONLY arm = PM * (c[jc] - e) / ADR20 over all events with PM != 0; D == burst d vs D != burst d (mean yclose, n); K = 10 and K = 40 versions of R1 (mean yclose, n, t); bars from burst to settle (median, 25%, 75%, share skipped); NO-BURST anchor: for each event, the bar on the PREVIOUS session (previous date present in the data) nearest the same `sec`, used as a fake settle bar provided no standout bar lies within 1800 s of it on that session; same K = 20 rule and outcome; report n, mean, t; OVERNIGHT: the same procedure for overnight standouts (window [7200, 54000], entry by 09:00, outcome to the last bar before 55800): n, mean, t.
6. Stages: `counts` (OUTCOME-BLIND: events, skipped, D zero, per half, settle-bar quartiles, share with VW == D, share with PM != D), `null`, `handcheck`, `run` (logs its look FIRST: `T.log_look(3, 'row 423 burst, settle, anchored delta / VWAP direction, hold to close: one pass', '2016-10-03..2025-05-16')`; refuses if `scratch/tape_burst/result_settle.json` exists; writes that and `scratch/tape_burst/settle_events.parquet` with every per-event column above incl. i, s, AD, AV, D, PM, VW, e).

## Checks BEFORE the run (print all, in this order)
- `counts`. If R1 has fewer than 800 events or R3 fewer than 200: STOP, do not run, report.
- `null`: the event table WITHOUT outcomes; 200 times replace yclose with seeded standard-normal noise x 0.3; for each of the three tests how many of 200 give one-sided p < 0.05. Expect 4-18. Outside 2-22: STOP and report.
- `handcheck`: 4 events from 2025-03..2025-05 with date, burst time (ET), settle time, bars to settle, the 20 bars' (2 * buy - 500) values and their sum, AV, c[s+K], D, PM, VW, entry time and price. Include 2025-05-01 (burst about 11:15 ET) and 2025-05-14 (burst about 14:34 ET) if they are events.

## Then
Run `run` ONCE. No reruns, no variants, nothing changed after seeing the result.

## Report (`scratch/hydrogen_queue_reports/J280.md`)
Counts; the null numbers; the hand-check events; the full result JSON; every spec interpretation; anything that looked wrong. Plain numbers; verdict words only as the prereg's pass rule gives them.
