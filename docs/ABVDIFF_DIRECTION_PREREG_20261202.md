# Does NASDAQ-100 aggressive volume (ABVDIFF) point NQ's next move? Pre-registration (row 253)

Status: FROZEN 2026-12-02 (explore run, written before any direction outcome on this series was read). RESULT: NOT SHOWN (look 796), parked.
Family: `abvdiff_direction_20261202`. Claim: `abvdiff_direction_20261202`.
User (2026-12-02): asked whether the sign of ABVDIFF (buyers vs sellers in control across the stocks) says anything about direction;
"You can start it after we're done with all these other things first".

## 1. What ABVDIFF is (Sierra docs, checked 2026-12-02)
Volume traded at the ask or higher minus volume at the bid or lower, summed across NASDAQ-100 stocks, reset at midnight ET
(`ABVDIFF-NQ.scid`, from 2026-05-18). Its SIZE of 15-minute change already showed up for move size (row 252 T3, forward). Its SIGN has
never been tested for direction. It is order flow, not a price-momentum (ROC) input (the user distrusts ROC for direction).

## 2. Data (EXPLORE now, FORWARD later)
- Window: RTH decisions 2026-06-15..2026-11-30 (116 sessions; 2026-05-18..06-14 is inside the sealed year and is NOT used).
- Decision points: the v3 / T5A RTH event times (`scratch/stat_model/events_NQ.parquet`, session RTH), the same population as row 252 T3.
- Globex: does not apply overnight (stocks do not trade 18:00-04:00 ET; pre-market is thin); recorded as such (hr-002).
- Predictor S = signed 15-minute change of ABVDIFF (last print strictly before the decision minus the last print strictly before
  decision - 15 min, same ET day), standardised by the SD of the same quantity over the prior 20 sessions' decision times (hr-003).
- Controls (causal, bars stamped at START, cv-118): NQ's own 15-minute delta (ask - bid volume), standardised the same way; NQ's own
  15-minute log return / ADR20.
- Outcome: NQ log return over the next 60 minutes, close at decision to close 60 minutes later, / (ADR20 / price), from the stitched
  1-minute bars; sessions where the 60 minutes cross 16:00 ET are dropped.

## 3. Test (m = 1, two-sided, alpha 0.05)
- PRIMARY: OLS coefficient of S on the 60-minute outcome with both controls in the regression; 5-session block bootstrap (3,000) of the
  coefficient; two-sided p. Sign of interest: positive = continuation with the stocks' aggressive flow.
- Descriptive (0 tests): the same at 30 and 120 minutes; tercile means of the outcome by S; both chronological halves; within NQ-delta
  terciles; the coefficient without controls.

## 4. Decision
- p < 0.05, same sign in both halves -> a FORWARD prereg (new decisions from 2026-12-03, one read 2027-06-03) as a direction INPUT
  candidate (a lean on the break / join rules), never an order by itself.
- Otherwise -> NOT SHOWN, stating the MDE (the coefficient the run could have detected at 80% power); the idea stays parked, not retired
  (co-025 needs two powered nulls).

## 5. Ledger
One EXPLORE look before the run (tests 1). Script `scripts/stat_model/next_tests/abvdiff_direction.py`.

## 6. Result (look 796, run 2026-12-02)
NOT SHOWN. 96 scored RTH sessions (20 warm-up), 2,092 decisions: coefficient of the signed ABVDIFF tilt on NQ's next 60 minutes, with
NQ's own delta and 15-minute return in the regression, = -0.005 ADR20 per 1 SD [-0.024, +0.018], p 0.51. No horizon shows anything
(30 min -0.004 p 0.46; 120 min -0.006 p 0.58; without controls -0.003 p 0.72); the halves disagree in sign (-0.012 / +0.010); tercile means
do not order (sellers -0.011, mid +0.008, buyers -0.030). MDE (80%) 0.027 ADR20 per SD, i.e. NOT a powered null under co-025 (needs <= 0.015):
the idea is PARKED, not retired. Next step if revived: forward only (fresh days), or a longer breadth history once it accrues.
Side note (descriptive, not tested): NQ's own last-15-minute return had a +0.08 continuation coefficient on the next 60 minutes here.
