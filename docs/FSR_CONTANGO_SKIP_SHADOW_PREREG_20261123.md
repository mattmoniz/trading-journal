# Pre-registration: failed sweep reversal (RTH) contango-skip shadow variant (2026-11-23)

Status: FROZEN at this file's first commit, 2026-11-23, written BEFORE any post-freeze outcome exists. User go 2026-11-23 (relaying Hydrogen: "Yes, set up the FAILED_SWEEP_REVERSAL contango-skip shadow test (with early futility checks)"). Register row 136.
Origin (post hoc, disclosed): Hydrogen J26 EXPLORE look 463 (claim vx_regime_clean_h1h2_20261123): the only properly powered rule from the clean VX re-test. H1 (2026-07-09..10-10): FAILED_SWEEP_REVERSAL RTH fires in CONTANGO lost -$42.1 / fire (n 51). H2 (2026-10-13..11-20): skipping contango fires lifted the cohort +$11.5 / fire (95% CI -8.4..+34.5; 34 fires, 7 skipped on 6 days; beat the day-block placebo, emp p 0.011). This test is confirmatory and forward-only.

## 1. Hypothesis
On new RTH FAILED_SWEEP_REVERSAL_* fires, skipping the fire when the 15-minute-delayed VX term-structure regime at the fire is CONTANGO (VX2 - VX1 spread >= its rolling 20-prior-session P67, as tagged by server/services/vxTermStructure.js into fire_vx_tags) improves net $ / fire of the cohort versus taking every fire.

## 2. MDE printed first (co-025)
0.015 x RTH ADR20 (median 340.5 pt, 2026-07-09..11-20) = 5.1 pt = $10.2 / fire on 1 MNQ. Estimate [GUESS]: with ~1/3 of fires skipped and a skipped-fire SD of ~$80, the paired cohort lift reaches an 80%-power MDE <= $10.2 at roughly n >= 150 cohort fires.

## 3. Population (outcome-blind)
FAILED_SWEEP_REVERSAL_* fires (LONG and SHORT, not the *_SWEEP_REVERSAL_*_OVERNIGHT level variants), session RTH, session_date >= 2026-11-23, clean filters of leaderboard.load_clean_sim_data, with a fire_vx_tags row; fires whose regime is UNKNOWN are kept (never skipped) and counted. Long, short and pooled reported.

## 4. Arms (frozen)
- TAKE_ALL: every fire, priced on the LIVE band with the frozen lag table scripts/lib/data/live_lag_frozen_20261122.json (fills.live_band, fire_sim's designed exit).
- SKIP_CONTANGO: identical, except fires tagged CONTANGO contribute $0.
Paired lift per fire = SKIP_CONTANGO - TAKE_ALL (= minus the P&L of the skipped fires). Simulated nightly by scripts/fire_sim/forward_variants.py; counts only until the read.

## 5. Read trigger and test
Read at the first nightly run with n >= 150 cohort fires on >= 40 RTH days, or at 60 RTH sessions after 2026-11-23 (cap), whichever comes first. One-sided day-block paired bootstrap (B = 10,000, seed 20261123), alpha 0.025 one-sided (single test), plus both chronological halves of the forward window > 0 and top-5-day share reported; placebo: the same number of skipped fires per day chosen at random within the cohort (cv-007).

## 6. Interim futility (binding, futility-only; same rule as the other 2026-11-22 shadow preregs, Hydrogen J25)
Looks at 1/3 and 2/3 of the n trigger (n >= 50 and n >= 100). Stop for futility if the conditional power under the observed trend is < 10% (one-sided alpha 0.025: z < 0.527 at t = 1/3, z < 0.996 at t = 2/3). No early success. The Monitor page shows only CONTINUE or STOPPED FOR FUTILITY at look k until the test ends.

## 7. Next-step tree (co-022)
- PASS: propose to the user a frozen Sim1 gate "skip FAILED_SWEEP_REVERSAL in RTH when the VX regime is CONTANGO" (live order path: user go, flat-broker deploy, step-down stays on).
- FAIL with realised MDE <= 0.015 ADR20 (incl. a futility stop at that MDE): one powered null (co-025).
- Otherwise: not shown; VX tagging continues.

## 8. Blind rules
Counts only until the read (or a futility stop). No live order behavior changes from this document.
