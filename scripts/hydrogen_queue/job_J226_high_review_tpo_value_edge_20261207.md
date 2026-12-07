# J226 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. A multi-day TPO value edge that keeps refusing price (register row 364)

The trader's own idea: "keep an eye on the 5 single day and 10 single day TPO rotations to see if the market keeps having a hard time
moving value past a certain level, it might be a good spot to go long or short from a larger market perspective", with "Use documentation
as to how to use TPO appropriately". It has been turned into exact rules and two tests. The look at outcomes has NOT been run. Your job:
find anything that would make the result wrong or unfair BEFORE it is run.

Read these files, nothing else is needed:
- `docs/TPO_VALUE_EDGE_PREREG_20261207.md` (the plan, frozen)
- `scripts/edge_plan/tpo_value_edge.py` (the code)
- `scripts/edge_plan/failed_breaks.py` (only `pokes`, `frames` and the constants the new script reuses)
- `scripts/edge_plan/screen_lib.py` (shared loader and statistics)

Answer each question in at most 110 words. Cite function names and line numbers. Say "None found" when that is the answer.

1. **Data guards.** Can any path read market data after 2025-05-16 (`load_all`, `_raw`)?
2. **Lookahead.** `day_table` holds each session's own value area. Is a session's own value area ever used as a SIGN for that session's
   events (it may only be the premise's outcome in `score`)? Check `edges_for` (window = the n sessions before), `find`, `first_cross`,
   `strata` (the median split of `open_gap` is taken over the whole sample: say whether that matters).
3. **The premise statistic** (`strat_diff`, `strat_boot`, `premise`): is "contested against fresh, inside time-of-day x open-distance
   groups" a fair like-for-like comparison? Name any remaining built-in reason the gap could be non-zero with no real effect, and whether
   it would push the gap up or down. (A check on exact random walks read -0.009 with noise 0.032.)
4. **The definition.** Is "a later session of the window traded past the highest value-area high and its own value stayed under it" a fair
   computable reading of the trader's words and of the Market Profile idea of a value edge that refuses? What would a veteran say is
   missing, and would it make the tests unfairly EASY or unfairly HARD?
5. **TPO construction** (`profile_counts`, `poc_index`, `value_area_sierra`, `tpo_day`): any error against Sierra Chart's documented
   rule as quoted in the script's header?
6. **Statistics** (`stats`): do the two counted tests, the Holm step and the verdicts match section 4 of the plan?
7. **Crashes after the look is logged** (`run` from `L.log_look` onward).

Finish with exactly one line: `ROW 364: SAFE TO SPEND` or `ROW 364: DO NOT SPEND`, then (if any) a numbered list of REQUIRED fixes.

## Rules

- READ ONLY. You may run `scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tpo_value_edge.py selftest` (made-up data only).
- Do NOT run the stages `power`, `precheck`, `run`, `audit` or `dryrun`. Do NOT query the database. Do NOT open any parquet or data file,
  anything under `scratch/edge_plan/`, `scratch/onoff_journal/`, `reports/sim_forward_reads/` or `public/`.
- Do NOT edit any file in the repository. Write ONE file only: `scratch/hydrogen_queue_reports/J226.md`. Do not start other agents or jobs.
- Length cap: 900 words in total.
