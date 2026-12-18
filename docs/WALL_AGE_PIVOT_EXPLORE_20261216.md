# Does resting depth that has sat at one price for a long time act as a pivot when price reaches it, more so if activity picks up there? (MAP on NQ 2026-07..10, ONE frozen check on 2026-11..12) — 2026-12-16

Families `wall_age_map_20261216` (map), `wall_age_check_20261216` (check). Script `scripts/tape_state/wall_age_map.py`. Register row 620. Written BEFORE any outcome is read.

## Why (the user, 2026-12-16, two MCLG27 depth-history screenshots)
"is there anything to be said for how long depth is persisting at the same level and whether it can be a possible pivot especially if volume/volatility picks up there?"
12-11: a bid sat at ~75.24 for ~20 min and at ~75.60 for ~20 min; price turned at / held above both. 12-11 / 12-14: a bid at ~76.15 sat ~1.5 h before the low and the turn;
an offer at ~77.00 sat ~4 h overnight under which price stalled. Never tested: rows 117-119 (tight walls near swing levels, opening hour), 255 (pull / stack snapshot),
the Book Fuel lean (book lean != direction) read size or imbalance, never the AGE of a resting level.

## Data
Sierra .depth files (full book replay; scripts/depth_absorption/depth_reader.py rules: per-file price scale, CLEAR_BOOK batches committed atomically, qty 0 = delete),
largest NQ file per date from both MarketDepthData folders, contract-checked (book mid within 2% of the stitched NQ close, else the date is dropped).
MAP = dates 2026-07-01..2026-10-31; CHECK = 2026-11-01..2026-12-15 (frozen below). Crude (CLG27, 6 days 12-11..12-16): described only.

## Measures (book sampled once a second; causal)
- A level on the bid side (40 ticks below the best bid) is a WALL at a sample if its size >= 3x the median non-empty level size in that 40-tick window. A wall STARTS only
  when it is >= 4 ticks from the best price (a resting order ahead of price, not the quote); it continues while it qualifies (gaps <= 5 s allowed). AGE = time since it started.
  Ask side mirrored.
- TOUCH = the best bid first reaches a level L from above (or the best ask from below) after L had not been at / through the best for 600 s. Every such touch is an event,
  wall or not (the non-wall touches are the geometry control).
- At the touch: wall age (0 = no wall), size / median, activity = range of the mid over the prior 300 s (ticks) and the 1-min bar volume of the prior 5 min vs the prior-20-session
  same-clock median (stitched NQ).
- Outcome: first passage of the mid to L + k ticks back (HOLD, the pivot) vs L - k ticks through (BREAK) within 900 s, k = 8 / 20 / 40 ticks (2 / 5 / 10 NQ points);
  the mid 60 / 300 s after the touch, signed toward the hold side.

## Map (described): hold rate and signed move by wall age bucket (none, <1 min, 1-5, 5-15, 15-60, >60 min) x activity tercile x RTH / Globex, minus the no-wall touches of the same
session hour (difference in hold rate, day-clustered). Lead = hold rate rising with age, above no-wall touches by >= 5 points at k = 20, in both halves of the map dates and both sessions or one named.

