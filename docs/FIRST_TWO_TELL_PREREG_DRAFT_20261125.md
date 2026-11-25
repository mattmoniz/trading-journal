# 'First or second time' tell: does how a family's first 1-2 signals of the day end predict the rest of its day? (DRAFT prereg, 2026-11-25)

Status: DRAFT for Hydrogen High critique (J84). No look logged, no outcome read.
User (2026-11-25): "Whether it works the first or second time. If the setup fails or gets run over... it failed." Claude's proposed operationalisation, which the user called "tight": split failure into a FAIR-FIGHT loss vs being RUN OVER.

## Classification of each of a family's first two resolved signals per session (fire_sim LIVE band; family / unit = J82 units, session RTH / Globex)
- WORKED: target hit, or MFE >= 1.0 x the signal's own risk (|entry - stop|) before exit.
- FAILED (fair fight): stopped out after MFE >= a 'reaction' threshold (proposal: the unit's trailing-60-session median MFE of stopped signals) but < 1R.
- RUN OVER: stopped out with MFE < that reaction threshold AND time-to-stop <= the unit's trailing-60-session P25 of time-to-stop (fast, no reaction).
- NEUTRAL: unfilled or a timed exit with |P&L| < 0.25R; does not count.
All thresholds from each unit's own trailing distribution (hr-003), causal (only signals resolved before the classified signal's exit).

## Switch rule tested (causal: a classification is only known once that signal resolved; later signals that day are judged)
- ON-TODAY: first or second resolved signal WORKED -> stay on.
- BENCH-TODAY: first or second resolved signal RUN OVER -> remaining signals that session are skipped ($0).
- One FAIR-FIGHT failure alone does nothing; two failures of any kind -> bench (= the B2 rule).
Compare remaining-day $ / signal after WORKED vs after RUN OVER vs after FAIR-FIGHT; the switch vs always-on, vs plain B2 (row 175), vs a random bench with the same count (1,000 draws); halves H1 <= 2026-10-10 / H2 >= 2026-10-13; RTH and Globex separately; three-bucket reporting.

## Data
scratch/fire_sim/fire_sim_outcomes.parquet (clean loader, A30 / ODTE_ORB blind rows masked), 2026-07-09..2026-11-23; columns mfe_pts_LIVE, mae_pts_LIVE, t_entry_LIVE, t_exit_LIVE, outcome_LIVE, dollars_LIVE; stop / entry geometry from fires.parquet.

## Questions for the critique
1. Are WORKED / FAIR-FIGHT / RUN OVER the right cut, and the right thresholds (1R, median-MFE reaction, P25 time-to-stop)? Simpler / better ways to say 'run over'?
2. Unit: family per session, or per level (the user also said 'don't keep trading off a level')? Both?
3. Traps: cluster siblings, simultaneous signals before the first resolves, families with 1 signal per day, overlap with B2 / L2 (rows 175), multiple testing.
4. Power per unit; which units can be judged; how to fold this into the forward shadow journal (row 177) and Engine B-ML as a feature.
