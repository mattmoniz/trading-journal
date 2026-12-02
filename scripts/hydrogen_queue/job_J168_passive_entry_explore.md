JOB J168 (Hydrogen Medium, EXPLORE on SPENT data): would a passive LIMIT entry beat v3's market entry on NQ? The user's idea #1, 2026-12-01: "Fix execution first ... passive limit / pullback entries with a short timeout". The result is a DESCRIPTION. Any arm that looks good later needs its own forward prereg, and nothing here changes v3, rows 237 / 239, or live trading. Worktree ../tj-hydrogen-J168 (branch hydrogen/J168-passive-entry) from main. You never merge. Under 120 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J168.md.

FACT TO START FROM (Opus, look 712): on NQ, v3's per-trade cost is only ~0.015 R STRESS / ~0.007 R REALISTIC. ES's big cost (~0.060 R) comes from ES ticks being large next to the bracket. So the question is mainly ADVERSE SELECTION: limit orders fill more often on the trades that go against you. Measure it; do not assume a saving.

HARD RULES (on top of COMMON):
- NQ only. Do NOT read ES outcomes or ES ticks for this job.
- Log a ledger look FIRST: scripts/stat_model/train_v3.log_look('NQ', 'J168 passive-entry explore (spent NQ v3 fires)', 0, script='scripts/stat_model/passive_entry_explore.py').
- Reuse labels_v2 / msm.fills machinery (hr-022): the same bracket (0.40 x ADR20, 120 min, cut at the first halt via halt_calendar), stop-fill rule cv-030, and the target through-ticks of each band.
- Python: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ...; stream ticks per session (hr-028).
- Worktree data: symlink read-only inputs from the main scratch/stat_model/ (ticks/NQ, events_NQ, v3/v3_trades_NQ_describe_full.parquet, v3/v3_preds_NQ_describe_full.parquet, halt_calendar_NQ.csv, scratch/.venv). Write only regular files in the worktree.

WHAT TO BUILD (scripts/stat_model/passive_entry_explore.py)
- Population: the v3 NQ walk-forward FIRES (v3_trades_NQ_describe_full: eid, side, decision_ts) 2019-12..2026-11.
- For each fire, from the ticks after the decision time, simulate:
  - M (reference): the market entry exactly as the REALISTIC band (15 s delay, 1 tick slippage). It must reproduce the stored REALISTIC R to within 1e-9 on a 200-fire sample; that is a parity check.
  - L0: a limit at the decision price (the last trade at or before decision_ts).
  - L1: a limit 1 tick better.
  - L2: a limit 2 ticks better.
  - Each limit arm, with timeouts of 60 s, 180 s and 300 s:
    - Fill rule: a print strictly THROUGH the limit (conservative queue position; a touch is not a fill).
    - No fill by the timeout: no trade (R = 0), reported as missed.
    - Bracket placed from the fill (as v2 / v3); same 120-minute barrier measured from the fill; same halt cut.
    - Costs: commission and exit slippage as REALISTIC. Entry slippage = 0 (limit).
- Report for every arm (spent data: description; day-block bootstrap via next_tests.common.mean_ci, block 5):
  - fill rate;
  - mean net R per CANDIDATE (missed = 0) and per FILL;
  - ADVERSE SELECTION = M's net R on the filled fires minus M's net R on the missed fires;
  - mean R saved per fill vs M;
  - all of the above by session (RTH / Globex) and by ET hour block (08-11 vs rest).
  - Also, the "chase" variant: if not filled by the timeout, enter at market (REALISTIC rules at the timeout). Report as L*_chase.
- No winner-picking language. The report states which arm, if any, would be worth a FORWARD reported arm (prereg needed). That a spent-data explore cannot confirm anything.

VERIFY (verbatim output)
a. The M parity vs the stored REALISTIC R: max abs diff on the 200-fire sample.
b. A full-run table: arm x timeout -> fill rate, per-candidate R, per-fill R, adverse selection, p (one-sided, mean > M per candidate, diff_ci).
c. 5 hand-checked fires: decision price, limit, the first through-print time, fill, exit.

REPORT:
- First line DONE / PARTIAL / BLOCKED.
- The branch and the commits ("Co-Authored-By: Gemini Hydrogen").
- The tables.
- The look id.
- Questions for Claude.
