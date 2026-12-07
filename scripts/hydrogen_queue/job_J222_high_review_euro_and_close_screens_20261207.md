# J222 (Hydrogen High, REVIEW ONLY): pre-look code check of two new research scripts

You are reviewing code BEFORE it reads any outcome. Two one-time looks will be spent right after your report, so a bug you miss costs a look that cannot be re-run.

## Hard limits
- Review only. Do not edit any file outside `scratch/hydrogen_queue_reports/J222_scratch/` (create it if you need scratch files).
- Do NOT run the stages `run`, `vault`, `audit` or `audit_vault` of either script. You MAY run `selftest` (made-up data only) with:
  `scratch/.venv/bin/python -I -W ignore scripts/edge_plan/euro_london_fix.py selftest` and the same for `close_ten_minutes.py`.
- Do NOT open, load or print any market data file (`scratch/quant/roll/*.parquet`, `scratch/stat_model/*.parquet`, anything under `scratch/edge_plan/`). Your own checks use made-up numbers only.
- No database. No network. No sub-agents. Every command in the foreground with a timeout of 120 seconds or less.
- Write the report to `scratch/hydrogen_queue_reports/J222.md`, under 900 words, file and line for every finding. No praise, no summary of what the code does.

## Files
- `scripts/edge_plan/screen_lib.py` (shared loader and helpers, new)
- `scripts/edge_plan/euro_london_fix.py` (row 360; plan `docs/EURO_LONDON_NY_FIX_PREREG_20261207.md`)
- `scripts/edge_plan/close_ten_minutes.py` (row 361; plan `docs/CLOSE_TEN_MINUTES_PREREG_20261207.md`)
- Reused, already reviewed, read only where called: `moves` and `one` in `scripts/edge_plan/other_markets_raw_move.py`; `p_one` in `scripts/edge_plan/opening_half_hour_vault.py`.

## Conventions you need
- One-minute bars are stamped at their START (a bar stamped 15:49 closes at 15:49:59). A reading "at 15:50" may use bars stamped up to 15:49 only.
- A trade date runs from 18:00 New York of the prior calendar day to 17:00. Nothing after 2025-05-16 may be loaded, ever. Dates before a market's vault date (NQ, ES 2016-09-09; 6E 2016-09-16) may be loaded only by the `vault` stage of `close_ten_minutes.py`.
- The last review of this author's code (row 359) found: a float tick-grid bug on one market, a horizon that ran past the session's end, a verdict (LEAN) that ignored the baseline, and a self-test that covered one market only. Look for the same classes of fault here first.

## Questions (answer each; say "none found" when that is the case)
Q1. Data guards. Is there ANY path in the three files that loads a date after 2025-05-16, or a vault date outside `vault()`? Check `screen_lib.load`, `on_grid`, both `audit` functions (they read the raw file directly), and the self-tests.
Q2. Lookahead. For T1 (London-range break), T2 (fix fade) and the close rule: does any event flag, reading, rank, side, range, ADR20 or baseline use a bar that starts at or after the entry time, or a later session? Check `t1_events` (prior close `c[j - 1]`, the both-at-once rule), `fix_table` / `at_clock` minute windows, `prior_rank`, `sessions` (ADR shift), `day_table` (`p16_prev`, `c16_prev == cs`), `with_base` (own-day leave-out).
Q3. Clocks and ticks. `frame()` derives New York and London minutes from a millisecond UTC index via `as_unit('ns')`; prices become integer ticks with `np.rint(px / tick)`. Any error on daylight-saving change days, on the weeks when London and New York are an hour closer, or for 6E at 0.00005? Is `first_passage`'s window `[i, j)` and its same-trade-date cut correct?
Q4. Session ends. Can any 120-minute horizon (6E) or the 15:50 to 15:59 trade cross a settlement, a halt or a trade-date boundary without being dropped or refused? Is `ends_before_settlement` given the right clock for T1 (`clock` = entry minute) and T2 (`et0`)?
Q5. Statistics. `summary`, `verdict`, `gate`, `diff_boot`, the Holm call in `euro_london_fix.run`, `stats` in both scripts: any place where the printed or judged number is not what the plan says (sections 3 to 5 of each plan)? In particular: T1 excess uses a fixed baseline with `p_one`; T2 and the close use `diff_boot` against the other days; the close counts the cost at today's range (`COST_NOW`) and prints the own-range figure beside. Any mismatch between `cost` passed to `summary` and the units of `gross`?
Q6. Crashes that would waste the look AFTER it is logged: empty groups, NaN handling, dtype problems (`start_ns` floats after `reindex`), `to_parquet` of the frames, JSON dumping of numpy types, the `by_year` comprehension in `summary`, `me` (month-end) selection in `euro_london_fix.stats`.
Q7. Self-test blind spots: name the most important behaviour of each script that no self-test case covers.

End with exactly two lines:
`EURO (row 360): SAFE TO SPEND` or `EURO (row 360): FIX FIRST`
`CLOSE (row 361): SAFE TO SPEND` or `CLOSE (row 361): FIX FIRST`
