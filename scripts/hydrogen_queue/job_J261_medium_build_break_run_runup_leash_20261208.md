# J261 (Hydrogen Medium, worker build): the break and run RUN-UP LEASH on Sim1, SHIPPED OFF. Build, test on the harness, report.

The user (2026-12-08): "Sure, build the +1r after run up." The rule: on a `BREAK_RUN_*` trade on Sim1 whose break came after a BIG run-up, once a completed 1-minute bar CLOSES at or beyond +1R from the fill, move the broker stop to the fill price (breakeven). No run-up reading, or not big: nothing changes. Target and the 16:00 exit unchanged.
History (Claude's description, 2016-10..2025-05, 4,063 trades, a LEAD not a result): with a causal rolling cut it costs about nothing per day and trims the swings (worst 20 days -5,598 against -6,718 dollars at today's scale). It ships OFF; the user decides when it goes on (a restart when flat).

Design to build: `docs/BREAK_RUN_STOP_LOCK_DESIGN_20261208.md` (the FAMILY table in `server/services/sierraChart/ovnProfitLock.js`, no second stop-mover). Critique you MUST apply: `scratch/hydrogen_queue_reports/J258_stdout.log` (every BLOCKER and SHOULD-FIX, and its harness scenarios 1-5).

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`. No other agents, no background jobs. Never run a repo script with `--help`. Never restart the server, never touch systemd, never arm or disarm anything, never write to live tables (`active_setups`, `order_placements`, `ovn_profit_lock_*`, `break_run_events`) except through the order-path harness's scratch schema `harness` (cv-115).
- `.env` has `OVN_PROFIT_LOCK=true`: the overnight lock is LIVE. Every OVN behaviour must stay byte-for-byte the same; prove it with the existing OVN harness scenarios.
- Default OFF: with the new env unset, nothing a `BREAK_RUN_` row does may change (prove it: `node scripts/test_break_run_orders.mjs` and the whole order-path harness pass unchanged).
- No literal thresholds in code beyond the tick and the trigger R (pre-commit blocks hard-coded cut-offs; the run-up cut is computed, see 2).
- Commit on your branch with exact `git add` paths (never `-a`), message ending `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`. If anything cannot be done as written, say so; never work around it silently.

## 1. The family in the stop-mover
- `BRK` family: prefix `BREAK_RUN_`, directions LONG and SHORT, trigger 1.0 R on a completed bar CLOSE (cv-118), lockFrac 0 (breakeven), `riskFloorPts` = one tick (J258 blocker: the OVN 10-point floor must not apply to BRK; OVN keeps 10). Env `BRK_STOP_LOCK` = `OFF` (default) | `RUNUP_BREAKEVEN`. `BREAK_RETEST_` is NOT in the family.
- Every J258 site goes per-family: `ovnProfitLock.js` (sweep, the candidate SQL as the union of enabled families, `completePendingOvnStopMove`, `resolveOvnSetupFromBrokerStopFill`), `reconciliation.js` (`isOvnStopMovePending` and the four `handleOrderUpdate` hooks; load `setup_type` where the row lacks it), `protection.js` (55, 165), `fillPriceRepair.js` (81-87), `resolveSetups.js` (the shared branch at 441-479: when the BRK lock is armed for THIS row, skip only the price check against the stale `stop_level`, keep the `qT1` target and the 16:00 timeout, and check a FILLED broker STOP first). Keep `resolution_method = 'PROFIT_LOCK'` (two files hard-code it).
- The two should-fix items: never submit a moved stop on a stale-bar fallback when the live price is not fresh; a live / bar disagreement on a sharp reversal through the fill must take the cv-030 market exit, not stall.

## 2. The run-up reading (at the break, stored, causal)
- Definition, exactly as `scripts/edge_plan/trade_path_map_factors.py` lines 189-195: run-up = (highest high - lowest low of the 1-minute bars with start in [break-bar start - 30 min, break-bar start), same trade date) / ADR20, ADR20 from the service's own `adr20` reference (`breakRunOrders.js` ~177).
- BIG = above the 2/3 quantile of the run-up readings of the previous 250 breaks (both ranges, both sides). Build those readings with the service's OWN break-detection functions over `price_bars_primary` (both time bounds on every query, cv-009), cached per trade date (`server/lib/cache.js`, cv-044); fewer than 100 prior readings = no reading = no leash (fail-closed to today's behaviour).
- Persist on the event / row (hr-001): the reading, the cut, and big yes / no (add nullable columns to `break_run_events` through the migration protocol `docs/DB_MIGRATION_PROTOCOL.md`, regenerate nothing live; write the migration file, do NOT apply it, say so in the report). Log one console line per break.
- Parity: a node script `scripts/test_break_run_runup.mjs` that, for 20 saved breaks from `scratch/edge_plan/trade_path_map/map_factors.parquet` (dates up to 2025-05-16 only; read the parquet via a small python helper writing JSON), computes the reading with the live JS function on the same bars and matches `pre30_range_adr` to 1e-9. Print the 20 pairs.

## 3. Tests (all must pass, printed)
- Harness scenarios with `BRK_STOP_LOCK=RUNUP_BREAKEVEN`: a long and a short with a big reading reach a +1R bar close -> exactly one stop, at the fill; price returns -> the stop fills, the row resolves STOP_HIT / PROFIT_LOCK with the real fill (cv-069), flat, no stop left. The same trade with a NOT-big reading and with NO reading: no move ever. A wick through +1R without a close: no move. Target after arming -> TARGET_HIT, the moved stop cancelled. 16:00 after arming, including during a PENDING_CANCEL -> a clean timeout exit. Narrow range (R < 10 points) arms at the true 1R. OVN ON + BRK ON: no cross-talk both ways. Restart mid-trade resumes from durable state. A gap through the fill after arming -> cv-030 market exit. Breakeven fill with broker_pnl -2.00 resolves STOP_HIT.
- `node scripts/test_break_run_orders.mjs`, the full order-path harness, `node scripts/test_invariants.mjs` (no new failures), `npx eslint` on the touched server files.

## Report (stdout, at most 500 words)
Files changed and why; each J258 item -> where fixed; the parity pairs; every test's pass line; the migration file name (not applied); anything that looked wrong or was not done.
