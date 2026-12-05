# The good list, round 2, batch B2: the five setups left without a verdict (PREREG, row 318)

**Written 2026-12-05 14:24 ET, before any of its outcomes was read.** Family / claim `good_list_r2b_20261205` (its own family: row
317's 2011-2016 look is spent). Runner `scripts/edge_plan/good_list_r2b.py` (+ `r2b_js_events.mjs`, which calls the live functions).
User, 2026-12-05 ~14:00, on "Port the five untested setups as a second batch? They would need their own look at 2011-2016": "Push ahead".

## 1. Recipe

Row 317's exactly: NQ stitched one-minute bars 2016-09-09..2025-05-16; each cell = one setup's trigger, taken in the setup's own
direction at the open of the bar after the trigger bar, +-0.25 ADR20, 120 minutes, 1.0 point a round trip; targets minus stops;
two-sided; Benjamini-Hochberg q 0.10 within each sub-batch; SURVIVOR = q < 0.10, |effect| >= 0.05, both halves (split 2021-01-01) the
same sign, dollars today > 0 at ADR 637.9 on its side; 2023-25 printed beside every pooled figure; reworked forms only for a survivor
and only at 1.5 times the dollars. All survivors of B2a and B2b go to ONE look at 2011-02..2016-09 at the end (the go is given).

## 2. Sub-batch B2a (2 counted cells), frozen now

- **POC_JOIN:** the live signal function itself (`detectSignalEvents` in `server/services/pocRotationService.js`), run on each
  23-hour session's bars: a leg of the session that has converged back to the running fair value, joined in the leg's direction at
  the next bar's open. The live call uses a fixed leg size of 65 points; over ten years the function's own percentage mode is used
  (0.22% of the running extreme, the value its code documents for multi-year runs) and its tolerance (the median one-minute bar
  range) is taken from the previous 60 sessions instead of the whole database. Cash and overnight triggers are pooled and printed
  apart. Described too: the live exit shape (stop 0.04 ADR20 = 20 points, out at 60 minutes, no target).
- **FSR (failed sweep reversal, the merged rule of 2026-10-21):** a port of the live `evaluateSweepReversal`, checked against the
  live function on random cases in the self-test. Levels in the live priority order: overnight low / high (the calendar day before
  09:30), prior-day low / high, IB low / high (from 10:31), prior-day POC / VAH / VAL, floor pivot / R1 / S1, 5-minute opening-range
  high / low. Within the last 10 cash bars price poked more than 0.006 ADR20 (3 points) beyond a level and the bar closes back
  inside; the drive into the level (the 60 bars before the extreme, in ADR20) must be at or above the 80th percentile of the previous
  250 loose candidates (the live cutoff is the same percentile, recalibrated by a job); at most one a direction a day; the
  reversal's direction. ADR20 stands in for the live rolling cash-session range.

## 3. Sub-batch B2b (to be frozen here before it is run)

Major pivot defended break, stack volume break, failed auction: their triggers are read from the live code and written into this
file before their run.

## 4. Power and odds

POC_JOIN fires several times a session (thousands of trades: it sees 0.03); FSR about once a day a side at most (about 1,500: 0.07).
The live code's own notes say the sweep rule's research showed no edge and the POC join's was thin. My odds of a survivor in B2a:
about 1 in 8.
