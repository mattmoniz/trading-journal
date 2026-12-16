# Gap reversal on Sim1: design (register rows 519 / 521)

Status: DESIGN, not built (2026-12-14 09:08 ET). The user, 2026-12-14 about 09:00 ET: "You can fire at 930 if you want ... if it's just a 930 thing, then just wire that." Row 521 settled the entry: 09:30. SIMULATED account only; never the prop account.

## The rule (row 519's, as row 521 made it live-realistic)

- **Signal at 09:29:5x ET:** gap = latest NQ price (close of the 09:29 bar, at most 2 minutes old) / the prior regular session's 16:00 close (same contract) - 1. Fire when |gap points| / ADR20 > today's cut, where ADR20 = the mean cash-hours range of the prior 20 sessions and the cut = the 95th percentile of the same ratio (measured at the open) over the previous 250 sessions. Also fire on |gap| > 2% (row 519's T1; the cut almost always covers it; logged which one fired).
- **Side:** against the gap (gap up -> short 1 MNQ; gap down -> long).
- **Entry:** market at 09:30:00 ET (the user's exception to the 09:30:00-09:34:59 no-entry window, for this seat only; `isInRthOpenDeadZone()` is not changed for anything else).
- **Exit:** market at 10:00:00 ET (the clock exit, through the existing sweepExits path, cv-078).
- **Safety stop:** 0.75 x ADR20 from the entry fill (row 521 section 7: hit 5 of 119; costs about 1.50 a trade). At today's range this is printed by the reader each night (both ADR flavours printed, per the 12-05 sizing memory).
- **Size:** 1 MNQ. ES not wired (ES range-sized +8 a trade: not worth a seat).

## Parts (the vol-control seat's shape: `server/services/volControlCloseOrders.js`)

1. Nightly reader `scripts/edge_plan/gap_reversal_live.py`: writes the next session's prior close, contract, ADR20 (both flavours) and cut, using row 519's own functions (hr-022).
2. Morning reader call at 09:29:40-09:29:55 ET: reads the live price, decides fire / no fire, writes one event row.
3. Service `server/services/gapReversalOrders.js` on `strategyOrderCore.js`: turns the event into ONE active_setups row (setup type `GAP_REVERSAL_LONG / _SHORT`), wired into the five places (cv-076), roster trial, demoted / blind-masked in tournament / leaderboard / unified account like the other trial seats; SHADOW row on every skip (cv-127).
4. Guards: kill switch armed, fresh price (else SKIPPED_PRICE_CHECK), contract gate (GUARD_CONTRACT_MISMATCH), busy -> SKIPPED_BUSY SHADOW row, early-close days blocked, self-pause on a double entry or an unflattened exit.
5. Tests: unit tests for the reader and the service; harness scenarios (entry at 09:30, stop placed from fill, clock exit at 10:00, skip paths, one working stop); full harness run ALONE (cv-115 addendum).
6. Review: an independent review pass before loading; load at a flat restart only.

## Judged record

Not the Sim1 fills: the nightly paper log (row 520, read at 30 range-sized trades or 2027-12-31). Sim1 shows whether the 09:30 fill matches the bar open.

## Blocked on (cleared 2026-12-14: the user said Gemini's changes can go live; the build touched `strategyOrderCore.js` with one term only)

The build sits on `strategyOrderCore.js`, which Gemini edited at 08:49 ET today (not reviewed by Claude). The user's word on Gemini's server changes comes first (memory: don't overwrite what Claude does not recognize).

## Decided after review (2026-12-14 10:45 ET)

- **Busy family (accepted as designed).** A `GAP_REVERSAL_*` row counts as a busy MNQ row (one term added to the MNQ busy query in `strategyOrderCore.js`). On a gap day it therefore holds off the other MNQ seats (strong open, opening-range break, 09:59 rule) until its 10:00 clock exit. That is about 5% of sessions (gap days only). It was accepted because the user trades exactly 1 MNQ (cv-064): two seats in the same contract at once would double the size, and the gap seat has the largest measured edge in the 09:30-10:00 window. Those seats' skips on gap days are written as SKIPPED_BUSY SHADOW rows, so their paper records stay complete.
- **Entry age cap 30 s** (`GAP_REVERSAL_ENTRY_MAX_AGE_SEC`, `server/config/setupTypes.js`). The sweep refuses a gap row first seen more than 30 s after its `fired_at` and writes one SIERRA_ENTRY_SKIP. The age is measured against the sweep's own `now`, never DB `NOW()` (conventions addendum before cv-116). The reader also refuses to fire once 09:30 has passed (STALE `LATE_START`). Harness scenario GAP 6; full harness 142 / 0.
- **Not fixed (reviewer nits, wording or unreachable).** SKIPPED_GEOMETRY writes no twin row (unreachable with a stop sized from ADR20). The cut flips to the trailing basis after about 135 usable sessions, as row 519 defines. `reconciliation.js` prints "past the planned stop" on every stop-from-fill fill: wording only, the stop is correct.

