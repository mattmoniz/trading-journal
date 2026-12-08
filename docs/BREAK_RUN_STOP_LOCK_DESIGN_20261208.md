# Break and run: breakeven / trailing stop on Sim1, SHIPPED OFF (design for critique), 2026-12-08

**STATUS 2026-12-08 12:15 ET: PARKED, NOT BUILT (the user: 'Park the stop lock').**
- Why: register row 394 (look 1067). Over 2016-10..2025-05 on all 4,063 saved trades, dollars a trade: today's rule 24.95; breakeven at +1R 22.49; trail to +0.5R at +1R 15.35; out at the bar after +1R 4.21. From 2019 on (3,000 trades): 22.31 / 18.98 / 12.48. Today's rule also won every one of the seven training windows.
- The trade-off, in counts: 2,062 trades reach +1R. 944 of them (46 %) still end as losers under today's rule, and breakeven turns those from -223 to -3 each. But breakeven also cuts short 387 of the 1,118 that go on to win (35 %), and that costs slightly more than it saves.
- Checked twice: Claude recomputed every in-trade label with a separate bar walk; 7,063 of 7,063 decision points equal to the cent (hold, exit, breakeven, tighten to the previous milestone).
- Reopen on: a state where breakeven pays (the row 394 continuation odds are calibrated and could name one), or the user's word. One null is not a retirement (co-025).
- If it is ever built, take the J258 Hydrogen High critique first (`scratch/hydrogen_queue_reports/J258_stdout.log`). Blockers: the stop-mover's 10-point risk floor turns +1R into +2R on narrow ranges; keep the `qT1` target check and check a FILLED stop first once the lock is armed; `resolution_method = 'PROFIT_LOCK'` is hard-coded in `reconciliation.js` and `fillPriceRepair.js`. Call sites the design missed: `protection.js` (two) and `fillPriceRepair.js`. Should-fix: a stale live price can put the new stop on the wrong side; a bar / live-price disagreement can stall the move.

**The user, 2026-12-08 ~12:00 ET:** "I thought the system was going to trail to stop. You can wire both of them in" ... then, offered A (on now, the forward test restarts) or B (built, tested, OFF until the model / exit test says which rule pays): **"B is fine"**.

## What it does (when switched on later)
For an open, FILLED, ACTIVE `BREAK_RUN_*` trade on Sim1:
- **BREAKEVEN mode:** once a completed 1-minute bar CLOSES at or beyond +1R from the fill (R = fill to the original stop), the broker stop moves to the fill price (tick-rounded, never loosened).
- **TRAIL mode:** the same trigger; then the stop = fill + lockFrac x peak favourable close (default lockFrac 0.75), ratcheting only toward the trade, never loosened, floor = breakeven.
- Target and the 16:00 exit unchanged. One stop at all times (the existing one-working-stop invariant).
- Mode chosen by one constant + env override `BRK_STOP_LOCK` = `OFF` (default) | `BREAKEVEN` | `TRAIL`; `BRK_STOP_LOCK_TRIGGER_R` (default 1.0) and `BRK_STOP_LOCK_FRAC` (default 0.75, TRAIL only). OFF = byte-for-byte today's behaviour.

## How: reuse the J146 overnight stop-mover (`server/services/sierraChart/ovnProfitLock.js`), no second copy (cv-077, cv-079)
That module already: walks completed bars from the fill (cv-118), checks the live price is fresh and agrees with the bar before any move, moves the broker stop by strictly sequenced CANCEL-then-NEW (or cancel-replace when enabled), market-exits by cv-030 when price is already through the new stop, keeps durable state (`ovn_profit_lock_state`) and an append-only audit log (`ovn_profit_lock_events`, hr-068), is restart-safe, never gated on the kill switch (manages open risk while halted), and freezes on early-close days.
Change: replace its hard-coded scope (`OVERNIGHT_ORDERFLOW_` prefix, one global enable flag, one trigger / fraction) with a small FAMILY table:

| Family | setup_type prefix | enabled | directions | triggerR | lockFrac |
|---|---|---|---|---|---|
| OVN (unchanged) | `OVERNIGHT_ORDERFLOW_` | `OVN_PROFIT_LOCK` (OFF) | SHORT | 1.5 | 0.75 |
| BRK (new) | `BREAK_RUN_` | `BRK_STOP_LOCK` != OFF | LONG, SHORT | 1.0 | 0 (BREAKEVEN) or 0.75 (TRAIL) |

- `computeLockStep` already gives both modes: lockFrac 0 -> the lock is the fill price (breakeven); lockFrac 0.75 -> a trailing ratchet. Floor = the effective base stop (already in the code).
- Every caller that today asks "is the OVN lock enabled" (reconciliation.js: `isOvnStopMovePending`, the STOP_MOVED / STOP_MOVE_REJECTED event hooks, the broker STOP-fill resolution hook, the CANCEL-then-NEW follow-up) asks instead "is the lock enabled for THIS setup's family" (a per-setup lookup), so turning BRK on never turns OVN on and vice versa.
- `sweepOvnProfitLock`'s candidate query takes the union of enabled families' prefixes (none enabled -> returns 'disabled' at once, as today).
- **The row's own resolution when the moved stop fills:** today a `BREAK_RUN_` row resolves in `resolveSetups.js` by price against the ORIGINAL `stop_level`; with a moved stop the broker can be flat while the row waits for 16:00. So, as the OVN branch already does: when the lock is armed for the row, the price-stop check is skipped and the row is resolved from the broker STOP fill (`resolveOvnSetupFromBrokerStopFill`, generalised), resolution `STOP_HIT` with method `PROFIT_LOCK` (or `BREAKEVEN_STOP`) and `actual_pnl` from the real fill (cv-069). Target / time exits unchanged.
- `BREAK_RETEST_` (the add-on) is NOT in the family (its own resolver, its own read); a later one-line addition if wanted.
- Names: the module keeps its file name (many importers); exported names stay, new generic ones are added beside them.

## Tests (before it ships, even OFF)
- Order-path harness (fake broker, scratch schema): with `BRK_STOP_LOCK=BREAKEVEN`: a long and a short reach +1R on a bar close -> exactly one stop, now at the fill; price then returns -> the stop fills at breakeven, the row resolves with the real fill, no exit order, flat, no stop left. `TRAIL`: the stop ratchets on new peaks only, never loosens; a gap through the lock -> cv-030 market exit. `OFF`: no stop move ever (today's scenarios unchanged). OVN scenarios unchanged with BRK on (no cross-talk). A restart mid-trail resumes from durable state.
- `scripts/test_break_run_orders.mjs` and the whole harness pass with the default OFF.

## Not in scope
Switching it on. That waits for the row 394 model / exit test (or the user's word), and then restarts break and run's forward count (its read: 60 trades or 2027-01-18) under the new exit.
