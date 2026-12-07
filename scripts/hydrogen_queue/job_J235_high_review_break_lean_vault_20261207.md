# J235 (Gemini Hydrogen High): REVIEW ONLY, before a ONE-TIME look at 2010-2016 history. The 'with the break' lean (register row 375)

Three earlier tests (2016-09..2025-05, NQ futures) faded a tested price edge and lost. The SAME entries taken the other way ("with the break") made about
+$20 a trade. Those figures were described only, never counted. The trader gave the go for ONE pooled look at 2010-03..2016-09, history never opened for
these trades. The look has NOT been run. Find anything that would make the result wrong, unfair, or unfairly easy, BEFORE it is run. The 2010-2016 window
can be opened only once.

Rules for you: read only; run nothing; no database; do not open any file under `scratch/` (your own report is the only file you write there); no
forward-test result; no edits to the repository; no sub-agents. Report at most 700 words.

Read: `docs/BREAK_LEAN_VAULT_PREREG_20261207.md` (the plan) and `scripts/edge_plan/break_lean_vault.py` (about 200 lines). Consult as needed only:
`scripts/edge_plan/edge_retest.py` (`find_all`, `uniq`, `score`, `audit_frame`, `_load`), `scripts/edge_plan/edge_balance.py` (`add_state`),
`scripts/edge_plan/single_print.py` (`find_all`, `uniq`, `score`, `_load`), `scripts/edge_plan/screen_lib.py` (`load`, `sessions`, `summary`).

Answer each in at most 100 words, with function names and line numbers; say "None found" when that is the answer.

1. **Same code as the source rows?** `build` must make A1 / A2 / A3 exactly as rows 366 / 83 / 369 did (edge_retest `_load`, edge_balance on the same
   scored tests, single_print `_load` with its 17:00 bar filter). Any difference in sessions, frames, filters or uniq order between `build` and the
   source scripts that would make the vault population differ in kind from the 2016-25 one?
2. **The with-break side** (`_with`): the trade is the source scripts' `m_` (other-way) columns. Are `side`, `gross`, `pnl`, `why` taken correctly, and
   is the pooling key (`ns` of the entry bar, `side`) right for both frames (cash bars `Z` for A1 / A2, all-hours `B2` for A3)? `entry_et` / `cash`?
3. **Vault loading** (`load`): `screen_lib.load(..., vault=True)` and `grind_shakeout.volumes` on 2010-03-11..2016-09-08. Anything in the source code
   that silently assumes the 2016-25 window (date constants, an ADR warm-up, the 5-day value window, the first-hour or overnight references at the
   window's first days, a tick size or bucket rule that differs when prices were lower)?
4. **Statistics and verdict** (`stats`, `verdict`): one-sided p from `screen_lib.summary` (larger of day- and month-block bootstrap), halves split at
   2013-06-01, verdict words exactly as plan section 4? Is pooling three overlapping arms with one-entry-once enough, or does same-day clustering
   need more than the day / month blocks already give?
5. **Cost basis**: the verdict uses today's cost share (1.5 points against ADR 910.4) like the source rows; the cost as it was then (6 ticks against
   that day's ADR20, far larger) is described only. Is that a fair headline? Say plainly if a positive result would mislead the trader.
6. **Crashes after the look is logged** (`vault`): any path that can fail on real 2010-2016 data (an `et_of` key miss, empty arms, json of numpy
   types, `audit_all` on the full scored sets, memory)? The look cannot be repeated.

Finish with exactly one line: `ROW 375: SAFE TO SPEND` or `ROW 375: DO NOT SPEND`, then a numbered list of REQUIRED fixes (if any), then optional ones.
Write the report to `scratch/hydrogen_queue_reports/J235.md`.
