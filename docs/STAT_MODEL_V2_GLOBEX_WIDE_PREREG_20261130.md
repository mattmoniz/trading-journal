# Pre-registration: Statistical Edge Model v2, Globex only, one wide shape, skill confirmed on ES first

Register row 228. Family `stat_edge_model_v2_20261130`. Written 2026-11-30 overnight (the user said "keep going until it's done, don't wait for me"), BEFORE any v2 label exists and before any ES label of this family is read.

Parent:
- v1 `docs/STAT_MODEL_ENGINE_PREREG_20261130.md`, NOT PASSED (looks 663 / 664)
- Opus xhigh build review `scratch/.../opus_review_stat_model_build.md` (must-fix M1-M6, should-fix S1-S11, recommendation for item 12)

## 0. Why this test, and why this way

**What v1 found.** On NQ 2018-2026, the Globex trees picked direction better than random-time trades and better than the flipped trade in both windows. The net edge was about the size of the cost.

**The lever.** Width is the only lever that changes the skill-to-cost ratio by mechanism. At 0.40 x ADR, the cost in R is a quarter of what it is at 0.10.

**Why NQ cannot judge it.**
- This variant was chosen after seeing NQ 2016-26, so any NQ backtest of it is description, not confirmation.
- So skill is judged on ES Globex. ES labels were never built or read in this family.
- Profit on NQ is judged only on forward days.

**Caveat.** ES and NQ trade on the same days and are highly correlated. ES is a strong but not fully independent replication.

## 1. What is fixed from v1 (all before any v2 read)

- **M1 tie-break / max-of-18:** one shape only, so there is nothing to tie.
- **M2 ADR:** cost in R at ADR_COST = the median ADR20 of the last 250 sessions up to FREEZE, per instrument. The historical-cost R is reported alongside.
- **M3 fill:** barriers anchored to the fill print (`fire_sim.simulate_fire_anchored`).
- **M5 levels across rolls:** a level whose source bars are another contract than the current bar is NaN. This covers prior-day RTH levels, week and month opens, and prior-week high and low.
- **M6 lookahead:** FOMC_UNSCHED events are excluded from the "minutes to" and "release day" flags. "Minutes since" keeps them, because they are known once they happen.
- **S1 COT:**
  - Among available reports, the newest as-of wins (ties resolved).
  - COT features are NaN from each government-shutdown start to 8 weeks after its end: 2018-12-22..2019-03-22 and 2025-10-01..2026-01-13 (conservative, since the CFTC catch-up dates are not fetched).
- **S2 feeds:**
  - VX current contracts and ZN H27 are ingested before features are built.
  - `vx_front_chg_15` is time-based (15 minutes, not 15 rows) and NaN across a front-contract switch.
