J219 (Hydrogen HIGH; review only, 10 minutes): code review of a one-time held-back look BEFORE it is spent

You are reviewing code that will read set-aside market data exactly once. Your job is to find a bug BEFORE that read. Do not run the read.

HARD LIMITS
- READ-ONLY. Do not edit any file except your report `scratch/hydrogen_queue_reports/J219.md` (and scratch files under `scratch/hydrogen_queue_reports/J219_scratch/` if you need them).
- NEVER run `scripts/edge_plan/break_run_held_back.py run` (with or without flags). You MAY run its `selftest` stage. Do not run `check` (it already passed; log in `scratch/edge_plan/break_run_held_back/check.log`).
- Do not read any market data dated after 2025-05-16 (no parquet rows, no bars, no ticks), and nothing dated 2010-03-11..2016-09-08. Do not open the database. Do not read Sim1 fills, forward logs or any file under `scratch/edge_plan/break_run_forward*`.
- Do not spawn agents. Do not use the network. Finish inside 10 minutes; a short report on time beats a long one late.

READ (in this order)
1. `docs/BREAK_RUN_HELD_BACK_PREREG_20261206.md` (the frozen plan: sections 3, 4, 5, 8).
2. `scripts/edge_plan/break_run_held_back.py` (the whole file, about 245 lines).
3. Only as needed: `scripts/edge_plan/older_years_checks.py` (`book`, `one`, `stat_a`), `scripts/edge_plan/globex_break_run.py` (`trades`, `net`, `grid`), `scripts/edge_plan/break_rule_older_years.py` (`from_bars`, `tables_from`, `speed`), `scripts/edge_plan/opening_half_hour_sealed.py` (`load`, `log_look`), `scripts/edge_plan/opening_half_hour_vault.py` (`p_one`, `frame_from`).

ANSWER THESE FOUR QUESTIONS, each with file:line evidence
Q1. Is there ANY path by which `selftest` or `check` can read bars after 2025-05-16? (`bars()` and `S.load` are the guards.)
Q2. Does the code do what the plan says? Check: the window filter and "completed sessions" in `cut` / `build`; that T1 is the mean of `GBR.net(Z)` on NQ trades of the window with `p_one`; the verdict order in `verdict`; that T2 is counted only when T1 is HELD UP; the as-traded ladder arithmetic in `beside`; the 09:35 split (`Z.m` is the break bar's start minute of day; the entry is the next bar); the split of the two parts at 2026-06-15. Any lookahead (a trade or an input using information from after its decision time)?
Q3. Can `run` fail AFTER the look is logged and BEFORE `result.json` is written, on the real window 2025-05-17..2026-12-04 loaded from 2024-01-02? Think about: the last session of the file (2026-12-04) and trades that end at its close; sessions without a 15:59 bar; empty groups in `beside`; NaN in the speed inputs; the `merge(..., validate='one_to_one')` and the `assert` in `build`; JSON serialization in `jd`; the two markets having different session sets. A crash there cannot waste the look (the script resumes under the same look), but say what would crash.
Q4. Is anything in the printed result likely to MISLEAD a non-technical reader (a wrong label, a number in the wrong unit, a statistic that means something else than its label)?

REPORT: `scratch/hydrogen_queue_reports/J219.md`, at most 350 words. First line: `VERDICT: SAFE TO SPEND` or `VERDICT: FIX FIRST`. Then Q1..Q4, one short paragraph each. List only real defects; say "none found" where that is the answer. No praise, no restating of the plan.
