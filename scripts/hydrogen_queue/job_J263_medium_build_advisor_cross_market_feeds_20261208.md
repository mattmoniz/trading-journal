# J263 (Hydrogen Medium, worker build): feed the paper advisor's MISSING inputs on live trades. Build, run, report.

The break and run paper advisor (register row 396) logs every live break from 2026-12-09 (`scripts/edge_plan/break_run_advisor_forward.py`, stages `log` / `dry` / `show` / `read`). Version 1 feeds only NQ inputs: 22 of its 43 entry inputs are filled with the training median, and the cross-market in-trade inputs are absent. The user (2026-12-08): tag everything as we go so patterns can be found later. This job fills every input that has a live source, using the history map's OWN functions (hr-022: never re-implement).

Read first: `scratch/edge_plan/break_run_advisor/inventory.json` (J260's list: input -> builder -> source -> status), `scripts/edge_plan/trade_path_map.py`, `scripts/edge_plan/trade_path_map_factors.py`, `scripts/edge_plan/break_run_model.py` (`_eval_other_index_at_points`, `_eval_vx_chg_since_entry`), `scripts/edge_plan/break_run_advisor.py` (`ALL_ENTRY_INPUTS`, `ALL_INTRADE_INPUTS`, `advise`).

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`; Python `scratch/.venv/bin/python -I -W ignore`; data runs via `scripts/msm/guard.sh 2000 ...`. No other agents, no background jobs, never `--help`. Work in your worktree; commit with exact `git add` paths, message ending `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.
- DATES: forward windows start no earlier than `break_run_forward.HIST_FROM` (2026-07-01). NEVER read any bar, tick or row dated 2025-05-17..2026-06-14 (the sealed year), no `.depth` files, no vault files. Parity checks use saved-book trades dated 2025-05-16 or earlier only. No network.
- Do not change the frozen model (`model.json`, its sha) or `advise`. Edit only `scripts/edge_plan/break_run_advisor_forward.py` (and, if a map function needs a small refactor to take a forward window, the smallest change with the history map's output proven unchanged).
- Never a stale value: every input whose source's latest timestamp is older than what the input needs at that trade (e.g. ES bars not reaching the break bar) is logged as MISSING with the reason, never filled from an older day.

## 1. Entry inputs
For each live trade, compute with the map's functions on forward windows: `range_used`, `rvol30` (if separate from rvol30_clock), `es_confirm`, `rty_confirm`, `nq_minus_es_sess_adr`, `zn_ret_30m`, `zn_ret_sess`, `6e_ret_30m`, `6e_ret_sess`, `vx_front_minus_second`, `vx_fms_chg_30m`, the calendar tags (`opex_day`, `quad_witch`, `month_end`, `quarter_end`, `nq_roll_week`), and anything else in the inventory marked `live source present` that v1 leaves missing.
- VIX / VIX9D / VIX1D / VXN: the live daily closes are in the DB table `iv_daily_history` (symbols as stored; `server/services/moveOutlook.js` reads VIX1D / VIX from it). Reproduce the map's `compute_vix_tags` definition (the latest close with trade_date BEFORE the trade's date) from that table. DB read-only, via `.env` (`set -a && . ./.env && set +a`).
- `gex` (`data/external/squeezemetrics_DIX.csv`) and `cpi` / `nfp` / `fomc`: look at the files' last dates. If they do not cover 2026-12, log them MISSING with reason `no 2026 source`, and say so in the report (Claude will source the 2026 calendars).

## 2. In-trade inputs
`es_confirm_now`, `rty_confirm_now`, `nq_minus_es_since_entry`, `vx_fms_chg_since_entry`, `rvol_since_entry` at each decision point, with `break_run_model`'s functions.

## 3. Logged per trade
Every input value, plus per trade `n_missing` and a JSON column `missing_why` (input -> reason). Keep every existing column.

## 4. Checks (print all)
- PARITY: for 20 saved trades dated 2025-03-01..2025-05-16, run the forward input path on a window ending 2025-05-16 and compare each newly fed input with `scratch/edge_plan/trade_path_map/map_factors.parquet` / the J260 labels (1e-9, or exact for flags). This window is allowed (before the sealed year). Print the per-input match count.
- `dry` on the 4 sessions before 2026-12-09: the trades, `n_missing` before and after (v1 had 22), and each input still missing with its reason.
- `selftest` of `break_run_advisor.py` still 9/9; the walk still reproduces the paper book.

## Report (stdout, at most 500 words)
Inputs now fed (list), inputs still missing with reasons, parity counts, the dry-run `n_missing`, anything that looked wrong.
