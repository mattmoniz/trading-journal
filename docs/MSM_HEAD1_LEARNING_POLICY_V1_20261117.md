# Market-state model Head 1 — LIVE LEARNING POLICY v1 (frozen 2026-11-17; supersedes the learning-loop section of docs/MSM_HEAD1_FORWARD_PREREG_20261117.md, whose R1 / R2 gates are unchanged)

Why a separate document: the forward prereg was frozen (hash in docs/MSM_HEAD1_FORWARD_FREEZE_20261117.json) before the cadence, drift and bias-correction work; R2 still scores the FROZEN DEPLOY model exactly as frozen. This document fixes how the LIVE forecast (the one the Monitor page shows and that step-3 uses) learns. Its sha256 is recorded in the commit that adds it.

Evidence (all prequential; worker jobs by Hydrogen Medium, reviewed by Hydrogen High; claims msm_refit_cadence_drift_20261117, msm_bias_correction_20261117):
- Refit cadence (sealed year, look 403): frozen +3.1%, monthly +7.4%, weekly +8.6% (weekly - monthly from one quarter only).
- Drift trigger (looks 404, 406): one extra refit on the sealed year (2025-07-17) and one on the forward era (2026-08-17), each in the worst stretch; forward MONTHLY + DRIFT +5.4% vs frozen +2.1%.
- Bias correction (looks 407-408): designed on the sealed year by a pre-fixed rule, applied unchanged to the forward era: +3.3% [+0.6, +6.3] over the uncorrected live track; mean residual -0.079 -> -0.028.

## The policy (exact)
1. Data: nightly extension of the tick store, minutes, events, inputs and labels by the same code.
2. Monthly refit: on the first trading day of each month, CAND and FLEX-BASE (scripts/msm/cv.py FittedModel, class by inner CV) are refitted on all rows with date < that day; the refit becomes live.
3. Drift-triggered extra refit (definitions as in the forward prereg learning section, review scratch/hydrogen_msm_drift_review_20261117.md): ld = CAND loss minus its own FLEX-BASE loss and cal = |weighted mean(y60 - CAND)|, each over the trailing 10 out-of-sample sessions; fires at the start of day d when either exceeds the 97.5th percentile of all earlier out-of-sample 10-session windows (history seeded from the explore monthly walk-forward and the sealed and forward prequential scores); 10-session cooldown after any refit; none within 5 exchange trading sessions before the next monthly refit.
4. Bias correction (variant C3_C2_H20_cry, scratch/hydrogen_msm/bias_correction.py): the live prediction on day d = CAND prediction + c_d, c_d = lambda x EWMA of daily weighted-mean residuals (y60 - CAND) of sessions < d (half-life 20 sessions), lambda = n / (n + 10) with n = sessions seen; the state CARRIES across refits (not reset); state continued from the end of the forward R1 period. Known limitation (Hydrogen): a half-life of 20 lags sharp reversals; NOT retuned on the spent R1 data.
5. Touch probabilities: the probability that a +/- u box is touched within H is taken from the DIRECT TIME-OUT heads (to60 / to15 models), never from a Brownian mapping of the range forecast (that mapping under-predicts NQ time-outs by about 0.07 even at zero range bias; Hydrogen review). Their own calibration is checked in the forward reads before any use.
6. Monitoring and alarms: as in the forward prereg (prequential 60-session comparison vs the frozen anchor and ridge(B + sigma); break-only alarms with automatic recovery). The pure MONTHLY track and the uncorrected track are shadow-logged.
7. Nothing here changes live orders.
