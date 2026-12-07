# J239 (Gemini Hydrogen High): REVIEW ONLY. A pre-registered test came back positive; find what could be faking it (register row 381)

A test of "does a rule's recent record say anything about its next trades" was run on 56 saved per-trade books (NQ 2016-10..2025-05). It passed at two scales, in the direction
"a rule does WORSE the day (and week) after it did better than its own usual". Before this is told to the user as real on these years, find any way the code or the design could
produce that result mechanically.

Rules for you: read only; run nothing; no database; do not open any file under `scratch/` (your own report is the only file you write there); no
edits to the repository; no sub-agents. Report at most 700 words.

Read: `docs/EDGE_ROTATION_PREREG_20261207.md` (plan, sections 1-5, and the result, section 6) and `scripts/edge_plan/edge_rotation.py` (about 250 lines).

Answer each in at most 110 words with function names and line numbers; say "None found" when that is the answer.

1. **Causality** (`labels`, `state_arrays`, `same_day`): can a day's own result enter its own ON / OFF label through the cumulative sums, the window bounds or the `hist` / `ok` masks?
2. **A mechanical negative gap?** Comparing "the mean of yesterday" with "the mean of everything before today" (which includes yesterday), then reading today: under no time structure is the expected gap exactly zero? The shuffled-days check gave 0.000 (sd 0.009). Is that check itself valid (`shuffled`)? Any bias from dividing each rule's results by its FULL-sample standard deviation?
3. **The pooling and the bootstrap** (`gap`, `blocks`, `test`): is the weight n_on n_off / (n_on + n_off) sound; does resampling 21-day blocks of days, all rules together, with the labels fixed, give an honest two-sided p for the 1-day and 1-week gaps? Is the Holm step right (`run`)?
4. **The books** (`library`, `panel`): duplicated trades, the same trade under two rule names, trade dates of overnight trades, entry times, anything that would make one day's result and the next day's result share a price path?
5. **A market explanation that is not 'edges rotate'**: name the two or three most likely plain causes (for example: levels built from yesterday's range; the same level tested again; trend day then balance day) and say what single check would separate each from the others.
6. **What must be true for this to be usable**, given that one earlier check of the same thing on one rule family (the break trade) shrank to about a seventh on 2010-2016.

Finish with exactly one line: `ROW 381: THE RESULT STANDS ON 2016-2025` or `ROW 381: DO NOT RELY ON IT`, then numbered REQUIRED fixes (if any), then optional ones.
Write the report to `scratch/hydrogen_queue_reports/J239.md`.
