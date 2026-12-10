# J284 (Hydrogen Medium, worker build): the unfinished-high break forward paper flag (register row 436, addendum 3). Build, selftest, dry, report. Do NOT run `read`.

The rules are FROZEN in `docs/MODEL_TILT_AND_UNFINISHED_BREAK_PREREG_20261210.md`, Addendum 3 (and addendum 1 for the match rule). Read the whole prereg first and build exactly that. Where it leaves a choice open, make the smallest reasonable choice, mark it `AMBIG:` and list each in the report.

Read first (reuse, never re-implement, hr-022):
- `scripts/edge_plan/break_run_forward.py` (the paper book: `book_trades`, `completed`, its bar frame and how its `log` stage runs after a close) and `scripts/edge_plan/break_run_advisor_forward.py` (a sibling forward log built on that book: copy its structure, its stages, its counts-only `show`, its file layout).
- `scripts/edge_plan/tilt_unfinished_break.py`: `match_range_extreme_bars` (the frozen match rule, addendum 1) and how it built the break trades' range extreme, range kind, side and break minute.
- `scripts/edge_plan/footprint_unfinished.py`: `extract_bar_extremes` (per-500V-bar bid / ask at the high and low from one session's ticks).
- `scripts/edge_plan/tape_burst.py` `day_bars` and `TICKS`: how one trade date's live tick file (`scratch/stat_model/ticks/NQ/<date>.parquet`, plus the previous calendar day's file for the evening when it holds the same contract) is sliced to the session.

## Hard rules
- EXCEPTION to the first COMMON rule, this job only: no worktree, no branch, no git command that changes anything. Write ONE new file `scripts/edge_plan/unfinished_break_forward.py`; outputs only under `scratch/edge_plan/unfinished_break_forward/`. Modify, move or delete nothing else.
- Stages: `selftest` (synthetic), `dry` (the wiring check on completed sessions 2026-12-01..2026-12-09, BEFORE the forward start: counts and labels only, written to `dry_counts.json`, never to the log), `log` (completed sessions from FORWARD_FROM = 2026-12-11 on; rebuilds the log deterministically each run; prints counts only), `show` (counts only), `read` (built per addendum 3, logs the ledger look first; you must NOT run it). Anything else prints usage and does nothing.
- BLIND STREAM: break and run's dollars must never be printed, written to the log, the board file or the report by `log`, `dry` or `show`. Only `read` may compute them.
- The label uses only ticks before the trade's entry. Prove it in the selftest (changing every tick at or after the entry changes no label).
- Write `scratch/edge_plan/unfinished_break_forward/board.json` on every `log`: {"updated": ISO time, "forward_from": "2026-12-11", "sessions": n, "counts": {"long": {"unfinished": n, "finished": n, "unmatched": n}, "short": {...}}, "read_rule": "40 unfinished longs or 52 weeks", "read_due": bool, "status": "ok" | "error", "error": text or null}. On any failure write status "error" with the reason, never a stale ok.
- Memory: run through `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ...`, FOREGROUND with a timeout. No pip, no network, no LLM calls.

## Parity (in `dry`, outcome-free)
On research dates the label must equal row 436's: for 10 break-and-run longs from 2019-2020 that `tilt_unfinished_break.py` labelled (reuse its outcome-free preparation), compute the label with THIS script's live-day path from the tick store files of those dates and print equal / not equal per trade. Any difference is a hard failure.

## Report (under 70 lines)
Selftest count line verbatim; the full `dry` output including parity; every AMBIG; functions with line numbers; what you did not verify.
