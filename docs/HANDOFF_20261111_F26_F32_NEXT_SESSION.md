# Handoff, 2026-11-11 ~08:10 ET (user clearing context): F26 + F32 in progress, F06 live, verification PENDING

Read this, then docs/OPEN_THREADS.md (top entries), docs/FABLE_AUDIT_REVIEW_20261110.md (BUILD LOG), CLAUDE.md (cv-115/116/117).

## State of the server vs the files
- LIVE (restart 07:42 ET): F06 shadow persistence (`persistShadowCandidates` above the `if (!active)` early return, forceShadow = SHADOW only), F33 import moves, everything from the 22:30 restart.
- ON DISK, NOT LIVE (needs the next restart, broker flat, outside RTH, re-arm is automatic on the sim profile): F26 (`server/services/strategyOrderCore.js`; amtTellOrders/vacuumLiveOrders/turnSignalOrders now use it), F32 step 2 (`runDetectionCycle()` returns `{status, body}`; route handler calls it), `server/services/shadowPersister.js` (verbatim move of the persister, closure wrapper in acd.js), `server/db.js` `setQueryInterceptor`.
- Do NOT restart until the replay validation below passes on RTH recordings.

## Golden replay (new, scripts/replay/, rule cv-117)
- `node scripts/test_replay_golden.mjs` replays every recording in scratch/replay_golden/ against the current route code (no DB, frozen clock, writes suppressed). `--route`/env REPLAY_ROUTE replays against another copy of the route file.
- Recording: scratch/replay_golden/20261111_0756_globex.json exists (Globex, 2 writes, passes on all three code copies). A background scheduler `REPLAY_ROUTE=server/routes/acd_golden.js scripts/replay/record_schedule.sh 0940 1035 1135 1335 1500` writes RTH passes into scratch/replay_golden/ (log scratch/replay/schedule_20261111.log). If the clear killed it, re-run it (it records with the frozen pre-refactor snapshot).
- TEMP FILES (untracked, delete when done): server/routes/acd_golden.js (snapshot = acd.js after F06 + F33, BEFORE F32 step 2 and the persister move: the golden reference), server/routes/acd_prevF06.js (acd.js before F06: replay it to show F06 added ONLY SHADOW inserts).

