(Hydrogen MEDIUM) JOB J88: BUILD phase 2, the in-the-moment per-signal skip model (hr-031 phase 2a; explore only; ONE ledger look). Claude 2026-11-25. Worktree: git worktree add ../tj-hydrogen-J88 -b hydrogen/J88-signal-skip ; FOREGROUND with hard timeouts; under 150 minutes. No live edits, no restart, no nightly.sh / onoffShadowSummary.mjs edits, DB read-only except the ONE look insert.

Spec = the High design in scratch/hydrogen_queue_reports/J87.md (sections 2-7, build brief section 7: files, 9+ poison tests, report tables) PLUS the amendment in scripts/hydrogen_queue/J87_amendment_ratio.md (the user's 500V real-depth Ratio: z vs rolling, |z| >= 2 band flags, 5-bar z change as speed, a volatility-residualised ratio z; has_depth flag; report the model with and without ratio features; add a poison test that the ratio z at fire time uses only depth bars closed before floor(fired_at) - 1 min).

Claude's answers to J87's open questions:
1. Primary arm = WITHIN_UNIT_Q (p_skip >= the training-fold Q85 within unit_dir). E_DOLLARS and P2_GBM_DOLLARS are secondary challengers. Freeze q = 0.85 in the prereg before the run.
2. P2_GBM_DOLLARS: target winsorized at training-fold P01/P99, squared_error loss.
3. TOD buckets: 15-min, separate RTH / GLX. Check num_trades coverage over 2026-06-15..2026-11-24 first and report it; fall back to volume only where num_trades is 0 or NULL, with a flag column.
4. Build --shadow-latest (writes scratch/onoff_journal/signal_skip_tags.jsonl, idempotent by id, no P&L printed) and run it once for the last completed session; do NOT wire nightly.sh (Claude wires it after the audit).

Order: (1) WRITE docs/SIGNAL_SKIP_ML_PREREG_20261125.md and COMMIT it on your branch BEFORE any outcome read; (2) code + tests, run tests, all pass; (3) --run-explore logs ONE look (family 'signal_skip_ml_20261125', kind EXPLORE, window '2026-07-09..2026-11-24', tests = number of counted arms, prereg path) then runs; (4) --shadow-latest once.
Report scratch/hydrogen_queue_reports/J88.md (MAIN repo path): DONE / PARTIAL / BLOCKED, branch, plain-English 6-line summary in three buckets (works / doesn't work with enough data / can't tell yet), the J87 report tables, with-vs-without-ratio comparison, verbatim test output, num_trades coverage. Do not merge.
