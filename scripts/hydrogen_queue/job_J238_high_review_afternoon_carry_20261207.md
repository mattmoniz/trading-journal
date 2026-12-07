# J238 (Gemini Hydrogen High): REVIEW ONLY, before a ONE-TIME look at unseen years. The afternoon carry-on (register row 379)

A single pre-registered test is about to be run ONCE on NQ 2010-2016, a history kept unread for this idea. The look cannot be repeated. Find anything that would
make the result wrong, unfair, or unfairly easy BEFORE it is run.

Rules for you: read only; run nothing; no database; do not open any file under `scratch/` (your own report is the only file you write there); no
edits to the repository; no sub-agents. Report at most 700 words.

Read: `docs/AFTERNOON_CARRY_VAULT_PREREG_20261207.md` (the plan) and `scripts/edge_plan/afternoon_carry_vault.py` (about 190 lines). It reuses `rank_top`, `cash_index`, `_at`
from `scripts/edge_plan/higher_tf.py` (you reviewed those in J237) and `my_sessions`, `my_rank` from `scripts/edge_plan/higher_tf_audit.py` for the second build. Consult
`scripts/edge_plan/screen_lib.py` (`load`, `sessions`, `one`) only as needed.

Answer each in at most 100 words with function names and line numbers; say "None found" when that is the answer.

1. **Lookahead** (`table`): bars are stamped at their START. Is anything from the 13:30 bar or later used in M or in the rank? Is the entry price knowable at 13:30:00? Is `adr` known before the day?
2. **The vault guard** (`load`, `vault`, `check`): can any path read a 2010-2016 bar before the look is logged, or read it twice, or read anything after 2025-05-16? Does the hash lock work as cv-111 intends?
3. **2010-2016 data traps**: anything about NQ minute bars of 2010-2016 that this code handles badly (half days, missing minutes, the roll and `contracts == 1`, the tick size, days with fewer than 300 cash bars, the first 100 unranked sessions)?
4. **Statistics and verdict** (`stats`, `verdict`): one-sided, the larger of day-block and month-block bootstrap, both halves positive. Correct as the plan section 4 says? Is one value a day?
5. **The cost and the dollars**: the counted mean subtracts 1.5 points over TODAY'S cash-session ADR20 (698.2 points) from a move measured in THAT day's ADR20 units. Is that a fair statement of "would this pay today"? The 2010-2016 cost at the time is described separately.
6. **Fair to the idea, and honest about it?** The clock (13:30) and the top-third cut were chosen on 2016-2025. Is the plan's account of that selection, and its power statement (89% if as seen, 42% if half), fair? Is the second build (`second`, `compare`) independent enough of `table` to catch a build error?
7. **Crashes after the look is logged** (`vault`, `stats`, `show`): NaN means, empty groups (e.g. an era or year with no trades), json of numpy types, `np.sort(x)[:-20]`, the parquet write.

Finish with exactly one line: `ROW 379: SAFE TO SPEND` or `ROW 379: DO NOT SPEND`, then numbered REQUIRED fixes (if any), then optional ones.
Write the report to `scratch/hydrogen_queue_reports/J238.md`.
