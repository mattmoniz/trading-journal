JOB J171 (Hydrogen Medium build): the row-241 test, "Does the Move-Size Forecast tell which of the user's setup fires pay?", exactly as FROZEN in docs/SETUP_SIZE_FORECAST_HISTORY_PREREG_20261202.md. Section 7 (the Opus critique amendments) is BINDING and supersedes sections 1-6 where they conflict; read the whole file first. Worktree ../tj-hydrogen-J171 (branch hydrogen/J171-setup-size) from main. You never merge. Under 120 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J171.md.

HARD RULES (on top of COMMON):
- YOU MUST NOT RUN THE LOOK. Never print, aggregate or save any setup dollar figure split by the forecast (BIG / QUIET or any tercile). Claude runs the one look after auditing your build.
- NO real setup dollar is read by anything you run. The calibration selftest (section 7 F) uses SYNTHETIC outcomes on the real fires' labels / strata / dates; log it tests = 0 (common.log_look('setup_size_forecast', 'J171 calibration selftest (synthetic outcomes)', 'selftest', tests=0, extra={'family': 'setup_size_forecast_20261202', 'prereg': 'docs/SETUP_SIZE_FORECAST_HISTORY_PREREG_20261202.md'})). The old within-date permutation selftest is FORBIDDEN (it previews the result, section 7 F).
- Blind SIM_FORWARD_TEST streams: counts only. Assert the count of blind fires after their start date. Expected 0; report it.
- Reuse the real functions (hr-022):
  - fire universe: scripts/fire_sim/unified_account.build;
  - the stratified statistic and bootstrap: scripts/stat_model/next_tests/t4_judge.stratified and next_tests/common;
  - the forecast: scratch/stat_model/v3/t5a_preds_NQ.parquet pred_model joined to events_NQ.
  - Identity proofs compare against the ORIGINAL code's output (COMMON).
- Worktree data rules as J167 / J169: symlink read-only inputs; every written file is a regular worktree file (realpath check).
- Python: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ...

BUILD: scripts/stat_model/next_tests/setup_size_forecast.py
- --dry (no dollars):
  - population counts by session / family / origin / month;
  - the blind-fire assert;
  - forecast coverage and age;
  - pct_hour (and pooled pct60) distribution;
  - BIG / QUIET counts per stratum;
  - the fixed stratum set (setup_type x direction x session x month; section 7 D: no minimum size) and how many strata have both arms;
  - fold check: every forecast used comes from fold 2026 (trained before 2025-12-14).
- --calibrate: section 7 F exactly. 9 cells (phi in {0, 0.5, 0.8} x between-day share in {0.02, 0.05, 0.10}) x 200 seeds, Student-t(4) noise, block lengths L in {5, 10, 20}. Accept L iff every cell rejects <= 17 / 200 at 0.05 two-sided. Write scratch/stat_model/next_tests/setup_size_forecast_calibration.json with the chosen L (the look reads it). Also report the planted-shift power at delta 0.05 / 0.10 / 0.15 sd in the 0.05-share, phi 0.5 cell.
- The combined B0 replay for section 7 G: the rule as ONE more stand-down inside UA.build's live-like engine with every live gate (hr-073; read docs/TRADE_PREVENTION_REGISTER.md). Reuse the engine; do not re-implement gates. Build and unit-test it on SYNTHETIC labels only (e.g. all fires BIG -> identical to the base replay; a dummy label removes exactly those fires). It is run with the real rule only inside --look.
- --look (refuses unless the prereg status line starts with "Status: FROZEN" and --i-am-claude is passed): logs tests = 1 FIRST, then computes the PRIMARY and every reported item, and writes scratch/stat_model/next_tests/setup_size_forecast_look.json. Do NOT run it.
- Implement every reported item and control in section 7 (placebo, realised-vol split, etc.) so the look is a single run.

VERIFY (verbatim output):
a. --dry, full output.
b. --calibrate: the per-cell rejection table, the chosen L, and the power figures.
c. Unit tests: the B0-replay stand-down identities above, and the statistic on SYNTHETIC fires with a planted BIG-minus-QUIET difference: it is detected, and the sign is right.
d. A causality assert: every attached event decision_ts <= floor(fired_at), on the same trade date, within 120 min; every pct_hour reference event is from earlier sessions.

REPORT:
- First line DONE / PARTIAL / BLOCKED.
- The branch and the commits ("Co-Authored-By: Gemini Hydrogen").
- The verbatim numbers.
- The look id.
- Questions for Claude.
