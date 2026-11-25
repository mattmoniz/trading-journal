(Hydrogen HIGH) JOB J90: REVIEW-ONLY pass (hr-031 phase 3) of J89, the Sim1 switch gate (branch hydrogen/J89-sim1-switch, worktree ../tj-hydrogen-J89, brief scripts/hydrogen_queue/job_J89_sim1_switch_gate_build.md, report scratch/hydrogen_queue_reports/J89.md). Claude is away until Sunday 2026-11-29 14:00 ET and audits then. Do NOT merge, deploy, restart, edit crontab or touch production rows. You may run tests FOREGROUND with timeouts inside the J89 worktree.
Check and report (scratch/hydrogen_queue_reports/J90.md), plain-English verdict first (SHIP / SHIP WITH FIXES / DO NOT SHIP):
1. Real/evaluation accounts provably unchanged (DTC_AUTO_REARM_SAFE guard on EVERY new path); kill switch restores today's behavior exactly.
2. Exempt streams (A30 isSimForwardTest, ODTE_ORB, AMT_TELL, VACUUM_EXP) untouched both ways.
3. Promotion SHADOW->ACTIVE: atomic, can't double-place, can't promote a stale / expired / passed-entry / sibling / BACKFILL row; every hard safety gate (kill switch, dllGate, event blackout, checkEntryGates, dead zones, CAPITAL_EXPOSURE_OVERRIDE, STOP_SWEEP_PAUSED, stepdown) still runs on promoted rows; resolver / expiry treat promoted rows like native ACTIVE (cv-003, cv-076, cv-125); one-working-stop invariant.
4. Fail-closed on missing/stale decisions or thresholds; alarm once per session.
5. Parity: unit mapping JS vs Python >= 99.5% on all fires; off-for-day JS vs first_two_tell blocked_BASE_PLUS_RO1 agreement; re-run the parity test yourself.
6. Which session's decision is used at 18:00 Globex and 09:30 RTH, and is it written in time by nightly.sh.
7. List every fix needed as file:line + exact change. If fixes are small and mechanical, apply them on the J89 branch as a separate commit 'J90 review fixes' and re-run all tests; otherwise list only.
