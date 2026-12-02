# Order-flow timing rules as SHADOW candidates, judged forward: pre-registration (row 251)

Status: DRAFT 2026-12-02 (before any forward outcome exists; the forward window starts 2026-12-03).
Family: `orderflow_timing_forward_20261202`. Claim: `orderflow_timing_forward_20261202`.
User (2026-12-02 ~17:50 ET), choosing option C of decision `orderflow_setups_on_sim1_after_10y_null_20261202`: keep only the timing
variants that beat random timing, as SHADOW candidates for a new test. AMT_TELL_SHORT demoted off Sim1 the same evening (the other tell /
vacuum / turn types were already demoted); every fire keeps writing SHADOW rows.

## 1. Why, and what history already says
Row 248 (look 786, 2017-22, live code): taking every tell / vacuum / turn fire lost about $4.4 per fire, every year, before any rule;
no edge before costs. Three timing arms beat their random-timing placebo (real timing information): F1_RIDE_L5 (+$11.2 / day vs
placebo p95 $9.4), F1_RIDE_L10 (+$11.7 vs $11.3), F3_TAPE_M2 'today's tape' (+$33.1 vs $21.0). All three still lost money on their own
(-$55k to -$88k over 6 years). So the honest prior is: these rules trade LESS of a losing book at better times; whether that ever turns
into money is what this forward test asks. Opus review (12-02): the F1 CUSUM compares a unit with its own trailing average and so never
stops a steady loser; F1 arms are kept here exactly as screened (frozen), and a corrected arm is added (F1_ZERO).

## 2. Data (forward only, never seen)
- Fires: every live tell / vacuum / turn SHADOW row in `active_setups` from 2026-12-03 (cluster primaries, hr-007), outcomes from the
  fire_sim forward path (the same simulate code row 248 used; cv-125: SHADOW rows must keep being written, checked at the first fire).
- Units, rules and costs exactly as `docs/ORDERFLOW_EDGE_GRID_PREREG_20261202.md` sections 3-5 for the three arms (code:
  `scripts/edge_factory/retro.py --universe orderflow`, frozen at the row-248 screen commit).

## 3. Arms (m = 4)
- F1_RIDE_L5, F1_RIDE_L10, F3_TAPE_M2: as screened in row 248.
- F1_ZERO (new, Opus fix): a unit is ON while the one-sided CUSUM of its own per-fire net P&L (after costs) against ZERO has not
  crossed its stop threshold; threshold and restart calibrated on 2017-22 OUTCOME-BLIND (synthetic zero-mean fires with the units' own
  fire counts and P&L dispersion: false-stop rate per 100 fires matched to F1_RIDE_L10's), fixed before the forward window.
- Always-on (every fire) is reported, not tested.

## 4. Read (ONE, at 2027-06-03 or 400 forward fires taken by always-on, whichever is later)
- Each arm: own net $ per day > 0 (one-sided, day-blocked), Holm m = 4 at 0.10, AND beats always-on, AND beats its random-timing
  placebo p95. Counts only before the read (blind stream: no P&L shown on cards, hr-019 / cv-006).
- PASS: a candidate for Sim1 only via hr-031 + hr-073 + the user's go. FAIL: the order-flow book stays SHADOW; the timing finding is
  recorded as information without profit.

## 5. Optional earlier evidence (needs the user's go, not part of this prereg's read)
Row 248's sealed year 2025-05-17..2026-06-14 is unspent. Spending it once on these 4 arms (own P&L > 0) would give an answer months
earlier; it can be spent only once, with a new look via spendSealedLook and the user's explicit go.

## 6. Build (next)
A nightly forward scorer reusing retro.py's frozen arm code on the forward SHADOW fires (counts only on the card), the F1_ZERO
outcome-blind calibration, a review-only pass, then FREEZE before the first forward session is scored.
