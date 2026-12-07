# J224 (Gemini Hydrogen High): REVIEW ONLY, before a one-time look. The shakeout in a quiet grind up (register row 362)

You wrote situation 4 of the field guide (`scratch/hydrogen_queue_reports/J223.md`: "Trapped shorts in a calm-volatility VWAP
shakeout"). The trader picked it and added one sign of their own: value migrating. It has been turned into an exact rule and a test.
The look at outcomes has NOT been run. Your job: find anything that would make the result wrong or unfair BEFORE it is run.

Read these three files, nothing else is needed:
- `docs/GRIND_SHAKEOUT_PREREG_20261207.md` (the plan, frozen)
- `scripts/edge_plan/grind_shakeout.py` (the code)
- `scripts/edge_plan/screen_lib.py` (shared loader and statistics)

Answer each question in at most 110 words. Cite function names and line numbers. Say "None found" when that is the answer.

1. **Data guards.** Can any path read market data after 2025-05-16 (NQ, ES, the per-contract VIX-future files, the grind-up event file)?
2. **Lookahead.** Is any sign read from a bar that is not yet closed at the decision, or from anything after the entry bar's open?
   Check: `state_from` / `state_at` (the event file's T is the END of the confirming bar, in seconds from the 18:00 session open),
   `cash` (VWAP), `find`, `refusals` (window ends), `value_sign`.
3. **Faithfulness.** Is this a fair computable reading of YOUR situation 4? List what a veteran would say is missing or wrong, and for
   each say whether it would make the test unfairly EASY or unfairly HARD to pass. Do not propose tuning on outcomes.
4. **The trade walk** (`walk`): stop, target, a bar that touches both, a bar that opens through the stop, the 15:59 exit, half days.
5. **Statistics** (`stats`): do the two counted tests, the Holm step and the verdicts match section 4 of the plan?
6. **Crashes after the look is logged** (`run` from `L.log_look` onward): anything that could fail after the ledger entry is written?
7. **Self-test blind spots:** what does `selftest` not exercise that matters?

Finish with exactly one line: `ROW 362: SAFE TO SPEND` or `ROW 362: DO NOT SPEND`, then (if any) a numbered list of REQUIRED fixes.

## Rules

- READ ONLY. You may run `scratch/.venv/bin/python -I -W ignore scripts/edge_plan/grind_shakeout.py selftest` (made-up data only).
- Do NOT run the stages `power`, `run`, `audit` or `dryrun`. Do NOT query the database. Do NOT open any parquet or data file, anything
  under `scratch/edge_plan/grind_shakeout/`, `scratch/onoff_journal/`, `reports/sim_forward_reads/` or `public/`.
- Do NOT edit any file in the repository. Write ONE file only: `scratch/hydrogen_queue_reports/J224.md`. Do not start other agents or jobs.
- Length cap: 900 words in total.
