(Hydrogen HIGH) JOB J181: REVIEW ONLY, the final gate before a one-shot look (stands in for the Opus xhigh check; the user put Opus extra on hold 2026-12-02). Review the merged build (main, merge of J180) and the DRAFT prereg docs/EDGE_FACTORY_RETRO_PREREG_20261202.md (all sections incl. Amendments A-D, precedence 11 > 10 > 9 > 8 > 1-7) as if you had not written J180: a fresh adversarial read. No repo edits, no commits, NO outcome computation (no --run-screen / --run-confirm, no real P&L, no F2 targets on real data; --dry, --synthetic-check and unit tests are allowed). Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J181.md. Under 90 minutes. FOREGROUND only.

Check, with file:line evidence:
1. Does the code do exactly what the prereg says, arm by arm (1-19), baseline by baseline (S2, Always-On, S2 & veto, Always-On & veto, COMB vs F1_RIDE_L10, B_TREND, B_HTF, B_LONG_ONLY, B_NQ) and PASS condition by PASS condition (screen and confirmation, per family)? List every mismatch.
2. Lookahead: anything in run_screen that reads a 2023+ fire, target or state? Anything in any arm, benchmark or conditional tag (s_lean, vix1d_high, va_ib) that uses information after the decision time?
3. One-shot integrity: can look 1 or look 2 be run twice, run on a dirty tree, run without FROZEN, or score non-survivors? Does the run from a fresh worktree of the frozen commit with symlinked scratch inputs work with the realpath / worktree guards?
4. Costs and units: $2/pt MNQ and $2 round trip (hr-005) in the simulated P&L and in B_NQ; are simulated fire P&Ls in $ per 1 MNQ?
5. Anything that would let an arm pass by construction, or make a real effect undetectable.
First line: GO / FIX FIRST (list) / NO-GO. Hard rules: COMMON.md; read-only.
