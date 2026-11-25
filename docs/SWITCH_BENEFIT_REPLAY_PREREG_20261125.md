# Which setups would have benefited from a quicker on / off switch? (explore prereg, 2026-11-25)

Family: `switch_benefit_replay_20261125`. Script: `scripts/fire_sim/switch_benefit_replay.py`. User 2026-11-25: "Are you able to verify or validate setups ... that would've benefited from having a quicker, more distinct promotion and demotion scenario?" Plan: docs/FLUID_EDGE_PLAN_20261125.md item 3 (multi-day come-and-go).

## Data
fire_sim clean rows (leaderboard.load_clean_sim_data: cluster primary, pass_real, lag <= 5 min, valid geometry, cv-051 out, A30 + ODTE_ORB blind rows masked), LIVE-band dollars, 2026-07-09..2026-11-23, every clean fire (ACTIVE or SHADOW) treated as 'would have traded 1 MNQ'. Units: (a) strategy family x bet_class x session (RTH / Globex) and (b) setup_type x session with >= 60 fires.

## Switch rules (fixed now; causal: a fire's result is known only after its t_exit_LIVE, and only fires CLOSED before the decision time enter the window)
- Q10 / Q20: ON when the mean of the last 10 / 20 closed fires of the unit is > 0, else OFF (needs >= 10 / 20 closed fires; before that ON).
- HYS (the plan's rule): bench when the last 20 closed fires have CI80 upper < 0 (normal approx); return when >= 10 trading days since benching AND the last 30 closed fires (shadow) have mean > 0 and CI80 lower > 0.
Switched result = sum of dollars of fires taken while ON (OFF fires score $0).

## Statistics per unit
always-on total and $ / fire; switched total; delta = switched - always-on; ON share; RANDOM placebo: 1,000 random ON / OFF sequences with the same ON share in runs of the same mean length -> percentile of the real delta; streakiness: Spearman correlation of (mean of last 10 closed) vs (next fire's result) and lag-1 autocorrelation of daily unit P&L; halves H1 <= 2026-10-10, H2 >= 2026-10-13 (hr-061).
BENEFITED = delta > 0 in BOTH halves AND placebo percentile >= 90 for at least one of Q10 / Q20 / HYS. Many units are tested: output is a CANDIDATE list for the live Sim1 come-and-go switch, not proof; reported in the three buckets (would have benefited / did not matter / can't tell yet: < 60 fires or a half with < 20 fires).
