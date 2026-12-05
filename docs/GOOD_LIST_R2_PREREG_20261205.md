# The good list, round 2: the setups never run on the long history (PREREG, row 317)

**Written 2026-12-05 13:51 ET, before any of its outcomes was read.** Family / claim `good_list_r2_20261205`. Runner
`scripts/edge_plan/good_list_r2.py`. User, 2026-12-05 ~13:40, on the plan (continuation-type setups first, both sides, execution
reworked where it clearly helps, survivors to one look at 2011-2016): "Go forit". Standing permission (2026-12-05 ~11:16): "Feel free
to modify how a particular setup is executed if you see it greatly improves the odds".

## 1. Recipe (the same as round 1, row 310)

NQ, stitched one-minute bars, 2016-09-09..2025-05-16. Each cell = one setup's trigger as the live code defines it, taken in the
setup's OWN direction at the open of the bar after the trigger bar, +-0.25 ADR20, up to 120 minutes, 1.0 point a round trip; the
statistic is targets minus stops per trade. Two-sided (a clearly negative cell says the other side is the trade). Benjamini-Hochberg
q 0.10 across all counted cells of the batch; a SURVIVOR also needs |effect| >= 0.05, both halves (split 2021-01-01) the same sign and
dollars today > 0 at ADR 637.9 on its side. 2023-01..2025-05 is printed beside every pooled figure. For a survivor only, the shape
stage tries +-0.10 / 60 min and entry 1 and 5 minutes later; a reworked form replaces the base form only at 1.5 times the dollars with
both halves (round 1's "greatly" rule). All survivors of all batches go to ONE look at 2011-2016 at the end (the user's go is given);
no batch opens it alone.

Point thresholds in the live code are written at 2026 prices; here they are scaled to the day's range (15 points = 0.03 ADR20,
5 points = 0.01 ADR20 at an ADR20 near 500). Filters that need other live state (the 30-minute trend state, day-type and order-flow
gates, per-setup suppression) are left out and named below: a cell tests the trigger, not the whole live gate stack.

## 2. Batch A: the opening and ACD family (7 counted cells)

Opening range (OR) = the first 5 minutes; live settings read from the database: A multiplier 0.25, A must hold 2 minutes.
- **OD5_GO:** the live opening call (`classifyACDOpeningCall` on the first 15 minutes against the 5-minute OR) says OPEN_DRIVE
  (one side extended by more than half the OR, the other by less than 9% of it); with the drive from 09:45.
- **OD5_PB (the live entry):** after that call, the first bar to 15:00 that closes in the pullback band at the OR edge on the drive's
  side (from 0.03 ADR20 inside to 0.01 beyond); with the drive. Left out: the 30-minute trend-state veto.
- **OD15_GO:** the 15-minute version (15-minute OR, the call on 09:30-10:14); with the drive from 10:15. The live magnitude split
  (immediate entry at 0.479 OR or more) is printed, not counted.
- **OD15_PB:** its pullback entry, same band, after 10:15.
- **A_FIRE:** price reaches OR high + 0.25 OR and does not trade back below the OR high for 2 minutes (mirror for A down), 09:35-11:00,
  the live state machine; with the A.
- **C_PAIRED:** after an A, the first bar at or after 10:00 (and after the A) that closes beyond the OR edge on the A's side; with it.
  (The live summary function marks C with hindsight of a later A; here it is causal.)
- **TRT:** after A and C one way, the first bar that closes beyond the OPPOSITE OR edge; the reversal's direction.

## 3. Batches to follow in this family (their cells are frozen in this file before each is run)

B: bracket breakout, VWAP reclaim, major pivot defended break, stack volume break, POC rotation join, stop sweep, failed sweep reversal,
failed auction. C: the level fades round 1 did not hold (Globex VWAP, weekly / monthly VWAP and opens, daily open, multi-day POC,
opening-range and IB mids), on round 1's level engine.

## 4. Power and odds

About 2,100 sessions. A cell with 500 trades sees an effect of about 0.12, with 1,500 about 0.07. My odds that batch A leaves a
survivor: about 1 in 4 (the nearest relative, the strong open at 10:00, is already on the list; the 2016-2025 read-time curve of that
rule was looked at in row 296, so OD15_GO is not fully fresh and is flagged as such).
