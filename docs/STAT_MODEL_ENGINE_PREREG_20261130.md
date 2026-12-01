# Pre-registration: Statistical Edge Model engine (register row 226), walk-forward 2016-2026

Family `stat_edge_model_20261130`. Written 2026-11-30 ~20:45 ET (time from `date`), while features were built and labels were being built blind (the builders print fill counts only), before any label was read or summarised. Frozen at its commit.

Design: `docs/STAT_MODEL_DESIGN_20261130.md` sections 11 and 12. Plan and gates: `docs/NQ_STAT_MODEL_PHASE0_AUDIT_20261130.md` section 9.

Code:
- `scripts/stat_model/` (`events.py`, `features_bars.py`, `features_ticks.py`, `labels.py`, `train.py`)
- tick store: `scripts/msm/tick_store.py --contracts roll`

## 1. Data and windows

- **Instrument:** NQ front month by the causal latched roll (`roll.py`). Coverage starts 2016-09-09. Thin-front sessions are excluded.
- **Missing tick days:** 8 NQ calendar days have no ticks, because the shared reader refuses their stray old-format records: 2017-03-12, 2017-03-15, 2017-03-28, 2017-06-04, 2017-08-20, 2017-09-03, 2018-04-16, 2018-11-08. Events on them get no label and drop out. Every other day is checked tick-for-minute against the independent 1-minute reader (`check_tick_store.py`).
- **Freeze date:** FREEZE = 2026-11-30, the last complete session before this prereg. `train.py` refuses any later session.
- **DISCOVERY:** 2016-10-07 to 2022-12-13. Walk-forward inside it.
- **SEEN:** 2022-12-14 to 2026-11-30. This is the second check. It is read once, after the discovery verdict is recorded.
- **FORWARD (sealed):** sessions after 2026-11-30. Scored only by the forward shadow run, never by `train.py`.

## 2. Decision points

A symmetric CUSUM on 1-minute closes in ADR20 units (h = 0.10 ADR).
- It resets each session and at each contract change.
- Decision time is the close of the crossing bar.
- That gives ~28 RTH and ~19 Globex events per session (`reports/stat_model_no_outcome_checks_NQ.json`).

## 3. Features

Every column of `features_bars_NQ.parquet` and `features_ticks_NQ.parquet`, except:
- the identifiers: `decision_ts`, `trade_date`, `session`
- the raw point-scale value `adr20`
- the raw VX price levels `vx_front` and `vx_second` (their spread, slope, basis and change stay in)

Plus the label shape (`w_adr`, `h_min`) as two inputs. The frozen column list is written to `scratch/stat_model/feature_list_frozen.json` by `train.py --freeze`. NaN stays NaN for the trees. The linear baseline uses median imputation plus missing-indicators.

## 4. Labels and target

- **Directions and shapes:** both directions. Symmetric barriers at W x ADR20 from the decision price, W in {0.10, 0.20, 0.40}. Time barrier H in {30, 60, 120} minutes, capped at the 17:00 close.
- **Fills:** on ticks with `fire_sim.simulate_fire`, using the STRESS delay (90 s after the bar close) and the STRESS trade-through.
- **Target:**

  ```
  R_net_today = gross_pts / (W x ADR20_event) - cost_pts(outcome, STRESS, session) / (W x ADR_TODAY)
  ```

  ADR_TODAY is the median ADR20 of the last 20 non-thin sessions up to FREEZE, computed in code. The historical-cost R `(gross_pts - cost_pts) / (W x ADR20_event)` is reported only.
- **REALISTIC band:** a reported sensitivity in a later run, not a gate.

## 5. Models (no hyperparameter search)

**Models:** one model per session (RTH, GLOBEX) per side (long, short), 4 models. Each is fit on all 9 shapes pooled (rows = event x shape).

