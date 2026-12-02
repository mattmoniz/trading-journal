JOB J176 (Hydrogen Medium build): build the row-243 pass-odds study exactly as FROZEN in docs/B0_RISK_OF_RUIN_2K_PREREG_20261202.md. Section 5 (J175 Amendment 1) is BINDING and supersedes sections 1-4; read the whole file first. Worktree ../tj-hydrogen-J176 (branch hydrogen/J176-pass-odds) from main. You never merge. Under 180 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J176.md.

HARD RULES (on top of COMMON):
- YOU MUST NOT RUN THE STUDY. Do not compute P(pass) or any rule comparison on the real B0 sequences. Claude runs the one run after auditing the build and after the Opus xhigh final check.
- What you MAY run on real data: identity checks that reproduce EXISTING card numbers (R0 == unified_account mainMetrics / asOf; dll passthrough default == current), and the export of per-session trade sequences, with counts only printed.
- No live / server / order-path changes. No DB writes.
- Reuse the real functions (hr-022): unified_account.build, j146 simulate_arm / run_live_like_book, flip_stale_engine, fire_sim._build_mtm_path, pass_race.race_intraday.
  - Every extension sits behind new parameters that default to today's behaviour, with byte-identical output proven against the ORIGINAL code (COMMON rule).
- Worktree data rules: symlink read-only inputs (scratch/msm/ticks, scratch/msm/minutes, scratch/fire_sim, scratch/onoff_journal); write only worktree files (realpath check). Never write main's card / learning_monitor.
- Python: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ...; stream ticks per session (hr-028).

BUILD (section 5.1-5.7):
1. A dll passthrough through j146.simulate_arm / run_live_like_book / unified_account.build. The default is identical; dll=400 and dll=250 for E1 / E2.
2. Per-session sequences for each baseline (refusal_mode 'today' and 'as_of') x {R0, E1, E2}:
   - FILLED taken trades only;
   - t_entry, t_exit (the locked exit for OVERNIGHT_ORDERFLOW_SHORT);
   - net $, planned_risk_usd (5.2), side, mae $;
   - a causal MTM path from ticks or 1-min bars (5.3 c).
   Cache them to the worktree scratch.
3. Extend pass_race.race_intraday, behind block_days / open_pnl_mode:
   - the circular stationary block bootstrap;
   - event-ordered realized updates (t_exit <= t);
   - breach modes (a) / (b) / (c) per 5.3;
   - the latched P1, the P2 cushion check at t_fired, the P3 session-start check;
   - own-demeaned and R0-demeaned;
   - the outer block bootstrap (5.5), the paired delta CI and the choice rule (5.6) as functions;
   - the extra reports (5.1: P(pass within 60 / 120 / 250), months to finish, the diffusion benchmark, expected attempts per pass).
4. scripts/fire_sim/pass_odds_2k.py with --export (sequences, counts only), --test (5.7 identities + synthetic unit tests) and --run (refuses without --i-am-claude and a FROZEN status line; writes scratch/fire_sim/risk_of_ruin_2k.json). Do NOT run --run.

VERIFY (verbatim):
a. Every 5.7 identity and unit test.
b. --export counts per baseline x rule: sessions, filled trades, max simultaneous open positions incl. AMT_TELL, trades crossing 17:00-18:00 (must be 0), MTM path coverage.
c. Runtime estimate for --run (B_outer 500 x M_inner 2,000 x 12 cells x 3 modes), plus a proposal if it is over 2 hours (e.g. vectorisation, fewer outer draws for (a) / (b) only, stated before the run).

REPORT:
- First line DONE / PARTIAL / BLOCKED.
- The branch and the commits ("Co-Authored-By: Gemini Hydrogen").
- The numbers.
- Questions for Claude.
