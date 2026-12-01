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

## Revision 1 (2026-12-01 ~01:30 ET, BEFORE the DRY batch and before any ES label is read): the Opus xhigh critique's MUST-FIX applied

Critique: `scratch/.../opus_critique_v2_prereg.md` (7 MUST-FIX, 9 SHOULD-FIX, a 26-row subtle-decisions table). My own first DRY (shuffle, and a +0.03 plant, 01:15) had already shown the problem independently: early stopping kept 1-61 trees, and the model fired about 30 times a year. Where this section conflicts with sections 1-7, **this section wins.**

### MF1: model and firing

- **Trees:** 400, fixed. No early stopping.
- **Score:** s = (pred_long - pred_short) / 2. Side = sign(s).
- **Firing:** an event fires when |s| is at or above the 0.85 quantile (r = 0.15) of |s| over a trailing window, then the one-position rule applies. No label is used.
  - **Trailing window:** every Globex event of the 60 sessions before the current session, plus the earlier events of the current session, all scored by the SAME fold model.
  - **Fold start:** the window reaches back into the last 60 training sessions.
  - **Minimum:** at least 200 events in the window, otherwise no fire.
- **Rates:** realised rates are reported, never tuned.

### MF2: what the firing rate means

Share r = 0.15 of events cross the threshold. After the one-position rule, expect about 200-300 trades per year, about 1,500-2,100 out-of-sample trades in total. Crossings are not trades.

### MF3: gates (replaces section 5's gates; the look logs tests = 2)

Both gates must hold, on the STRESS band.

