# ODTE_ORB only in EXPANSION: sealed confirmation prereg (2026-11-29, frozen before any sealed read)

User go 2026-11-28 ("Yea do these"); lead #2 of the Opus xhigh 3-day review. Register row 211. Family `odte_expansion_only_20261129`.

## Hypothesis (Market Profile: initiative)
ODTE_ORB is an initiative breakout of the 09:30-10:00 opening range. It pays when the market has accepted outside prior value (va_ib EXPANSION at the decision) and gives back in BALANCE (rotations back into value).

## Already seen (explore, NOT re-judged)
ODTE recon on non-sealed history 2023-03..2025-05 + 2026-06..11 (J154, 248 trades): EXPANSION +$65.85/trade (N 120) vs BALANCE -$29.83 (N 128); Opus: day-block CI of the gap excludes 0, 3 of 4 years agree (look 621).

## Confirmation: ONE sealed look (2025-05-17..2026-06-14, never read for ODTE)
Same reconstruction as profit_capture.reconstruct_odte_orb_specs (prior-close VIX1D/VIX top third, OR 09:30-10:00, first 1-min close breakout 10:00-15:30, stop = opposite OR bound, exit 15:55), same tick simulator (simulate_timed_profit_lock BASELINE), regime from scripts/fire_sim/va_ib_regime.compute_causal_va_ib at floor(decision) on the prior RTH value area. Two separate commands (cv-111): (1) explore-check of the exact sealed pipeline on the non-sealed window must reproduce J154 (N 248, EXPANSION 120 +65.85 / BALANCE 128 -29.83); (2) the sealed run with the id from spendSealedLook().
PRIMARY (frozen): gap = mean(EXPANSION) - mean(BALANCE) > 0 AND standing down BALANCE ODTE trades adds money (= -sum BALANCE net > 0). PASS also needs >= 20 trades in each regime; fewer = INCONCLUSIVE. Reported: by direction, by year-half.

## Next steps
PASS -> propose to the user an ODTE regime gate on Sim1 (live via the existing regime sidecar; combined B0 replay first, hr-073; up/down-day check). FAIL -> park with the number (cv-034). INCONCLUSIVE -> forward tag only (regime_forward.py already tags every fire).
How it could fail: few ODTE days in the sealed year (only top-third VIX1D/VIX days arm it); the regime and the OR breakout overlap (a breakout often creates the expansion).

## Deviations and review (added 2026-11-29 after the sealed read)
- cv-111 deviation: `profit_capture.py` was edited after spendSealedLook (19:12:39Z) and the explore-check was not re-run before the sealed run; the first sealed run crashed before any outcome was computed, and the J162 re-run of both commands reproduces byte-identical output.
- J162 (Opus xhigh, look 630): the frozen PASS rule (point estimates, no CI) false-passes 38% with zero true effect at N 40/48 (explore SD $400/trade, cv-120); sealed gap z ~1.24 (one-sided p ~0.11). Read: same direction, not significant. Explore mechanism: EXPANSION breaks back toward value +204.62/trade (N 36) vs with the expansion +6.37 (N 84), so the edge looks responsive, not initiative.
