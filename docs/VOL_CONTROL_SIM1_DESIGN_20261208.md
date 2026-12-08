# Vol-control close rule on Sim1 (register row 400; the user 2026-12-08: "Yes, go ahead and do it" to a Sim1 TRIAL)

Sim1 fills are for SEEING the trade and measuring fills at the close. The judged record stays the paper log `scripts/edge_plan/vol_control_forward.py` (read at 60 NQ trades). Simulated account only.

## The trade (frozen rule, looks 1086 / 1087; no change)
- Side for today: pending forced cut S = mean ES X over the 3 prior sessions (X = 1 - sd20 before / sd20 including the day, ES daily closes); SHORT when S > the prior 250 sessions' 80th percentile, LONG when S < the 20th, else no trade. Computed by `vol_control_forward.build(..., add_next=True)` (hr-022: the same function as the paper log; never re-implemented).
- One MNQ, MARKET entry in the 15:50 minute (the tested entry is the 15:50 bar's open), out at the 15:59 bar's close (16:00:00) by the timeout.
- Protective broker STOP at 0.15 x ADR20 (NQ, prior 20 sessions) from the entry reference. The tested trade had NO stop; this one is a disaster stop only (10 minutes rarely travel that far). Target: none in the test; the row carries a far target (1.0 x ADR20) only because the row shape needs one; it is never expected to touch.
- Half days / early close: no trade. Flat-rule days: no row.

## Wiring (mirror STRONG_OPEN_ exactly; grep every STRONG_OPEN_ / openHalfHour occurrence repo-wide, cv-107)
- Types `VOL_CONTROL_CLOSE_LONG` / `_SHORT`, prefix `VOL_CONTROL_CLOSE_`.
- Reader `scripts/edge_plan/vol_control_live.py fire --root NQ`: started by the server once per weekday 15:49:00-15:49:40 ET; computes the side and ADR20; REFUSES (state STALE, no trade, alarm) unless the ES stitched store holds the previous NQ session; waits until 15:50:02 ET; writes ONE row to the new table `vol_control_events` (root, trade_date, fired_at '15:50:00', expires_at '15:59:00', state, action LONG / SHORT / FLAT, dir, adr20, S, q20, q80, detected_at, link_status, setup_id, linked_at) and exits. Holidays: a NO_SESSION row.
- Service `server/services/volControlCloseOrders.js` built on `strategyOrderCore` like `openHalfHourOrders.js`: px_ref = the app's own latest NQ bar close (fresh within 2 minutes, else SKIPPED_PRICE_CHECK), stop / far target from px_ref and the event's adr20; maxAgeSec 30; sim profile only; kill switch armed; early close blocked; busy -> SKIPPED_BUSY SHADOW row; self-pause on generic resolution / unflattened / double entry; detectorHealth item.
- The rest of the places STRONG_OPEN_ appears: MARKET_ENTRY_PREFIXES, COLLAR_EXEMPT_PREFIXES, DESIGNED_TIMEOUT_EXIT_PREFIXES, setupExpiry exclusion, resolveSetups QUIET branch (bars bounded at expires_at; the flatten must come right after the 15:59 bar closes), orderEligibility sim-only refusal, setupEligibility roster entry (name 'Vol-control close', since 2026-12-09, row 400), bet class, tournament / B0 demotion, NOT in MARKET_MECHANICS_PREFIXES, wiring invariants.
- Known interference (accepted with the trial): break and run can hold a position until 16:00; Sim1 refuses an opposite-side entry then (SKIPPED_BUSY, SHADOW row); a same-side fire adds a second MNQ for 10 minutes.

## Done means
New table via the migration protocol + schema.sql regenerated; unit test against the real schema in a rolled-back transaction (as `scripts/test_open_half_hour_orders.mjs`); an order-path harness scenario (cv-115) ending with the one-working-stop invariant; existing suites still pass; lint clean; ARCHITECTURE.md + MODEL_CHANGELOG entries. Goes live only with a restart when Sim1 is truly flat (Claude, on the user's go given 2026-12-08).