## Frozen check rule (written now)
From the map pick ONE cell (age bucket x activity tercile, k = 20) with the largest hold-rate excess over no-wall touches, only if: excess >= 5 points, day-clustered t >= 2,
both map halves > 0, >= 100 events. CHECK on 2026-11..12: excess > 0 with one-sided p <= 0.05 and the trade (enter at L, stop L - 20 ticks, target L + 20 ticks, else the 900 s mark,
$2/pt, $4 cost) positive -> CONFIRMED (paper log on the user's word); excess > 0, p <= 0.10 -> LEAN; else NOT CONFIRMED.

## Amendment A1 (2026-12-16 ~15:00 ET, before ANY outcome was read; the build was restarted to add it)
The user asked whether their chart settings matter (their eye spots walls on Sierra's Market Depth Historical Graph: Percent thresholds 10 / 60 / 90, min / max from the VISIBLE bars,
100 levels around price; Sierra doc page doc/MarketDepthHistoricalGraph.php: brightness = the level's size as a share of the largest depth on the visible chart). Rule 2 added:
a BRIGHT wall = size >= 60% (the user's Range 2 threshold) of the largest single-level size within 40 ticks of either best price over the prior 4 hours (the visible window approximated
by 4 h), same start / continue / gap rules; its age = age2. Rule 1 (3x the neighbours' median) unchanged. The no-wall control = touches that are walls under NEITHER rule.
A1 detail from the user's gold study settings (screenshot, 2026-12-16 ~15:05, before any outcome): Percent thresholds .1 / .60 / .99, 'Use Last Quantity Instead Of Max Quantity
For Bars' = No (each bar's block shows the MAX size held at that price during the bar), min / max from Visible Bars, 100 levels. So rule 2's continuity = bright at least once every
2 minutes (rule 1 keeps 5 s). Gold (GCG27, 6 days 12-11..12-16) is described beside crude.
Both rules mapped; the carry rule (unchanged criteria) picks the best cell across both rules (cells r1/... and r2/...); still ONE carried cell, ONE check.

## Amendment A2 (2026-12-16 15:22 ET, before ANY outcome was read; v3 replaces the v1 event + control design, the v1/v2 builds were stopped unread)
The user, with more crude / silver / gold screenshots: "you kind of need to see a second touch or more with forward progress ... in oil it got blown through so different levels
and different timeframes reveal different things for different instruments"; "you need to wait for price to test it somewhat or pull away"; gold "was hard but spotted it on a
30 minute chart". Their 12-16 crude box (75.55-75.65 bids, 20:30-04:20) shows DIM lines that lasted for hours: lasting matters, not only size.
- Walls, four rules side by side (tracked within 150 ticks of each best; the recorded book holds ~100 levels per side): r1 size >= 3x the median non-empty level within 40 ticks
  of the best (5 s gap); r2 size >= 60% of the largest level over the prior 4 h (the 500V / 5-min chart; 2 min gap); r3 the same over the day so far (the 30-min chart; 2 min gap);
  r4 size >= 2x the median (dim but lasting; 2 min gap). A wall starts >= 4 ticks from the best; it ends when it stops qualifying past its gap, when price trades through it
  (the "blown through" case, a break), or at file end.
- Events (price only up to the event): every TOUCH (the best on the wall's side reaches the wall level; re-armed once price is 8 ticks off) and every NEAR approach
  (within 8 ticks; re-armed at 16) of a live wall, numbered 1, 2, 3+ per wall, with AWAY = the farthest price got from the level since the previous event of that kind
  (first event: since the wall started), bucketed in units of 8 ticks: aS < 2.5 (< 20 ticks), aM 2.5-7.5 (20-60 ticks), aL >= 7.5 (>= 60 ticks; NQ 15 pts, crude 0.60, gold 6.0).
- Control = the MIRROR GHOST: at each wall's start, the level the same number of ticks from the other best on the other side of price, kept only if it was no wall under any rule
  then; it lives as long as the wall (ends if price trades through it) and gets the same touch / near numbering. A wall's events are compared with ghost events in the same cell.
- Outcome unchanged: first passage of the mid to L +/- 20 ticks within 900 s (+1 hold / -1 through / 0), mid at 60 / 300 / 900 / 3600 s; trade = in at the event's mid,
  out at L +/- 20 ticks or the 900 s mark, MNQ $0.50 / tick, $4 cost (crude MCL $1 / tick $3, gold MGC $1 / tick $3.60).
- Cells: rule (4) x kind (touch, near) x touch number (1, 2, 3+) x away (aS, aM, aL) x volume (all; busy = the top third of the prior-5-min volume ratio, cut from the map) = 144.
  Excess = the wall's mean fp20 minus the ghost's mean fp20 in the same cell, per trading day (days with both), averaged over days; t = mean / se over days.
  Only walls with a valid ghost count (pairs). Halves = map dates split at the middle day.
- Frozen carry rule (replaces the one above): among cells with >= 100 wall events on >= 30 days, excess >= 0.05, t >= 2.5 (raised for 144 cells), both halves > 0,
  carry the ONE with the largest t; none -> NOT SHOWN, no check. Rehearse on the map dates (must reproduce n within 2%, excess within 0.01), then the CHECK (NQ 2026-11-01..12-15,
  one look): excess > 0 with one-sided p <= 0.05 and the wall trade's mean $ > 0 -> CONFIRMED (paper log on the user's word); excess > 0, p <= 0.10 -> LEAN; else NOT CONFIRMED.
- Crude (CLG27, 4 full days) and gold (GCG27, 6 days): described beside on the cells closest to the user's eye (touch / near number 2+, away aM / aL, every rule), no verdict.

## Amendment A3 (2026-12-16 15:25 ET, before ANY outcome was read; the build only records wall lifetimes and is unaffected)
The user: "Im not looking to trade it immediately but a push away from it or a retest that fails". So the TRADE is not at the touch:
- ENTRY event: after a NEAR approach (price within 8 ticks of a live wall, numbered 1, 2, 3+ as in A2), price pushes 8 ticks back off the closest point it reached, within 30 min,
  with the wall still live and not traded through -> enter at that second in the direction away from the wall. Entry 1 = the push away after the first test; 2 / 3+ = a retest
  that failed to break it. Its away bucket = that of its approach (how far price had gone since the previous approach).
- Outcome for entries: first passage of the mid +/- 20 ticks from the ENTRY (continue vs come back), within 900 s; trade = that bracket or the 900 s mark, same $ / costs; mid at 3600 s described.
- The ghost gets the identical entry logic. The carry rule (A2 criteria unchanged: >= 100 entries on >= 30 days, excess >= 0.05, t >= 2.5, both halves > 0, largest t)
  now picks only among ENTRY cells (rule x number x away x volume = 72); touch / near cells are described beside. One cell, one check on NQ 2026-11-01..12-15.
- Not covered (named so it is not lost): a retest that stalls more than 8 ticks short of the wall (the user's 12-15 crude 75.00 bid, two bases ~20 ticks above it).

## Result (2026-12-16 15:47 ET)
NQ map, look 1665 (look 1664 crashed on a numba cache import before any read): 85 trading days. NOTHING carried -> NOT SHOWN, no check. Opposite of the idea: after a push off a live
wall, price comes back toward it MORE than after a push off the empty mirror level (2x-lasting walls: excess -0.14 to -0.30 in every test-number x move-away cell, both halves
negative; 3x walls -0.09 to +0.02). Bright walls almost never occur on NQ. Crude / gold (4 days each) described in the follow-on: crude 2nd-test + 16-tick pull-away ahead on 4/4 days,
gold ahead only on a slow (30-min) scale -> frozen forward row 621. Claim wall_age_map_20261216 (REFUTED for NQ), wall_context_clgc_20261216.
