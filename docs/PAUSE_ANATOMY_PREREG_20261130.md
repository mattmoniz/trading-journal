# Pre-registration (EXPLORE; written 2026-11-30 before any outcome is read): the pause in an up-trend — what the order flow does when a pullback stops and the trend resumes

User, 2026-11-30: "look at the big picture and then kind of wait for it in the smaller time frames"; "when the market pulls
back from the larger direction and then it decides to go back in the original direction ... that sort of move against the
trend and then pause and then return back to the trend, what happens in that pause ... with the market order flow and all
the rest of it". Family `pause_anatomy_20261130`, register row 222. Results go to OPEN_THREADS, the claim and the register
row, not into this file. Related: grind up (look 651, row 221), held low + book (look 647), cue test (row 220).

## 1. Events (scripts/pause_anatomy/build_events.py; causal; outcome-blind)

- Big picture UP: the r = 1.5 zigzag (features_dir.Zigzag on 1-minute closes over all bars, reset on a contract change) is in
  an up leg (its last confirmation is a swing LOW: a bottom is in and no top has been confirmed since).
- Pullback: the r = 0.5 zigzag confirms a swing high H1 while the big picture is UP; the pullback runs until the r = 0.5
  zigzag confirms the next swing low.
- PAUSE (decision time P): during a pullback, the first 1-minute bar close after which 3 consecutive bars made no new
  pullback low (no 1-minute low below the pullback's running low), counted again after every new low. RTH 10:00-15:00
  (P), pullback depth at P >= 25 percent of the prior r = 0.5 up-leg (a real pullback, not noise).
- Mirror (big picture DOWN, rally, pause) built for context only.

## 2. Pause fingerprint (ticks, aggressor side; all windows end at P)

X = the time of the pullback's lowest trade (first print at the low, ticks in [H1's bar start, P)); DESCENT = [H1's bar start,
X] (from the swing high itself); PAUSE = [X, P]. Windows shorter than 60 s give NaN for that feature.
F1 delta_descent = (buy - sell) / volume, aggressor volume, DESCENT. F2 delta_pause = the same over PAUSE. F3 delta_shift =
F2 - F1. F4 vol_ratio = volume per second PAUSE / DESCENT. F5 sell_at_low = sell-aggressor volume within 1 tick of the low
during PAUSE / PAUSE volume (absorption: selling into the low without a new low). F6 big_buy = share of PAUSE buy volume
in trades at or above the 95th percentile of the prior 20 sessions' RTH trade sizes (rolling, hr-003). F7 pace = trades
per second PAUSE / DESCENT. 2026-06-15+ only (reported): F8 book bid growth G at the pause (depth_held_low definition).

## 3. Outcome (read only after the ledger look)

From the close at P: RESUME if price trades at or above close_P + 1 U before it trades below the pullback low (the pause's
natural stop), FAIL if the low breaks first, TIMEOUT if neither within 90 minutes or by the RTH close. Also M60 = (close at
P + 60 min - close at P) / U, and the same-clock long baseline of grind_up for an excess version.

## 4. Tests (explore 2023-03-07..2025-05-16, one look; family tests 8)

A. Fingerprint (7 tests, Holm 0.05): for each of F1-F7, RESUME minus FAIL mean (each feature ranked within the prior 20
   sessions' pauses to percentiles, causal), 1-day block bootstrap. Reported with TIMEOUT counts.
B. Real-time call (1 test): monthly expanding walk-forward logistic regression of RESUME vs FAIL on F1-F7 (rolling-
   percentile inputs; test months from 2023-09, >= 60 training sessions); long at P when the out-of-sample probability is at
   or above its prior-60-session median; PASS iff mean M60 excess of the called pauses minus the uncalled > 0 with the
   block-bootstrap CI above 0 AND > 0 in both halves. Reported: called pauses' raw USD per trade (1 MNQ, stop below the
   pullback low, 60-minute exit, $2 round trip), the base RESUME rate, the mirror (down-trend pauses).
Resolution stated from a DRY run (random-walk outcomes) before the read. The sealed year stays unspent (one spend only
after an explore lead, with the rule frozen).

## 5. Next-step tree

- Fingerprint differences (A) -> describe them to the user in chart terms; feed the passing features to B's forward log.
- B passes -> freeze, ONE sealed spend, then forward (with the book layer, F8) and only then any Sim1 proposal (hr-031,
  hr-073, the user's go).
- Nothing -> parked with the resolution (co-025); the order-book version (F8) continues forward-only.

## 6. Frozen facts before the read (blind build + DRY, 2026-11-30)

- Build (scripts/pause_anatomy/build_events.py; counts and feature quantiles only): 5,282 pauses 2023-03-07..2025-05-16
  RTH 10:00-15:00: 2,812 long-side (big picture up, 531 sessions, median pullback depth 0.74 of the prior up-leg) and 2,470
  mirror. Feature coverage 98-100 percent (F6 needs 10 prior sessions). Medians (long side): F1 -0.052, F2 +0.062, F3 +0.119,
  F4 0.873, F5 0.003, F6 0.293, F7 0.878 (F2 / F3 are partly mechanical: a stalled pullback has upticks after the low; the
  test compares RESUME vs FAIL, which share that mechanic).
- DRY (random outcomes): fingerprint percentile differences have 95 percent CI half-width about 0.023 (detects a shift of
  about 3 percentile points); B scores 2,040 long pauses out of sample, SE of called-minus-uncalled ex60 about 0.045 U
  (MDE about 0.12 U).
