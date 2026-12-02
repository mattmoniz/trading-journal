# Next 2 hours: break today's high / low, or stay inside? Pre-registration (row 249)

Status: FROZEN 2026-12-02 (the commit that adds this line). J194 Hydrogen High review-only: FIX, all fixes applied (section 10). No outcome of this question computed or read before the counted run.
Family: `t5a_break_inside_20261202`. Claim: `t5a_break_inside_20261202`.
User (2026-12-02): "can I predict the next two hours within the already traveled span of the expected range? Or are they mutually exclusive",
then "keep it going" after Claude proposed this test as part of the regime test.

## 1. Question
At each T5A forecast point, will price over the next 120 minutes make a NEW high or low for the current session part (RTH so far, or Globex so
far), or stay INSIDE the range already traveled? And does the T5A 2-hour size forecast (rows 237 / 240, PROVEN as a size forecast) help
answer that beyond the plain distances to the high and low and the clock?

Why it matters: the phone shows the expected day range and the 2-hour size. A trader acting on "confirmed direction + room left" needs to know
whether the next 2 hours are likely to extend the range (join a move) or chop inside it (do not chase). Size only, never direction (section 6
reports direction descriptively, not as a test).

## 2. Data (all years already read by v1 / v2 / v3: EXPLORE only; there is no unseen hold-out; the forward log is the judge)
- Forecast points: `scratch/stat_model/v3/t5a_preds_NQ.parquet`, v3 T5A walk-forward out-of-sample `pred_model` (log of next-120-min range /
  ADR20), plus `pred_base` (the STRONG OLS baseline T5A beat) and `pred_ref`. 74,300 NQ points 2019-12-16..2026-11-30 (RTH 42,993, Globex
  31,307); `eid` = row of `events_NQ.parquet` (checked: 0 trade_date mismatches). ES replication: `t5a_preds_ES.parquet`, 75,921 points.
- Bars: `scratch/stat_model/stitched_1m_{NQ,ES}.parquet` (start-stamped, cv-118). ADR20: the event's own causal `adr20`.

## 3. Definitions (fixed now)
- Part: RTH = 09:30-16:00 ET; Globex = 18:00 ET to 09:29 ET, same `trade_date`, same contract. An event belongs to the part of its bar_ts (the crossing bar that closed at decision_ts; a 09:29 bar is Globex and is dropped by the fit rule).
- Range so far: high / low of the part's bars with START <= the event's bar_ts (the event bar is closed at decision_ts). H, L, R = H - L.
- Window: bars with START in [decision_ts, decision_ts + 120 min), same trade_date and contract, ending no later than the part's end (RTH 16:00,
  Globex 09:30; early close = the last bar of that part). An event whose full 120-minute window does not fit inside its part is DROPPED (counted
  and reported): the chip will say "less than 2 hours left in this part" there.
- Label BREAK = 1 if any window bar's high > H or low < L (strict); else INSIDE = 0. Also stored: BREAK_UP, BREAK_DOWN, both, and which came first.
- Distances: dH = H - close at decision, dL = close - L, each floored at 0.25 (one tick); scaled by ADR20 and logged.

## 4. Models (logistic regression, sklearn L2 C=1, inputs standardized on the training rows only)
- A (plain): log(dH/ADR20), log(dL/ADR20), RTH dummy, ET-hour dummies, log(R/ADR20).
- A_base: A + pred_base (the simple size forecast).
- B: A + pred_model (the T5A forecast).
- C: B + log(R / expected part range), expected part range = the mean of the prior 20 sessions' range of the same part (causal, from bars;
  RTH: 09:30-16:00 high-low; Globex: 18:00-09:29 high-low), i.e. "how much of the usual range is already used".
- Walk-forward: for each test year Y in 2021..2026, fit on all points with fold < Y, score fold Y. The 2020 fold is training only.

## 5. Tests (one-sided, Holm m = 3 at 0.10), metric = per-point Brier score difference, 5-day-block bootstrap (10,000 resamples, seed 249)
- T1: B beats A (does the 2-hour forecast help predict break vs inside at all?). PRIMARY.
- T2: B beats A_base (does T5A add beyond the simple size forecast?).
- T3: C beats B (does "range already used vs usual" add?).
A test PASSES only if ALL hold: Holm-adjusted p < 0.10; mean Brier gain > 0 in both halves (2021-23 and 2024-26); same sign on ES (ES run
identically, its p reported, not Holm-counted). Reported alongside, never as tests: RTH and Globex separately (hr-002), per-year gains,
calibration deciles of B (predicted vs actual break rate), the base break rate, Brier skill score (1 - Brier_new / Brier_old) and AUC of
both models, and the minimum detectable Brier gain at 80% power (2.68 x the block-bootstrap SE for Holm rank 1; 2.49 x at plain 0.05).
USEFUL = PASS and Brier skill >= 1% over the comparison model; a PASS below 1% is reported as real but too small to show on a chip.

