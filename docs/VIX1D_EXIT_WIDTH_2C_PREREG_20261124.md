# Door 2C: use the confirmed VIX1D / VIX range signal for stop / target width (prereg, 2026-11-24)

Family: `vix1d_exit_width_20261124`. Script: `scripts/fire_sim/vix1d_exit_width.py` (reuses fire_sim: `leaderboard.load_clean_sim_data`, `fire_sim.simulate_fire`, `fills.live_band`, tick `store`, J20's geometry scaling that preserves the stop / target ratio, cv-002). Program: docs/VIX_OPTIONS_TEST_PROGRAM_20261124.md, J69 rank 1. User go 2026-11-24 ("Yep and have it check your work"): Hydrogen High reviews prereg + code + results before anything is reported as a verdict.

## Why
Row 163 (CONFIRMED): when VIX1D / VIX at the prior close is in the top third of its trailing 60 dates, NQ's next RTH session ranges ~25-31% more and the Globex night before ~31-37% more, with no direction. A bigger two-way range should hurt fixed stops / targets (stopped out by noise) and reward wider ones; the reverse on low days.

## Population
Clean fire_sim fires (cluster primary, pass_real, create lag <= 5 min, valid geometry, cv-051 rows out, blind SIM_FORWARD_TEST rows masked by the loader), exit model STOP_TARGET_EXPIRY only (timed exits have no target), session_date 2026-07-09..2026-11-20, all kinds. LIVE delay band per setup (fills.live_band). Explore only; confirmation is FORWARD (no sealed real fires exist).

## Arms (fixed before any outcome is read)
- A0 DESIGNED: the setup's own stop / target / expiry.
- W WIDTH: stop and target distances from the entry reference multiplied by m(day) = (mean outcome of that day's VIX1D / VIX tercile over the trailing 250 dates) / (mean outcome over the same 250 dates), computed only from dates before the fire's session_date, outcome O1 (RTH range ratio) for RTH fires and O3 (Globex night range ratio) for Globex fires, clipped [0.5, 2.0]. Tercile = door 2 definition (trailing-60 percentile of the prior close VIX1D / VIX). No fitted constant: m is the row-163 relationship itself, estimated causally.
- (secondary) SIZE: A0 dollars x 1 / m(day) (risk parity; reported per unit of risk; the user trades exactly 1 MNQ, cv-064, so this is descriptive only).

## Statistic and pass rule
Paired per-fire difference W - A0 (dollars, LIVE band), mean over fires, 90% day-block bootstrap; RTH and Globex separately (hr-002). Primary: the 2 session cells, Holm 0.10. PASS for a cell needs ALL of: Holm pass; day-label permutation placebo p <= 0.10 (each fire is simulated under all three tercile factors of its day; 2,000 permutations of the tercile labels across days within the session type give the null of 'the same widening applied on random days'); H1 (07-09..10-10) and H2 (10-13..11-20) the same sign (hr-061); top-5-days share of the positive total < 0.45.
Secondary: W - A0 on HIGH days only and LOW days only; SIZE arm.

## Next-step tree
PASS in a session -> forward SHADOW logger (each live fire tagged with m(day) and its would-be W geometry; counts only on the Monitor page), read at >= 60 sessions; any live order change needs the user's go and the deploy rules. FAIL -> row 163 stays a morning readout; size / skip on HIGH days tested only if the user asks.

## First run (look 534): FAIL (RTH +$0.14, Globex -$0.53, both p > 0.7)
## Amendment 1 (Hydrogen J70 review, verified by Claude, 2026-11-24)
J70 reproduced every headline number exactly from the saved rows and found: (1) LIVE delay resolved without the per-fire create_lag_min provenance (`_resolve_fire_live_delay`), wrong on 5,384 / 8,613 fires; (2) RTH fires capped at the 17:00 session close instead of 16:00 (71 fires); (3) the 250-day calibration of m(day) read 139-234 sealed-window dates; (4) permutation p not centred on the null mean; (5) top5_share meaningless near a zero total. All five fixed; rerun as amendment 1 (own look). Known and NOT fixed: scaling is around the signal entry, not the actual fill (152 fires get a stop already crossed at the fill); holidays where VIX1D is missing pair VIX of one date with VIX1D of an earlier date (3 dates). J70 also flags the same delay shortcut in scripts/fire_sim/globex_exit_variants.py:806 (J20, 11-22): its Globex exit results may have used wrong delays for create_lag_min == 0 setups.
Amendment 1 result (look 535): RTH W - A0 +$0.33 (CI90 -0.79..1.43, p 0.63, centred perm p 0.88; halves +0.42 / +0.28), Globex +$0.99 (-1.83..3.80, p 0.58, perm p 0.34; halves +0.54 / +2.12). FAIL both. Fidelity: A0 vs stored fire_sim dollars_LIVE now differs on 988 / 8,613 fires (was 4,157) and the A0 means match the stored means (RTH -1.65, Globex -2.67); the remainder is live_lag.json drift since the parquet was built (J70: <= 0.06 s).
