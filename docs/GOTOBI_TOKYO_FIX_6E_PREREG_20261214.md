# The euro into the 09:55 Tokyo fix on gotobi days (register row 555)

Frozen 2026-12-14 15:10 ET, before any outcome is read. Family / claim `gotobi_tokyo_fix_6e_20261214`. Script `scripts/edge_plan/gotobi_tokyo_fix_6e.py`.

## Mechanism
- Row 548 found no footprint of the gotobi dollar buying on NQ (a clean null). That link was indirect.
- The buying is of DOLLARS. Japanese importers settle at the 09:55 Tokyo fix on the 5th / 10th / 15th / 20th / 25th / month-end (Ito & Yamada, NBER w21518).
- We hold no yen bars, but the euro future (6E, euros priced in dollars) trades the same dollar. The euro is prop-approved (6E full size; row 530).
- The direction is fixed in advance by the mechanism: dollar demand means the euro falls into the fix (D = -1). No side is picked from the data.

## Measure (one counted test)
- Dates and the control exactly as row 548: `gotobi_tokyo_fix.gotobi()` / `tokyo_sessions()`, imported unchanged.
- y = (P[09:55 JST] - P[09:00 JST]) / ADR20 on 6E (`clock_step.table`, Asia/Tokyo clock; `gold_clock_times.adr20`).
- COUNTED over 2016-09-12..2025-05-16 (the direction is not picked, so no years are spent on a pick): -(mean gotobi - mean other) > 0, one-sided Welch p <= 0.05.
- Held back, not read: after 2025-05-16.

## Beside (described, never counted)
- Each half (2016-20, 2021-25) separately.
- The raw gotobi mean and dollars per 6E net of cost (2 ticks + $2.40 a side Lucid fee = $17.30 a round trip).
- After the fix, 09:55 -> 11:00 JST (the documented give-back).
- Month-end gotobi vs the others.
- By year.

## Verdict, next steps
- PASS: Leads card + paper log. Ask the user to load yen futures (6J / micro yen) history, where the effect should be larger. A seat only on the user's word, and only if it clears the full-size 6E cost.
- NOT SHOWN: the dollar footprint is not visible in the euro. Gotobi waits for yen data.

## Counts (unsigned, before the look)
- 601 gotobi / 1,476 other Tokyo sessions. Counted MDE 0.012 ADR20 (strong).
- Full-size 6E cost $17.30 = 0.018 ADR20, so a pass near the MDE would still be under the cost. The point is the mechanism read, not a seat.

## RESULT 2026-12-14 15:11 ET (look 1476): NOT SHOWN, the opposite sign
- D-signed diff: -0.0118 (t -2.45).
- The euro falls into the 09:55 fix on ORDINARY days (-0.0095, t 3.2) and is flat on gotobi days (+0.0023). Same direction in 8 of 9 years.
- Post hoc: a daily dollar-buying drift into the Tokyo fix. At about half the full-size 6E cost, it is not tradeable on the prop account.
- Gotobi in the yen itself is still untested (no 6J files).
