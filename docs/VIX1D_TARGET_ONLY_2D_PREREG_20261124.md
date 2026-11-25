# Door 2D: widen only the TARGET on high-0DTE days (prereg, 2026-11-24)

Family: `vix1d_target_only_20261124`. Script: `scripts/fire_sim/vix1d_target_only.py` (same machinery as door 2C AFTER its J70 fixes: per-fire live-delay provenance, RTH 16:00 close, sealed-free calibration). User go 2026-11-24 ("Yes continue on"), Hydrogen J70's pick.
Hypothesis: on days row 163 flags as bigger-range days (VIX1D / VIX top tercile at the prior close), winners travel further, so moving the target out by the day's expected-range factor m_HIGH (causal, trailing 250 non-sealed dates, clip [1.0, 2.0]) while keeping the designed stop and expiry raises $/fire. LOW / MID days are unchanged.

## Population, outcome
As door 2C (clean fire_sim STOP_TARGET_EXPIRY fires 2026-07-09..2026-11-20, LIVE band, blind streams masked). Outcome: per-fire dollars, T (target-only on HIGH days) minus A0 (designed).

## Statistic and pass rule
Primary (Holm 0.10 over 2): mean T - A0 over HIGH-day fires, RTH and Globex separately; 90% day-block bootstrap. PASS needs Holm + centred day-label permutation placebo p <= 0.10 (every fire is also simulated with the target widened by its own day's HIGH factor, and random sets of days of the same count are labelled HIGH; block-free, as 2C) + both halves (07-09..10-10, 10-13..11-20) positive.
Secondary (reported): the same split by strategy_family (MEAN_REVERSION fades vs CONTINUATION), and T - A0 if the target is widened on ALL days (to show whether it is the day or just a farther target).

## Next-step tree
PASS -> forward SHADOW logger (live fires tagged with the would-be target on HIGH days, counts only), read at >= 60 sessions; no live change without the user's go. FAIL -> row 163 stays a readout; the 0DTE exit question closes.

## Result (look 536; Hydrogen J71 review reproduced every number): FAIL -> 0DTE-for-exits CLOSED
RTH HIGH-day T - A0 +$0.16 (CI90 -1.28..1.54, p 0.84, centred perm p 0.89, halves -0.62 / +0.55); Globex +$0.84 (-2.40..3.71, p 0.64, perm p 0.87, null mean +1.09, halves +0.56 / +0.96). Generic Globex farther target (all nights) +$1.09, CI90 -0.84..2.92, p 0.34, top-5 nights 113% of the total, largest on LOW days: noise, matches J21. Small subgroups (Globex HIGH CONTINUATION n = 14, UNCLASSIFIED excluded from by_family) are directional only. Cosmetic leftovers fixed (docstring, unused import, label).
