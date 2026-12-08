# J252 (Hydrogen HIGH, code review, READ-ONLY): the built break-and-run long retest add-on, before it goes live on Sim1

Your own J251 critique (`scratch/hydrogen_queue_reports/J251_stdout.log`) listed 7 items for the design `docs/BREAK_RETEST_SIM1_DESIGN_20261208.md`. The build is done. Review it:
- the whole diff: `scratch/hydrogen_queue_reports/J252_retest_diff.patch`
- the new module: `server/services/breakRetest.js`
- the tests: `scripts/test_break_run_orders.mjs` (12 checks pass) and the three `BREAK_RETEST_` scenarios at the end of `scripts/test_order_path_harness.mjs` (99/99 pass).

Rules: read-only. No edits, no git, no database writes, no server restart, no network, no other agents. Never run a repo script with `--help`. Do not run the harness or any script that writes.

Answer, each with file:line evidence, at most 600 words, ranked by severity (BLOCKER / SHOULD-FIX / NIT):
1. Is each of your 7 J251 items actually addressed in the code? One line each: addressed / partly / not, and where. (Item 3, a resting limit blocking opposite-side entries, was kept on purpose, fail-closed.)
2. Real bugs in the new code: `breakRetest.js` (fill time from `latest_transaction_time`, which is Unix seconds on real rows; deadline = fired_at + 30 min; the walk from the fill minute), `addRetest` / `buildRetestInsert` in `breakRunOrders.js` (ordering after the market insert, idempotency, the SHADOW twin), the early `continue` in `resolveSetups.js` (can any BREAK_RETEST_ row escape every resolver, or be closed by another path first?).
3. Order path: can the retest limit be escalated, cancelled early, left resting after its row expires, or end with zero or two stops?
4. Anything the tests assert that does not prove what their names claim.
