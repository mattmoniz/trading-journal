# Order-flow timing rules as SHADOW candidates, judged forward: pre-registration (row 251)

Status: FROZEN 2026-12-02 ~20:37 ET (Claude audit of J201: 7/7 tests, 60/60 parity, --read refused; code at merge 58bc6eeb; F1_ZERO h_stop 10.7146 / h_start 9.1074 in scratch/edge_factory/forward/f1_zero_calibration.json). No forward outcome existed at freeze (0 sessions scored; window starts 2026-12-03). Was DRAFT 2026-12-02.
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
- Fires: rebuilt nightly from `scratch/stat_model/ticks/NQ` (`scripts/fire_sim/build_volbars_500.py` 500-volume split bars) using the
  row-248 live-code extractors (`AMT_TELL_V1` via `scripts/amt_vbars/history_10y_fires.py`, `VACUUM_EXP` taken and
  `VACUUM_EXP_TURN` `S2_IGNITION` taken via `scripts/vacuum_live/shadow.py`), with outcomes attached by
  `scripts/edge_factory/orderflow_universe.py:attach_real_outcomes` (primary research fills, no live gates; `2026-12-02` bridges
  `s1_hist` causally before `2026-12-03` fires are scored).
- Sessions: weekday `live_comparable` sessions only (Sunday-evening-only tick files and non-comparable contract roll sessions are
  excluded from `orderflow_forward_states.parquet` and `--read`; incomplete or missing-tick sessions — `< 16:55 ET` on normal days,
  `< 13:10 ET` on CME early closes, or `evening_missing` on non-roll evenings — are deferred for retry rather than locked in).
- Units, rules, costs ($2.00 MNQ round-trip commission, 1 MNQ), and timing arms (`F1_RIDE_L5`, `F1_RIDE_L10`, `F3_TAPE_M2`)
  exactly as `docs/ORDERFLOW_EDGE_GRID_PREREG_20261202.md` sections 3-5 (code: `scripts/edge_factory/retro.py --universe orderflow`,
  frozen at the row-248 screen commit).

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

## 7. Built (J199, merged e45c51fb, Claude audited; J200 / J201 fixes applied)
- `scripts/edge_factory/orderflow_timing_forward.py` (incremental forward builder: row-248 extractors on `stat_model` 500V split
  bars + `attach_real_outcomes` on complete weekday `live_comparable` forward sessions, frozen `retro.py` arm masks, `F1_ZERO`,
  persisted `volbars500/manifest.csv` + `turn_s1_hist_checkpoint.json` for O(1) nightly updates), `f1_cusum.run_f1_zero_unit` /
  `build_f1_zero_masks`, tests `scripts/edge_factory/test_orderflow_timing_forward.py`. History parity (2022-11-01..03): 60 / 60
  fires identical, P&L diff 0.
- F1_ZERO calibration (outcome-blind, 10 seeds of dry random-walk outcomes over the 2017-22 fire calendar, direct zero-mean null
  false-stop target 0.35 per 100 fires; achieved 0.349807 / 100): h_stop = 10.7146, h_start = 9.1074 (ratio 0.85), lookback 10,
  per-unit blind sigma; saved in `scratch/edge_factory/forward/f1_zero_calibration.json`. Note: with no CUSUM allowance, a unit losing
  ~0.09 sigma per fire is stopped after roughly 120 fires (stated, not tuned on outcomes).
- Nightly: `forward_nightly.sh` step 9b (counts only). `--read` refuses before 2027-06-03 / 400 always-on fires / 120 sessions (or
  while DRAFT) and logs a FORWARD look.
- Amendment log: **J200 / J201** (2026-12-02) — fixed `--read` jackknife key (`p_one` -> `p_one_pos`) and placebo (`retro.run_placebo_screen`
  for F1/F3 + per-unit calendar shift for F1_ZERO, median/SD/p95 saved, missing/non-finite placebo fails, `< 120` days requires
  `--force-read`); aligned Section 2 to the built `stat_model` + `attach_real_outcomes` pipeline; excluded Sunday-only /
  non-`live_comparable` / incomplete sessions with retry; added O(1) manifest + `s1_hist` checkpoint; recalibrated `F1_ZERO` to
  0.35 false stops per 100 fires (`h_stop = 10.7146`, `h_start = 9.1074`).
- Freeze waits for Claude review of J201; scoring of 2026-12-03 happens at the 2026-12-04 17:05 run (timer moved from 16:20 on 12-02), so the freeze lands first.
