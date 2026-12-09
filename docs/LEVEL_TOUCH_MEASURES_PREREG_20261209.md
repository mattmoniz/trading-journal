# Row 428: do Neon's level-touch measures predict a rejection? (frozen 2026-12-09 evening, before any look)

Family / claim `level_touch_measures_20261209`. User 2026-12-09, asked whether we can use the tools and chart items Neon asked for: 'Sure'.
Script (to build) `scripts/edge_plan/level_touch_measures.py`, reusing `level_absorb_blind_stats.py` (episodes, outcome, measures) and
`level_absorb_blind_sheet3.py` (levels, touch geometry). hr-022: no re-implementation.

- Population: every level-touch EPISODE (first gated touch bar of each episode, the base-rate sample of the stats script) on NQ
  2016-10-03..2020-12-31, at the entry levels of round 3 (spec levels + ON high / low + PD VAH / VAL + IB extensions), cash hours
  09:35-15:40, outside blackouts. Thousands of episodes; the exact n is printed before any outcome is read.
- Outcome (same as the stats base rate): price reaches level +/- 1 ATR on the rejection side before level -/+ 1 ATR through, same
  session, by 15:50; else not a rejection.
- Six measures, each computed at the touch bar, causal (20-session references from prior sessions only): (1) absorption ratio
  log(lambda_away / lambda_into); (2) acceptance: share of volume beyond the level in the episode so far; (3) variance ratio VR(5) of
  the last 60 1-minute returns; (4) large-print skew (bounce minus push); (5) z of the 20-bar delta INTO the level (signed so +
  = pushing into it); (6) prior episodes of that level today.
- Model per measure: logistic regression of rejection on the measure (standardised) + controls (level group, side, time bucket,
  approach speed in ATR, distance of the touch-bar close from the level in ATR), day-clustered standard errors. ONE counted test per
  measure: its coefficient != 0, two-sided; 6 tests, Holm at 0.10. Also reported: rejection rate by measure quintile (no test).
- Trade relevance (reported, no test): for a passing measure, the 1-MNQ net $ of a simple fade at the touch close (stop 1 ATR beyond
  the level, target 1 ATR the other way, $4.00) in its top vs bottom quintile.
- Verdict wording: PASS = Holm-adjusted p < 0.10 on the build window, which is EXPLORE ONLY (these years were read by row 427), so a
  PASS earns one pre-registered look on the sealed window 2021-01..2025-05-16 (only with the user's go) or a forward paper log; it is
  never shown in the app before that. NOT SHOWN = no measure passes; the measures stay chart context only.
