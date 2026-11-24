# Door 1a: 'ready to boogie' expansion with a SAME-DAY control and an event check (prereg, 2026-11-24)

Family: `vx_boogie_1a_sameday_20261124`. Program: docs/VIX_OPTIONS_TEST_PROGRAM_20261124.md door 1a. Script: `scripts/vx_flow/vx_boogie_1a.py` (reuses `vx_boogie_explore.scan`).
Origin: row 160 lead (+10% next-hour range) had a control from other times; both reviewers asked for a same-day control.

## Definitions (unchanged from row 160 unless stated)
BOOGIE / CONTROL / QUIET exactly as docs/VX_BOOGIE_BREAKOUT_PREREG_20261124.md (VX 30-min change >= trailing P90 vs P25..P75, NQ 30-min close range <= trailing median), lag 15 primary, 60-min cooldown per arm.
CHANGED outcome: next-60-min NQ close range divided by the trailing-20-session median of the 60-min range AT THE SAME CLOCK HOUR (per session type), so hour-of-day mix cannot drive the result.
Same-day contrast: for each session-day with >= 1 BOOGIE and >= 1 CONTROL event, d = mean(BOOGIE) - mean(CONTROL); statistic = mean of d over days; 90% day-block bootstrap; thirds; top-5-days share of the positive total.
Event check (reported, not counted): the same contrast on days that are NOT CPI / NFP / FOMC_DECISION days (`event_calendar`).

## Tests
Primary (Holm 0.10): RTH, Globex (lag 15). Secondary: lag 0 both; non-event days both. Ledger tests 6.
Gatekeeper for the sealed spend (program rule 6): Holm pass, thirds agree, top-5-days share < 0.45, effect >= 0.10 (10% of the hour's median range). If met: ONE frozen sealed run of the passing cell(s) on 2026-01-27..2026-06-14 (frozen in this file before the run).

## Result (look 520): NOT SHOWN within-day; the row-160 effect is day-level
Same-day: RTH -0.056 (CI90 -0.131..0.013, p 0.19, 83 days), Globex +0.045 (-0.001..0.091, p 0.11, 106 days, top-5 share 0.84); non-event days similar; lag 0 null. Diagnostic (same look, no new test): cross-day contrast +0.104 / +0.124 (hour-normalised) RTH, +0.099 / +0.101 Globex, all p <= 0.006; boogie and control hour mixes similar. The same-day control alone removes the effect. Gatekeeper failed; sealed not spent. Door 1b parked (its intraday premise did not hold).
