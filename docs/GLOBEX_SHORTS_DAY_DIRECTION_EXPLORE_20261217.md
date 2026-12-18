# Do Globex POC-join shorts that pay in a big overnight fall say the cash session will be down? — EXPLORE map, written 2026-12-17 08:06 ET before any outcome

Family `globex_shorts_day_direction_20261217`. Script `scripts/edge_plan/globex_shorts_day_direction.py`. Register row 627.

## Why (the user, 2026-12-17)
After seeing the Globex POC rotation join short +$3,292 vs the long -$2,607 over Aug 31 - Dec 14 (the shorts paid because NQ fell): "Well can we use the short side in globex
in a big fall as a signal that the day will be short".

## Known before (cited, not re-tested)
- Rows 519-521: big overnight gaps REVERSE from the 09:30 open (most of it 09:30-09:35; Sim1 seat at 09:30). So the first half hour after a big fall leans UP.
- Row 343 / 89: lower opens helped cash-hours short fires on 5 months of paper data (10-year check in row 343).

## Data
NQ stitched 1-min bars (bars stamped at their start, cv-118) and the live POC join detector's 10-year fires (`scratch/edge_plan/good_list_r2b/events_B2a.parquet`,
cell POC_JOIN, 2016-10-07..2025-05-16; row 318 run). Sessions whose contract changes inside the session are dropped. ADR20 = mean of the prior 20 full-session ranges.

## Readings at 09:30 (all known by the 09:29 bar's close)
- ON = (09:29 close - 18:00 open) / ADR20, the overnight move.
- SHORTS = the Globex POC-join shorts fired 18:00-09:29: their points from the fire bar's close to the 09:29 close, summed, / ADR20 (are the shorts paying at the open?);
  NSHORT / NLONG = the count of short / long fires.
- "Big fall" = ON in the bottom 20% of the window's sessions (described with its point cutoff).

## Outcomes (cash session, / ADR20 and points at the day's ADR)
R1 = 09:30 open -> 16:00 close; R2 = 10:00 -> 16:00 (skips the gap-reversal half hour); DOWN% = share of sessions with R < 0.

## Map (described; nothing tuned on it is a finding)
1. ON quintiles -> R1, R2, DOWN%.
2. Inside big-fall sessions: shorts paying (SHORTS > 0 and NSHORT >= 1) vs not (no shorts, or SHORTS <= 0); R1 / R2 / DOWN%, per-day difference, both halves of the window.
3. The same for a big RISE with the longs (the mirror).
A pattern only becomes a candidate if it holds in both halves and adds to ON alone (shorts-paying vs not, inside the same ON quintile). A candidate then gets its own frozen
check (2010-2016 bars with the detector re-run, or forward), written first.

## Result (2026-12-17 08:07 ET, look 1697; 2,137 NQ sessions 2016-10-07..2025-05-16; R in ADR20 units)
- All sessions: R1 +0.016, down 45%.
- Biggest overnight fall (bottom 20%, ON -1.94..-0.23 ADR20, 428 sessions): R1 +0.060 (t +1.8), R2 +0.047 (t +1.7); DOWN only 41% (R1 and R2). The cash session leans UP after
  a big fall, past the first half hour too (fits rows 519-521).
- Inside the big fall, Globex shorts paying at 09:29 (405 of 428 sessions): R1 +0.038 (t +1.1), down 42%; 2+ paying fires (270): +0.049, down 42%. Halves +0.055 / +0.025.
  Not paying / none fired: only 23 sessions (+0.443): too few to read. Shorts paying adds nothing a down-day reading could use.
- Mirror (biggest rise, longs paying, 410): R1 +0.008, down 42%. All sessions: shorts paying +0.019 (down 45%), losing +0.003, none fired +0.051.
VERDICT: NOT SHOWN as a "the day will be down" signal; the lean is the other way (after a big overnight fall the cash session is up 59% of the time). The 2025-05..2026-12 stretch
(the recent fall) is not in the detector's 10-year file.
