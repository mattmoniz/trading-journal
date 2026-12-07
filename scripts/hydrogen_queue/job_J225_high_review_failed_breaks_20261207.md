# J225 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. Failed breaks the other markets do not join (register row 363)

You wrote situations 1, 2 and 3 of the field guide (`scratch/hydrogen_queue_reports/J223.md`). The trader asked for all three to be
tested. They have been turned into one exact rule shape and a test. The look at outcomes has NOT been run. Your job: find anything that
would make the result wrong or unfair BEFORE it is run.

Read these files, nothing else is needed:
- `docs/FAILED_BREAKS_PREREG_20261207.md` (the plan, frozen)
- `scripts/edge_plan/failed_breaks.py` (the code)
- `scripts/edge_plan/grind_shakeout.py` (only `_exit`, `cash`, `compute_profile`, `_ext`, `volumes`, `mde`, which the new script reuses)
- `scripts/edge_plan/screen_lib.py` (shared loader and statistics)

Answer each question in at most 110 words. Cite function names and line numbers. Say "None found" when that is the answer.

1. **Data guards.** Can any path read market data after 2025-05-16 or before a market's vault date (NQ, ES, RTY, ZN, 6E; `other`, `load_all`)?
2. **Lookahead.** Is any sign read from a bar that is not yet closed at the decision, or from anything after the entry bar's open?
   Check `refs` (overnight range, first-hour range, yesterday's value area, the 5 / 10 session balance), `pokes`, `find`, `refusals`
   (its window is the poke's first bar through the reclaim bar), `context`.
3. **Mirrored shorts.** A short is scored as a long on negated prices (`frames`: open, -low, -high, close negated). Check `pokes`,
   `find` (stop = one tick past the poke's extreme), `edges`, `walk` and the sign handling in `refusals` and `context` for the short side.
4. **Faithfulness.** Is each of S1, S2, S3 a fair computable reading of YOUR situation? List what a veteran would say is missing or
   wrong, and for each say whether it makes the test unfairly EASY or unfairly HARD to pass. Do not propose tuning on outcomes.
   Note the known departures: one-minute bars; S2 uses the volume 70% value area of the cash session; the Nasdaq share-count sign of
   situation 3 is not used (no history); the entry is the next minute's open; the target is twice the risk for all three.
5. **Statistics** (`stats`): do the three counted tests, the Holm step, the pass rule (excess over JOINED, both halves) and the verdicts
   match section 4 of the plan?
6. **Crashes after the look is logged** (`run` from `L.log_look` onward): anything that could fail after the ledger entry is written?
7. **Self-test blind spots:** what does `selftest` not exercise that matters?
8. **Market Profile.** Section 6 of the plan summarises Sierra Chart's TPO page and the CBOT study guide. Is anything in that summary
   wrong or misleading as a description of how the method is meant to be used?

Finish with exactly one line: `ROW 363: SAFE TO SPEND` or `ROW 363: DO NOT SPEND`, then (if any) a numbered list of REQUIRED fixes.

## Rules

- READ ONLY. You may run `scratch/.venv/bin/python -I -W ignore scripts/edge_plan/failed_breaks.py selftest` (made-up data only).
- Do NOT run the stages `power`, `run`, `audit` or `dryrun`. Do NOT query the database. Do NOT open any parquet or data file, anything
  under `scratch/edge_plan/`, `scratch/onoff_journal/`, `reports/sim_forward_reads/` or `public/`.
- Do NOT edit any file in the repository. Write ONE file only: `scratch/hydrogen_queue_reports/J225.md`. Do not start other agents or jobs.
- Length cap: 1000 words in total.
