# J257 (Hydrogen Medium, worker build): row 394, the all-factor break-and-run model, STAGE 1. Build, run, report.

The design is frozen: `docs/BREAK_RUN_MODEL_DESIGN_20261208.md`. Sections 8 (amendment A) and 9 (amendment B) OVERRIDE sections 1-7 where they differ. Build exactly that: nothing added, nothing dropped. Stage 1 only (ridge / logistic); the boosted rival is a later job. Claude audits every number with separate code.

## Hard rules
- Always start shell commands with `cd /home/mmoniz/trading-journal &&`; absolute paths to `/home/mmoniz/trading-journal/scratch`. Python `scratch/.venv/bin/python -I -W ignore`; data runs via `scripts/msm/guard.sh 2000 ...`. Never two multi-GB loads at once.
- DATES: the 4,063 saved trades only (2016-10-07..2025-05-16); drop every bar after 2025-05-16 before use. No tick, `.depth` or vault files, no database, no network.
- Look 1067 is logged: `run` asserts `/home/mmoniz/trading-journal/scratch/edge_plan/break_run_model/look.txt` exists and stores it. Do not log another look.
- Write ONE new file `scripts/edge_plan/break_run_model.py` (stages `labels`, `selftest`, `run`) and outputs under `scratch/edge_plan/break_run_model/`. Do not edit any existing file. No other agents, no background jobs. Never run a repo script with `--help`.
- Statistics ONLY from `scripts/quant/validate.py` (`purged_walk_forward`, `block_ci`, `stationary_boot_p`, `holm`). Inputs ONLY the section 9 allowlist from `scratch/edge_plan/trade_path_map/map_factors.parquet`, plus in-trade inputs computed by your walk.
- If anything cannot be done as written, or the data looks wrong, say so; never work around it silently.

## labels
1. Reproduce: P0 by `globex_break_run.trades` must equal the saved book (entry, code, gross) for every trade; assert.
2. Plan dollars per trade (today's terms, the row 393 map's `usd` formula and constants): P0, P1 (target 1R), P2 (target 2R): same walk, target changed, stop-first on a shared bar, moved to the tick grid like `GBR.trades`.
3. Decision points per trade (section 8 + 9): the close of the bar where MFE FIRST reaches +0.5R, +1R, +2R, +3R, and 15 / 30 / 60 / 120 minutes after entry, while the trade is still open under P0. At each: in-trade inputs from bars at or before that bar only (minutes to reach it, worst drawdown so far in R, pace in R per minute, pullbacks so far, ES / RTY past their own edge NOW, NQ minus ES since entry, VX front-minus-second change since entry, relative volume since entry vs its same-clock median); labels from the NEXT bar on: dollars of HOLD (P0's own exit), EXIT at the next bar's open, TIGHTEN to breakeven, TIGHTEN to the previous milestone (for the +1R point: +0.5R; etc.); and whether the target was reached before the stop under HOLD.
4. Save `labels_trades.parquet` and `labels_points.parquet`.

## selftest
Synthetic bars with known answers: the milestone bar is walked with the ORIGINAL stop; a tightened stop applies from the next bar only; an exit fills at the next bar's open; a gap through a tightened stop fills at the open (cv-030); an input computed with a bar after the decision bar must fail the test.

## run (walk-forward by year, section 3 + 9)
Folds: train 2016-10..2018-12 -> decide 2019; expanding to train ..2024 -> decide 2025-01..2025-05-16; 5-day gap. Inside each training window only: standardise inputs, collinear groups to their first principal component (section 9), ridge penalty and the decision margin chosen by `purged_walk_forward` on the training window.
- Entry: ridge on P0 dollars -> take / skip; ridge on (P1 - P0) and (P2 - P0) -> the starting plan.
- In-trade: logistic for P(target before stop | hold) and ridge on (each alternative - hold) dollars at each decision point type; act on the highest expected dollars above the margin.
- The policy's dollars per decided trade = the walk under its choices (exactly, from the labels).
Yardsticks, same pass (section 3 + 9): P0 on every trade; the best single fixed plan chosen on each training window (among P0, P1, P2, always-breakeven-at-1R, always-exit-at-1R); and P0 with the model's take / skip only (descriptive).

## Outputs: `result.json`
- `look`; reproduction; trade and day counts per decision year.
- COUNTED (one-sided, Holm 0.10 over the two): model minus P0 and model minus best-fixed, dollars a DAY over 2019-01..2025-05-16: mean, `block_ci` 90 %, `stationary_boot_p`, Holm-adjusted p; the sign in each year; the result without the best 5 days.
- DESCRIBED: the take / skip-only yardstick; dollars a trade for each policy; which fixed plan won each training window; calibration of P(target before stop) on the decision years by decile (predicted vs actual, n per decile), per decision point type; the largest-weight inputs per model (standardised coefficients, averaged across folds).

## Report (stdout, at most 600 words)
Reproduction, the counted table, the yearly signs, calibration, the top inputs, and anything that looked wrong.
