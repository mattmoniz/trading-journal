# Next 2 hours: break today's high / low, or stay inside? Pre-registration (row 249)

Status: DRAFT 2026-12-02 (written before any outcome of this question was computed or read). Freezes after the review-only pass (section 9).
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
- Part: RTH = 09:30-16:00 ET; Globex = 18:00 ET to 09:29 ET, same `trade_date`, same contract. An event belongs to the part of its decision_ts.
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
calibration deciles of B (predicted vs actual break rate), the base break rate, and the minimum detectable Brier gain at 80% power.

## 6. Reported, not tested (descriptive)
- Given a break: share that broke the NEARER edge first; share up vs down by session part. No direction model is fitted (user: size only;
  no ROC for direction).

## 7. Verdict and next steps
- T1 PASS = SHOWN ON HISTORY (explore). Then: freeze B's coefficients fit on all points through 2026-11-30; the live scorer logs B's break
  probability for every live T5A point (`scratch/stat_model/v3/live/`, append-only), the phone gets a "2H: break likely X% / likely inside"
  chip labelled FORWARD TEST, display only, never gates or sizes a trade (any trading use = a new prereg + hr-031 + the user's go).
  Forward read ONCE at 1,000 live points with a full window (~40 sessions): Brier(B) < Brier(A) frozen, 5-day blocks, one-sided p < 0.05.
  Counts only before that read (cv-006).
- T1 FAIL = NOT SHOWN: no break chip; the 2H size chip stays as is. Park with the detectable Brier gain stated; retire only per co-025.
- T2 / T3 PASS add their input to the frozen forward model (T3 = the "room left" measure the chip would show); FAIL = left out.
- Failure autopsy (co-022): if A alone calibrates well but B adds nothing, the answer is "distance to the edges and the clock already say it";
  the chip can then show A's probability as a plain rule, labelled as such, with no claim for the forecast.

## 8. Guards
- Ledger: ONE EXPLORE look (family above, tests = 3, window 2020-2026 NQ + ES) logged before any label is computed; the script stops if it
  cannot log. No re-runs with changed definitions after the look (an amendment needs a new look and is reported as such).
- No lookahead (hr-020): H / L / R use bars up to the event bar; expected part range uses prior sessions only; pred_* are walk-forward OOS.
- Reuse (hr-022): the forecasts are read from the T5A files, never recomputed; the live chip would use the live scorer's own forecast.

## 9. Review
Review-only pass (hr-031) on this document and on the script's --dry output (counts, label rates withheld) before the look.
