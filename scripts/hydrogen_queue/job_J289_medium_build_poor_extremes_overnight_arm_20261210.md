# J289 (Hydrogen Medium, worker build): add the REPORTED-ONLY overnight arm to `scripts/edge_plan/poor_extremes_touch_target.py` (register row 438). Build, selftest, outcome-free dry, report. Do NOT run the `run` stage.

Read `docs/POOR_EXTREMES_TOUCH_AND_TARGET_PREREG_20261210.md` in full, especially Addendum 1 and Addendum 2 point 5 (the spec). You built this script in J288; Claude since changed it (resolution floor `resolvable()`, power formula, Russell, H2 dropped, H1 alpha 0.10): read the current file and do NOT undo or alter any of that.

## Hard rules
- EXCEPTION to the first COMMON rule, this job only: no worktree, no branch, no git command that changes anything. Edit ONLY `scripts/edge_plan/poor_extremes_touch_target.py`; outputs only under `scratch/edge_plan/poor_extremes_touch_target/`.
- All existing date guards stay; nothing after 2023-03-06 loaded. Everything through `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ...` in the FOREGROUND with a timeout. No pip, network, LLM calls or DB.
- You run `selftest` and `dry` only. NEVER `run`.

## Build
1. `classify_overnight_tpo(...)`: the session's 18:00-09:30 ET minutes in 30-minute periods; ACTIVE periods = 18:00-21:00 and 03:00-09:30 ET (19 periods). Overnight high = max high over ALL overnight minutes; if it printed outside an active period -> not a candidate (count it). POOR = >= 2 active periods whose high is within tol of it (tol = max(tick, 0.010 x ADR20) and the session must pass `resolvable()`); CLEAN = exactly 1 active period within tol AND the second-highest active-period high is >= 0.02 x ADR20 below; else AMBIG. Mirror for lows. ADR20 = the same RTH ADR20 the script already uses for that session.
2. Feed these candidates into the SAME H1 touch / outcome machinery (first touch from 09:30 of the same session through D+5, repair, gap-through exclusion, k = 0.15 x ADR20, same-bar both = against, 15:59 MTM capped, R scores, strata). Mark events `arm = "OVERNIGHT"`; the RTH H1 events must be byte-for-byte unchanged (prove it: dry H1 counts and MDE identical to before, 1347 / 189 / 1158 / 0.2131).
3. `dry` adds: overnight POOR / CLEAN / AMBIG per side per market per year, extremes outside active hours, touches by stratum, dropped counts. No outcome.
4. `run` adds (built, not run): a reported-only `overnight_arm` block (counts, POOR - CLEAN stratified mean R, its own block bootstrap one-sided p, by market). It never enters Holm, the gate, or the verdict. The look stays tests=1.

## Selftest additions (each must be able to fail)
Active-period masking (a flat top made only of 22:00-02:59 periods is NOT poor; one at 18:30 + 19:00 is); extreme outside active hours -> not a candidate; an overnight candidate's walk starts at 09:30 (no earlier touch); RTH H1 events unchanged on the existing synthetic sessions. All previous selftests still pass.

## Report (under 50 lines, scratch/hydrogen_queue_reports/J289.md)
Selftest tally, the RTH-H1 unchanged proof, the overnight dry table (compact), every AMBIG choice.
