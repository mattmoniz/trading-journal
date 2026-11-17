# Market-state model Head 1 (activity): SEALED-YEAR RESULT — PASS (2026-11-17 08:40 ET)

The one sealed spend (spendSealedLook family msm_head1_sealed_20261117, look 402, 4 counted tests). Prereg docs/MSM_HEAD1_SEALED_PREREG_20261117.md (sha b7e63faa...), predictions frozen BEFORE any sealed label (docs/MSM_HEAD1_SEALED_FREEZE_20261117.json, predictions sha 274be3ab..., committed before the spend). Models fitted on 501 explore dates; sealed events 9,483 on 240 dates after exclusions. Hydrogen High approved the design and the script before the spend. Output scratch/msm/sealed/output.txt, results.json, sealed_spend.log.

## Primary: CAND (the full state library) vs FLEX-BASE (the same model-class freedom on the realized-variance baseline only)
| cell | gain | 95% CI (day-blocked) | halves | Holm |
|---|---|---|---|---|
| CUSUM next-60-min range (PRIMARY) | +3.1% | [+0.8, +5.3] | +2.2 / +4.0 | 0.0049 |
| CUSUM TIME-OUT 60 | +1.2% | [+0.5, +1.8] | +1.2 / +1.2 | 0.0004 |
| CUSUM next-15-min range | +6.0% | [+4.8, +7.1] | +5.5 / +6.5 | 0.0004 |
| CUSUM TIME-OUT 15 | +1.4% | [+1.0, +1.8] | +1.2 / +1.6 | 0.0004 |
| RANDOM next-60-min range (sign check) | +3.2% | [+0.4, +6.0] | +2.8 / +3.7 | — |
Walk-forward over the sealed months +5.7%. Placebo (a) (labels permuted across dates within 30-minute buckets, 10 draws): mean gain -1.6%, mean CI lower -3.0% (no spurious gain). Placebo (b) (all CAND-only inputs permuted, frozen model, 20 draws): null mean -11.2%, SD 0.5%; the real +3.1% is far above it; the refit reproduced the frozen predictions exactly. **Every PASS condition met: Head 1 is CONFIRMED on data it never saw.**
Secondary (Hydrogen's design: 6-fold CV inside the sealed year): +4.2% [+1.3, +6.8].

## Reported arms
- The realized-variance input itself: ridge(B + sigma) over ridge(B) (the hard persistence baseline of look 184) +14.6% at CUSUM events, +14.1% at random times, +19.7% for the next 15 minutes — far stronger than on explore (+7.8 to +9.1%). Look 184's range model could not beat the hard baseline on the same sealed year (+4.33% [-0.13, +8.26]); a realized-variance input does, by a wide margin.
- CAND over the plain ridge(B + sigma): +3.9% (y60), +6.6% (y15).
- The library's increment shrank from explore (+6.4% vs the flexible baseline) to sealed (+3.1%): real but smaller out of time, as expected.

## Pre-registered reported check: the news-timing lead (claim msm_news_timing_lead_20261117)
Sealed FOMC days available after exclusions: 7 of 8. Frozen ridge(B + sigma) residual of the next-60-minute range: decisions 13:00-13:59 (the hour contains the 14:00 release) x1.69, 7 of 7 days positive (explore x2.16, 14/15); before 13:00 (pre-release lull) x0.88, 7 of 7 days negative (explore x0.86, 15/15); 14:00-14:59 x1.54, 6 of 7 positive (explore x1.61, 15/15). NFP 09:30-10:29 x1.16, 6 of 9 days positive (explore x1.15). The fixed reading (the same sign on at least 6 of the 8 sealed FOMC days per window; 7 were available) is MET in all three FOMC windows: **the FOMC timing pattern is confirmed out of sample** (22 FOMC days in all, 21-22 of 22 with the same sign per window).

## What this means and what follows (plan sections 9-10)
1. Head 1 is a confirmed activity forecast: the realized-variance core (about +14% over persistence on the sealed year) plus a smaller, real increment from the library (+3%; that it is mostly scheduled-news timing comes from the EXPLORE drop-group ablation, not from a sealed attribution).
2. Uses (none live yet): the stop / target unit for vol-scaled exits (the payoff-shape Read 2 thread), a size / skip input for the existing setups, and the FOMC / NFP windows for docs/EVENT_WINDOW_PLAN_20261115.md (an entry in the hour before an FOMC release holds into about 1.7-2.2x the forecast range; FOMC mornings run about 0.86-0.88x).
3. Next per the plan: (a) the forward read: a log-only sidecar scoring live (40 sessions, pre-registered), (b) step 3: Head 3, the meta-label on simulated fires of the existing setups using Head 1 as an input, under its own prereg. Direction (Head 2) still last and conditional.

## Post-spend review (Hydrogen High, 2026-11-17; scratch/hydrogen_msm_sealed_result_review_20261117.md)
PASS valid on all 7 gates; the news reading honest (7/7, 7/7, 6/7 clears 'at least 6 of 8' even if the excluded day flipped). Two write-up fixes applied (a CI bound rounded 1.1 -> 1.0; the news attribution is from explore). Guardrails for live use, adopted for the forward read and the step-3 prereg: (1) most of the value is the realized-variance core (+14.6%); the library's increment shrank out of time (+6.4% explore -> +3.1% sealed) and the TIME-OUT lift is thin (+1.2%), so log-range accuracy overstates exit-barrier usefulness: step 3 must test Head 1's DOLLAR value against both ridge(B + sigma) and a no-Head-1 baseline; (2) drift: the walk-forward (+5.7%) beat the frozen model (+3.1%) and the second half beat the first, so the forward read compares frozen vs a rolling refit and checks calibration by regime; (3) feeds: the forward read audits live-vs-batch feature parity (ES, GARCH, 500V pace missingness), roll and thin days, and calendar reschedules; step 3 reports ex-FOMC/NFP and ES-missing splits, with the house rules (bars before floor(fired_at), $2 round trip, 1 MNQ).
