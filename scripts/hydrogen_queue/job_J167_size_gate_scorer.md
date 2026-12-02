JOB J167 (Hydrogen Medium build): the row-239 scorer, "v3 gated by the Move-Size Forecast", exactly as FROZEN in docs/STAT_MODEL_V3_SIZE_GATE_FORWARD_PREREG_20261201.md. SECTION 9 IS BINDING and supersedes sections 1-8; read it line by line first. Build on main AFTER J166 is merged (Claude merges J166 first). Worktree ../tj-hydrogen-J167 (branch hydrogen/J167-size-gate) from main. You never merge. Under 180 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J167.md.

HARD RULES (on top of COMMON):
- No orders and no live or server changes. v3's 7 F decisions must not change (forward_shadow_v3 only GAINS an output).
- Nothing reads a forward outcome statistic. Nightly output is COUNTS ONLY (section 9 E "Blindness"): counts, gated share by hour, the kill flag.
- Spent-history replays print flags and counts only.
- The power DRY (9 H) uses spent NQ labels ONLY through train_v3.shuffle_within_hour, with a tests = 0 look first. The frozen rule is never run on real spent outcomes.
- Reuse the real functions (hr-022): forward_shadow_v3, labels_v2.label_session, train_v3.net_R / shuffle_within_hour, next_tests.common.mean_ci / diff_ci / holm / mnq_usd_per_R, forward_model_t5a (J166). Refactor in place when needed, and prove that historical outputs are identical.
- Worktree data: the same symlink / copy rules as J166 (scratch is git-ignored; copy v3/forward/ and v3/t5a_preds_*; assert not-a-symlink before every write).
- Python: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ...; at most 2 heavy processes.

ALREADY DONE BY CLAUDE (do not change): t5_size.ref_median keeps pivot dropna semantics and re-appends only the grid's last (masked) date; forward forecast replay parity is EXACT (NQ 3,162 / ES 3,141 events, 2026-09-01..11-27) and forward_model_t5a parity is 1e-16 for window 2026. Keep both exact after your changes (re-run the replay check in VERIFY a).

FIRST, fix J166's plumbing to the frozen definitions (also binding for row 240, see that prereg's section 4):
- 9 A / R1. forward_model_t5a for a window with no walk-forward rows (2027): refit the latest window that has rows; it must reproduce them to < 1e-9, else fail closed. Forecasts must not stop at the 2026-12-14 retrain.
- 9 A / R2. ONE pct60, written once into <root>_t5a_forecast.parquet:
  - as-of forecasts (history = t5a_preds_<root>.pred_model; forward = the model in force that day; never re-predicted);
  - pct60 = the share of reference forecasts strictly below f;
  - reference = every event of the 60 completed sessions before plus earlier same-session events.
  - The tagger and the scorer READ pct60; neither recomputes it.
- R3. Reason codes: structural (15:00-16:59, 18:00-18:29 ET) vs data. Row 240's coverage is measured only where a forecast can exist.

BUILD (section 9 B-H)
1. forward_shadow_v3.py: in the SAME pass that scores 7 F, append the full per-session label table to <root>_forward_labels.parquet: every event, both sides, STRESS and REALISTIC, t_exit_us, cap_us. Append-only, idempotent per session.
2. Factor out ONE stream function (one position at a time; occupancy follows the STRESS exit; positions carry across sessions) that takes a keep-mask. Nightly assert: mask = all reproduces 7 F's fired set exactly.
3. scripts/stat_model/forward_size_gate_v3.py, NQ and ES:
   - Arms, each as its own stream:
     - G = gate pct60 >= 0.5; fires with no forecast are not gated and do not occupy;
     - U = 7 F; U* = U fires with a forecast;
     - C = 200 seeded hour-matched random-keep draws (keep probability = the gate's pass share among the same ET hour's candidates over the trailing 60 sessions; 0 where structurally undefined);
     - P = 200 seeded direction-placebo draws on G's candidates, long share matched per calendar month;
     - S = the same gate with a same-ET-hour reference;
     - B = the bracket arm on all candidates, W = 0.40 x ADR20 x clip(exp(f - m), 0.5, 2), W = 0.40 x ADR20 without a forecast.
   - B's labels: extend labels_v2.label_session to take a per-event width. Scalar-width output must stay BYTE-IDENTICAL; prove it on 5 sessions. Same bands, halts and 120-minute barrier. Scored with train_v3.net_R (reference R = 0.40 x ADR20).
   - Every arm uses exactly the sessions 7 F scored. A data-missing-forecast session is dropped from ALL arms and counted.
   - Nightly writes counts only: v3/forward/size_gate_summary.json (fires per arm, gated share by hour, the kill flag at the 100th and 300th gated NQ fire).
   - Kill flag (9 F): mean net REALISTIC < -0.10 R at those two points. It is computed and stored, but shown only as PARKED / not, never as a number.
4. A read() function implementing 9 C. NOT RUN; it refuses before 2028-12-01. It is unit-tested only on SYNTHETIC data:
   - (i) common.mean_ci on G per fire (block 5, n 5000, seed 1201);
   - (ii) common.diff_ci(G, U*);
   - Holm m = 2 with 7 F's NQ p (the largest of its component p's);
   - the C attribution: SIZE / SESSION and the randomisation p;
   - the 9 E reported items.
5. The synthetic power DRY (9 H): scripts/stat_model/size_gate_power_dry.py.
   - NQ walk-forward candidates 2019-12..2026-11, as-of forecasts = t5a_preds_NQ.pred_model, labels via train_v3.shuffle_within_hour, tests = 0 look.
   - Three non-overlapping 500-session blocks x 10 seeds per level.
   - Levels:
     - N0: shuffle only.
     - N1: size-independent, +a R on sign(s), with a set so that U's REALISTIC net = +0.02 R.
     - M1-M4: mechanism swap plant. With probability eps the two sides' R are swapped, in all bands, so v3's side gets the better one. eps gives U a gross gain of +0.015 R, then x2, x3, x4.
   - Report per level: P(i), P(ii), P(PASS), P(SIZE), mean N_G, mean G - U, and the MDE (the smallest multiple with P(PASS) >= 0.8).
   - Write v3/size_gate_power_dry.json.
6. forward_nightly.sh: step 8 after J166's step 7, `|| echo` guarded, plus the header comment. The results_page card gets a counts-only line if trivial.

VERIFY (each its own foreground command, verbatim output)
a. The J166 fixes:
   - window-2027 refit parity (latest window with rows), < 1e-9;
   - pct60 as-of: recomputing from t5a_preds for 20 random sessions matches the log exactly;
   - the causality assert.
b. Replay 2026-09-01..2026-11-27 NQ and ES (spent: flags and counts only):
   - mask = all reproduces the existing v3 replay fired set exactly;
   - per-arm fire counts;
   - G's share in 08:00-14:59 ET (Opus measured 87-91 %).
c. label_session per-event width: byte-identical scalar output on 5 sessions; B-arm counts on the replay.
d. The power DRY: the full table.
e. bash -n forward_nightly.sh, then a dry run of the new steps with today's date.

REPORT:
- First line DONE / PARTIAL / BLOCKED.
- The branch and the commits (each ending "Co-Authored-By: Gemini Hydrogen").
- Per-step verbatim numbers.
- The look ids.
- Anything in section 9 you did not implement and why.
- Questions for Claude.
