(Hydrogen HIGH) JOB J71: REVIEW-ONLY check of Claude's door 2D (target-only widening on high-0DTE days). Claude 2026-11-24. Under 40 minutes. No worktree; write only the report. You may recompute statistics from the saved rows; do not run new simulations or read new windows.

User (standing request today): "have it check your work". This test is your J70 pick.

- Prereg: docs/VIX1D_TARGET_ONLY_2D_PREREG_20261124.md (look 536, written before the run).
- Code: scripts/fire_sim/vix1d_target_only.py (built from scripts/fire_sim/vix1d_exit_width.py after your J70 fixes).
- Log + results: scratch/vix1d_target_only.log, reports/vix1d_target_only_explore_2026-11-24.json, rows scratch/fire_sim/vix1d_target_only_rows.parquet.
- Headline: HIGH-day fires, T - A0: RTH +$0.16 (CI90 -1.28..1.54, p 0.84, centred perm p 0.89, 2,871 fires / 33 days); Globex +$0.84 (-2.40..3.71, p 0.64, perm p 0.87, null mean +$1.09; the farther target helps ~+$1 on ANY Globex night, all-days mean +1.09). FAIL both. ~35-42% of fires change outcome under the farther target.

Check (report: /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J71.md):
1. Plain-English verdict first (3-5 lines).
2. Correctness, file:line: did the J70 fixes carry over (per-fire delay provenance, RTH 16:00 close, sealed-free calibration)? Is the target-only geometry right (target moved out by m_HIGH from the signal entry, stop untouched, clip >= 1)? Is the permutation (random sets of days of the same count, using each fire's own HIGH-factor widened target) a valid null for 'high-0DTE days specifically'? Bootstrap and Holm.
3. Recompute the two headline means from the parquet independently.
4. Is the Globex 'farther target helps on any night (~+$1.09)' worth anything? Compare with J21 (wider Globex targets: 2R / 3R / next level, look 454, NOT SHOWN) before suggesting a test; say plainly if it is noise.
5. Anything Claude got wrong; and whether the 0DTE-for-exits question should now be closed.