1. **Gate A: ranking skill on every out-of-sample ES Globex event, one-sided p < 0.05.**
   - Rank s, and the realised STRESS gross long R, within each (calendar month x ET hour) cell, as percentile ranks.
   - Subtract each cell's mean rank: a_i, b_i.
   - IC = sum(a_i x b_i) / sqrt(sum a^2 x sum b^2).
   - p: take the per-session contributions x_d, centre them, and resample in 5-day blocks (10,000 times, seed 20261130). p = (1 + #{boot mean >= IC}) / 10,001.
2. **Gate B: the trade rule realises it, one-sided p < 0.10.**
   - Fired trades: mean(R_trade - R_random_hour) > 0.
   - R_random_hour is the mean STRESS net R of 200 random events from the same calendar month, ET hour and side.
   - Day-block bootstrap of the daily sums (5-day blocks, 10,000 resamples).

**Reported, not gating:**
- the flipped trade (a duplicate of gate 1 with symmetric fill-anchored barriers, correlation -0.998) and same-day random
- the within-session and pooled IC
- deciles of |s| on all events
- crossings and trades by fold
- hour buckets, long / short, per year, both bands
- the historical-cost R

### MF4: DRY (NQ only, the same `train_v2.py` path, only the label source switched)

- **Shuffle:** NQ v2 Globex labels move between sessions in 5-day blocks, with both sides of an event together.
- **Plant (symmetric):** +a R to the side chosen by sign(delta_15), -a R to the other side. Events with delta_15 = 0 or NaN get no plant.
- **Runs:**
  - 10 null shuffles (seeds 1-10)
  - 5 runs at a = 0.03 (seeds 11-15)
  - 5 runs at a = 0.015 (seeds 16-20)
- **Accept the pipeline only if:**
  - PASS (both gates) in at most 2 of the 10 null runs (P(3 or more | alpha 0.05) = 1.2%, cv-120)
  - AND PASS in at least 4 of the 5 runs at a = 0.03
- **Boundary:** a = 0.015 is reported as the detection boundary.
- **No re-tuning:** never raise a after a miss. If the DRY fails, the ES look does not happen; a design change comes first, as a new revision.

### MF5: order

1. DRY accepted and recorded here.
2. ES feature list frozen (`train_v2.py --root ES --freeze`). The git commit of `scripts/stat_model/` and `scripts/msm/fire_sim.py` goes into the look payload.
3. ONE ES look.
4. `recordClaim()` with the result and the next step.
5. Only then the NQ description.

No ES re-run: a later fix is a new, reported look, and the first result stays on record.

### MF6: section 6 (NQ forward shadow, only if ES passes), replaced

- **What runs:** the NQ v2 model, retrained each Dec 14, scored live by a sidecar on the same code after a parity test. No orders.
- **Bands:** LIVE band once the sidecar's own lag is measured, STRESS until then.
- **Kill check:** stop at 100 trades if mean net R < -0.10 (about a 7% false-kill rate).
- **Full read at 2 years:**
  - (i) forward Gate A IC > 0 at p < 0.05 (powered for IC >= 0.035), AND
  - (ii) the 90% lower bound of mean net R > -0.03.
- **Plainly:** forward P&L cannot confirm a ~0.02 R edge on one instrument (that would need about 5,000 trades). The forward read shows whether the skill persists and rules out a disaster. It is longer than the six-week Sim1 cap, which does not bind because it places no orders.

### MF7: next-step tree

| ES result | Next step |
|---|---|
| A and B pass | NQ forward shadow (MF6) |
| A passes, B fails | The skill is real but the trade rule does not realise it: a new prereg on the trade rule, judged on forward days only |
| B passes alone | Parked: a trade-rule result without ranking skill is not trusted |
| Both fail | The NQ lead is parked as NQ-specific (co-025: parked, not retired). Next step: a one-year, no-order NQ forward IC read |

The claim must say that ES and NQ trade the same nights and that the ES model uses NQ features. An ES result therefore rules out NQ-specific quirks, not lucky nights.

### SHOULD-FIX applied

- **ES costs:** 1 MES ($5 per point, $2 round trip assumed; MES is not in `instruments.js`, hr-005). ES net R is reported, never gated.
- **Population:** decision times 16:00-17:00 ET are dropped (cv-058; their labels are truncated).

### DRY result (MF4), 2026-12-01 02:05 ET: pipeline ACCEPTED

Shuffled NQ v2 Globex labels, `train_v2.py --dry`, result files `scratch/stat_model/stat_model_v2_NQ_dry_*_s*.json`.

| Runs | PASS | Notes |
|---|---|---|
| Null, 10 runs | 0 of 10 | the rule allowed at most 2 |
| Plant +0.03 R, 5 runs | 4 of 5 | the rule required at least 4. IC +0.017 to +0.041; Gate A p <= 0.016 in all 5; Gate B p 0.003-0.118 |
| Plant +0.015 R, 5 runs (the boundary) | 0 of 5 | Gate A p < 0.05 in 4 of 5; Gate B (the trade rule) did not realise it |

Realised rate: 301-353 trades per year in every run.

## Amendment 2 (2026-12-01 03:35 EST, after the Opus xhigh final review, BEFORE any forward session is scored or read)

Nothing above is edited. This amendment changes the FORWARD read definition and records errata. It changes no past verdict.

1. **Gate A cells (MF-A).**
   - **Finding.** Ranking within calendar-month × ET-hour cells subtracts a cell mean that includes later events of the same month. Their prices already contain the current event's 2-hour outcome, so a score that fades distance from highs or levels gets IC > 0 by construction.
     - Measured on a pure random walk: month × hour IC +0.097 to +0.110, against hour-only −0.003 to +0.023 (Opus c3: +0.085 to +0.099 on shuffled real returns).
     - v2 is such a fader: Spearman of s with distance from highs or levels is −0.16 to −0.34.
   - **Audit (look 667, post-hoc, spent data):**

     | | Pre-registered month × hour IC | Hour-only cells IC |
     |---|---|---|
     | ES | 0.0566 | 0.0454 (p 0.001) |
     | NQ | 0.0460 | 0.0370 |

     The ES PASS stands: hour-only Gate A has p 0.001, and Gate B carries no such bias.
   - **From now on, Gate A, and the forward 2-year read in MF6, use rank IC with ET-hour-only cells** and the same 5-day block bootstrap of per-session contributions (`forward_shadow.forward_ic`). `ic_within_session` is dropped as biased.
2. **Erratum (DRY boundary).** At +0.015 R, Gate A had p < 0.05 in **3** of 5 runs (seeds 17, 19, 20), not 4. The acceptance rule was applied correctly.
3. **Erratum (MF6 band).** The forward shadow is a nightly batch (weekdays 16:20 ET), not a live sidecar. Its R is STRESS (primary) and REALISTIC for the whole forward test; no LIVE band.
4. **Forward input parity (MF-B, MF-C, S2–S5).** History is byte-identical (2,551 VIX dates; COT rebuild identical, with the API matching all 3,445 zip rows).
   - **VIX:** CBOE has no same-day row at 16:20, so a trade date past the file's last row gets that file's last close.
   - **COT:** reports newer than the saved CFTC zip come from the CFTC public reporting API, added only after a parity check against the zip history.
   - **Tick gaps:** a session with less than 90% STRESS-label coverage is retried for 3 days, then scored with `low_label_cover`. Roll-week Tuesdays are naturally 46–89% covered (26 of 1,749 walk-forward sessions).
   - **One-position rule:** it uses only earlier sessions' trades.
   - **Audit trail:** every scored event's feature vector is kept (`forward/features_fwd.parquet`).
   - **Replay parity after these changes:** 97/97 trades, R identical (09-01 to 11-19).
5. **Data warnings.** The nightly prints DATA WARNING lines and the card shows them for: a stale VIX file, COT more than 10 days old, a missing next NQ/ES/ZN quarterly or next two VX monthly Sierra file, and low label coverage.
   - The 2-year read reports results with and without the sessions scored while a VIX, COT or contract warning was active.
   - The verdict uses all sessions unless a warning lasted more than 5 sessions in a row. Those runs are excluded and listed.
6. **Retrain (S1).**
   - The Dec-14 retrain checks the training path by retraining the latest walk-forward window. The check passes at s correlation ≥ 0.95 and side agreement ≥ 0.85; the exact difference is always reported.
   - Why a tolerance: the 12-01 02:13 re-ingest changed `avg_trade_size_15_rel` on about 22 of 39,970 training rows, boosting diverges from tree ~90, and a retrain gives correlation 0.987 / side 94.4%. On the 22:31 inputs it was exact.
   - Model files are written only after the check passes.
   - Known limit: training is capped at `train_v2.FREEZE` (labels end 2026-11-27). The 2027 window model is therefore effectively the fixed model. Labels must be extended past FREEZE before the 2027-12-14 retrain, or that retrain adds nothing (tracked in OPEN_THREADS).
7. **ES net.** ES skill is not profit: −0.043 R/trade at STRESS fills (−65.8 R over 1,546 trades), +0.002 at REALISTIC.
