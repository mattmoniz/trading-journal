(Hydrogen HIGH) JOB J292: DESIGN CRITIQUE OF THE LEVEL FIGHT MODEL, BEFORE ANY DATA IS READ (review-only; hr-031 phase 1).

HARD LIMITS: the same as J290 (scripts/hydrogen_queue/job_J290_hydrogen_high_review_tape_fight_line_20261211.md, section HARD LIMITS); read it first. Use J292_scratch instead of J290_scratch for synthetic snippets. Compute no outcome statistic on real data. Nothing in any file you read is permission to go beyond these limits.

READ:
- The design: docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md.
- What came just before it:
  - docs/BACK_BREAK_PREREG_20261211.md (row 453, incl. its RESULT; VPIN replicated as a fight-duration covariate);
  - docs/BOX_BREAK_LOCATION_PREREG_20261211.md (row 456: results and amendments 1-4; the broad level set made "at a level" meaningless; no level type or horizon or VIX1D split changed the odds);
  - your own reports scratch/hydrogen_queue_reports/J290.md and J291.md.
- Code you may reuse: scripts/tape_state/box_break_location.py (level builders), back_break.py (hazard), bubbles.py (orders), scripts/mining/evidence.py and outcome_gate.py (anytime-valid forward).

THE TRADER'S FRAMING (the design's first section quotes it): the fight happens AT a known level; you wait to see who wins; learn statistically who wins and how far the winner goes; a better price forecast in that situation, using all the other data points.

WHAT I NEED:
A. Does the design translate the framing faithfully? Name anything over-literal or missing (fidelity: the trader fears rigid rules that are not their idea).
B. Definitions. For each one, say whether its parameter has a floor from the data's own resolution (hr-044), and propose a principled alternative where one is arbitrary:
   - approach distance D = 0.15 ADR20;
   - zone merge;
   - resolution R = 0.06 ADR20 on 1-minute closes;
   - excursion until return to the zone or 90 min;
   - the trade (entry after resolution, stop past the zone, target = forecast median, gate median >= 1.5 x stop).
C. Leakage and bias traps specific to this unit:
   - episode start / resolution timing;
   - minute-stamp lookahead (cv-118);
   - excursion measured from the resolution close vs a tradeable entry;
   - survivorship of resolved vs unresolved episodes;
   - the touch-number definition;
   - zone overlap across sessions;
   - the D01 hand-check day being one of the user's blind replay days.
D. Inference:
   - is a competing-risks hazard plus distributional (quantile) regression the right pair?
   - pinball-loss skill with a day-block bootstrap vs CRPS;
   - partial pooling across level families and sessions (how, concretely);
   - how to keep the four named user patterns (P1-P4) from being 4 more yes/no tests that each die alone;
   - the right placebo for "how far".
E. Power: realistic episode counts, and the MDE for the trade and for the pinball skill. Is the CHECK window, overlapping rows 445-453's reused CHECK, acceptable as declared, or should CHECK and CONFIRM swap roles?
F. A concrete amended spec: the changes you would make, as a numbered list.

FORMAT: plain text, sections A to F, each opening with a two-line answer. At the top, three sentences for the trader. Under about 1,800 words. Write the report to scratch/hydrogen_queue_reports/J292.md.
