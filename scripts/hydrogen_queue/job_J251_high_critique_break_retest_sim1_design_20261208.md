# J251 (Hydrogen HIGH, design critique, READ-ONLY): break and run's long retest as an add-on on Sim1

Read `docs/BREAK_RETEST_SIM1_DESIGN_20261208.md` (the design), then the code it touches: `server/services/breakRunOrders.js`, `server/services/sierraChart/orderSweep.js` (entries, `escalateUnfilledEntriesToMarket`, `sweepExits`), `server/services/resolveSetups.js` (the primary no-fill gate and chase-abandon ~lines 229-340, the BREAK_RUN_ bar walk ~430-470), `server/services/strategyOrderCore.js`, `server/services/sierraChart/reconciliation.js` (stop after fill, `cancelUnfilledEntry`), `server/services/setupExpiry.js`, `server/services/sierraChart/orderEligibility.js`, `scripts/edge_plan/expand_retest.py` (`retest`, the tested rule).

Rules: read-only. No edits, no git, no database writes, no server restart, no network, no other agents. Never run a repo script with `--help`.

Answer, each with file:line evidence, at most 600 words:
1. Is every place a new setup type must be wired (cv-076: resolver, expiry, timeout prefixes, eligibility, roster, health, display) listed? Name any missing one.
2. Order path: can anything turn the resting retest limit into a market order, cancel it before 30 minutes, leave it resting after the row expires, or place a second stop / no stop? Two long positions from one event: does reconciliation attribute each fill and each stop to the right row (same symbol, same side)? Does any check (double entry, busy, unknown broker order halt hr-069, position cross-check hr-066) misfire with 2 to 4 same-side contracts?
3. Fidelity to the tested rule (`expand_retest.retest`): limit at H - 1 tick; stop / target from that price; bar walk from the fill minute, target not counted on the fill minute; the 30-minute window from the entry bar's start. Any lookahead or mismatch?
4. The resolver: can a pre-fill bar resolve the row (a target touched before the dip)? Does the no-fill gate expire it at 16:00 instead of at 30 minutes unless the design's deadline is added?
5. Anything that should change before building. Rank by severity.
