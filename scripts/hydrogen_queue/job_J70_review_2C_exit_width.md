(Hydrogen HIGH) JOB J70: REVIEW-ONLY check of Claude's door 2C test. Claude 2026-11-24. Under 45 minutes. No worktree: write only the report. Do not re-run simulations on new windows; you MAY re-read the saved per-fire rows (scratch/fire_sim/vix1d_exit_width_rows.parquet) and recompute statistics from them to verify Claude's numbers.

User (verbatim): "Yep and have it check your work" (for J69's rank-1 test).

## What Claude did
- Prereg: docs/VIX1D_EXIT_WIDTH_2C_PREREG_20261124.md (look 534, written before the run).
- Code: scripts/fire_sim/vix1d_exit_width.py (reuses globex_exit_variants.py J20 helpers: compute_a1_scaled_geometry, load_lag_classification, store / fills / fire_sim; and scripts/vx_flow/daily_doors.py for the VIX1D / VIX terciles and O1 / O3).
- Results: reports/vix1d_exit_width_explore_2026-11-24.json, log scratch/vix1d_exit_width_run.log, per-fire rows scratch/fire_sim/vix1d_exit_width_rows.parquet.
- Headline: RTH W - A0 +$0.14 / fire (CI90 -0.67..0.93, p 0.78, permutation p 0.78, 6,741 fires, 95 days); Globex -$0.53 (-3.06..2.05, p 0.71, perm p 0.72, 1,872 fires). Both FAIL. Sanity (Claude): 82-97% of fires end differently under W, so scaling was applied; mean factors LOW 0.82, MID 0.92-0.97, HIGH 1.19-1.23; Globex LOW narrowing -$4.0 / fire (n.s.).

## Check (report: /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J70.md)
1. Plain-English verdict first (4-6 lines).
2. Correctness, file:line: causality of m(day) (only dates < session_date? does daily_doors.prepare / pct_trailing leak?), tercile assignment for Globex fires (session_date vs the prior close used by row 163), geometry scaling (entry reference for wide / market entry zones; stop-target ratio preserved), LIVE band / delay use, expiry handling, clean-population filters and blind-stream masking, the bootstrap and the permutation placebo (does permuting labels across days with each day's own three factors give a valid null?), top5_share (printed 4.09 for RTH: meaningless when the total is near zero, as in row 159), Holm.
3. Recompute the two headline means and one CI from the parquet independently (different code path) and say if they match.
4. Appropriateness: is 'scale both stop and target by the expected range ratio' a fair test of 'use row 163 for exits'? What would a better consumer test be (asymmetric: widen stop only; target only; time-stop; skip HIGH days; size), and which ONE is worth a counted test next, given that symmetric scaling of a near-zero-EV population mostly scales P&L variance?
5. Anything else Claude got wrong.
