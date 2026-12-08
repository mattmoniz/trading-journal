# J265 (Hydrogen High, worker build): the vol-control close rule as Sim1 orders. Build + tests, NO restart.

Spec: `docs/VOL_CONTROL_SIM1_DESIGN_20261208.md` (read it fully). Template to mirror exactly: `server/services/openHalfHourOrders.js` + `scripts/edge_plan/opening_half_hour_live.py` + `scripts/test_open_half_hour_orders.mjs` + `docs/OPENING_HALF_HOUR_SIM1_DESIGN_20261205.md`. Side logic: import `scripts/edge_plan/vol_control_forward.py` `build(..., add_next=True)`; never re-implement the rule (hr-022). Its `dry` stage must still print sides_equal 110 of 110 after your change.

## Hard rules
- Shell commands start with `cd <your worktree> &&`; Python `scratch/.venv/bin/python -I -W ignore` (use the main repo's `/home/mmoniz/trading-journal/scratch/.venv`); data runs via `scripts/msm/guard.sh 2000`. No other agents, no background jobs, never `--help` on a repo script. Commit with exact `git add` paths (never `-a`, never stash), message ending `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.
- NO server restart, no `./restart.sh` / `./start.sh`, no systemctl, no `.env` edits, no crontab / timers. Never place, cancel or modify an order; never arm or disarm the kill switch. DB: only the new table's migration (follow `docs/DB_MIGRATION_PROTOCOL.md`; additive CREATE TABLE only) and rolled-back test transactions; never write live tables.
- Grep EVERY occurrence of `STRONG_OPEN_`, `STRONG_OPEN_PREFIX`, `isOpenHalfHourType`, `openHalfHour` repo-wide (`grep -rn ... .`, excluding node_modules / scratch) and decide for each whether VOL_CONTROL_CLOSE_ needs the same line; list every one in the report with done / not needed + why.
- No outcome reads, no research data beyond what `vol_control_forward.build` already loads (post 2026-07-01 windows + its frozen reference files).

## Checks (run all, foreground, with timeouts; print results)
1. `node scripts/test_vol_control_close_orders.mjs` (new; the whole loop on the real schema in a rolled-back transaction: LONG, SHORT, FLAT, STALE, late, not-sim, disarmed, busy, price check, early close, duplicate re-link).
2. The order-path harness with your new scenario (`scripts/test_order_path_harness.mjs`, cv-115): passes, ends with the one-working-stop invariant; run it 3 times.
3. `node scripts/test_open_half_hour_orders.mjs`, the break-run order tests, `node scripts/test_invariants.mjs` lines `[26]` (all pass; add the VOL_CONTROL_CLOSE_ wiring checks), `npm run lint` (server files you touched).
4. The reader on today's data in a dry mode that does NOT wait or write (add `dry`): prints the side for the next session, adr20, ES last date.
5. When exactly the timeout flatten fires for an expires_at of 15:59:00 in the resolver branch you used (read the code; state the expected wall-clock second).

## Report (stdout, at most 500 words)
Files changed, the STRONG_OPEN_ occurrence list, each check's result line, the flatten timing, every deviation from the spec and why, anything you could not do.
