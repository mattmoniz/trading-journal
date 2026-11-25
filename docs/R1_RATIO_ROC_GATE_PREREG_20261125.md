# R1: the user's exact 500V Ratio band (absorption wall) and ROC strength as gauges on real fires (prereg, 2026-11-25)

Family: `r1_ratio_roc_gate_20261125`. Script: `scripts/vx_flow/r1_ratio_roc_gate.py`. Program: docs/VIX_OPTIONS_TEST_PROGRAM_20261124.md door R1 (+ ROC-as-momentum addendum). User 2026-11-24/25: "check on the ratio and if it jumps out of the bollinger band as a point to jump in or out"; "roc might be good as a unit of momentum but not direction"; "Continue on with whats left".

## Indicators (exactly as the user's notes, docs/ORIGINAL_NOTES_500V_LIQUIDITY_VACUUM_20261108.md; built by scripts/vacuum_sim/depth_sessions.py, no re-implementation, hr-022)
On 500-volume NQ bars, at the last bar COMPLETED before the fire (bar end <= fired_at, cv-118):
- WALL = real-depth Ratio (EMA10 true range / EMA10 bid + ask depth, all levels) below its lower band: z <= -1.5 vs its 50-bar SMA / sd. The user's 'concrete absorption wall, breakouts here have zero EV'.
- ETR_LOW = control: EMA10 true range alone below its own 50-bar band (z <= -1.5). TR / depth double-counts volatility (J52); WALL only counts if it adds beyond ETR_LOW.
- ROC_AGAINST = ROC10 beyond its own +-2.0 sd band AGAINST the fire's direction (momentum unit, never direction).

## Sample
Real fires = fire_sim clean rows (cluster primary, pass_real, blind streams masked, cv-051 excluded), outcome stored `dollars_LIVE` (fire_sim LIVE band with per-fire delay provenance), session dates that are also real-depth sessions 2026-07-09..2026-10-09 (depth_sessions window). Explore; the forward window from 2026-11-24 is the confirmation (DEPTH_RATIO_FOUNDATION plan). hr-061 does not apply (window ends before 10-11).

## Model and tests
Per session (RTH, Globex), fades (strategy_family MEAN_REVERSION): dollars ~ WALL + ETR_LOW + ROC_AGAINST, day-block bootstrap (90% CI), thirds.
Primary (Holm 0.10): WALL coefficient for fades, RTH and Globex (expected > 0: fades work at an absorption wall). Secondary: ROC_AGAINST for fades (expected < 0 in RTH, may flip in Globex per hr-039); WALL for CONTINUATION fires (expected < 0); WALL without the ETR_LOW control (to show what depth adds). Ledger tests 8. Group sizes reported; any WALL group < 20 fires is directional only (hr-008).

## Next-step tree
WALL passes -> forward SHADOW tag on live fires from the live depth feed (counts only), read at >= 60 depth sessions; no gating without the user's go. ROC_AGAINST passes in RTH only -> consistent with hr-039; a shadow 'skip fades into strong momentum (RTH)' tag. Nothing -> the user's indicators stay chart aids; the VIX-book version (5B) remains.

## Result (look 537; Hydrogen J73 review reproduced all numbers): NOT SHOWN, PARKED
65 depth sessions, 4,626 fires. Fades WALL (+ ETR_LOW + ROC controls): RTH -$0.11 (CI90 -8.23..8.09, p 0.97, 405 flagged), Globex +$13.09 (-16.42..44.41, p 0.47, 37 flagged). corr(Ratio z, ETR z) = 0.91. 2x2 (fades): RTH WALL-only +$1.81 (119) vs ETR-only +$3.03 (103); Globex WALL-only +$12.69 (13). ROC_AGAINST fades RTH -$1.12, Globex +$8.20 (n.s.). Globex follow WALL p 0.0003 = degenerate (3 fires, all losers; J73). Per the next-step tree: the user's 500V indicators stay chart aids; the VIX-book version (5B) remains.
