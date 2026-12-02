JOB J170 (Hydrogen Medium build): forward-scorer hygiene from the Opus xhigh final review of 2026-12-02. The report is /tmp/claude-1000/-home-mmoniz-trading-journal/0ab997bd-ba06-4f3a-8659-98dfe707c14b/scratchpad/opus_final_review_night_20261202.md; read its SHOULD-FIX S3, S4, S5, S6 and S9 first, because they are the spec. Worktree ../tj-hydrogen-J170 (branch hydrogen/J170-forward-hygiene) from main. You never merge. Under 120 minutes. FOREGROUND verification with timeouts. Report /home/mmoniz/trading-journal/scratch/hydrogen_queue_reports/J170.md.

HARD RULES (on top of COMMON):
- No orders, no live or server changes.
- v3 7F decisions, row 238 and row 239 RULES are FROZEN: these are plumbing fixes only, and no rule may change.
- No forward outcome is read or printed. Spent-history replays print counts and parity only, under a tests = 0 look.
- Reuse the real functions (hr-022). Identity proofs compare NEW code against the ORIGINAL code's output (COMMON rule).
- Worktree data rules as J167 / J169.

FIXES
- S3. forward_size_gate_v3.py: score each root independently.
  - A missing input for one root (7F log, labels, or forecast file) skips that root, with a `missing` field in the summary. The other root is still written.
  - Add `generated_at` per root. results_page shows staleness on the size-gate line (e.g. "as of <date>").
- S4. Warm-up parity, needed only before the 2028 read but cheap now:
  - forward_size_t5a.py persists the trailing-window (warm-up) forecasts it computes: the pre-forward events with finite x1 / x2, whatever y is.
  - forward_size_gate_v3 uses that SAME reference for m (B width), the S gate and the C arm, instead of the y-filtered t5a_preds.
  - The C arm's trailing hour shares use the warm-up history. Remove the typed 0.5 fallback (hr-003); where an hour has no history, record "no keep share" and keep nothing.
- S5. _build_bracket_labels: merge on decision_ts, not eid.
- S6. forward_size_gate_v3.py:
  - --replay logs V3.log_look(root, ..., 0) per root before reading R.
  - Delete the unused live-mode `c_means_real` computation.
  - Log a tests = 0 look when the kill is evaluated (at 100 and at 300 gated fires).
- S9. htf_forward.py:
  - A HISTORY DRIFT, FEATURE DRIFT or data-health skip is written into the forward summary (`status`, `reason`, `since`) instead of only exiting.
  - results_page shows it on the lean line (cv-103: a failed check is visible).
  - Each logged block also stores its data-health reason (sensitivity cut at the read, as v3's short_session).
  - Do NOT loosen the 1e-12 history assert. Report it as a visible stall instead. If an upstream revision (e.g. VIX / COT) is the cause, list in the report which inputs drifted and on how many rows; Claude decides.

VERIFY (verbatim)
a. forward_size_gate_v3.py --replay 2026-11-02 2026-11-27:
   - the U arm still equals 7F's fired set on both roots;
   - per-arm counts before vs after the change;
   - B / S / C counts are expected to change slightly (warm-up): report the deltas.
b. Remove the ES forecast replay file in a TEMP copy and rerun: NQ's summary is still written, and ES shows `missing`.
c. htf_forward.py --replay NQ 2026-11-02 2026-11-26: parity unchanged (pred / s_lean / y_c vs preds_NQ / targets_NQ). Forced-drift test on a temp copy: the summary shows the stall.
d. bash -n forward_nightly.sh, then results_page --publish in the worktree (the lines render with staleness / stall fields).

REPORT:
- First line DONE / PARTIAL / BLOCKED.
- The branch and the commits ("Co-Authored-By: Gemini Hydrogen").
- The verbatim numbers.
- The look ids.
- Questions for Claude.