- **S3 threshold:**
  - Fire when the better side's prediction is at or above the q-quantile of the same model's out-of-fold training predictions.
  - The out-of-fold predictions come from 4 contiguous time blocks of the training set, each with a purge.
  - q is set so the expected rate is about 150 trades per year per instrument: q = 1 - 150 / (Globex events per year in that fold's training window).
- **S4 duplicates:** one row per event and side.
- **S5 DRY:**
  - Shuffle NQ (already spent) real Globex labels across days in 5-day blocks, which keeps their distribution and destroys any signal.
  - Plant +0.03 R on a pre-chosen feature rule, then run the pipeline. It must detect the plant (gate p < 0.05) in the plant run and not in the plain shuffled run.
  - This runs before the ES look.
- **S8:** one cost formula (`labels.cost_pts`, imported by training).
- **S11:** LightGBM `n_jobs = 6`.

## 2. Data and windows

- **ES (the skill test):** Globex events, CUSUM h = 0.10 ADR on the ES stitched front month (same `events.py`). Features are the same families with ES as the instrument and NQ + ZN as the cross markets (`features_bars.py` v2, `features_ticks.py`).
- **Burn-in (Opus item 7):** the first scored year starts after at least 3 years of training. Test windows run Dec 14 to Dec 13: 2019-12-14 to 2020-12-13, then 2021, 2022, 2023, 2024, 2025, and 2025-12-14 to FREEZE = 2026-11-30. Expanding training, purge on label end, one-session embargo.
- **NQ:** the v2 pipeline is run on NQ only as (a) the DRY on shuffled labels and (b) a DESCRIPTION of the same years. That description is explicitly not a test, because NQ is spent.

## 3. Label (one shape, both directions)

- **Entry:** a market entry after the band delay from the bar close.
- **Barriers:** symmetric stop and target at 0.40 x ADR20 from the fill print. Time barrier 120 minutes from the decision, capped at the 17:00 close.
- **Bands:** two in the same pass (hr-041):
  - STRESS (90 s, 3/4 ticks, 2-tick through)
  - REALISTIC (15 s, 1 tick, 1-tick through)
- **Gross:** gross points are simulated at zero slippage. Cost per band is added per outcome by the one cost formula.

## 4. Model

**Trees:** for each side, a LightGBM regression of GROSS R (gross points / (0.40 x ADR20)) on the frozen v2 feature list. Fixed settings:

| Setting | Value |
|---|---|
| learning_rate | 0.03 |
| num_leaves | 15 |
| min_child_samples | 300 events |
| subsample | 0.7 (every iteration) |
| colsample_bytree | 0.7 |
| reg_lambda | 5.0 |
| n_jobs | 6 |
| seed | 20261130 |
| early stopping | on the last 20% (by time) of the training window, 50 rounds, max 800 trees |

**Firing:**
1. At an event, the side with the higher prediction is the candidate.
2. It fires if that prediction is at or above the fold's quantile threshold (S3).
3. One position at a time, Globex only, 1 MNQ-equivalent.

**Uniqueness weights:** AFML average uniqueness of the label spans, per side.

## 5. The ES skill test (ONE logged look)

Out-of-sample ES Globex trades, scored per band in net R at ES's own ADR_COST.

**Gates.** Both must hold. Each is one-sided, day-block bootstrap (5-day blocks, 10,000 resamples), p < 0.05, on the STRESS band:
1. **Timing skill:** mean(R_trade - R_random_hour) > 0. R_random_hour is the mean R of 200 random events from the same session, calendar month, ET hour and side.
2. **Direction skill:** mean(R_trade - R_flipped) > 0. R_flipped is the same event's opposite side.

**Reported, not gating:**
- mean net R in both bands, with p
- per year
- deciles of prediction vs realised R
- trades per year
- the long and short split
- the same-day-matched baseline
- the historical-cost R

**ES PASS:** both gates. ES costs are a larger share of its ADR, so ES judges skill, not profit.

**ES FAIL:** the NQ Globex lead is parked as likely NQ-specific (co-025: parked, not retired; the next step is written in the claim).

## 6. Only if ES passes: NQ forward shadow (no orders, the user's go needed for anything live)

- **What runs:** the v2 NQ Globex model, trained on all NQ through FREEZE, scored live by a sidecar on the same code (parity test against this pipeline first). Events from 2026-12-01 onward. LIVE band once the sidecar's own lag is measured; STRESS until then.
- **Kill check at 100 trades:** stop if mean net R < -0.10.
- **Full read at 300 trades:** PASS = mean net R > 0 at one-sided p < 0.10 AND it beats hour-matched random at p < 0.10.
- **Power, stated plainly:** at about 3 trades a week, 300 trades is about 2 years. Six weeks (about 18 trades, standard error ~0.12 R per trade) can only catch a disaster, not confirm a ~0.03 R edge.

## 7. Review

Opus xhigh critiques this prereg before the DRY and before the ES look (hr-031). Its must-fix items are applied, or rebutted in an amendment, before freezing.
