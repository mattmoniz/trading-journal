(Hydrogen HIGH) JOB J178 (Hydrogen HIGH build, user 2026-12-02: "Have hydrogen high-build it"): Edge Factory step 1, the engine hooks plus the scorer plus the 10-year retro harness. Spec: docs/EDGE_FACTORY_DESIGN_20261202.md, ALL sections. The binding amendments win in this order: 10 (the user's direction) > 9 (your J177 amendments) > 8 (10-year retro first) > 1-7. Worktree ../tj-hydrogen-J178 (branch hydrogen/J178-edge-engine) from main. You never merge. Under 180 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J178.md.

HARD RULES (on top of COMMON):
- No live / server / order-path changes. No DB writes.
- Run NO real screen or retro test: no F1 / F2 / F3 outcome is computed on real data in this job. Real-data runs are limited to identity checks that reproduce EXISTING card numbers, plus counts-only dry runs.
- Reuse the real functions (hr-022): j146 run_live_like_book / simulate_arm, flip_stale_engine, unified_account (build_context), tournament.py, setup_size_forecast.jackknife_stat, next_tests.common, backtest_unified.js (for the simulated setup universe).
  - Every new hook defaults to today's behaviour, with byte-identical output proven against the ORIGINAL code.
- Worktree data rules: symlink read-only inputs; write only worktree files (realpath check, COMMON).
- Python: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ...; at most 2 heavy processes.

BUILD
1. Engine hooks (section 9 A):
   - run_live_like_book / simulate_book gain:
     - `day_gate` override (replaces the S2 day_mask);
     - `allow_types` (lifts DEMOTED / SHADOW for named types);
     - an explicit `override_tell_exempt` flag (default False, AMT_TELL stays EXEMPT_FROZEN);
     - a shared `build_context(window_end)` reused across arms.
   - Identity: with no hooks, the output equals today's card for BOTH lines (today / as-of).
2. scripts/fire_sim/seq_scorer.py (section 9 E):
   - the paired daily difference vs the incumbent;
   - the delete-a-block jackknife t(G-1) (import setup_size_forecast.jackknife_stat's core, or factor it into a shared module and prove it identical);
   - LD-OBF one-sided reads at 60 / 120 of N_max 120 (z 2.538 / 1.662), with n_disagreed_sessions floors;
   - Holm 0.10 across concurrent arms;
   - the harm / futility check at 30 / 60;
   - jackknife_delta > 0; passes_both_directions (reuse beta_split.py);
   - SYNTHETIC calibration on AR(1) + t(4) + sparse-zero nulls, 9+ cells x 1,000 seeds, <= 66 / 1,000 two-sided at 0.05 (cv-120). Report the table.
3. scripts/edge_factory/retro.py, the 10-year harness (sections 8 and 10 B):
   - (a) F2 state builder on bars (stitched NQ / ES / ZN 1-minute, VIX / VX daily, COT), causal (cv-118): RTH and Globex separately, at the 09:25 / 17:55 ET decision times plus 240-minute blocks.
     - Target: directional expansion / fade run-over asymmetry (section 9 C).
     - A slot for RTY / DX inputs (None until supplied).
   - (b) A simulated setup universe 2016-10..2026-11 from backtest_unified.js's detectors (export the real functions, hr-022). Fires with outcomes at LIVE-like fills; strategy style (FADE / CONT) x direction x session macro-units (section 9 B).
     - Report what each detector covers and its coverage by year, including which of the user's live setup families have NO simulated counterpart (AMT_TELL, OVERNIGHT_ORDERFLOW, 500V tick setups).
   - (c) F1 macro-unit state (trailing P&L, both RIDE and FADE variants) and its CUSUM stop / restart, with thresholds derived causally per section 9 B (hr-003).
   - (d) The episode-level report (section 10 B): episodes, hit rate, entry / exit lag, P&L per episode, give-back share.
   - (e) The split machinery: screen 2016-2022, ONE confirmation read 2023-2026, BH q 0.10 over the registered grid. A refuse-to-run guard unless a prereg file with "Status: FROZEN" is passed. Do NOT run it.
4. --dry for the harness: counts only (simulated fires per year / unit, F2 decision points per session, disagreement rates vs always-on and vs S2 for each grid arm), with NO outcome aggregation.

VERIFY (verbatim):
a. The engine identity tests (both card lines).
b. The seq_scorer synthetic calibration table.
c. retro.py --dry counts, plus the simulated-universe coverage table.
d. Unit tests for the CUSUM stop / restart on synthetic regime-switch series (it detects planted switches; the false-stop rate meets the target).

REPORT:
- First line DONE / PARTIAL / BLOCKED.
- The branch and the commits ("Co-Authored-By: Gemini Hydrogen").
- The numbers.
- Questions for Claude.
- Claude then writes the F1 / F2 / combined retro prereg (the grid), has it checked, and runs the retro.
