JOB J166 (Hydrogen Medium build): the Move-Size Forecast (T5A) forward model + nightly forecast log, and the WATCH-ONLY tagger that stamps every live setup fire with v3 direction + the size forecast. Register row 240, prereg docs/SETUP_FIRES_V3_T5A_TAG_PREREG_20261201.md (READ IT FIRST; it is the spec). Worktree ../tj-hydrogen-J166 (branch hydrogen/J166-t5a-tags) from main. You never merge; Claude audits and merges. Under 180 minutes. FOREGROUND verification with timeouts.

HARD RULES (on top of COMMON):
- NO ORDERS, no detector / acd.js / order-path / server changes, no DB writes (DB = read-only SELECTs on active_setups). Nothing here gates or sizes anything.
- Do not read any setup OUTCOME (actual_pnl, exit price, status RESOLVED results): the tag is counts only until 2027-06-01. Blind SIM_FORWARD_TEST streams stay blind.
- Labels / targets: fitting T5A reads the future-range target (an outcome): every script that fits or scores against y logs a ledger look FIRST, tests = 0 (scripts/stat_model/train_v3.log_look(root, '...', 0, script=...)). Forecasting (x1, x2 + the 149 inputs) needs no outcome.
- Do NOT touch the row-239 gate test (its prereg is in review): build only the shared plumbing below.
- Reuse the real functions (hr-022): t5a_size.py / next_tests/t5_size.py (minute_grid, ref_median, build_targets), train_v3.load / columns, forward_model.window_for / train_window conventions, forward_shadow_v3's input builders. Do not re-implement them. If a function must be split (e.g. a causal x1/x2-only path that skips y), refactor it in place and prove that the historical output is identical.
- Worktree data: scratch/ is git-ignored. Create scratch/stat_model/ as a REAL directory in the worktree and SYMLINK the read-only inputs you need from /home/mmoniz/trading-journal/scratch/stat_model/ (events_*, stitched_1m_*, bars_1m/, ticks/, features_*, labels_v2_*_all_w040h120.parquet, feature_list_v3_*_frozen.json, halt_calendar_*.csv, cot, scratch/iv/, scratch/.venv). COPY (not link) v3/t5a_preds_{NQ,ES}.parquet, v3/t5a_size_ES.json, v3/fire_rule.json and the whole v3/forward/ folder into the worktree. Assert that the destination is not a symlink before every write.
- Python: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ...; at most 2 heavy processes. Never edit a file while a run that imports it is in flight.

BUILD
1. scripts/stat_model/forward_model_t5a.py --root NQ|ES [--window 2026]:
   - Fit the T5A LightGBM of the walk-forward window containing the date, exactly as t5a_size.py fits that fold (same columns + x1, x2, the same training mask). Also store the OLS strong-baseline betas.
   - Save model_t5a_<root>_<window>.txt + meta_t5a_<root>_<window>.json in scratch/stat_model/v3/forward/.
   - PARITY vs t5a_preds_<root>.parquet rows of that fold: max |pred_model diff| < 1e-9, else exit without saving. If the preds file exists but has no rows for the fold: exit (fail closed).
   - Refuse to run unless v3/t5a_size_ES.json exists.
2. scripts/stat_model/forward_size_t5a.py (nightly, after forward_shadow_v3):
   - For each completed session not yet logged, for every v3 event (NQ and ES): forecast, the window id, and pct60 = the forecast's percentile within the trailing 60 completed sessions' events of the same root plus earlier same-session events (causal).
   - Use the same inputs forward_shadow_v3 builds (same 122-session history). x1 and x2 come from the causal minute grid (no y needed).
   - Append to v3/forward/<root>_t5a_forecast.parquet.
   - The same data-health / short-session skip rules as forward_shadow_v3.
   - Add --replay ROOT START END, writing <root>_t5a_forecast_replay.parquet.
3. scripts/stat_model/tag_setup_fires.py (nightly, after step 2):
   - Read active_setups fires since TAG_START (the first session after merge; a constant in the script, set to 2026-12-02): origin_status IN (ACTIVE, SHADOW), is_cluster_primary.
   - Find the column holding the setup's own long/short side. Grep server/routes/acd.js and the inserts; never parse setup_type (cv-083/084); report what you used.
   - For each fire, attach the latest NQ v3 event with decision_ts <= date_trunc('minute', fired_at) (cv-010/118). Store: age_min, s, thr, s_over_thr, v3_side, v3_agree, the v3 window, forecast, pct60, the T5A window, and the reason if missing (no_event_120min / no_forecast / data_health).
   - Write v3/forward/setup_fire_tags.parquet (upsert by active_setups.id, cv-023) and v3/forward/setup_fire_tags_summary.json, COUNTS ONLY: fires, tagged share, by session, by setup family, agree share, pct60 halves.
   - Add --replay START END, writing setup_fire_tags_replay.parquet.
4. scripts/stat_model/forward_nightly.sh: add step 7 after step 6. Steps 1 and 2 run for NQ and ES (2 only when the models exist; 1 only when a model is missing, like step 6's pattern); step 3 follows. Every line ends with `|| echo "... FAILED"`.
   - Update the header comment.
   - Add the tag summary to results_page.py's card as a small counts-only line ("Setup fires tagged: N (x% covered)"), if trivial. Otherwise list it as a question.

VERIFY (each its own foreground command, verbatim output in the report)
a. forward_model_t5a.py --root NQ --window 2026 and --root ES --window 2026: parity numbers.
b. forward_size_t5a.py --replay NQ 2026-09-01 2026-11-27 and ES the same:
   - Compare with t5a_preds_<root>.parquet rows in that range: max |forecast diff| (target < 1e-9) and the row overlap.
   - pct60 causality assert: recomputing pct60 with all data after each event's decision_ts deleted gives identical values (test on 20 random sessions).
c. tag_setup_fires.py --replay 2026-11-01 2026-11-27: counts only.
   - Fires, tagged share (target >= 90 %), age_min distribution.
   - A causality assert that every attached event's decision_ts <= floor(fired_at).
   - A spot check of 10 random fires: print fired_at, the event decision_ts, s and pct60.
   - The side-column choice with 5 examples.
d. bash -n scripts/stat_model/forward_nightly.sh. Then a dry run of steps 1-3 on the worktree with today's date (no outcome read beyond the logged tests=0 fits).

REPORT scratch/hydrogen_queue_reports/J166.md (MAIN repo path):
- First line DONE / PARTIAL / BLOCKED.
- The branch and the commits (each ending "Co-Authored-By: Gemini Hydrogen").
- Per-step verbatim numbers.
- The ledger look ids you logged.
- Anything you could not do and why.
- Questions for Claude.
