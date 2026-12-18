# Row 631: cumulative resting-depth lean since the last major pivot (EXPLORE map, frozen 2026-12-17 09:04 ET before any outcome)

## The user's idea (2026-12-17, with 3 screenshots of NQ 500-volume charts + Market Depth Historical Graph)
"what if its not just about these large buyer flashes in nq, what if we track the cumulative buying or selling pressure from major pivots? so here in this photo when price
goes up, you see more selling (yellow) vs buying and when price goes down you see more buying (blue) vs selling it doesnt seem consistent but maybe you might see more snaps
of larger depth that helps move the market one way vs another or further in one direction ... is it possible to assess the depth statistically vs just counting depth in
order to notice cumulative anomolies"
Their chart settings: percent thresholds .40/.60/.80, Minimum Volume Intensity Percent 20, Lowest Quantity for Coloring 1, Highest Quantity 0 (auto). Colour is not used here:
the numbers are (the user 12-16: "The color shouldn't matter. It's something in the math").

## Data
NQ Sierra .depth files, the 89 explore days 2026-07-10..2026-10-30 (flash_lines.explore_days). Nothing after 2026-10-30 is read. Book replay = the wall_numbers.py replay
(committed book, CLEAR batches applied at their commit flag). Each file is processed on its own; a leg does not cross a file boundary.

## Per-second book record (no outcome; scripts/tape_state/depth_lean.py scan)
At the end of every second: best bid / ask; resting lots on each side within 10, 40 and 160 ticks of its own best (2.5 / 10 / 40 points); order counts within 40 ticks;
GROSS lots added and GROSS lots removed on each side within 40 ticks of the best (removals include fills: the depth feed cannot tell a pull from a fill). Adds inside a CLEAR
(full refresh) batch are not counted.

## Pivots (causal)
Mid price per second. Zigzag with reversal size H: a high is CONFIRMED when price has fallen H from it (and vice versa); it is known only at that confirmation second.
The current leg runs from the last confirmed pivot's extreme. PRIMARY H = 0.10 x ADR20 (major pivots; ADR20 = mean full-session range of the prior 20 sessions from the
stitched NQ 1-min bars, known before the day; about 85 points at Dec 2026 ranges, smaller in Jul-Oct). Described: H = 0.05 x ADR20.

## Readings (signed so + = with the leg, - = against it; leg direction d = +1 up-leg, -1 down-leg)
1. LEAN40: the mean since the pivot of d x log((bid40 + 1) / (ask40 + 1)): + = more resting behind the leg (supporting it), - = more resting in front of it.
   The user's picture: on up-legs more resting offers (yellow) = LEAN40 < 0 is normal. The question is whether an UNUSUAL lean (for a leg of that age) predicts.
2. SNAPS: the count since the pivot of seconds whose gross ADDS within 40 ticks on one side are above that side's 99th percentile of the PRIOR 5 explore days (same session
   part), behind-the-leg side minus in-front side.
3. PULLS: the same on gross removals (in front minus behind: the side in front getting taken away = for the leg).
Each reading is turned into a percentile against the same reading at the same leg milestone on PRIOR days only (at least 5 prior days), so "anomaly" = unusual for its age.

## Decision points and outcome
A decision point is each time the current leg first reaches m x H from its pivot, m = 1, 2, 3 (the leg is already a big move). Read the three percentiles there.
Outcome (symmetric first passage, no lookahead): from the decision second, does price go a further 0.5 x H WITH the leg before it comes back 0.5 x H AGAINST it?
(a random walk gives 50%), plus the 5- and 15-minute mid move with the leg in H units. Cash hours (09:30-16:00) primary; Globex described (hr-002).

## Map and bar (EXPLORE; one look logged before outcomes)
For each reading: terciles (low / mid / high percentile) -> extension share, 5- / 15-minute move, n, days. Control 1: all decision points (base rate). Control 2: a day-shuffle
placebo (the reading's percentiles permuted across days within each m), 500 draws, family-wise over 3 readings x 2 sessions = 6 cells: the p of the high-minus-low gap.
A reading is a CANDIDATE only if the high-minus-low extension gap is >= 8 points of share with family-wise placebo p <= 0.05 in cash hours, holds in both halves of the 89 days,
and the 15-minute move agrees in sign. A candidate then needs its own prereg + a forward watch (no orders); described as "a lean, not proven" until then.
Context splits (the user's standing ask): VIX9D/VIX and relative volume described beside, not counted.

## Known traps (stated before the run)
- Book imbalance predicts the next few SECONDS (microprice): a 5-15 minute horizon and a 0.5H first passage are far past that; the user cannot trade on speed.
- Removals include fills; "pulls" on the side in front will be inflated by the leg itself trading through it (mechanical): the percentile-at-same-milestone control is
  there for that, and PULLS is read with that caveat.
- 89 days, Jul-Oct 2026 only, one regime (mostly up). A null here does not retire the idea (co-025).

## Result (2026-12-17 09:15 ET, look 1707; 80 of 89 days had an ADR20 and resolved points; scripts/tape_state/depth_lean.py map NQ)
- Base: a leg that has already run 1-3 x H goes a further 0.5H before coming back 0.5H 49.4% of the time in cash hours (2,355 points), 50.3% in Globex (1,973): a coin flip.
- PRIMARY H = 0.10 ADR20, high-minus-low tercile gap in that share (family-wise day-block shuffle, 500 draws, shuffle max |z| 95th 2.50):
  cash lean40 -0.023 (fw p 0.94), snaps -0.031 (0.86), pulls -0.020 (0.99); Globex lean40 -0.066 (z -2.3, fw p 0.088, halves -0.068 / -0.062, 15 min agrees),
  snaps -0.001 (1.00), pulls +0.033 (0.82). NO CANDIDATE.
- The one faint spot (described, not a lead): overnight, when unusually much size rests IN FRONT of the leg (low lean40), the leg went on 54% vs 48% when unusually much
  rests behind it. Same direction as A18 (big first-visit size gets run through). It vanishes at H = 0.05 (-0.008) and misses the family-wise bar.
- H = 0.05 (described): every gap |z| <= 1.4.
- Context: only 2 of 80 days had VIX9D/VIX >= 1 (Jul-Oct calm), so the volatility split says nothing; relative volume not computed in this map.
VERDICT: NOT SHOWN. The cumulative lean of resting size since a major turn, big add snaps and big removals do not tell a leg that keeps going from one that stops, in
cash hours or overnight, on 80 days of NQ depth. Next step (per the 12-16 rule): the user's own marked pivots where they saw the build, scored on the same readings.