## 6. Reported, not tested (descriptive)
- Given a break: share that broke the NEARER edge first; share up, down, both, and both inside the same minute (no order), by session part. No direction model is fitted (user: size only;
  no ROC for direction).

## 7. Verdict and next steps
- T1 PASS = SHOWN ON HISTORY (explore). Then: freeze B's coefficients fit on all points through 2026-11-30; the live scorer logs B's break
  probability for every live T5A point (`scratch/stat_model/v3/live/`, append-only), the phone gets a "2H: break likely X% / likely inside"
  chip labelled FORWARD TEST, display only, never gates or sizes a trade (any trading use = a new prereg + hr-031 + the user's go).
  Forward read ONCE at 1,000 live points with a full window (~40 sessions): Brier(B) < Brier(A) frozen, 5-day blocks, one-sided p < 0.05.
  Counts only before that read (cv-006).
- T1 FAIL = NOT SHOWN: no break chip; the 2H size chip stays as is. Park with the detectable Brier gain stated; retire only per co-025.
- T1 USEFUL and T2 FAIL: the chip still uses B (the live scorer produces pred_model; pred_base is not computed live), and its card says the
  simple size forecast does as well, so no credit goes to the ML forecast for this question.
- T3 USEFUL: the forward model is C instead of B, and the forward read is C vs A frozen (C vs B frozen reported). T3 FAIL: left out.
- T1 PASS but not USEFUL (skill < 1%): no chip; reported as real but too small to matter.
- Failure autopsy (co-022): if A alone calibrates well but B adds nothing, the answer is "distance to the edges and the clock already say it";
  the chip can then show A's probability as a plain rule, labelled as such, with no claim for the forecast.

## 8. Guards
- Ledger: ONE EXPLORE look (family above, tests = 3, window 2020-2026 NQ + ES) logged before any label is computed; the script stops if it
  cannot log. No re-runs with changed definitions after the look (an amendment needs a new look and is reported as such).
- No lookahead (hr-020): H / L / R use bars up to the event bar; expected part range uses prior sessions only; pred_* are walk-forward OOS.
- Reuse (hr-022): the forecasts are read from the T5A files, never recomputed; the live chip would use the live scorer's own forecast.

## 9. Review
Review-only pass (hr-031) on this document and on the script's --dry output (counts, label rates withheld) before the look: J194, section 10.

## 10. Chip rules, fixed now (J194 section 6), applied only if T1 is USEFUL
- Shows the probability itself: "2H: break X%", coloured against the base break rate of the same part (shown in the modal), never a hidden
  cutoff; "likely inside" wording only as the modal's reading of 1 - X.
- Cadence: updated only at T5A points (like the 2H chip), with the point's age; nothing between points.
- Fit rule live: the part's SCHEDULED end (16:00 / 09:30, or the early close in `halt_calendar_NQ.csv`); under 2 hours left = the chip says
  "under 2 h left in this part" and no probability. The 07:31-09:29 and 14:01-16:00 blanks are accepted for this test; a 60-minute variant
  is a possible later test, not part of this one.
- H / L live: from the same stitched-contract bars as history; if the live bars of the part are incomplete (a roll evening) the chip is off.
- Frozen model: coefficients, scaler and the h_* column schema of A, A_base, B, C fit on ALL points through 2026-11-30 (fold 2020 included),
  saved to `scratch/stat_model/v3/forward/break_inside_frozen.json` before the chip ships. Forward log append-only
  `scratch/stat_model/v3/live/NQ_t5a_break_log.parquet`, key = decision_ts (restart-safe dedup).
- Forward read: RTH and Globex reported separately (hr-002); a window containing an unscheduled halt (a gap > 5 minutes in the part's bars)
  is excluded and counted; a fail states the detectable Brier gain (co-025).
- exp_range (C) is this test's own definition (prior 20 sessions of the part, half days included); it is not the phone's dayRanges
  number, and if C ships, the modal says which one it shows.

## Amendment log
- 2026-12-02 J194 (review-only, before any outcome): part by bar_ts; MDE from the bootstrap SE at the Holm rank-1 level; both / same-minute
  shares; st sorted + one-contract-per-part assert + atomic output write; BSS / AUC + the USEFUL floor; the T1 / T2 / T3 decision tree;
  the chip rules (section 10). Script re-run --dry: identical counts (NQ 61,709 / ES 61,998); synthetic end-to-end run on noise forecasts:
  null p-values spread 0.10-0.99 for T1 over 5 seeds.

## 11. Result (look 787, 2026-12-02, EXPLORE; `scratch/stat_model/next_tests/t5a_break_inside.json`)
Test points 2021-26 with >= 2 h left in the part: NQ 52,122 (base break rate 73.5%), ES 52,157 (74.4%).

| Test | NQ Brier gain | skill | p (Holm) | halves | ES gain | Verdict |
|---|---|---|---|---|---|---|
| T1 B vs A (does the 2h forecast help?) | 0.0063 | 4.8% | < 0.001 | + / + | 0.0065 | PASS, USEFUL |
| T2 B vs A_base (beyond the simple forecast?) | 0.0008 | 0.66% | 0.058 | + / + | 0.0012 | PASS, not useful (< 1%) |
| T3 C vs B (range used vs usual adds?) | 0.0000 | 0.0% | 0.42 | - / + | 0.0000 | FAIL |

- T1 positive in every test year 2021-26 on both roots, RTH (0.0062) and Globex (0.0065) alike; AUC 0.858 -> 0.871 (ES 0.843 -> 0.858).
- Calibration of B (NQ deciles, predicted -> actual): 0.26 -> 0.23, 0.42 -> 0.40, 0.54 -> 0.52, 0.65 -> 0.63, 0.77 -> 0.77, then 0.87-1.00 matching.
- Direction (descriptive): the nearer edge breaks first 86% (RTH) / 91% (Globex); both edges inside 2 h 15% (RTH) / 5% (Globex).
- Verdict: SHOWN ON HISTORY (explore). Per section 7: the chip ships with B (the card states the simple size forecast does nearly as
  well, so no credit to the ML); C is left out; frozen B + forward log; ONE forward read at 1,000 live points.

## 12. Built (2026-12-02, after the result)
- Frozen model: `--freeze` (look 788, 0 tests, refit only) -> `scratch/stat_model/v3/forward/break_inside_frozen.json`, A and B fit on all
  61,709 NQ points through 2026-11-30; base break rate RTH 78.3%, Globex 64.6%.
- Live: `scripts/stat_model/break_inside_live.py` (BreakScorer, BreakLog) inside `t5a_live.py`; the scheduled part end comes from
  `server/services/marketCalendar.js` via `scripts/stat_model/session_close_info.mjs` (one calendar, hr-022). Parity: 11-25 scid replay vs
  this script's own population / design on the same events: 53 / 53 probabilities identical (max diff 2e-16), forecasts still identical.
- Deviation from section 10 (format only): the forward log is JSON lines `scratch/stat_model/v3/live/NQ_t5a_break_log.jsonl` (append-only,
  key decision_ts, `logged_at` stored so points first logged after the fact can be told apart at the read), not parquet.
- Phone: Brk chip (probability, amber above / blue below the part's usual rate, nearer edge arrow) + modal; the stats it shows (usual rate,
  nearer-edge share) come from the frozen / result files (hr-019). A reading whose 2-hour window has ended hides the Brk chip and greys 2H.
- J195 (review-only QA of the live build, FIX, applied 2026-12-02 before the forward read): non-finite inputs / probabilities return no
  probability; the forward log never glues a record onto a partial line and never logs a non-finite p; a test run with a non-default
  --out writes its own log; chip / modal guard missing fields. FORWARD-READ RULE (fixed now, before any forward outcome): a point counts
  toward the 1,000 only if logged_at - decision_ts <= 5 minutes (the 14 points of 2026-12-02 logged at 16:52 after a restart do not count);
  points are de-duplicated on decision_ts; RTH and Globex reported separately.
- 2026-12-02 ~18:40 Opus xhigh review (user-requested; scratch/opus_review/opus_review_20261202.md B1), BEFORE any forward outcome:
  the 1,000-point read (~40 sessions = 8 five-day blocks) had ~46% power and an unreliable bootstrap. REPLACED: ONE forward read at
  >= 120 completed sessions with qualifying points (logged within 5 minutes), statistic = the per-SESSION mean Brier gain (A frozen minus
  B frozen), one-sided t-test on session means, its size checked by a synthetic calibration first (cv-120: null data built from the
  frozen model's own probabilities, rejection rate at alpha 0.05 must fall inside its binomial band); power ~85% at the historical gain.
  RTH and Globex reported separately. Qualifier for the card (already stated in the modal): ~87% of the T1 gain comes from any size
  forecast (A_base vs A), and the nearer-edge share is mostly geometry (points fire near an edge), not direction.