## To do, in order
1. When RTH recordings exist: `node scripts/test_replay_golden.mjs` (current acd.js) must show 0 decision differences on every recording; also `REPLAY_ROUTE=server/routes/acd_prevF06.js node scripts/test_replay_golden.mjs` should show diffs = added `INSERT INTO active_setups ... SHADOW` writes only (that is F06's effect). Any other diff = a bug in step 2 / the persister move: fix before any restart.
2. The 10:00 ET F06 check output: /tmp/claude-1000/-home-mmoniz-trading-journal/16cc42fd-b2a4-4fbb-b631-aa67a3e65b41/scratchpad/f06_check.out (background script f06_check.sh, written by the previous session, NOT scratch/replay; rows with SHADOW_CAUSE `NO_ACTIVE_SLOT_PERSIST`, no unexpected ACTIVE rows, errors). Confirms F06 live.
3. After 16:00 ET with a flat broker: `systemctl --user restart trading-journal-server.service`, verify one process, `/api/sierra-chart/status` armed, journal clean; then watch the first tell/vacuum/turn fire (F26 is unit-tested only; no live fill has gone through it).
4. Delete acd_golden.js / acd_prevF06.js (STILL TO DO, only after step 1 passes). DONE 08:20 ET: ARCHITECTURE.md rows (strategyOrderCore.js, shadowPersister.js, scripts/replay/); OPEN_THREADS already carries the F26/F32 entry. regenerate nothing in schema.
5. (Now recorded as OPEN_DECISION `vacuum_like_matches_turn_types_20261111`, 08:20 ET.) Open finding to decide: vacuumLiveOrders reconcile uses LIKE 'VACUUM\_EXP\_%' which also matches the turn-signal types VACUUM_EXP_TURN_* (and turn's double-entry check likewise): a turn misfire can pause vacuum. Kept identical in the refactor on purpose.
6. F32 steps 3-8 remain (one inputs loader, decisions as data, extract families one at a time, selection/gates, separate timers, backtests on the same detect()); each step is validated by test_replay_golden.mjs.

Still needing the user (decision fable_audit_followups_user_20261110): F16 P&L rule, Anthropic credits, rotate_logs.sh crontab line, EMPTY live roster, F19 commit.

## STATUS 09:45 ET (replay validation, first RTH result)
- HARNESS FIX: the first RTH recording (09:40) could not replay: a random `cluster_touch_id` UUID (`randomUUID` imported by name in acd.js/acdShared.js) changed the INSERT's hash, so replay answered the fake row id 1 instead of 900000002 and four follow-up UPDATEs differed (10 diffs, all from that one UUID; the SQL was identical). Fixed in `scripts/replay/lib.mjs` `freezeClock()` (deterministic UUID counter, `syncBuiltinESMExports()`); the unusable recording is in `scratch/replay_golden_unusable/`. The scheduler's later passes (10:35, 11:35, 13:35, 15:00) use the fixed lib.
- RESULT: new RTH recording `scratch/replay_golden/20261111_0943_rth.json` (recorded against acd_golden.js, 8 suppressed writes incl. one active_setups INSERT + 4 shadow UPDATEs, status 200): current `server/routes/acd.js` (F06 + F33 + F32 step 2 + shadowPersister move) replays it with 0 decision differences, 0 unrecorded reads; also the Globex recording; the golden snapshot itself and `acd_prevF06.js` also pass.
- NOT YET SHOWN: F06's own effect. The 09:43 pass had an ACTIVE candidate, so the no-active-candidate (forceShadow) path never ran, which is why prevF06 matches. Need a recording from a poll with NO active candidate: expect the current code to differ from prevF06 by added `INSERT INTO active_setups ... SHADOW` writes only. Check each later recording with both routes.
- Still one RTH pass only. Do NOT restart on this alone: wait for at least the 10:35 and 11:35 passes (and a Globex pass after 18:00 if it can be recorded) to replay with 0 differences, then restart after 16:00 with a flat broker.


## STATUS 15:22 ET (replay validation, all five scheduled RTH recordings)
- `node scripts/test_replay_golden.mjs` on current `server/routes/acd.js`: 6 of 6 recordings (07:56 Globex, 09:43, 10:35, 11:35, 13:35, 15:00) replay with 0 decision differences, 0 unrecorded reads.
- Against `acd_prevF06.js`: 07:56 and 09:43 identical; 10:35, 11:35, 13:35, 15:00 differ only by writes present in the recording and absent before F06 (no write missing the other way): one `BRACKET_BREAKOUT_LONG` SHADOW insert per pass, its `SHADOW_CAUSE NO_ACTIVE_SLOT_PERSIST` gate-log row, its cluster id and four shadow-column updates, and gate-log rows `RISK_CHECK_SHADOW` (A_DOWN_WEAK, C_PAIRED_SHORT) and `REFIRE_COOLDOWN_SHADOW` (VWAP_MAGNET_SHORT). That is F06's intended effect.
- Step 1 of the validation is therefore PASSED for RTH. Still open: a Globex recording after 18:00 (optional extra), the restart itself (user go, broker flat, after 16:00), then delete acd_golden.js / acd_prevF06.js.

## STATUS 2026-11-12 03:03 ET (restart done, temp files deleted)
- Before the restart (01:26 ET): `node scripts/test_replay_golden.mjs` 6 of 6 with 0 decision differences; `node scripts/test_order_path_harness.mjs` 22 passed, 0 failed.
- Broker flat (the last liquidity pull position closed 02:58:41 ET; exit FILLED, stop CANCELED). `systemctl --user restart trading-journal-server.service` at 02:59:28 ET. One `node server/index.js` (pid 3481181). Switch auto-re-armed at 02:59:34 after a clean reconciliation (0 orders, 0 positions). No error line in the journal since.
- Step 4 done: `server/routes/acd_golden.js` and `server/routes/acd_prevF06.js` deleted. New recordings now use the current `server/routes/acd.js`.
- STILL OPEN: the first tell / liquidity pull / turn order through `strategyOrderCore.js` (entry, stop, exit, one-working-stop) had not happened when this was written; its check is recorded in the top entry of `docs/OPEN_THREADS.md`. The optional Globex recording after 18:00 was not made. F32 steps 3 to 8 remain.

## STATUS 2026-11-12 06:06 ET (first live order through strategyOrderCore.js)
- Liquidity pull event 121 / setup 163333 (Globex long, 04:33:47 ET): market entry FILLED 28288.50, one real stop placed at 28234.35, stop FILLED 28235 at 06:01:27 (fill check MATCH), setup RESOLVED with `actual_pnl` -110.3, reconciliation clean (0 orders, 0 positions), switch armed, no error line; log sequence identical to the last trade on the old code.
- Not yet seen live on the new core: a timed 30-bar exit (market EXIT + stop cancel), a tell order, a turn order. Check the first of each.
