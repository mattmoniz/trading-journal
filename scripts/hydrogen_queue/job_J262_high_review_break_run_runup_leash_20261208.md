# J262 (Hydrogen High, REVIEW ONLY): the break and run run-up leash, branch `hydrogen/j261` (worktree `/home/mmoniz/tj-hydrogen-j261`), before it is merged. Read, do not edit.

What it is: J261 built a breakeven stop for `BREAK_RUN_*` trades on Sim1 (env `BRK_STOP_LOCK=RUNUP_BREAKEVEN`, default OFF), as a second family in the overnight stop-mover `server/services/sierraChart/ovnProfitLock.js`; Claude then audited it (last commit on the branch). The brief: `scripts/hydrogen_queue/job_J261_medium_build_break_run_runup_leash_20261208.md`. The earlier critique it had to apply: `scratch/hydrogen_queue_reports/J258_stdout.log`. Diff: `cd /home/mmoniz/tj-hydrogen-j261 && git diff main...HEAD`.

## Hard rules
- READ ONLY: no edits, no commits, no restarts, no DB writes, no order paths run against live tables. You may run `node scripts/test_order_path_harness.mjs`, `node scripts/test_break_run_orders.mjs`, `node scripts/test_break_run_runup.mjs` inside the worktree (they use a scratch schema). No other agents, no background jobs, never `--help`.

## Questions (answer each, with file:line)
1. With `BRK_STOP_LOCK` unset (OFF), does ANY live behaviour change after a restart, for any setup type? Walk every changed call site (reconciliation `applyOrderUpdate` now joins `active_setups`; `isOvnStopMovePending` adds a query; `resolveSetups.js` BREAK_RUN_ branch; `breakRunOrders.detectStep` now computes a run-up reading and warms a cut in the background). Anything that could slow, block or fail the break and run entry (its 30-second max age) or any other order?
2. `.env` has `OVN_PROFIT_LOCK=true` (the overnight lock is LIVE). Is its behaviour byte-for-byte unchanged (candidate SQL, directions, risk floor, trigger, lock fraction, the live-price / bar-disagreement / cv-030 order, stop-fill resolution, fillPriceRepair)?
3. With `RUNUP_BREAKEVEN` on: is the stop moved only after a completed bar CLOSE beyond +1R measured from the real fill against the ORIGINAL stop distance; only when `break_run_events.runup_big` is true for that row; never loosened; one working stop at all times; target and 16:00 exits intact; the row resolved with the real fill (cv-069)? Any race between `resolveSetupsByPrice`, the sweep and a moved stop's fill?
4. `priorRunupCutFor` / `cachedRunupCut`: is the cut causal (only breaks before today), the same definition as `scripts/edge_plan/trade_path_map_factors.py` pre30_range_adr, and fail-closed (no cut = no leash)? Is the in-flight promise handling right (cv-097, cv-122)? Note: the `break_run_events` columns exist only in the harness schema; the migration `scripts/migrate_break_run_runup_20261208.mjs` is not applied. Confirm the code is safe both before and after it is applied.
5. Anything else that is wrong. Rank as BLOCKER / SHOULD-FIX / NIT.

## Report (stdout, at most 600 words)
The answers 1-5, each finding with file:line and a one-line fix; the test results you ran.