**Trees (the model's own decision tree):** LightGBM regression, fixed settings:

| Setting | Value |
|---|---|
| num_leaves | 31 |
| learning_rate | 0.03 |
| n_estimators | 400 |
| min_child_samples | 200 |
| subsample | 0.7 (bagging every iteration) |
| colsample_bytree | 0.7 |
| reg_lambda | 1.0 |
| seed | 20261130 |

**Linear baseline:** ridge regression (alpha 1.0) on standardised features, with the same rows and weights.

**Sample weights:** AFML average uniqueness of each label within its (session, side, W, H) group, from the overlap of the label spans [entry, exit].

**Walk-forward (purged, expanding):**
- Test windows are one year each, starting Dec 14: 2017-12-14 to 2018-12-13, ..., 2021-12-14 to 2022-12-13 (DISCOVERY folds). Then 2022-12-14 to 2023-12-13, 2023-12-14 to 2024-12-13, 2024-12-14 to 2025-12-13, and 2025-12-14 to FREEZE (SEEN folds).
- Each fold trains on all earlier events.
- Purge: training rows whose label exit is at or after the test start are dropped.
- Embargo: one session.
- 2016-10-07 to 2017-12-13 is training-only (no out-of-sample trades).

## 6. How it fires (out-of-sample)

1. At each event, the session's two models predict E[R_net_today] for all 9 shapes x 2 sides.
2. The best of the 18 fires if it is above tau_session.
3. One position at a time across both sessions, 1 MNQ. Events during an open position are ignored. The trade is the label of the chosen side and shape.
4. tau per session is chosen from {0.00, 0.025, 0.05, 0.10, 0.15, 0.20} R on the DISCOVERY out-of-sample folds only. It maximises total net R, subject to an average of at least 50 trades per year; ties go to the higher tau. It is frozen before SEEN.
5. No daily stop in this run. The max daily loss, the worst day and the prop $2k trailing drawdown are reported. The daily stop is derived later by the pass race.

## 7. Gates (DISCOVERY out-of-sample, per session; revision 2 item 2)

1. Mean net R per trade > 0. The stationary block bootstrap on daily net R (mean block 5 days; sensitivity 3 and 10), centred under the null, gives a one-sided p. Benjamini-Hochberg q 0.10 is applied across the two sessions.
2. It beats the same-direction random-time baseline. For each trade, take a random event in the same session type and calendar month with the same side and shape. The paired mean difference must be > 0, judged by a day-block bootstrap (200 random draws averaged).
3. It beats the direction placebo: the same event and shape, opposite side. The paired mean difference must be > 0.
4. No calendar year carries more than 50% of total net R.
5. The trees beat the linear baseline: total out-of-sample net R, each with its own tau chosen by the same rule.

**PASS (per session)** = all five. **SEEN confirmation** = mean net R > 0, and gates 2 and 3 hold on SEEN.

**Reported, not gating:**
- t-stat, deflated Sharpe, PBO (CSCV, 16 blocks over the tau grid x {trees, linear})
- profit factor, win rate, max drawdown, trades per year
- year, side and shape tables
- historical-cost R
- feature importance (gain, and mean |SHAP| from LightGBM `pred_contrib` on out-of-sample rows)

## 8. Looks (hr-023)

- `train.py --phase discovery` logs ONE explore look (tests = 2 sessions) before it reads a label.
- `train.py --phase seen` logs ONE look, only after the discovery claim is recorded.
- A bug fix after a read is a new look and is reported as such.

## 9. Next-step tree

- **PASS + SEEN confirms:** that session goes to the forward shadow sidecar, live features with the same code and a parity test. It is judged against B0 on the sealed forward window (non-inferiority, power stated). No orders without the user's go.
- **PASS, SEEN fails:** parked. Report which years and what changed. Next step: the REALISTIC band and feature-family ablations, as a new prereg.
- **NOT PASSED:** parked per session with its numbers (co-025: never retired on one read). Next steps: tick features from ES (lead-lag), a meta-labelling variant, a different event threshold. Each is a new prereg.

## 10. Review order

On the user's instruction (2026-11-30: "after you've built everything make sure you build the chart and then have opus extra check everything"), the Opus xhigh review of the whole build comes after the results page is built. Three Opus design reviews preceded the build (`scratch/stat_model/opus_*`).

A bug found by that review is fixed and re-run as a new, reported look.

## Amendment 1 (2026-11-30 ~21:30 ET, before any real label was read)

**What the DRY run showed:** on pure-noise outcomes (`STAT_DRY=noise`, `scratch/stat_model/dry_noise.log`) the gates failed as they should, but RTH came out at p = 0.065 (vs random 0.054). Section 6 chose tau on the same discovery years that the gates judge, so the best of 36 tau pairs was selected on the judged data and noise looked slightly good. PBO 0.73 and deflated Sharpe 0.17 flagged it; the gates should not depend on catching that.

**Change:**
- The discovery out-of-sample trades are simulated with tau chosen NESTED. Each test year uses the tau that the section 6 rule picks on the earlier out-of-sample years only. The first year (2018) has no earlier year and uses 0.05 R for both sessions, the middle of the grid.
- The gates of section 7 are computed on these nested trades. The trees and the linear baseline are treated alike.
- The tau carried to SEEN is still the section 6 rule applied to all discovery years.

Nothing else changes.
