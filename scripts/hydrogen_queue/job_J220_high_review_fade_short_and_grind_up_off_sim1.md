J220 (Hydrogen HIGH; review only, 10 minutes): review of a small live change BEFORE the server is restarted

Two setups stop sending orders on the simulated account (Sim1) and keep logging:
(a) GLOBEX_VWAP_FADE_SHORT: removed from `SIM_FORWARD_TEST` and from `SIM1_TRADE_ROSTER.types` in `server/services/setupEligibility.js` (its one registered read said BACK TO SHADOW; steps in `docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md` section 12).
(b) GRIND_UP_LONG: `GRIND_UP_SHADOW.orders` set to `false` in `server/services/grindUpShadow.js` (the design's own "to undo at once", `docs/GRIND_UP_SIM1_TRIAL_DESIGN_20261206.md` section 9). Its roster seat stays in the map.
The whole change is in `scratch/hydrogen_queue_reports/J220_scratch/change.patch` (uncommitted working tree; read the files themselves too).

HARD LIMITS
- READ-ONLY. Do not edit any file except your report `scratch/hydrogen_queue_reports/J220.md`. Do not restart, stop or signal any process or service. Do not open the database. Do not run the test suites (they were run: roster 11 of 11, fade gate 4 of 4, grind-up 13 of 13, order-path harness 95 of 96 with one clock-dependent overnight stop-lock scenario failing, invariants wiring checks ok).
- Do not read results (P&L, exits) of any forward test, and no market data after 2025-05-16. Do not spawn agents. No network. Finish inside 10 minutes.

ANSWER, each with file:line evidence
Q1. After the change, is there ANY path by which a GLOBEX_VWAP_FADE_SHORT fire or a GRIND_UP_LONG event can still send a Sim1 order (row creation as ACTIVE, `orderSweep.sweepEntries`, `sim1SwitchGate` promotion of a SHADOW row, `orderEligibility.isOrderEligible`, `grindUpShadow.decideEntry` / `considerEntries`, any exemption list such as `isSim1SwitchExempt` / `isAmtTellSimExempt` / market-mechanics exemptions)?
Q2. Do both keep logging? State what `origin_status` / `status` / `suppression_reason` the next GLOBEX_VWAP_FADE_SHORT fire and the next on-time GRIND_UP_LONG event will get, and that the rows still resolve.
Q3. What else reads `SIM_FORWARD_TEST`, `SIM1_TRADE_ROSTER` or `GRIND_UP_SHADOW.orders` and now behaves differently in a way that could break or mislead (weekly review `scripts/lib/sim1RosterReview.mjs`, `scripts/lib/simForwardTestSummary.mjs`, hidden-result lists, `scripts/fire_sim/*`, `server/public/quick-check.html`, health checks such as `server/services/detectorHealth.js`)? Only real problems.
Q4. Does any test edit in the patch weaken a check it should not (for example the broadened reason regex in the order-path scenario, or flipping `GRIND_UP_SHADOW.orders` back on inside the grind-up test file)?

REPORT: `scratch/hydrogen_queue_reports/J220.md`, at most 350 words. First line `VERDICT: SAFE TO RESTART` or `VERDICT: FIX FIRST`. Then Q1..Q4. Real defects only; "none found" where true.
