# J286 (Hydrogen Medium, worker build): the ONE 2021-2025 confirmation of the unfinished overnight-high break (register row 437, addendum 2). Build, selftest, outcome-free dry, report. Do NOT run the outcome stage.

The test is FROZEN in `docs/UNFINISHED_BREAK_TIMEFRAMES_PREREG_20261210.md`, Addendum 2 (read the whole file and its parent `docs/MODEL_TILT_AND_UNFINISHED_BREAK_PREREG_20261210.md`). Build exactly that. Mark any open choice `AMBIG:` and list it.

You built `scripts/edge_plan/unfinished_break_timeframes.py` (J285) and `tilt_unfinished_break.py` (J283): reuse their functions by import (label_trade_on_ticks / label_all_trades_one_day_at_a_time, the break-trade preparation, the outcome join, diff_stats use, halves, the look functions). Those scripts hard-guard dates to <= 2020-12-31: do NOT edit them; where a function takes the window as an argument pass the confirm window, and where it does not, write the smallest window-parameterised wrapper in the new file (say which in the report). The replay (globex_break_run / squeeze_flip_cvd g_build) and the tick store cover 2021-2025: verify and print the replay check against the saved 2016-2025 runs restricted to the confirm window.

## Hard rules
- EXCEPTION to the first COMMON rule, this job only: no worktree, no branch, no git command that changes anything. Write ONE new file `scripts/edge_plan/unfinished_break_confirm.py`; outputs only under `scratch/edge_plan/unfinished_break_confirm/`.
- WINDOW: trades with trade_date 2021-01-01..2025-05-16 only. Assert on every loaded array that NOTHING after 2025-05-16 is read (ticks, bars, replay rows) and nothing before 2021-01-01 enters the test. The sealed year after 2025-05-16 must never be opened.
- Stages: `selftest` (synthetic), `dry` (OUTCOME-FREE: counts, labels, power; never a gross, net, exit or anything priced after entry), `run` (logs the ledger look FIRST with window '2021-01-01..2025-05-16 NQ CONFIRM (row 437 addendum 2)' and 1 test, then reads outcomes; refuses a second run once result.json exists). You run `selftest` and `dry` only. NEVER run `run`.
- One day of ticks in memory at a time; everything through `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ...` in the FOREGROUND with a timeout. No pip, no network, no LLM calls.

## `dry` prints (and writes `dry_counts.json`)
The replay check; ON-range break-and-run longs in the window, excluded and why (refuse at 2% or more), unfinished share overall and by year (5m label), the power line (row 436 addendum 1 method: 2 x stop in dollars), and the same counts for the reported-only sets (500V and 60m labels on the ON longs, IB longs, all longs, mirror shorts). Note: the 500V label needs the per-bar extremes for 2021-2025; if building that cache is heavy, compute it one day at a time into `scratch/edge_plan/unfinished_break_confirm/` (never write into the footprint script's folder).

## `run` (built, not run)
CONF_ON_5M exactly as addendum 2 (difference, one-sided day-block bootstrap p, halves, unfinished arm net), verdict CONFIRMED / NOT CONFIRMED with the failed part named, every reported-only line, `result.json`.

## Selftest (must be able to FAIL)
The window guard (a 2025-05-17 tick or trade refused; a 2020-12-31 trade excluded); ON-only selection; label reuse equals row 437's function on hand-made ticks; a planted difference detected and a null within a binomial bound (cv-120); the second-run refusal; the argument refusal.

## Report (under 70 lines)
Selftest count line verbatim; the full `dry` output; every AMBIG; functions with line numbers; what you did not verify.
