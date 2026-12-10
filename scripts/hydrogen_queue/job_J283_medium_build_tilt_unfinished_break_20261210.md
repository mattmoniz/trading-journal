# J283 (Hydrogen Medium, worker build): the 4h-model tilt + unfinished-high break test script (register row 436). Build, selftest, outcome-free dry run, report. Do NOT run the outcome stage.

The design is FROZEN in `docs/MODEL_TILT_AND_UNFINISHED_BREAK_PREREG_20261210.md`: read it first and build exactly that. If this brief and the prereg disagree, the prereg wins; say so in the report. Where the prereg leaves a choice open, make the smallest reasonable choice, mark it `AMBIG:` in a code comment and list every one in the report.

Read first (reuse, do not re-implement, hr-022):
- `scripts/edge_plan/squeeze_flip_cvd.py`: `g_build` (outcome-free replay events and signal times), `g_run` (how the break-and-run and strong-open trades are produced: `globex_break_run.trades`, `opening_half_hour_vault.rule_events`, the replay check against the saved runs), `g_signal_times`, `arm_from_replay`, `diff_stats`, `day_vec`, `ctx_days`, `need_sorted`, and the look functions `look_plan` / `resolve_look` / `close_look` / `parse_run_args`.
- `scripts/edge_plan/tracking_tournament.py` `retrain_fold2020` and `fold2020_setup`: the pattern for getting a learner-B 4h fold model through row 429's own `next_move_seq.run_fold` with a learner wrapper. You need folds 2017, 2018, 2019, 2020 (generalise the year; do not edit that file), and from each fold the calibrated direction of EVERY test-year 4h bar (`Calibrator`, `conf_dir` in `next_move_seq.py`), with the bar's close time in the same clock as the replay trades' entry. State in the report how you aligned the 4h bar close to the trade entry, and prove it causal in the selftest.
- `scripts/edge_plan/footprint_unfinished.py` and its cache `scratch/edge_plan/footprint_unfinished/bar_extremes.parquet` (per-500V-bar bid / ask at the high and low; aligned 1:1 with `next_move_seq.bars_500v()`): use it for the unfinished label. Read how the replay defines the ON and IB ranges (`globex_break_run.py`, its `RANGES` and `trades`) to find each range's bars.
- `scripts/edge_plan/level_absorb.py` (`net_usd`, `log_look`), `scripts/quant/validate.py` (every p value).

## Hard rules
- EXCEPTION to the first COMMON rule, this job only: no worktree, no branch, no git command that changes anything. Write ONE new file, `scripts/edge_plan/tilt_unfinished_break.py`, in `/home/mmoniz/trading-journal`; write outputs only under `scratch/edge_plan/tilt_unfinished_break/`. Do not modify, move or delete any existing file (the footprint cache is read-only).
- Stages: `selftest` (synthetic only), `dry` (real inputs, OUTCOME-FREE), `run` (logs the ledger look FIRST, then reads outcomes). You run `selftest` and `dry` only. NEVER run `run`. Anything else prints usage and does nothing.
- OUTCOME-FREE means: `dry` may build the trades' entry times, sides, setups, dates and stop distances, the model directions and the unfinished labels, but must never compute, print or store a trade's gross, net, exit, hit or anything priced after the entry. Fitting the fold models reads labels from before each test year only (row 429's own fit / calibration data, already read under looks 1175 / 1176); that is allowed and is not an outcome of THIS question; say so in the code. Cache the fold directions so `run` reuses them.
- Model fits must be deterministic (row 429's seed and `torch.use_deterministic_algorithms(True)`); `dry` checks that fold 2020's tau and test fires equal row 429's `result_learner_B.json` 4h fold 2020 (as `tracking_tournament.freeze` does) and refuses otherwise.
- Nothing after 2020-12-31 and nothing before 2016-10-03 is read; assert it.
- Memory: 16 GB shared with a live server. Everything through `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore ...`, FOREGROUND with a timeout, one job at a time.
- No pip installs, no network, no LLM calls.

## What `dry` prints (and writes to `dry_counts.json`)
Per test: trades in the window by setup and year; excluded trades and why; the agree share (Test 1) and unfinished share (Test 2) overall and by year; trading days; the power line exactly as the prereg's Power section defines it (stop distance in dollars as the spread; state the formula) with POWERED / UNDERPOWERED; the replay check result (event / reading columns only).

## Selftest (must be able to FAIL)
At least: the 4h-bar-to-entry alignment (a direction on a bar closing one minute after the entry must NOT be used; one closing at the entry may be); the fold choice (a 2018 trade uses only the fold-2018 model); the range-high bar match on hand-made bars (latest matching bar, half-tick tolerance, wrong span refused); the unfinished label read from the cache row of that bar; a planted difference that the test detects and a null whose false-positive count stays inside a binomial bound at the test's alpha (cv-120); the argument refusal.

## Report (under 90 lines)
The selftest count line verbatim; the full `dry` output; every `AMBIG:` call; functions with line numbers; what you did not verify; anything in the prereg that cannot be built as written (do not silently change it).
