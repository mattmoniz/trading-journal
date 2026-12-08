# J258 (Hydrogen HIGH, design critique, READ-ONLY): breakeven / trailing stop for break and run, by generalising the J146 overnight stop-mover

Read `docs/BREAK_RUN_STOP_LOCK_DESIGN_20261208.md` (the design), then the code it changes: `server/services/sierraChart/ovnProfitLock.js` (all of it), `server/services/sierraChart/reconciliation.js` (every `ovnProfitLock` import / `isOvnProfitLockEnabled` call, `placeExitOrder`, the STOP-fill handling), `server/services/sierraChart/orderSweep.js` (`sweepOvnProfitLock` call, `sweepExits`), `server/services/resolveSetups.js` (the OVERNIGHT_ORDERFLOW_ branch and whichever branch resolves BREAK_RUN_ rows), `server/services/breakRunOrders.js` (reconcile checks: unflattened / double entry / generic resolution), `server/services/sierraChart/protection.js`, and the J146 / J145 history in `docs/` if present.

Rules: read-only. No edits, no git, no database writes, no server restart, no network, no other agents. Never run a repo script with `--help`.

Answer, each with file:line evidence, at most 700 words, ranked BLOCKER / SHOULD-FIX / NIT:
1. With every family OFF (the default), is the change provably a no-op? Name any path where generalising could change today's OVN or BREAK_RUN_ behaviour.
2. Per-family gating: list every place that must switch from the global OVN flag to a per-setup family check. Any you would miss?
3. BREAK_RUN_ resolution with a moved stop: which branch resolves BREAK_RUN_ rows today, and what must change so the row closes at the real broker fill (cv-069) without racing the 16:00 exit, the target, or breakRunOrders' own reconcile checks (unflattened / generic resolution)?
4. Breakeven correctness: lockFrac 0 in `computeLockStep` -> lock = fill. Is the trigger on a completed bar CLOSE right (vs the high / low)? Any case where the stop would be moved to the wrong side of the market or loosened?
5. Both directions: the OVN family is SHORT-only; does anything in the module assume SHORT?
6. Tests: which harness scenarios are needed beyond the design's list?
