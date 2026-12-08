# J255 (Hydrogen Medium, worker build): row 393 Amendment A, the extra factors on the trade-path map. Build, run, report. DESCRIBED ONLY.

Read first: `docs/TRADE_PATH_MAP_PREREG_20261208.md` (section "Amendment A" is the frozen list: build exactly that, nothing added, nothing dropped), your own J254 critique (`scratch/hydrogen_queue_reports/J254_stdout.log`, which names the loaders), and `scripts/edge_plan/trade_path_map.py` (J253, audited by Claude: every MFE / share / dollar matched). Claude audits every new number with separate code.

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`; absolute paths to `/home/mmoniz/trading-journal/scratch`. Python `scratch/.venv/bin/python -I -W ignore`; every data run via `scripts/msm/guard.sh 2000 ...`. Never two multi-GB loads at once.
- DATES: the same 4,063 trades (2016-10-07..2025-05-16). Drop every bar / row after 2025-05-16 before use. No tick files, no `.depth` files, no vault files, no database, no network.
- Look 1066 is already logged: assert `/home/mmoniz/trading-journal/scratch/edge_plan/trade_path_map/look.txt` exists and store it. Do not log another.
- Write ONE new file `scripts/edge_plan/trade_path_map_factors.py` (stages `selftest`, `run`). It reads J253's `scratch/edge_plan/trade_path_map/map.parquet` (do not rewrite it) and writes `map_factors.parquet` (map + new columns) and `summary_factors.json`. Do not edit existing files. No other agents, no background jobs. Never run a repo script with `--help`.
- CAUSAL: intraday tags use only bars stamped at or before the BREAK bar (`E.ns`; the entry bar is the next one). Daily tags use the latest date strictly before the trade date. The selftest must show a tag built with a later bar fails.
- If a loader does not exist as J254 said, or data looks wrong, say so; do not substitute silently.

## Build (Amendment A)
1. Other markets at the break bar: ES (calib) and RTY (from 2017-06-08) past their own same-day ON / IB edge (same cell definition as the NQ trade) in the trade's direction, yes / no; NQ minus ES session return in ADR units; ZN and 6E 30-minute and session returns.
2. Break bar: range / ADR; close location in its bar (0 = at the low, 1 = at the high, flipped for shorts so 1 = with the trade); earlier touches of the same edge that day; the 30 minutes before the break: range / ADR (compression).
3. Structure: distance from the break-bar close to the prior RTH session's high, low, VAH, VAL, POC in ADR (volume spread across each bar's high-low range, hr-021; say which function you used); overnight gap (RTH open minus prior RTH close, ADR); RTH VWAP stretch at the break bar (ADR; NaN for ON breaks before 09:30).
4. Volatility: VX front minus second month and its 30-minute change at the break bar; prior-day GEX; prior-day VXN/VIX; VIX1D/VIX only for trades from 2022-05-13 (summaries on that subset only).
5. Calendar: monthly options expiry day, quarterly expiry day, last trading day of month / quarter, NQ roll week (from the roll file).
6. Plan fixes: minutes left to 16:00 at entry; checkpoint MFE set to NaN where the trade had less time left than the checkpoint; R milestones (MFE / risk >= 0.5, 1, 1.5, 2, 3) and the "reached it then stopped" share for each; MAE before MFE (points); `rvol30_clock` = the 30 bars before the break bar / the same-clock median over the prior 20 sessions, the window never crossing 09:30 (shorter window after 09:30, state it).
7. `summary_factors.json`: every tag in terciles (or yes / no), EVERY summary split by cell (ON / IB) and side, with n trades, n days, mean usd (J253's usd), share target, share reached 1R then stopped, share reached 2R then stopped, median MFE ADR. No p-values, no verdict words. Also report each tag's coverage (trades with a value).

## Report (stdout, at most 600 words)
Loader used for each tag and its coverage; the tercile rows (compact); anything that looked wrong.
