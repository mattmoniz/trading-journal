# J285 (Hydrogen Medium, worker build): unfinished-high breaks on 5-minute and 1-hour bars (register row 437). Build, selftest, outcome-free dry run, report. Do NOT run the outcome stage.

The design is FROZEN in `docs/UNFINISHED_BREAK_TIMEFRAMES_PREREG_20261210.md`: read it and its parent `docs/MODEL_TILT_AND_UNFINISHED_BREAK_PREREG_20261210.md` (BRK_UNF and addenda 1-2) first and build exactly that. Where it leaves a choice open, make the smallest reasonable choice, mark it `AMBIG:` and list each in the report.

Read first (reuse, never re-implement, hr-022): `scripts/edge_plan/tilt_unfinished_break.py` (you built it: its outcome-free preparation of the BRK_UNF trades with their range kind, range high, side, break minute and entry; its `run_stage` outcome code, `diff_stats` use, halves, verdict; the look functions; the 2% refusal); `scripts/edge_plan/footprint_unfinished.py` and `scripts/edge_plan/next_move_seq.py` / tick store access (`NM.ST.load_session`, ticks carry `sec` from the 18:00 ET session open, `price`, `size`, `side` +1 ask / -1 bid); `scripts/edge_plan/squeeze_flip_cvd.py` (`look_plan`, `resolve_look`, `close_look`, `diff_stats`, `day_vec`).

## Hard rules
- EXCEPTION to the first COMMON rule, this job only: no worktree, no branch, no git command that changes anything. Write ONE new file `scripts/edge_plan/unfinished_break_timeframes.py`; outputs only under `scratch/edge_plan/unfinished_break_timeframes/`. Modify, move or delete nothing else (import `tilt_unfinished_break` rather than editing it).
- Stages: `selftest` (synthetic), `dry` (real inputs, OUTCOME-FREE: labels, counts, power; never a gross, net, exit or anything priced after entry), `run` (logs the ledger look FIRST, then outcomes). You run `selftest` and `dry` only. NEVER run `run`. Anything else prints usage and does nothing.
- The label exactly as the prereg's "The label on a time chart": clock bars from the 18:00 ET open (5m and 60m); the bar containing the LAST tick at the range-high price inside the range's own span; bid and ask volume at that price inside that bar, counting only ticks before the earlier of the bar's end and the START of the break bar. Prove causality in the selftest (changing every tick at or after the break bar's start changes no label).
- One day of ticks in memory at a time (hr-028); everything through `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ...`, FOREGROUND with a timeout. No pip, no network, no LLM calls. Nothing after 2020-12-31 or before 2016-10-03.

## `dry` prints (and writes `dry_counts.json`)
Per scale (5m, 60m): trades, excluded and why (refuse if 2% or more), unfinished share overall and by year, the threshold-5 share, the power line (row 436 addendum 1 method: 2 x stop in dollars as the spread) with POWERED / UNDERPOWERED, and the label agreement table between 500V (row 436's label for the same trades), 5m and 60m.

## `run` (built, not run)
The 2 counted tests, Holm over 2, halves, favoured-arm net, the three-scale Holm adding row 436's BRK_UNF p (read it from `scratch/edge_plan/tilt_unfinished_break/result.json` -> BRK_UNF counted p), the verdict words (PASS / LEAN / NOT SHOWN as the prereg defines), and every reported-only item. `result.json` in the output folder.

## Selftest (must be able to FAIL)
At least: time-bar assignment on hand-made ticks (5m and 60m edges at 18:00 / 09:00 / 10:00); the last-tick-at-price bar choice; bid / ask at that price only before the cut (a tick after the break bar's start ignored); the span rule (a tick at the price outside the span ignored); a planted difference detected and a null inside a binomial bound at the test's alpha (cv-120); the argument refusal.

## Report (under 80 lines)
Selftest count line verbatim; the full `dry` output; every AMBIG; functions with line numbers; what you did not verify.
