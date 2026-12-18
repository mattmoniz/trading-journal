# Crude / gold: enter after a wall's 2nd+ test once price has pulled away — FORWARD check on new recorded depth days — prereg 2026-12-16 15:41 ET

Families `wall_retest_forward_20261216`. Script `scripts/tape_state/wall_retest_forward.py`. Register row 621. Written BEFORE any day after 2026-12-16 is recorded or read.

## Why (the user, 2026-12-16)
"the reason I'm looking for a retest is because sometimes those walls don't hold, but if they pull away a second third or fourth time, maybe it's worth engaging after it's pulled away a little bit."

## Where it comes from (explore, looks 1660-1662, CLG27 + GCG27, 4 recorded days each: 12-11, 12-14, 12-15, 12-16; described in docs/WALL_AGE_PIVOT_EXPLORE_20261216.md)
Entry = the A3 entry of scripts/tape_state/wall_age_map.py (a near approach of a live wall, then price pushes P ticks back off the closest point it reached, wall still standing)
numbered by the test it followed; vs the mirror ghost (empty level the same distance on the other side of price, same logic). One entry per (side, level, second) across the wall rules.
- Crude, P = 16 ticks, 2nd test: wall fp20 +0.298 (n 47) vs ghost +0.081 (n 37), wall ahead on 4 of 4 days, 85% of resolved entries went 20 ticks further first, +$2.70 / MCL after $3.
  3rd test: +0.214 (14) vs -0.071 (14), 3 of 4 days. P = 30, 2nd test: +0.318 (22) vs 0.000 (6).
- Gold, P = 30 ticks ($3.00), 3rd test: +0.175 (80) vs -0.143 (35), 4 of 4 days; but gold at P = 8 / 16 is worse than the ghost almost everywhere (every test number).
24 cells were looked at (2 markets x 3 push sizes x 4 test numbers), 4 days each: selection is likely. Hence a forward check with frozen rules, nothing tuned after this.

## Frozen rules
- Data: every CLG27 / GCG27 (and the next front contract after the roll, same rules) recorded depth day AFTER 2026-12-16 (files >= 20 MB, largest per date), built with
  wall_age_map.py v3 as of this commit (rules r1-r4, NEAR 8, gaps as A2; gold scale fix of 12-16).
- C (crude, primary): entries with P = 16 ticks after the 2nd, 3rd or 4th+ test (num >= 2) of a wall with a valid ghost; ghost the same.
- G (gold, secondary): entries with P = 30 ticks after the 3rd or later test (num >= 3); ghost the same.
- Measure: fp20 from the entry (+1 = 20 ticks further before 20 back, -1 the reverse, 0 neither in 900 s); per day wall mean minus ghost mean (days with both), mean over days, t over days.
  $ per entry: out at +/- 20 ticks or the 900 s mark, MCL $1 / tick - $3, MGC $1 / tick - $3.60.
- Judge when each has >= 20 qualifying days (expected ~2027-01-20): Holm over the two at 0.05 (one-sided, excess > 0) AND wall mean $ > 0 -> CONFIRMED (Sim1 / paper only on the user's word);
  one-sided p <= 0.10 and excess > 0 -> LEAN; else NOT CONFIRMED (no paper log, per the user's 12-16 rule). Interim: counts only (no outcome) until the judge date.
- Not judged here: NQ (row 620's own map / check), the 500V / 5-min / 30-min chart emulation (wall_chart_grid.py; described), the "road" (other side pulled; described).

## Amendment A1 (2026-12-16 15:43 ET, before any forward day exists or is read)
The user: "Gold was hard. Different timeframe?" (they spotted gold walls on a 30-min chart). Slow-scale explore (look 1663, GCG27 4 days): walls alive >= 60 min, near = 30 ticks,
entry after a 50-tick push off the closest point, first passage +/- 50 ticks within 2 h: after the 2nd test wall +0.176 (34) vs ghost -0.333 (12), 2 of 3 days; all tests +0.014 (138)
vs -0.217 (46); 3rd+ test -0.391 (23). Added rule S (gold, slow): exactly that, test number == 2, one entry per (side, level, second), walls with a valid ghost. Judged with C and G:
Holm over THREE at 0.05 one-sided, same day minimum (>= 20 days with both wall and ghost entries for S; if S has not reached 20 such days by 2027-02-28 it is judged on what it has
and called UNDERPOWERED unless p <= 0.05 / 3). $ for S: out at +/- 50 ticks or the 2 h mark, MGC $1 / tick - $3.60.

## Result
(at the judge date)
