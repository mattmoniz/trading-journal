# J232 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. Fading a tested edge on a range-bound ("balance") day (register row 83)

Today's tests (rows 366, 368) found that fading a known edge (5-day value, yesterday's value, the overnight range, the first-hour range) lost on every
test number and that the shape of the retest and the 5-day direction did not sort it. The trader said the defence "is not going to be there every
day", that the market "stays in balance for a few days", and, asked what a balance day is:

> "You can probably read about balance days by referencing volume profile shapes and TPO profile shapes. You probably get good information there
> about balance days better than me I think an easy way to put it is that it's a range bound day."

It has been turned into exact rules from the Market Profile day types and THREE counted tests. The look at outcomes has NOT been run. Your job: find
anything that would make the result wrong, unfair to the idea, or unfairly easy, BEFORE it is run. You are also the trade thinker here: say where a
veteran would read a balance day differently AT THE MOMENT OF THE TRADE (not at the close).

Rules for you: read only; do not run anything that reads market outcomes; no database; do not open any file under `scratch/` (your own report is the
only file you write there); do not open any forward-test result; no edits to the repository; no sub-agents. Report at most 800 words.

Read these files, nothing else is needed:
- `docs/TPO_VALUE_EDGE_PREREG_20261207.md` section 15 (the plan, frozen) and section 12.10 (what row 366 showed)
- `scripts/edge_plan/edge_balance.py` (the code, about 150 lines)
- `scripts/edge_plan/edge_defence.py` (only `_arm`, `_gap`, `_desc`, `_eras`, `adverse`) and `scripts/edge_plan/edge_retest.py` (only `uniq`, `score`, `audit_frame`)

Answer each question in at most 100 words. Cite function names and line numbers. Say "None found" when that is the answer.

1. **Range-bound so far** (`outside_so_far`, `add_state`): the first-hour range is the cash high / low of 09:30 through 10:29; a test whose poke begins
   at 10:30 or later is range-bound when price has traded at most 0.10 of ADR20 outside that range, on either side, from the open through the bar
   BEFORE the poke. Is that a fair, causal reading of the documented normal / non-trend / neutral day as known at that minute? Is anything at or after
   the poke bar read (check `b4 = ik - 1`)? Would a veteran use a materially different live reading, and would it make the test unfairly EASY?
2. **Both edges defended** (`other_edge_held`, `add_state`): a 2nd-or-later test of an edge when the other edge of the same range already has a held
   test whose reclaim bar comes before this poke. Fair reading of "tests a low, makes a high, defends both; then fade the edges"? Any lookahead?
3. **Built-in overlap**: a FIRST test of the first-hour range's own edge is range-bound by construction (2,869 of the 4,102 range-bound tests are at
   that edge). Does that make B1 or B2 unfair either way? The plan shows the result by kind of edge and by test number; is that enough?
4. **Grouping** (`_groups`): one entry bar and side is counted once BEFORE the range-bound / extended split (so the two B2 groups cannot share an
   entry), and B3 takes its own cases first. Any double counting, or a case counted in both B2 groups?
5. **Statistics** (`stats`, `ED._arm`, `ED._gap`): do B1, B2, B3, the x11 family step and the verdict words match section 15.5? Is `diff_boot` used
   in the right order for a one-sided "range-bound minus extended above zero"?
6. **The second method** (the pandas check inside `add_state`; `audit`): independent enough to catch an error in the day state? Name any rule both
   methods could share by mistake.
7. **Crashes after the look is logged** (`run` from `L.log_look` onward, `_score`, `stats`, `show`): any path that can fail on real data (an empty
   group such as "range-bound at S1" with 0 rows, NaN in a boolean mask, a column lost by the parquet round trip, `bal` / `both` dtypes)?
8. **Selection**: can conditioning on "no move outside the first hour yet" alone push a first-passage result away from zero with no real effect?
   The measured answer is the random-walk check in section 15.9; say whether it covers the concern.

Finish with exactly one line: `ROW 83: SAFE TO SPEND` or `ROW 83: DO NOT SPEND`, then (if any) a numbered list of REQUIRED fixes, then optional ones.
Write the report to `scratch/hydrogen_queue_reports/J232.md`.
