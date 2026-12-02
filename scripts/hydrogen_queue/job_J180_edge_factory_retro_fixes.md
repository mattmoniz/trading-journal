(Hydrogen HIGH) JOB J180 (Hydrogen HIGH build): implement the row-245 retro prereg amendments so the 10-year retro can run. Spec: docs/EDGE_FACTORY_RETRO_PREREG_20261202.md, ALL sections; precedence section 9 (Amendment B, adopting your J179 critique) > section 8 (Amendment A) > 1-7. Your J179 report (scratch/hydrogen_queue_reports/J179.md) holds the exact text Amendment B cites. Worktree ../tj-hydrogen-J180 (branch hydrogen/J180-retro-fixes) from main. You never merge. Under 180 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J180.md.

HARD RULES (on top of COMMON):
- NO real outcome computation: no F1 / F2 / F3 / benchmark P&L, no F2 targets on real data, no --run-screen / --run-confirm on real data. Real data only for counts-only dry runs, the coverage counts and identity checks.
- No live / server / order-path / DB writes. The ledger code paths are tested with a stub or a dry flag, never by writing research_looks.
- hr-022 reuse (backtest_unified.js detectors, adaptive_switch S2, jackknife, beta_split, look_ledger). Every change to a shared function keeps today's default output byte-identical (prove it), except the documented lookahead fixes (nl30, vwapStd fallback), whose fire-count change you report.
- Worktree data rules: symlink read-only inputs; write only worktree files. Python via scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore; at most 2 heavy processes.

BUILD (prereg section 9 B1-B10, section 8 A1-A4, section 7):
1. retro.py: three BH families; baselines per B2 (S2, Always-On, S2 & veto, Always-On & veto, COMB vs F1_RIDE_L10) and Amendment A benchmarks B_TREND, B_HTF, B_LONG_ONLY, B_NQ (the B_NQ series from NQ bars, causal); A1 own-P&L test; side-by-side table (A4).
2. G = 20 for N >= 300 in the retro scorer; extend seq_scorer calibration (B3 cells) and run it at N 1,550 and 970: report the table.
3. Placebo per B4 (mean_d; F1 calendar forward-fill; F3 minute grid; joint shift for combined arms; 200 shifts, seed 245001).
4. sim_universe.mjs / retro.py: --exclude-coil-surge (primary), causal nl30 (prior 30 sessions), causal vwapStd fallback (B5).
5. f2_state.py: GLX slice 18:00-09:29 ET; OPEN joins tol 4,320; time-based 4h / 1d returns for auxiliary roots; F2T centered scoring and the naive-persistence benchmark (B6, A3); arms 10-12, 17 (Arm 12 vote_sum >= 2) and 18-19; arm 16 veto_style_only = False.
6. RTY / DX / 6E loaders (B7): read the Sierra .scid files the user is downloading now into C:\SierraChart-DTC\Data (list: reports/edge_factory_symbols_RTY_6E_DX_plain.txt; RTYU17..RTYH27, 6EZ16..6EH27, DXZ16..DXH27; DX may carry an ICE suffix, check the actual file names) via the repo's ingest_scid / roll / stitch path (PLAUSIBLE ranges added, thin_front masked, roll_offsets). Stream per file (hr-028). If the download is incomplete when you get there, build and test on what exists and report which files were missing.
7. Coverage gate counts (no outcomes): per input, the share of screen (RTY: 2017-09-01..2022-12-31) and confirmation sessions with a valid value at OPEN_0925, OPEN_1755 and at RTH fire times.
8. Episodes per B10 (unmasked unit P&L, stopped-run giveback).
9. One-shot looks per B9: --run-screen / --run-confirm --survivors, refs edge_factory_retro_20261202_screen / _confirm, refuse if the look exists, log FIRST, git head + prereg sha256, clean tree, --i-am-claude, Status: FROZEN; --run-confirm refuses on 0 survivors and never scores non-survivors. Add a --synthetic-check that runs both end to end on synthetic data with zero ledger writes (cv-111).
10. MDE (sigma_d units at N 1,550 / 970 per family m; an outcome-free $/day proxy from --dry counts x bracket geometry), written into your report for Claude to paste into section 6.

VERIFY (verbatim): the identity tests (unchanged defaults), the calibration table, --dry counts with the coverage-surge exclusion and the nl30 fire-count change, the coverage gate table, --synthetic-check output, all unit tests.
REPORT: first line DONE / PARTIAL / BLOCKED; branch and commits ("Co-Authored-By: Gemini Hydrogen"); the numbers; questions for Claude.
