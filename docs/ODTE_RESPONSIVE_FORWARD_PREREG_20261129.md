# Responsive ODTE: FORWARD-only prereg (2026-11-29, frozen)

Lead from J162 item 9 (Opus xhigh review, look 630; Claude re-derived look 634 family). Register row 214. Family `odte_responsive_20261129`. User: "continue to work on the other to-dos".

## Hypothesis (Market Profile: responsive)
On a flagged ODTE day where the open has already held outside the prior value area (va_ib EXPANSION), an opening-range breakout BACK toward value (AGAINST the expansion) pays, and a breakout WITH the expansion does not.

## Already seen (explore, NOT re-judged)
Non-sealed 2023-03..2025-05 + 2026-06..11: EXPANSION breaks AGAINST the expansion +204.62/trade (N 36) vs WITH +6.37 (N 84). Found post hoc; the sealed window is already spent for this family, so forward only.

## Forward read (frozen)
scripts/fire_sim/regime_forward.py tags every ODTE_ORB fire with direction_vs_expansion (shared tag_fires_causal, hr-022) and sums them in arm ODTE_BY_DIRECTION_VS_EXPANSION (ACTIVE + SHADOW, fire_sim LIVE outcome). PRIMARY at 15 AGAINST_EXPANSION fires: mean AGAINST minus mean WITH_EXPANSION > 0 AND AGAINST mean > 0; fewer than 15 by 2027-06-30 = INCONCLUSIVE.

## Next steps
PASS -> propose to the user an ODTE direction rule (combined B0 replay first, hr-073; up/down-day check E1). FAIL -> park with the number (cv-034). INCONCLUSIVE -> keep the tag.
How it could fail: AGAINST breaks are rare (36 in ~3 years of flagged days), so the read is slow; the explore split was found after looking.
