(Hydrogen HIGH) JOB J73: REVIEW-ONLY check of Claude's R1 test (the user's exact 500V Ratio band + ROC strength on real fires). Claude 2026-11-25. Under 40 minutes. No worktree; write only the report. You may recompute from the saved rows; do not read new windows.

User: "have it check your work"; "Continue on with whats left to check."
- Prereg: docs/R1_RATIO_ROC_GATE_PREREG_20261125.md (look 537, before the run).
- Code: scripts/vx_flow/r1_ratio_roc_gate.py (uses scripts/vacuum_sim/depth_sessions.py: depth_sessions(), ratio_z(F, cont, 'ALL'); F['etr'], F['zroc'] from v2.feats; fires from scripts/vx_flow/vix1d_routing.py load_fires()).
- Log: scratch/r1_ratio_roc_gate.log; rows scratch/r1_ratio_roc_rows.parquet; report reports/r1_ratio_roc_gate_explore_2026-11-25.json.
- Headline: 65 depth sessions, 4,626 fires. Fades: WALL (Ratio z <= -1.5) with ETR_LOW + ROC controls: RTH -$0.11 (p 0.97, 405 flagged), Globex +$13.09 (p 0.47, 37 flagged; without the ETR control +$15.77, p 0.18, thirds +33.8 / +6.7 / +15.6). ROC_AGAINST fades: RTH -$1.12, Globex +$8.20 (n.s.). Claude's diagnostic: corr(Ratio z, ETR z) = 0.91 in both sessions (the user's Ratio band is mostly volatility, as J52 found); WALL-only (not ETR_LOW) fades RTH +$1.81 (n 119), Globex +$12.69 (n 13).

Check (report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J73.md):
1. Plain-English verdict (3-5 lines) for the user.
2. Correctness, file:line: bar alignment (fired_at -> seconds since 18:00 of the previous day vs P['en']; only bars at or after n0 and ending <= fired_at; cv-118), the Ratio and band match the user's notes (EMA10 TR / EMA10 bid+ask depth, 50-bar SMA +- 1.5 sd; ROC10 +- 2.0 sd), ETR_LOW definition, the weighted day-block bootstrap (it skips draws with no flagged fire - bias?), Holm, early-close days, Globex bars from the previous session joined by v2.continuous.
3. Recompute the two primary coefficients from the parquet independently.
4. Is anything here worth a forward tag (e.g. Globex fades at a WALL, or WALL-only), or should R1 be parked? Say plainly given n = 37 / 13.
5. Anything else Claude got wrong.
