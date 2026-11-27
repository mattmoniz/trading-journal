# Early-close flatten: design DRAFT (2026-11-27; HIGH decision early_close_session_end_not_flattened; must ship before the 2026-12-24 early close)

Incident 2026-11-27 (CME early close 13:15 ET, RTH ends 13:00): TRT_LONG 187671 (ACTIVE on Sim1, expires_at 13:34) would have been held into the closed market until Sunday 18:00; flattened by hand at 12:53 with the user's OK (+$8 broker). Root cause: server/services/sessionBoundary.js isPastMechanismSessionEnd() hardcodes the RTH end at 16:00 (barMod >= 960), resolveSetups / widerTargetWalker use it, and no generic path flattens open Sim1 positions before an early close. Some services already handle it on their own (odteOrbOrders.js pre-flattens 25 min early, vacuumLiveOrders.js exits 13:10 on early closes, ibLowPnrDetector reads getEarlyCloseMinute) - a single shared rule is missing.

## Draft design (for Hydrogen High critique; nothing frozen)
1. One source of truth: marketCalendar.getEarlyCloseMinute(date) / getMarketStatus(date). sessionBoundary.isPastMechanismSessionEnd gains the trade date and uses the early-close minute when present (RTH-origin rows), unchanged otherwise.
2. New-entry cutoff on early-close days: no new entries after (early close - buffer), mirroring the 16:00-18:00 no-new-entries dead zone (cv-058) and the RTH-open dead zone; a trade-prevention gate (hr-073, docs/TRADE_PREVENTION_REGISTER.md).
3. Generic pre-flatten: at (early close - buffer, e.g. 15 min, matching the existing ODTE / liquidity-pull conventions or derived from them) every ACTIVE Sim1 row with an open filled position is marked RESOLVED / TIME_EXPIRED with a real actual_pnl (cv-069) and sweepExits() flattens it (cv-078: never new order code); the broker-truth guard stays.
4. expires_at at insert capped at the early close for rows created that day.
5. Globex: the session after an early close opens 18:00 Sunday / next day as normal; overnight rows that would cross the early close (e.g. OVN 00:00 -> 14:30 on an early-close day) get the same pre-flatten.
6. Tests: order-path harness scenarios on a fake early-close date (open position at 12:45 -> flattened by 13:00; no new entry after the cutoff; a normal day unchanged; ODTE / vacuum own exits not double-fired; the OVN profit lock interplay); replay check (cv-117 golden replay unaffected on normal days).
Open questions for the critique: buffer size; which services already exit early and must not double-fire; holiday half-days that close at 13:15 vs 13:00 (RTH end) for futures; whether SHADOW rows also resolve at the early close (replay parity, the user's pending half-day policy question).

## Amendment 1 (2026-11-27 ~19:15 ET): J156 critique (Hydrogen HIGH) folded in; Claude-verified
Verified by Claude on code and bars before accepting (hr-034):
- Calendar: `marketCalendar.js` EARLY_CLOSES lists `2026-07-02`, but NQ traded a full 1,380-bar day then; the real half-days are holiday sessions in HOLIDAYS (`2026-07-03`, `2026-09-07`, `2026-11-26`: last bar 12:59, CME halt 13:00, no cash session). Equity early closes (`2026-11-27`): last bar 13:13, CME close 13:15, cash 13:00. So there are TWO schedules, and `getEarlyCloseMinute()` misses the holiday halts entirely.
- `reconciliation.js:619` `placeExitOrder()` returns `DEFERRED_STOP_MOVE_PENDING` while a stop move (OVN profit lock) is in flight, so a pre-flatten can be skipped, then protection can halt.
- `strategyOrderCore.checkGenericResolution()` self-pauses on MARK_TO_MARKET resolutions; only ODTE passes `activeOriginOnly`; a generic MTM close would self-pause AMT_TELL / VACUUM_EXP / TURN (SHADOW rows included).
Accepted design (supersedes draft items 1-5 where they differ):
1. Calendar: new `getSessionCloseInfo(date)` -> `{ rthCloseEtMin, cmeCloseEtMin, kind }` (`EQUITY_EARLY` 780/795, `CME_HOLIDAY_HALT` null/780, `FULL_CLOSED`, `NORMAL`); fix `2026-07-02` -> not early; add 2027 dates (fetch the CME holiday calendar, hr-027). Shared constants `ENTRY_CUTOFF_BEFORE_CME_CLOSE_MIN = 15`, `PRE_FLATTEN_BEFORE_CME_CLOSE_MIN = 5` (equity early: cutoff 13:00, flatten 13:10; holiday halt: 12:45 / 12:55). Matches ODTE 12:55 and vacuum / turn 13:10, so no double-fire.
2. ONE central wall-clock guard (resolverPhase.js + orderSweep.js), not per-walker bar loops (bars stop at the halt): at `flattenEtMin` every ACTIVE Sim1 row closes: filled -> RESOLVED / TIME_EXPIRED, `resolution_method = 'EARLY_CLOSE_FLAT'`, real actual_pnl (cv-069); unfilled or unfilled sibling -> EXPIRED / NOT_FILLED, `'EARLY_CLOSE_UNFILLED'` (20 chars, cv-071), resting E<id> cancelled. sweepExits() flattens (cv-078). New methods are NOT MARK_TO_MARKET, so no generic self-pause.
3. Early-close exit overrides `DEFERRED_STOP_MOVE_PENDING`; the OVN lock freezes new stop moves from `flattenEtMin - 2`.
4. Entry gate at `entryCutoffEtMin` in orderSweep.sweepEntries / sim1SwitchGate / strategyOrderCore (one gate, registered in docs/TRADE_PREVENTION_REGISTER.md, hr-073).
5. Behind env `EARLY_CLOSE_FLATTEN` (default OFF); turned on only with the user's go, at a flat restart.
6. Layer 2 (later, parity): sessionBoundary / acdShared / detector expires_at caps / amtTellOrders 15:57 / SHADOW resolution policy (still the user's half-day question).
7. Harness: J156 Q5 scenarios 1-8 (scripts/test_order_path_harness.mjs), each ending with the one-working-stop invariant (cv-115); golden replay 0 diffs on normal days (cv-117).
Build = J157 (Hydrogen MEDIUM, worktree), then a review-only Hydrogen HIGH pass (hr-031), then the user's go.

## Build status (J157, 2026-11-27)
- **Branch:** `hydrogen/J157-early-close` (Layer 1 only, shipped **OFF** behind `EARLY_CLOSE_FLATTEN=false` default).
- **Implemented:**
  - `server/services/marketCalendar.js`: `getSessionCloseInfo(date)`, `ENTRY_CUTOFF_BEFORE_CME_CLOSE_MIN = 15`, `PRE_FLATTEN_BEFORE_CME_CLOSE_MIN = 5`, `entryCutoffEtMin(date)`, `flattenEtMin(date)`; removed wrong `'2026-07-02'` early close, classified CME `13:00` holiday halts vs full closures, added 2027 dates.
  - `server/services/earlyCloseFlatten.js` + `resolverPhase.js`: central wall-clock `preFlattenForEarlyClose(io)` (`EARLY_CLOSE_FLAT` with real `actual_pnl` in transaction for filled rows; `EXPIRED / NOT_FILLED / EARLY_CLOSE_UNFILLED` for unfilled / unfilled siblings).
  - `server/services/sierraChart/orderSweep.js`: `sweepExits()` passes `ignorePendingStopMove: true` for `EARLY_CLOSE_FLAT` / `EARLY_CLOSE_UNFILLED`; `sweepEntries()` and `escalateUnfilledEntriesToMarket()` enforce `entryCutoffEtMin`.
  - `server/services/sierraChart/ovnProfitLock.js`: freezes new stop moves from `flattenEtMin - 2`.
  - `server/services/sierraChart/sim1SwitchGate.js` & `server/services/strategyOrderCore.js`: enforce `entryCutoffEtMin`; `checkGenericResolution` verified not to trip on `EARLY_CLOSE_FLAT` / `EARLY_CLOSE_UNFILLED`.
- **Pending:** Layer 2 parity (`sessionBoundary`, `acdShared`, detector `expires_at` caps, `SHADOW` resolution policy), Hydrogen HIGH review, and user go before enabling `EARLY_CLOSE_FLATTEN=true`.
