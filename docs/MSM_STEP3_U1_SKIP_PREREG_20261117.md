# Pre-registration DRAFT: step 3, use U1 — SKIP a fire whose target is too far for the forecast next hour (2026-11-17; no fire outcome read by this family)

Design: docs/MSM_STEP3_DESIGN_DRAFT_20261117.md; Hydrogen High critique scratch/hydrogen_msm_bias_step3_review_20261117.md Part B (U1 first, ACTIVE only, binary skip at 1 MNQ, outcome-blind cutoff, park U2 until after the payoff-shape Read 2 of 2027-01-08, U3 deferred). Forecast: docs/MSM_HEAD1_LEARNING_POLICY_V1_20261117.md (+ v1.1).

## Population (outcome-blind, scripts/msm/score_fires.py)
Forward ACTIVE, RTH, cluster-primary fires (active_setups origin_status ACTIVE, is_cluster_primary) with entry zone, stop and t1 set, from 2026-06-15. Target distance = |t1 - entry midpoint|. EXCLUDED (fixed geometry rule, not outcome-based): fires with target distance >= 1,000 points, i.e. setups whose stored t1 is a placeholder because they exit on time or a runner (as of 2026-11-16: VACUUM_EXP 72, AMT_TELL 50, POC_ROTATION_JOIN 10, 1 other; 133 of 1,021 scored). Core so far: 888 fires on 70 days, 140 setup types.
Forecast at each fire: decision minute = fired_at floored to the minute; inputs by the research code; the RANDOM-time population's live learning-policy track (that day's live model + bias correction) — fires happen at arbitrary times, the random-time model passed the sealed spend (+3.2%); forecast range F = exp(predicted log range / price) x price, in points.

## The rule (frozen now)
SKIP when target distance > K x F, else TAKE. K = 0.50: the 80th percentile of target distance / F over the core fires scored to 2026-11-16 (0.504, outcome-blind; about 20% of fires skipped). Within the core, the forecast rule and a plain largest-target rule overlap on only 62% of the skipped fires, and the forecast varies about +/-36% within a setup type, so the rule carries state information beyond target size.

## The counted test (ONE test, FORWARD look; Holm not needed)
Statistic: paired mean dollars per core fire, U1 minus TAKE-ALL, a skipped fire counting $0 (so the total-dollar effect is measured), using each fire's RECORDED real outcome (actual_pnl under the house REAL_TRADE_FILTER: Sim1 fills, 1 MNQ, $2 round trip already included). Day-blocked bootstrap CI, 1-day and 5-day blocks.
PASS = the mean > 0 with BOTH CI lower bounds > 0 AND U1 also beats (point estimates > 0, CIs reported) the two control skips with the SAME number of skipped fires: (b1) the identical rule with the plain ridge(B + sigma) forecast, (b2) skipping the fires with the largest target distance (no forecast). Reported: $/day, $/taken trade, win rate of skipped vs taken fires, SHADOW fires (secondary, same rule), splits ex-FOMC / NFP, ES-missing, before / after 2026-10-12, an exitSim REALISTIC re-simulation of the same fires (one simulator, scripts/lib/exitSim.mjs) as a sensitivity.

## When the read happens (power)
At the freeze the core holds about 178 would-skip fires on ~70 days; the read waits until at least 250 skipped core fires AND 100 trading days exist (Hydrogen: 'N_skip >= 250 or N_days >= 150'; this uses both, the stricter pairing), counted from 2026-06-15. All fires to the read date count; the rule was fixed without any outcome by this family (other studies have read some of these outcomes, but nothing from them entered K or the rule). The read script and its hash are committed before the read.
