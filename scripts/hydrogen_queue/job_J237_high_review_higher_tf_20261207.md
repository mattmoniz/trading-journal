# J237 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. The London close and NQ against ES (register rows 377 / 378)

You picked these two in J236. They are now written as four counted tests; the look at real signed outcomes has NOT been run. Find anything that would
make the result wrong, unfair, or unfairly easy BEFORE it is run.

Rules for you: read only; run nothing; no database; do not open any file under `scratch/` (your own report is the only file you write there); no
edits to the repository; no sub-agents. Report at most 700 words.

Read: `docs/HIGHER_TF_PREREG_20261207.md` (the plan) and `scripts/edge_plan/higher_tf.py` (about 260 lines). Consult `scripts/edge_plan/screen_lib.py`
(`load`, `frame`, `sessions`, `one`) only as needed.

Answer each in at most 100 words with function names and line numbers; say "None found" when that is the answer.

1. **Lookahead** (`lc_table`, `rs_table`, `rank_top`): bars are stamped at their START. Is anything from minute t or later used in M / RS, or anything
   from the same or a later day in the rank? Is `adr` known before the day?
2. **The London clock and calendar** (`london_close_min`, `uk_bank_holidays`, `london_shut`): right for 2016-2025? (The self-test checks 2021-2025 against
   gov.uk.) Anything about LSE hours or half days the plan misses?
3. **Missing bars**: `_at` returns NaN for a missing minute; rows with a NaN M / R are dropped. Could that drop days in a way tied to the outcome (e.g. half
   days, halts)? Is the ES / NQ merge in `rs_table` right?
4. **Statistics and verdict** (`two_sided`, `stats`, `verdict`, Holm): correct as the plan section 2 says? Is one value a day with day / month blocks enough?
5. **Fair to the idea?** Is 120 minutes after the London close and 10:30 to 15:55 the natural hold for each mechanism? Is the clock control (plan section 2)
   a real test of 'it is London, not the clock'?
6. **Crashes after the look is logged** (`run`, `stats`, `show`): NaN means, empty groups, json of numpy types, the second-method loop.

Finish with exactly one line: `ROWS 377-378: SAFE TO SPEND` or `ROWS 377-378: DO NOT SPEND`, then numbered REQUIRED fixes (if any), then optional ones.
Write the report to `scratch/hydrogen_queue_reports/J237.md`.
