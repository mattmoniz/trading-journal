# Row 604: hang-on exit by price location (side class), on history

Written 2026-12-15 21:43 ET (from `date`), BEFORE any script exists or any history output of this split is read. User: "test the MIDDLE vs WITH side split on history" (after the row 70 forward read, look 1614).

## Where the idea came from
Row 70 read 1 (forward, 60 live rows, DESCRIBED only): among liquidity pull fires on a one-time-framing WITH day, the hang-on (structure hold, A13 rule) minus the live 30-bar exit was +32.19 pts when the signal close sat WITH the day's structure side (beyond the IB extreme and VWAP in the trade's direction, N 25) and -37.13 when it sat in the MIDDLE (N 19). That split was found by looking, so it can only be tested on data that did not produce it: the explore history.

## Data
- Explore window: 500V NQ bars through 2025-05-16 (`features.LAST_EXPLORE`). The held-back data after 2025-05-16 is NOT touched.
- Population: the live rule's TAKEN RTH onsets (`unified_exit_lock.vacuum_onsets(apply_lock=True)`, track V_RTH), as in A12/A13.
- Classes come from the functions the live log uses (`scripts/vacuum_live/structure_fill.py` `class_columns`, hr-022). One-time-framing class WITH (K = 2) defines the population. Side class is WITH / COUNTER / MIDDLE, or PRE_IB before the IB completes.
- Outcomes:
  - H30 = `unified_exit_lock.sim_vac` (the live 30-bar exit, stop 2.5 x ETR).
  - SH = `structure_fill.outcome_columns` `sh_net` (A13 rule).
  - Both are in points, net of 2.0 pts cost.
- D = SH minus H30 per fire.

## Parity checks (before any test is printed)
1. The taken RTH onset count and the sum of H30 equal the V_RTH rows of `t11_events.csv` (A12).
2. The sum of SH on one-time-framing WITH rows equals the A13 file's (`st2 == 1`) to 0.01.
3. The side-class counts on fires after 10:30 equal A14's corrected counts (WITH 1,189 / COUNTER 1,504 / MIDDLE 2,539).

## Counted tests
2 tests, own family `structure_side_hold_20261215`, Holm 0.10. A pass is a LEAD only.
- **T1:** mean D on side WITH minus mean D on side MIDDLE > 0 (one-time-framing WITH fires only). Day-block bootstrap (`zlookback.boot_diff`, 10,000 draws, seed 20261215), one-sided p.
- **T2:** mean D on side WITH > 0, paired (`boot_diff` with the same day vector on both arms), one-sided p.

## Verdict rule
- **LEAD:** both pass Holm 0.10, both halves of the window (split at the middle day) have the same sign as the whole, and side-WITH SH net > 0 after cost. Next step: a forward read on the live log at 60 side-WITH rows. That needs the live log to keep running (it does: row 70).
- **NOT SHOWN:** anything else. The row 70 split is then noted as forward noise.
- Retirement under co-025 is impossible here: the MDE is far above 7 pts. The idea is at most parked.

## Described only (not counted)
- D for side COUNTER and PRE_IB.
- SH net and H30 net per side class, win shares, worst trade, without the 5 best days, by year.
- Flipped-side placebo for side WITH: SH and H30 with the side reversed on the same bars.
- The same split on one-time-framing NONE and AGAINST days.
- The three standing context splits, all known before the fire:
  - stress: VIX9D / VIX at the prior close above its trailing-250 median.
  - VXN level: prior close above its trailing-250 median.
  - relative volume: RTH 500V bars completed by the signal time against the median of the same clock time over the previous 20 sessions.
- Globex: the side class needs the RTH initial balance and VWAP, so it does not apply overnight (hr-002, recorded). Globex one-time-framing WITH D is printed for reference only.

## Power (stated before the run)
A13 had 1,458 RTH one-time-framing WITH fires, with an MDE of about 4.6 pts on SH. The side subsets are about a quarter to a third of that each, so the MDE is about 9 to 12 pts per subset. Read 1's forward gap (about 69 pts between WITH and MIDDLE) is far above that. A real effect of even a fifth of that size would show.

## Amendment (before the look; no test printed yet)
The first run stopped at parity check 2. The sum of hang-on results was 0.04 off on 1,458 rows. The cause is that `structure_fill.outcome_columns` rounds `sh_net` to 0.01, and A13's file kept full precision. Every row matched within 0.005 (largest 0.00498), and the one-time-framing class agreed on all 7,118 rows.

Check 2 is now row-level: the same rows, the same class, and each SH within 0.005. Nothing else changed.
