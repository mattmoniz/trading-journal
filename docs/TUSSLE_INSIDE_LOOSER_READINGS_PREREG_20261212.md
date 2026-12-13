# Inside-the-tussle entry with adjusted readings: pick on 2016-22, check on 2023-26 (prereg, row 474)

**Frozen 2026-12-12 09:29 EST**, before any of the rules below was run on any trade except the one already published (3 of 3 strong at the 2/3 bar).

## The user's words
- "So you only had huge days 52 times out of 2200 trading days with tussles clearly our criteria is wrong" then "I think the readings need to be adjusted" (2026-12-12).

## The problem
- Row 467's entry needs all three flow readings to agree in sign **and** each to be in its top third. A tussle is live at 10:00 on about 873 days, but the rule took 53 trades there and 313 at all hours in about 8.6 years.
- Too rare to trade or to prove (row 471 power: 30% in 5 years).

## The readings (unchanged definitions; only the bars move)
- **Flow:** buy minus sell market volume since the box began, as a share of all volume (`OI_EP`).
- **Rounds:** the slope of the last 15 one-minute lows plus highs, against the box height (`ROUNDS`).
- **Edge:** market buying in the top fifth minus market selling in the bottom fifth, since the box began, as a share of volume (`EDGE`).
- All three must point the same way in every rule (that is the side we take).

## The rule grid (fixed now, 20 rules)
- **How many must be strong (k):** 3, 2, 1, or 0 of 3 (0 = signs agree only).
- **The strength bar (q):** each reading's |value| at or above its 2/3, 1/2 or 1/3 quantile (RTH in-box rows, both windows pooled, sealed out, features only).
  - k = 0 ignores q, so this makes 10 strength rules.
- **Clock:** all RTH entries, or entries 10:00-10:59 only. 10 x 2 = 20 rules.
- **Everything else as row 467:**
  - The first qualifying in-box minute of each box; enter the next minute's open, only if still inside the box.
  - Stop past the far side; target 0.30 ADR20; out at 15:58; 1 tick + 1.0 pt cost.
  - Sealed window and picker days out.
  - Code path `tussle_10am_es.trades_from` with the event rule swapped in; the k3 / q 2/3 rule must reproduce 313 trades, +2.958.

## Step 1: pick (2016-09..2022-12 only; one look, tests 20)
- For each rule: trades, mean net in ADR20 units, and a day-blocked t (mean / bootstrap sd; block 5, 2000 reps).
- **More trades is the point**, so each family has a floor:
  - All-RTH rules need **at least 400 trades** in 2016-22 (the published rule had 234).
  - 10:00 rules need **at least 80** (published 37).
- **Pick the highest t in each family** that meets its floor: one all-RTH rule, one 10:00 rule.
- If no rule in a family meets the floor, that family stops.

## Step 2: check (2023-03..2026-12 minus sealed and picker days; one look, tests 2)
- Only the two picked rules, unchanged.
- **Pass:** mean net pts a trade > 0. Day-block bootstrap (block 5, 4000 reps, seed 20261212), one-sided, Holm 0.05 across the two.
- **Described:** trades a year, win rate, the target rate, each year's sign, and ES (both windows) for the same two rules.

## Honesty about the data
- The 2023-26 trades of the published rule were already seen (rows 467-473). The other 19 rules' results there were not. This is the best split available without spending the sealed year.
- **If a rule passes,** the clean final check is the sealed year (2025-05-17..2026-06-14), one spend, on the user's go only.

## Power (step 2)
- Expected 2023-26 trades:
  - All-RTH rule: about 150-400 (3 to 8 times the published rule's 79).
  - 10:00 rule: about 30-60.
- Per-trade sd about 55 pts.
  - All-RTH with 250 trades: SE about 3.5 pts, 80% power at about 9 pts a trade.
  - 10:00 with 45 trades: SE about 8 pts, 80% power only at about 20 pts.

## What each outcome means
- **All-RTH rule passes:** propose it as a paper log next to row 471 (many more trades a year), and offer the sealed-year check.
- **10:00 rule passes:** the same for the 10:00 version.
- **Fails:** looser readings don't keep the edge; the strict rule stays a slow watch. Next idea: the readings' WINDOWS (recent flow, not since the box began), which needs a tick pass.

## Amendment log
- (none)

## Result (step 1 look 1321, step 2 look 1322; `scratch/tape_state/tussle_inside_looser/{picks,check}.json`)
- Parity: the k3 / 2/3 rule reproduced 313 trades, +2.958.
- **Step 1 (2016-22):**
  - All 10 all-RTH rules were at or below zero in ADR (t -1.5 to -0.1; +0.07 to +1.3 pts a trade, -0.04 for one).
  - All 10 10:00 rules were positive in points (t -0.4 to +1.3; +1.5 to +12.7 pts).
  - Picks: all-RTH '2 of 3 strong, bar 2/3' (1,015 trades, +1.2 pts, t -0.36); 10:00 '1 of 3 strong, bar 2/3' (312 trades, +4.5 pts, t +1.34).
- **Step 2 (2023-26, unchanged):**
  - **All-RTH:** 338 trades, -3.8 pts a trade (90% -8.9 to +0.9), p 0.91. **FAIL.**
  - **10:00:** 118 trades on 113 days, **+6.9 pts a trade** (90% -3.5 to +17.2), one-sided p 0.134. **Not passed.**
    - Won 42%, reached the target 36%, +810 pts total.
    - By year: 2023 -1.6 (n 47), 2024 +9.3 (49), 2025 +41.5 (15), 2026 -27.5 (7).
    - ES (both windows, same rule): 423 trades, -0.009 ADR. No support.
- **Reading:** loosening the readings brings many more trades (10:00: about 40 a year instead of 5) but no proven edge.
  - What stays positive in both periods is the 10:00 clock, not the readings' strictness. Every 10:00 variant was positive on 2016-22, and the picked one again on 2023-26.
  - Small (about +$14 a trade on 1 MNQ after costs) and not proven; ES does not agree.
  - NOT SHOWN, a lean. The sealed year is not offered (nothing passed).
