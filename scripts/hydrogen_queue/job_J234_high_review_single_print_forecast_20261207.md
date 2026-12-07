# J234 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. Can a single print be seen coming? (register row 371)

The trader asked: "Is there a way to forecast to a high probability that a single print is about to happen based on what's happening before it that
day, that night?" It has been turned into a walk-forward forecast of every half-hour (label: the half-hour made a single-print strip by the rule of
register row 369) from readings known at the half-hour's first minute, and ONE counted test F1: in the top 5% of forecasts, single prints per 100
flagged half-hours, full forecast minus a clock-and-geometry yardstick. The look at real outcomes has NOT been run. Find anything that would make
the result wrong, unfair to the idea, or unfairly easy, BEFORE it is run.

Rules for you: read only; run nothing; no database; do not open any file under `scratch/` (your own report is the only file you write there); no
forward-test result; no edits to the repository; no sub-agents. Report at most 700 words.

Read: `docs/SINGLE_PRINT_FORECAST_PREREG_20261207.md` (the plan) and `scripts/edge_plan/single_print_forecast.py` (about 230 lines); from
`scripts/edge_plan/single_print.py` only `strips` and `rel_min`.

Answer each in at most 90 words, with function names and line numbers; say "None found" when that is the answer.

1. **Lookahead in the readings** (`one_day`, `letter_table`): is anything from the half-hour itself or later used in `r1, r4, rel1, edge_pos, sess,
   known, yday, poc3, box`? Check `known` (a strip of letter q counts from letter q + 3), `rel1` (rolling median then `shift(1)` inside each clock
   letter), `yday` (`T.rng.shift(1) / T.adr`), and `poc3` / `box` (`searchsorted(..., side='left') - 1`: the last cash day strictly before the trade
   date; note a trade date starts at 18:00 the evening before).
2. **Eligibility**: a half-hour is kept only if the 2 letters AFTER it have 20 bars each (the label needs them). Does that filter leak the outcome
   in any way that matters?
3. **Walk-forward** (`walk`): train on calendar years before the test year; `clock` is the training-years rate of that letter. Any leak (labels
   completed after the train cut, the in-sample `clock` rate, ranking inside the test year)? Is the within-year top-5% ranking a fair headline given
   the live-style line is also shown?
4. **The yardstick and F1** (`BASE`, `gain_boot`, `stats`): the plan's section 6 says the clock-alone comparison passes on random walks by
   construction and was replaced by a clock-and-geometry model. Is that the right correction? Is the month-block bootstrap of the difference of two
   rates done correctly (`weights`, the tie rule, per-month sums)? Do the verdict words match section 5?
5. **Fair to the trader's idea?** Readings a veteran would use "that day, that night" that are missing and can be built from one-minute bars alone
   (name at most three). Is forecasting "this half-hour" the right horizon?
6. **Crashes after the look is logged** (`run`, `stats`, `show`, the reduced models, the label-swap control, the how-often tables): any path that can
   fail on real data (NaN columns into LightGBM, empty groups, json of numpy types, the merge in the label-swap control)?

Finish with exactly one line: `ROW 371: SAFE TO SPEND` or `ROW 371: DO NOT SPEND`, then a numbered list of REQUIRED fixes (if any), then optional ones.
Write the report to `scratch/hydrogen_queue_reports/J234.md`.
