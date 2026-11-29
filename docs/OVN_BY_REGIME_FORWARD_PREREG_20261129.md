# OVN orderflow by overnight regime: FORWARD-only prereg (2026-11-29, frozen)

Lead #5 of the Opus xhigh 3-day review (scratch/opus_edge_review_20261127.md); user go for the research queue 2026-11-27 23:55 ("OVN by regime forward tag"). Register row 213. Family `ovn_by_regime_20261129`.

## Hypothesis (Market Profile: initiative overnight)
OVERNIGHT_ORDERFLOW pays when the overnight session has accepted outside the prior RTH value area (va_ib EXPANSION at the fire, ~00:00 ET) and gives back on BALANCE nights.

## Already seen (post hoc, NOT re-judged)
J119 65 nights: EXPANSION at 00:00 +$273/trade (38) vs BALANCE +$44.9 (27). fire_sim OVN fires: EXPANSION +$3,644.50 on 7 vs BALANCE -$3,570 on 8. Thin (N ~73) and found on the scored window, so forward only.

## Forward read (frozen)
From 2026-11-29, scripts/fire_sim/ovn_lock_forward.py (nightly) tags every live OVN fire with va_ib at the fire and at the lock trigger via the live sidecar function regime_sidecar.regime_at (hr-022; parity with tag_fires_causal 17/17 on past OVN fires). PRIMARY at 20 OVN nights: mean lock_dollars (the live rule) EXPANSION nights minus BALANCE nights > 0, reported per direction (only SHORT trades live; LONG stays demoted). PASS also needs >= 6 nights in each regime; fewer = keep logging to the six-week cap (2027-01-08), then INCONCLUSIVE.

## Next steps
PASS -> propose an OVN regime gate or a sizing input to the user (combined B0 replay with every live gate first, hr-073; up/down-day check E1). FAIL -> park with the number (cv-034). INCONCLUSIVE -> keep the tag.
How it could fail: BALANCE nights were still positive in J119 (+$44.9), so it may be a sizing input, not a skip; the VIX split (OVN worse on high VIX1D/VIX) may be the same thing (the tracker logs both, so the read reports both).
