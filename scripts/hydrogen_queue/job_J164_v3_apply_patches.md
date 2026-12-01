J164 (Hydrogen Medium build): apply the VERIFIED pre-ES fixes to the Statistical Edge Model v3, rebuild, and re-verify, on your own worktree branch. Claude audits and merges; you never merge.

Context (read first): docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md (sections 7, 8), reports/v3_proposed_patches_2026-12-01.md (Gemini's Patches 1-8),
scratch/hydrogen_queue_reports/J163.md (Hydrogen High review), and the Opus xhigh APPLY LIST at the end of
/tmp/claude-1000/-home-mmoniz-trading-journal/0ab997bd-ba06-4f3a-8659-98dfe707c14b/scratchpad/opus_review_v3_build_and_htf.md (Part C).
WHERE THE APPLY LIST AND THIS BRIEF DIFFER, THE APPLY LIST WINS; say so in your report.

HARD RULES (on top of COMMON): NO ES OUTCOME may be read: do not run train_v3.py --phase skill, t5a_size.py --root ES (non-selftest), forward_model_v3.py --root ES, or anything that reads labels_v2_ES_all_w040h120.parquet outcome/R columns. NQ is spent development data. Every script you run that reads NQ labels must log a ledger look first (the repo scripts do it; for any ad-hoc script call scripts/stat_model/next_tests/common.log_look(..., tests=0) first). Do NOT edit features_bars_<root>_v2.parquet, the v2 code path, or fetch_cot.py's existing windows (v2 is frozen and its forward shadow runs nightly). Do not touch scratch/stat_model/v3/dry*.json, fire_rule.json or rwcheck.json in the MAIN tree; write outputs in your worktree's scratch and report paths.
Python: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore ... ; at most 2 heavy processes. Never edit a file while a run that imports it is in flight.

WORKTREE DATA (scratch/ is git-ignored, so a new worktree has no data). In your worktree create scratch/stat_model/ as a REAL directory and
SYMLINK only these read-only inputs from /home/mmoniz/trading-journal/scratch/stat_model/: events_NQ.parquet, events_ES.parquet,
stitched_1m_NQ.parquet, stitched_1m_ES.parquet, bars_1m/, ticks/, features_ticks_NQ.parquet, features_ticks_ES.parquet,
features_bars_NQ_v2.parquet, features_bars_ES_v2.parquet, labels_v2_NQ_all_w040h120.parquet, cot_tff_2016_2026.parquet,
feature_list_v3_NQ_frozen.json, feature_list_v3_ES_frozen.json, halt_calendar_NQ.csv, halt_calendar_ES.csv, and scratch/iv/ (VIX). Also
symlink scratch/.venv. Do NOT symlink labels_v2_ES_all_w040h120.parquet (no ES outcome is needed), features_htf_*, or v3/. Every file you
WRITE (features_bars_*_v3, features_htf_*, v3/*) must be a new regular file in your worktree: before each write assert the destination is not
a symlink (a pandas write through a symlink would overwrite the main copy). Copy scratch/stat_model/v3/{rwcheck.json,dry.json,dry_round2.json,
fire_rule.json,t5a_selftest_NQ.json,t5a_selftest_ES.json,v3_preds_NQ_describe_full.parquet,v3_trades_NQ_describe_full.parquet} into your
worktree's scratch/stat_model/v3/ as regular files (copies, not links). If any other input is missing, report it as BLOCKED rather than
reading it from the main tree with a write path.

DECISIONS ALREADY MADE (prereg section 9, committed 16bb0978; Opus APPLY LIST): (a) add eid/decision_ts alignment asserts for tick features
and labels in train_v3.load / load_labels (a per-band entry-lag assert: label t_entry_us minus decision_ts within the band's delay + gap);
(b) Patch 6 parity compares pred_long and pred_short (not s); (c) Patch 7 lookback = 122 sessions (2 x 60 + 2); judge replay parity only on
sessions after the first 61 of a fold; (d) COT 2023: per-report availability overrides with the CFTC's actual release dates (reports dated
2023-01-31..2023-03-14 released 2023-02-24, 03-03, 03-08, 03-10, 03-14, 03-16, 03-21: map each report to its date per the Opus report Part C),
applied in the v3-only features path, NOT as a mask and NOT in fetch_cot.py's v2 path; (e) add a small Holm script for {v3, T5A}
(scripts/stat_model/v3_family.py: m = 2, alpha 0.10, v3 p = max(Gate A p, Gate B p), T5A p = fresh day-session DM p; PASS conditions per 7 B / 7 C);
(f) DRY round-2 re-verification uses the SAME seeds 326-350; do NOT save any forward model into the main tree.

STEPS
1. Patch 1 (t5a_size.py reads dry_round2.json first; log_look gets a script= argument, train_v3.log_look takes script=).
2. Patch 4 (features_htf.min_to_halt: early-close days before 2021-06-28 use the earlier of 16:15 and the early close).
3. Patch 5 (train_v3: rwcheck sets STATE['pos']; add a day/night 1.4x volatility regime and a drift 0.02 case to rwcheck; sd > 1e-12 guard).
4. Patch 2, v3-ONLY: add a `tag` path to features_bars.build so tag 'v3' applies the gap_adr / open_vs_prior_value same_pd mask, the
   vwap_sess_slope_15 same-session+contract mask and the 2023 ION COT delay mask (dates per the APPLY LIST), writing
   features_bars_<root>_v3.parquet; tag 'v2' must stay byte-identical (prove it: rebuild features_bars_NQ_v2 into a temp path and compare to
   the main-tree file for rows <= 2026-11-30). Point train_v3.load, forward_shadow_v3.inputs and forward_nightly.sh step 6 at the _v3 file.
   Do NOT apply Gemini's Patch 3 (replaced by decision d).
5. Patches 6 + 7 as amended by decisions (b) and (c) (forward_shadow_v3: 122-session lookback, EID DRIFT check, data_health
   DATA WARNINGs, eid-based tick merge).
6. Prereg: section 9 is ALREADY written by Claude; do not edit it. (Was: append section 9 to docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md: the pre-ES bug fixes (what, why, decided on correctness not on
   NQ results), the _v3 features file, and that DRY round 2 is RE-VERIFIED on the fixed inputs (not a third round).
7. Rebuild in your worktree: features_bars_{NQ,ES}_v3, features_htf_{NQ,ES} (feature computation reads no outcome). Assert alignment with
   events_<root>. Re-freeze NOT needed (same 149 columns): assert the column list equals feature_list_v3_<root>_frozen.json.
8. Verify, each as its own command, verbatim output in your report:
   a. train_v3.py --rwcheck (rule demean): ACCEPT required.
   b. Full DRY round-2 re-verification on NQ with the fixed inputs (train_v3.py --dryall --round 2, its 25 runs; seeds per the APPLY LIST;
      default: the SAME seeds 326-350 as a verification). Report shuffles / plants / plants05 / slow passes and ACCEPT.
   c. NQ describe full (train_v3.py --root NQ --phase describe): report IC, Gate A/B, fresh parts, net R (compare with the pre-fix run).
   d. forward_model_v3.py --root NQ --window 2026: parity must pass vs s_raw.
   e. forward_shadow_v3.py --replay NQ 2026-09-01 2026-11-27: compare fired trades with v3_trades_NQ_describe_full.parquet in that range:
      trade overlap (Jaccard), threshold max diff. Target: exact.
9. Commit on your branch in logical commits (each ending with "Co-Authored-By: Gemini Hydrogen" is fine), and write
   scratch/hydrogen_queue_reports/J164.md in the MAIN repo path: DONE / PARTIAL / BLOCKED, branch, per-step results with verbatim numbers,
   anything in the APPLY LIST you did not do and why, and questions for Claude.
