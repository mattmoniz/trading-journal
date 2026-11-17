# Market-state model Head 1: forward REPLAY read R1 — NOT PASSED (2026-11-17 09:20 ET)

Prereg docs/MSM_HEAD1_FORWARD_PREREG_20261117.md (R1); freeze docs/MSM_HEAD1_FORWARD_FREEZE_20261117.json (DEPLOY models fitted on explore + sealed, 741 dates, saved and hashed before any forward label). Look 405 (FORWARD, 1 counted test). Forward era 2026-06-15..2026-11-16: 105 dates after exclusions, 3,122 CUSUM events. Output scratch/msm/forward/output_r1.txt, results_r1.json.

## Counted test: NOT PASSED
DEPLOY CAND vs DEPLOY FLEX-BASE, CUSUM next-60-minute range: +2.1% [-4.8, +8.8] (halves +1.4 / +2.7). The CI includes 0, so the gate fails. The interval is about +/-7 points on 105 days: it cannot resolve the +3.1% seen on the sealed year (which lies inside it); this neither confirms nor contradicts the library's increment. R2 (60 live sessions after the freeze) remains the decisive read.
Reported: next-15-minute +2.6% [-0.5, +5.4]; TIME-OUT 60 -0.5%, 15 +0.3%; RANDOM y60 +1.6% [-6.2, +8.8] (halves +5.6 / -2.2); split at 2026-10-12 +2.6 / +0.5.

## What held up
- The realized-variance core: ridge(B + sigma) over the hard persistence baseline +12.2% (y60), +16.1% (y15), +12.4% at random times: confirmed a third time out of sample (explore +8-9%, sealed +14.6%).
- FOMC timing on the 4 forward FOMC days: hour containing the release x2.42 (4 of 4 days), after x1.84 (4 of 4), the morning before x0.88 (3 of 4 below). With explore (15) and sealed (7): 26 FOMC days, the containing hour and the hour after above forecast on 25 and 25 of 26. NFP 09:30-10:29 x1.17 but only 2 of 5 days positive (the NFP after-effect is the weakest piece).

## A real problem found: calibration
The DEPLOY CAND forecast ran too HIGH in every forward month: mean log residual 2026-06 -0.04, 07 -0.07, 08 -0.17, 09 -0.05, 10 -0.06, 11 -0.09 (realized ranges about 4-16% below forecast), across all sigma terciles (low -0.11, mid -0.10, high -0.05). The forward era is quieter, relative to its own recent volatility, than anything the frozen model learned. The FROZEN-EXPLORE model shows the same picture (its CAND vs FLEX gain about 0). This is the drift the learning policy (MONTHLY + DRIFT) is meant to catch; whether it would have corrected it on this period is being checked post hoc (uncounted; the period has now been looked at) before R2 starts.
Missing inputs: ES complete in the forward era (0% missing vs 12% sealed); otherwise similar to the sealed year.
