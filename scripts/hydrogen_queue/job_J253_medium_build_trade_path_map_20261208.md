# J253 (Hydrogen Medium, worker build): row 393, the trade-path map for break and run. Build, run, report. DESCRIBED ONLY.

Plan (frozen, read it first and follow it exactly; no added cuts, none dropped): `docs/TRADE_PATH_MAP_PREREG_20261208.md`. Claude audits every number with separate code.

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&` (data and the look marker live under `/home/mmoniz/trading-journal/scratch`; use absolute paths if you work in a worktree). Python: `scratch/.venv/bin/python -I -W ignore`. Every data run: `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ...`.
- DATES: the saved book only, 2016-10-07..2025-05-16. Read minute bars ONLY through `V.frame('NQ', 'calib')` as `scripts/edge_plan/expand_retest.py` does, and drop every bar after 2025-05-16 23:59 before any use. No tick files, no `.depth` files, no vault files, no database, no network.
- The look is already logged by Claude (look 1066): `run` starts with `assert os.path.exists('/home/mmoniz/trading-journal/scratch/edge_plan/trade_path_map/look.txt')` and stores its content in the json as `look`. Do not log another look.
- Write ONE new file, `scripts/edge_plan/trade_path_map.py` (stages `selftest` and `run`), and its outputs under `scratch/edge_plan/trade_path_map/`. Do not edit any existing file. No other agents, no background jobs. Never run a repo script with `--help`.
- If something cannot be done as written or the data looks wrong, say so. Do not guess, do not work around it silently.

## Build
1. Imports and paths as in `expand_retest.py` (ER, GBR, `V = ER.AC.L.V`). Load `scratch/edge_plan/break_more_trades/trades_NQ_BASE_with.parquet`, keep cells `IB_BO`, `ON_BO`, sort by `ns`.
2. REPRODUCE FIRST: `GBR.trades(B, E[[...same columns as expand_retest.py...]], GBR.F, True)` must give the same entry, code and gross for every trade (assert, as expand_retest.py does). Read `GBR.trades` to learn exactly which bar is the entry bar and which bar the trade exits on; the path walk below must use the SAME entry bar and stop at the SAME exit bar. Assert that your walk's final outcome (stop / target / time) agrees with `code` on every trade; report any mismatch count and stop if it is not zero.
3. Per trade (side = `side` column; favorable = in the trade's direction): MFE and MAE in points from the entry price over the bars entry..exit inclusive, the minute (from entry) of each; MFE at 5 / 15 / 30 / 60 / 120 minutes (capped at the exit); target distance = `dist` if that is what the book uses (check GBR) and the share MFE / target distance; `ran_then_stopped_25/50/75` = stopped out after MFE reached that share of the target. Same values divided by `adr` (ADR20 units). Dollars on one MNQ in today's terms as expand_retest.py: `usd = gross / adr * MULT - COST` with its MULT and COST.
4. Tags known at entry (all strictly before the entry bar; bars are stamped at their start):
   - `vix`, `vix9d_ratio` (VIX9D/VIX), `vix1d_ratio` (VIX1D/VIX, NaN before 2022-05-13) from `scratch/edge_plan/trade_path_map/vix_daily.parquet` (columns trade_date, symbol, close), the latest trade_date STRICTLY before the trade's trade_date.
   - `adr` (book) and `range_used` = (high - low of the day's session bars before the entry bar) / adr. Use the session definition GBR uses for the trade_date (read it); state which one you used.
   - `rvol30` = volume of the 30 bars before the entry bar / median of the same 30 clock minutes over the prior 20 sessions that have them (NaN with fewer than 10). Report how many trades have rvol30 outside [0.1, 10] and list their dates (the mid-2025 volume inflation, hr-070).
   - `cpi`, `nfp`, `fomc` booleans for the trade_date: `bad_days.release_days()` and the FOMC csv at `signal_bench.FOMC` (as bad_days.py line ~75 does).
   - `month`, `weekday`, `cell`, `side`, entry minute ET.
5. Outputs: `map.parquet` (one row per trade, every field above) and `summary.json` with:
   - `look`, the reproduction result, trade count, day count;
   - shape counts: share reached target; share stopped; share stopped after 25 / 50 / 75 % of target; MFE (ADR20) quantiles 10/25/50/75/90; the same split by cell x side;
   - for each tag: terciles (by the tag's own values over the whole book; yes / no for booleans; each month and weekday): n trades, n days, mean usd, share reached target, share ran-50-then-stopped, median MFE ADR20. No p-values, no bootstrap, no verdict words.
6. `selftest`: synthetic bars and two or three hand-made trades with known MFE / MAE / ran-then-stopped, asserting your walk; and the causal checks (a tag computed with a bar at or after entry must fail the test).

## Report (stdout, at most 500 words)
Reproduction result; the shape table; for each tag the tercile rows; anything that looked wrong. Plain numbers.
