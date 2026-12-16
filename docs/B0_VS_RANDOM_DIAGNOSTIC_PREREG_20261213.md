# Why does B0 lose to its own random placebo? Diagnostic pre-registration (register row 490)

FROZEN 2026-12-13 14:43 ET, before any cut below was read. User go 2026-12-13 ("Yea do it and use sonnet as needed").
Family / claim prefix: `b0_vs_random_diagnostic_20261213`. Script: `scripts/fire_sim/b0_vs_random_diagnostic.py`.

## Question
Forward (2026-11-26..12-11) B0 nets -$1,498.50 on 125 trades and sits at the 0th percentile of its day-matched random placebo
(B_RAND, +$490 median); in the replay (2026-07-09..11-25) B0 -$5,358 vs placebo +$4,206. The placebo keeps B0's units and per-unit
take counts and only moves WHICH fire-days are ON (`simulate_random_placebo`), so the gap is B0's day choice inside each unit.
Which part of that choice loses the money?

## Status of this work
DESCRIPTIVE DIAGNOSTIC. No verdict, no promotion, no kill, no change to any live or shadow rule comes out of it directly. Its output
is (a) leads, (b) the choice of the setup-selection layer in the B9 composite design (`docs/TOURNAMENT_B9_COMPOSITE_DESIGN_20261213.md`),
which is then judged only on forward sessions after its own slot start.

## Data
`scratch/lab/b0_context.pkl` (the tournament's exact B0 inputs: `work`, `b0_mask`, `b0_reasons`, built 2026-12-11 17:56 ET).
Outcome = `y` (`dollars_LIVE`, 1 MNQ, $2 round trip). Blind-masked, DEMOTED and EXEMPT_FROZEN fires are excluded from every cut.
Two windows, always reported side by side: REPLAY 2026-07-09..2026-11-25 and FORWARD 2026-11-26..2026-12-11. No sealed window is read.

## Cuts (10, frozen)
- C1 by B0 reason: N, total and mean `y` of TAKEN / DAY_BENCHED / OFF_FOR_DAY / DLL_1K fires.
- C2 PRIMARY, ON vs OFF unit-days: per unit-day, the first fire's `y`. Mean on ON days (B0 took it) vs benched days (DAY_BENCHED),
  restricted to units B0 took at least once in the window. Difference with a day-blocked bootstrap 80% and 95% CI (2,000 draws, seed 20261213),
  plus the same contrast weighted so each unit counts by its B0 take count (the placebo's own weighting).
- C3 switch age: taken fires by the unit's run of consecutive ON fire-days (1 / 2-3 / 4-7 / 8+).
- C4 after the unit's previous ON day: that day's unit net > 0 vs <= 0 (first ON day ever = own bucket).
- C5 by unit_dir: B0 net vs the unit's own placebo distribution (200 seeds, the tournament's function and seed), ranked by gap.
- C6 session x style x side: `sess` (RTH / GLX) x `style_group` x `dir`, taken fires vs benched first-fires.
- C7 time of day (ET, from `fired_ts`): 18-24 / 00-06 / 06-09:30 / 09:30-11 / 11-14 / 14-16+.
- C8 volatility: `vix1d_high_latest` 0 / 1, and `env_pct` thirds, taken vs benched first-fires.
- C9 daily lean: fire direction with / against / no lean, via `daily_lean_skip.lean_at_fires` (the real function, hr-022).
- C10 fire order inside a unit-day for taken fires: 1st / 2nd / 3rd+.

## Reading rules (frozen)
- 20 descriptive tests (10 cuts x 2 windows) are charged to the ledger. Nothing here is "shown".
- A cell is a LEAD only when: same sign in REPLAY and FORWARD, N >= 20 in the replay cell, and it is not carried by one day
  (drop the best and the worst day, sign holds). A forward cell under N 20 is printed with a "thin" flag (hr-008).
- `mean y` is sum(y) / N; the bootstrap gives the CI only (hr-062). Cluster siblings: the context frame is the tournament's own
  candidate pool (already one row per taken candidate); the day-blocked resample handles same-day correlation.
- No lookahead: every grouping variable is known at the fire (switch state, prior unit result, VIX1D flag of the latest prior close,
  lean at the fire). C7 uses the fire's own time. The day's eventual range or direction is NOT used.
- Replay context for B5 / B6 is in-sample (they were found on it): C8 / C9 replay cells say so on the printout.

## Next-step tree
- C2 says benched days are BETTER than ON days in both windows -> the day switch is the loss; B9 uses the slow tier (B3's layer) or no
  switch, and a follow-up row tests "switch inverted / lagged" on the replay as a mechanism check.
- C3 / C4 say the loss sits on freshly switched-on or after-a-win days -> lead for a switch with a cool-off; registered as its own row before any test.
- C5 says a few units carry the gap -> those units are listed for the Saturday roster review; no unit is removed here.
- Nothing separates (all CIs span zero, signs disagree) -> record the null, B9 keeps B3's layer as designed, and the placebo gap is
  watched on the board; no further cuts of this family without a new prereg.

## Failure autopsy (if the diagnostic itself is wrong)
A parity gate runs first: the script must reproduce B0's tournament numbers from the pickle (forward -$1,498.50 / 125 trades, replay
-$5,358.20 / 970) or it stops before printing any cut.
