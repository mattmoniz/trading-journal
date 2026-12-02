JOB J172 (Hydrogen Medium build): implement row-241 SECTION 8 (the delete-a-block jackknife) in the J171 code, then re-run the calibration. Spec: docs/SETUP_SIZE_FORECAST_HISTORY_PREREG_20261202.md section 8 A-G plus the reference-value table that follows it. Section 8 is BINDING. Continue on the EXISTING worktree /home/mmoniz/tj-hydrogen-J171, branch hydrogen/J171-setup-size: first merge main into it (git merge main), then commit on top. You never merge into main. Under 120 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J172.md.

HARD RULES (as J171, still binding):
- YOU MUST NOT RUN THE LOOK. No real setup dollar is read by anything you run.
- The calibration uses synthetic outcomes only. Log it tests = 0 with the J171 log_look call, label 'J172 jackknife calibration (synthetic outcomes)'.
- Identity proofs compare against the ORIGINAL code's output, here Opus's reference values. Never adjust them to match. If the population (fires / sessions / strata) differs from 9,276 / 101 / 886, STOP and report it.
- Worktree data rules as J171.

BUILD (scripts/stat_model/next_tests/setup_size_forecast.py)
1. jackknife_stat(df, val_col, G=20):
   - sessions sorted;
   - numpy.array_split into G contiguous blocks;
   - T_-g = the existing 7 D stratified_stat point estimate on the fires outside block g (weights recomputed, strata missing an arm dropped);
   - V = (G-1)/G x sum (T_-g - mean)^2; SE = sqrt(V); t = T/SE;
   - p = 2 x P(t_{G-1} > |t|) (scipy.stats.t);
   - 95 % CI; MDE = (t_0.975 + t_0.80 at G-1 df) x SE;
   - fail closed (NOT SHOWN) if any T_-g is undefined or SE == 0.
   G = min(20, floor(sessions / 5)). If G < 8: point estimate and SE only, labelled "uncalibrated, no p" (8 C).
2. PRIMARY and every stratified figure in sections 3 / 7 H use jackknife_stat.
   - Reported beside the PRIMARY: the old 5-day MBB p (labelled "miscalibrated, look 765"), the G = 25 jackknife, the boundary-shifted G = 20 partition (first block = 8 sessions), and max |T_-g - T| / SE.
   - The combined B0 replay keeps its 5-day MBB (a daily series, 8 C).
3. --test adds the reference check: on the scored population with sim_y(phi=0.5, share=0.05, seed) for seeds 550000-550002, reproduce T, SE_JK and p to 1e-8 (the table in the prereg).
4. --calibrate per 8 D:
   - 9 grid cells plus 3 stress cells (heteroskedastic strata exp(0.7 z_s), phi 0.5 / share 0.05; a stratum x session effect with 0.10 of var(y) on top of phi 0.5 / share 0.05; the day effect sign-flipped for CONTINUATION fires, phi 0.8 / share 0.10);
   - 1,000 FRESH seeds per cell with the seed formulas in 8 D;
   - ACCEPT iff every cell rejects <= 66 / 1,000 at two-sided 0.05;
   - report cells below 30 / 1,000, and power at delta 0.05 / 0.10 / 0.15 sd in the phi 0.5, share 0.05 cell;
   - write scratch/stat_model/next_tests/setup_size_forecast_calibration.json, with ACCEPT and the method 'jackknife_G20'.
5. --look refuses unless that calibration file says ACCEPT with method jackknife_G20. It still also needs Status: FROZEN and --i-am-claude.

VERIFY (verbatim):
a. --test: the reference table, ours vs Opus's, with the max abs diff.
b. --calibrate: the 12-cell table, ACCEPT or not, and the power figures.
c. --dry unchanged (population 9,276 / 101 / 886).

REPORT:
- First line DONE / PARTIAL / BLOCKED.
- The commits ("Co-Authored-By: Gemini Hydrogen").
- The verbatim numbers.
- The look id.
- Questions.
