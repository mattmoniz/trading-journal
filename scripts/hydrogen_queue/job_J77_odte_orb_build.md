(Hydrogen MEDIUM) JOB J77: BUILD the ODTE_ORB Sim1 live order path in a worktree (hr-031 phase 2). Claude 2026-11-25. FOREGROUND only, a hard timeout on every command, print progress. Under 120 minutes.
Worktree: git worktree add ../tj-hydrogen-J77 -b hydrogen/J77-odte-orb ; no node_modules symlink (install or reuse per COMMON.md rules). NEVER restart the server, never touch the live DB except read-only SELECTs, place no orders, do not merge.

Spec: docs/ODTE_ORB_SIM1_FORWARD_PREREG_20261125.md (frozen rules + Amendment 1) and the design scratch/hydrogen_queue_reports/J76.md (sections 1-3 and the build brief in section 5, copied below). Follow the design exactly; where the design and the prereg disagree, the prereg wins; anything unclear -> STOP and report, do not improvise.

Deliver: the module server/services/odteOrbOrders.js, the cv-076 five-place wiring, setupTypes.js classification, the pre-market CBOE ingest schedule (inside the server's existing job scheduling, not crontab), fire_sim blind masking for ODTE_ORB_, unit tests for every pure function, and the harness scenarios in scripts/test_order_path_harness.mjs (try1 stop -> try2; cap skip; timed exit incl. early close; restart mid-trade; missing VIX1D -> no trade; opposite position -> SHADOW). Run: node scripts/test_order_path_harness.mjs (scratch 'harness' schema only), the new unit tests, npm run lint:frontend if any frontend file changes, and node --check on every edited server file. Report scratch/hydrogen_queue_reports/J77.md (MAIN repo path): first line DONE / PARTIAL / BLOCKED, branch, files changed, verbatim test output, open questions.

--- J76 section 5 build brief ---
## 5. Build Brief for Hydrogen MEDIUM Worker

- **Worktree:** `git worktree add ../tj-hydrogen-J77 -b hydrogen/J77-odte-orb-live` (or assigned job slug; never edit main working tree, never restart server/services, never arm DTC, never touch live DB tables except read-only `SELECT`s / rolled-back dry-runs / `harness` schema).
- **Files to create/edit:**
  1. **Create `server/services/odteOrbOrders.js`:** `ODTE_ORB_ORDERS`, `createStrategyService` shell, `pct_trailing(60)` parity against `scripts/vx_flow/daily_doors.py:61`, holiday-aware `expectedPriorTradingDate` (`marketCalendar.js`), `09:25 ET` fail-closed `SERVER_ERROR` (`scratch/server_errors.jsonl`) + `amt_tell_alarms`, completed-bar OR (`09:30..09:59`, `09:59` present, `>= 25` bars, single contract), `10:00..15:30` breakout scan (`ts < date_trunc('minute', NOW()::timestamp)`), DB-rebuilt 2-tries + `$500` broker-truth cap, `SHADOW` logging on non-flagged/cap/stepdown/opposite-busy (`cv-125`), `syncExits` on `STOP` fill & `expires_at` (`RESOLVE_SQL`), `reconcile` (`checkStuckActive`-equivalent / `checkGenericResolution` / `checkUnflattened` / `checkDoubleEntry`).
  2. **Edit `server/index.js`:** Start `startOdteOrbOrders()` at ~line 807; add Mon–Fri `08:45 ET` (and `09:05 ET` conditional retry) `ingest_cboe_iv.py --db` schedule (or document if Claude owns cron).
  3. **Edit `server/config/setupTypes.js`:** Add `'ODTE_ORB_'` to `DESIGNED_TIMEOUT_EXIT_PREFIXES` (line 729), `ODTE_ORB_PREFIX`/`isOdteOrbType` into `isAmtTellSimExempt` (lines 736–742), `'ODTE_ORB_'` to `MARKET_MECHANICS_PREFIXES` (line 748), `'ODTE_ORB_LONG'/'SHORT'` to `CONTINUATION_TYPES` (line 181).
  4. **Edit `server/services/sierraChart/orderSweep.js`:** Add `'ODTE_ORB_'` to `MARKET_ENTRY_PREFIXES` (line 152).
  5. **Edit `server/services/resolveSetups.js`:** Add `ODTE_ORB_` to `needsBars` skip (line 121) and target-less custom branch (line 433; use `ts >= $1` on `ODTE_ORB_` so entry-bar stops on `SHADOW` rows match `odte_orb.py:39`).
  6. **Edit `server/services/setupExpiry.js`:** Add `|| row.setup_type.startsWith('ODTE_ORB_')` to `structurallyInvalidateSetups` (line 218).
  7. **Edit `server/services/strategyOrderCore.js`:** Add `OR setup_type LIKE 'ODTE\\_ORB\\_%'` to `isBusyAcrossFamilies` (line 31).
  8. **Edit `scripts/sim1_stepdown.mjs`:** Add `'ODTE_ORB_LONG', 'ODTE_ORB_SHORT'` to `STATIC_MM_CANDIDATES` (line 46).
  9. **Edit `scripts/fire_sim/extract_fires.mjs` (line 72 -> `TIMED_STOP_EXPIRY`), `lag_classify.mjs` (line 11 -> `SIDECAR_PREFIXES`), `simulate_fires.py` (`(-1e9, 1e9)` market entry per `cv-126`), `leaderboard.py` (blind-mask `ODTE_ORB_` until read).**
  10. **Edit `scripts/test_invariants.mjs`:** Update check `[26]` regexes cleanly and add `ODTE_ORB_` wiring verification.
  11. **Create `scripts/test_odte_orb_orders.mjs`:** Unit tests (OR calc, `pct_trailing(60)` parity vs `daily_doors.py`, Try 1/Try 2/non-stop exit, $500 cap, VIX1D missing/holiday, `VARCHAR(20)/(30)` bounds, Sim1-only exemption + `SIM1_STEPDOWN` block) + rolled-back `active_setups` `buildInsert`/`RESOLVE_SQL` schema dry-run.
  12. **Edit `scripts/setup_order_path_harness.sh` + `scripts/lib/orderPathHarnessEnv.mjs` (add `amt_tell_alarms` to `harness` or intercept it) + `scripts/test_order_path_harness.mjs`:** Add the 5 scenarios in Section 3, each asserting `inv(ctx.fake)`.
- **Foreground verification commands (all synchronous, with timeouts):**
  - `for f in server/services/odteOrbOrders.js server/index.js server/config/setupTypes.js server/services/sierraChart/orderSweep.js server/services/resolveSetups.js server/services/setupExpiry.js server/services/strategyOrderCore.js scripts/sim1_stepdown.mjs scripts/fire_sim/extract_fires.mjs scripts/fire_sim/lag_classify.mjs scripts/test_odte_orb_orders.mjs scripts/test_order_path_harness.mjs scripts/test_invariants.mjs; do node --check "$f" || exit 1; done`
  - `timeout 60 node scripts/test_odte_orb_orders.mjs`
  - `timeout 60 ./scripts/setup_order_path_harness.sh && timeout 120 node scripts/test_order_path_harness.mjs`
  - `timeout 60 node scripts/test_amt_tell_orders.mjs && timeout 60 node scripts/test_vacuum_live_orders.mjs && timeout 60 node scripts/test_turn_signal_orders.mjs`
  - `timeout 60 node scripts/test_live_roster.mjs && timeout 60 node scripts/test_sim1_stepdown.mjs`
  - `timeout 120 node scripts/test_invariants.mjs`
  - `scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/test_fire_sim.py`

## Open Questions for Claude
