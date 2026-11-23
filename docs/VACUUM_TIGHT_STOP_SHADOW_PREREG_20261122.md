# Pre-registration: liquidity pull (VACUUM_EXP) tight-stop shadow variant (2026-11-22)

Status: FROZEN at commit (this file's first commit), 2026-11-22, written BEFORE any post-freeze outcome exists. User go 2026-11-22 ("easy yes", relaying Hydrogen). Register row 135.
Origin (post hoc, disclosed): Hydrogen J21 EXPLORE look 454 found VACUUM_EXP Globex fires with the stop at 0.75 x the designed distance did +$18.2 / fire better than designed (Holm-adjusted 95% LB +$14) but on only 20 fires over 5 nights, all in the second half, and the setup still lost (-$9.5 / fire with it vs -$27.7 designed). Claim globex_targets_vacuum_explore_20261122. This test is confirmatory and forward-only.

## 1. Hypothesis
On new VACUUM_EXP fires, a stop at 0.75 x the designed stop distance (everything else unchanged: entry at the live lag, the designed TIMED_VOLBAR_30 hold of 30 x 500-volume bars, the designed hard flat) improves net $ / fire versus the designed stop.

## 2. MDE printed first (co-025)
0.015 x ADR20 (full-session ADR20 median 512.4 pt over 2026-07-09..11-20) = 7.7 pt = $15.4 / fire on 1 MNQ. Estimate [GUESS]: paired SD ~$40-60 / fire -> 80%-power MDE <= $15.4 needs roughly n >= 60-120 paired fires.

## 3. Population (outcome-blind)
VACUUM_EXP_LONG / VACUUM_EXP_SHORT fires (not VACUUM_EXP_TURN_*) with session_date >= 2026-11-23, exit model TIMED_VOLBAR_30, the clean filters of leaderboard.load_clean_sim_data (cluster primary, REAL_TRADE_FILTER, cv-051, valid geometry), BOTH sessions; RTH and Globex reported separately (the origin was Globex-only; hr-002 / hr-039), long and short separately and pooled. The same fires as the J15 later-entry VACUUM_EXP baseline arm.

## 4. Arms (frozen)
- BASE: designed stop, entry delay = the frozen live lag 11.63 s (scratch/fire_sim/live_lag.json of 2026-11-22), fills.live_band.
- TIGHT_075: identical except stop distance x 0.75 from the same entry (floor at 1 tick from the entry).
Simulated by scripts/fire_sim/forward_variants.py with fire_sim.simulate_volbar_timed_fire; counts only until the read.

## 5. Read trigger and test
Read at the first nightly run where Globex paired fires n >= 60 on >= 20 nights (or 60 clean sessions after 2026-11-23, ~2027-02-20, whichever comes first); RTH read separately at the same trigger on its own n. One-sided day-block paired bootstrap (B = 10,000, seed 20261123), Holm across the two sessions (m = 2), alpha 0.05; also both chronological halves of the forward window > 0 and top-5-day share reported. No placebo needed (symmetric change to one parameter with the same entry and hold; cv-029 concerns asymmetric targets with long holds).

## 6. Next-step tree (co-022)
- PASS (Globex and / or RTH): propose to the user a frozen Sim1 order change for VACUUM_EXP in that session only (live order path: user go, flat-broker deploy).
- FAIL with MDE <= 0.015 ADR20: counts as one powered null (co-025: a second one retires the idea).
- UNDERPOWERED at the trigger: continue to the 60-session cap, then report as not shown.

## 7. Blind rules
Counts only until the read: no P&L, means or CIs are inspected or displayed. No live order behavior changes from this document.
