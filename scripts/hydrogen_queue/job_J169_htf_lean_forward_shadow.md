JOB J169 (Hydrogen Medium build): the FORWARD SHADOW for row 238, the bigger-picture lean (docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md, FROZEN; read sections 6, 7 and 8 G first). The ES look (734) did NOT pass (+0.0145 ADR20/day, p 0.14; same sign as NQ). Per section 6, the NQ + ES forward shadow runs anyway. NO ORDERS, ever. Worktree ../tj-hydrogen-J169 (branch hydrogen/J169-htf-forward) from main. You never merge. Under 150 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J169.md.

HARD RULES (on top of COMMON):
- Reuse htf_direction.py's functions (block_ends, block_frame, targets_at, centre, lean, input_columns, walk_forward's training mask and LGB_HTF, rules, daily_return, primary). Do NOT re-implement them (hr-022).
- Do NOT change their historical output: blocks_<root>.parquet, targets_NQ.parquet and preds_<root>.parquet must reproduce byte-for-byte or to < 1e-12.
- Do not modify the frozen list scratch/stat_model/htf_dir/feature_list_frozen.json, and assert against it.
- No outcome statistic is shown before the reads. The nightly summary and the card show COUNTS ONLY: blocks logged, blocks scored, sessions, and the kill flag (PARKED or not, never the number).
- Every script that fits on or reads targets logs a ledger look first, tests = 0 (scripts/stat_model/next_tests/common.log_look('htf_direction', '...', 'forward', tests=0, extra={'family': 'stat_htf_direction_20261201', 'prereg': 'docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md'})).
- Worktree data: the same rules as J166. Symlink read-only inputs (stitched_1m_*, bars_1m/, cot, scratch/iv, events_*, scratch/.venv). COPY scratch/stat_model/htf_dir/ into the worktree. Assert not-a-symlink before every write.
- Python: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ...; at most 2 heavy processes.

BUILD
1. scripts/stat_model/htf_forward_model.py --root NQ|ES [--window 2026]:
   - Fit the LGB_HTF model of the walk-forward window containing the date, with EXACTLY walk_forward's training mask for that fold (purge on target end, one-session embargo, day weights). Save model_<root>_<window>.txt + meta (frozen columns, window, train count).
   - PARITY: on that fold's rows of preds_<root>.parquet, max |pred diff| < 1e-9, else exit without saving.
   - For a window with no walk-forward rows (2027, after the Dec 14 retrain): accepted only if refitting the latest window that has rows reproduces it to < 1e-9 (forward_model_v3's convention). Otherwise fail closed.
2. scripts/stat_model/htf_forward.py --root NQ|ES (nightly) and --replay ROOT START END:
   - Rebuild the block inputs from the stitched file (block_frame with extra=root).
   - Assert: history blocks are unchanged vs blocks_<root>.parquet (same decision_ts set and values for every row up to its last date); the frozen-column assert.
   - For every block of a completed session from FORWARD_START = 2026-12-02 not yet logged: pred from the window model in force on that session. s_lean = lean() over the same model's predictions of the 60 sessions before plus this block (the warm frame, exactly as walk_forward builds it).
   - Append to scratch/stat_model/htf_dir/forward/<root>_forward_log.parquet: decision_ts, trade_date, et_hour, window, pred, s_lean, and the five rule signs.
   - Scoring: once a block's 1,380-bar target window has completed, compute y (targets_at) and y_c (centre over history + forward targets; causal). Write them to the same log (append-only columns), with a tests = 0 look.
   - Kill (section 8 G): ONE check, at the 250th forward session per root: centred daily mean of sign(s_lean) x y_c < -0.08 ADR20 -> kill_flag = PARKED. Stored; shown only as PARKED / not.
   - Data health: a session with a gap in the stitched bars, or missing inputs beyond the history's own missing rates, is logged with a reason and skipped for RETRY_DAYS = 3 (forward_shadow_v3's convention).
   - Write htf_dir/forward/<root>_forward_summary.json, counts only.
3. scripts/stat_model/forward_nightly.sh: add a step after the existing steps.
   - Build the window model only when it is missing (like step 6). Run htf_forward.py for NQ and ES.
   - Every line `|| echo "... FAILED"`. Update the header comment.
4. results_page.py: a counts-only line on the card ("Bigger-picture lean forward: N blocks logged, M scored"), if trivial. Otherwise list it as a question.

VERIFY (each its own foreground command, verbatim output)
a. htf_forward_model.py for NQ and ES, window 2026: the parity numbers.
b. htf_forward.py --replay NQ 2026-09-01 2026-11-26 and ES the same (spent data; print counts and parity only):
   - pred and s_lean vs preds_<root>.parquet on the same blocks: max diff < 1e-9, every block present;
   - y_c vs targets (NQ: targets_NQ.parquet; ES: targets_ES.parquet): max diff < 1e-12.
c. The history-blocks-unchanged assert passes on both roots.
d. bash -n forward_nightly.sh, then a dry run of the new step with today's date.

REPORT:
- First line DONE / PARTIAL / BLOCKED.
- The branch and the commits ("Co-Authored-By: Gemini Hydrogen").
- Per-step verbatim numbers.
- The look ids.
- Questions for Claude.
