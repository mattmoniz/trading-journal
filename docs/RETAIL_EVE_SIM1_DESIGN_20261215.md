# RETAIL_EVE Sim1 trial seat: design (2026-12-15, register rows 595 / 598, held-back look 1603)

Status: BUILT, SHIPPED OFF, never switched on by the builder. A labelled Sim1 TRIAL (results hidden, own read, six-week cap), never the prop account.
The user's words, 2026-12-15 ~21:00 ET: "Can't you just build it all now?" (earlier the same evening: "build something for everything that shows"). Template: the payrolls seat (`docs/` payrolls entries in MODEL_CHANGELOG / TRADE_PREVENTION_REGISTER).

## 1. The rule (frozen, nothing tuned)

The study is `scripts/edge_plan/release_windows.py` `window_values` DAY_BEFORE for the RETAIL report: entry = the OPEN of the 09:30 bar of the session before the report day, exit = `price_at(15:55)` (the close of the bar that started 15:54) the same session, unconditional LONG, ADR = the eve's own full-session ADR20 (`adr_prev`).

- Days: every session whose NEXT trading session is an advance-retail-sales day (`scripts/edge_plan/data/release_dates_forward.csv`, report RETAIL, 08:30 ET). A Monday report makes the eve the Friday; a holiday between them is skipped (NYSE sessions through `noise_band_live.Calendar`, the repo's session helper, as every other reader). Nothing on any other day. First forward fire: Thu 2027-01-14 (report 2027-01-15). The csv also lists 2026-12-16; its eve (2026-12-15) was before this build.
- Side: LONG only. Types `RETAIL_EVE_MES_LONG` (1 MES) and `RETAIL_EVE_NQ_LONG` (1 MNQ); both fit VARCHAR(30) (cv-071).
- Entry MARKET at 09:30:00 ET, clock exit 15:55:00 ET via `expires_at` (the existing sweep flattens it: cv-078, no new order code).
- Safety stop 0.50 x ADR20 from the FILL (`RETAIL_EVE_STOP_MULT`, the reader carries the same value; a unit test compares them). The study had NO stop, so this is a catastrophe guard only. ADR20 is the full-session one (`release_grid.adr20`); the cash-hours ADR20 and the stat book value are stored beside it in every event row.

## 2. Which markets order: MES only by default

`rootsOn = ['ES']`; `RETAIL_EVE_MNQ_ORDERS=true` adds NQ at a server start. Reasons (held-back look 1603): MES +$14.78 a trade vs ordinary long days +$8.89; MNQ +$14.53 vs ordinary long days +$31.97, i.e. no better than being long any day. An all-day MNQ position would also block the whole MNQ roster under the one-MNQ rule (section 6). The MNQ event still writes a GUARD SHADOW twin (`SKIPPED_ROOT_OFF`) so the paper record is kept.
Evidence caveat (Gemini review, OPEN_THREADS 2026-12-15 ~21:15): the held-back RETAIL/ES/DAY_BEFORE t vs ordinary days is about 0.10 (sd $241, 10 wins / 9 losses, N < 20): not decisive (hr-008). The seat stays OFF; it is a trial on the user's word, not a verdict.

## 3. Reader and service

- `scripts/edge_plan/retail_eve_live.py` (copy of `payrolls_am_live.py`; ticks, ADR20 pack and session plumbing are IMPORTED from it, hr-022). Started by the service 09:27:00-09:28:30 ET (only when a RETAIL date lies within the next 10 days, once per ET date); it prepares the ADR20 (store plus .scid), then waits for 09:30:00.5 and decides from the 09:29 bar (last real trade tick strictly before 09:30:00, bars are stamped at their start, cv-118). A decision before 09:30:00 is STALE `EARLY_DECISION`, after 09:30:30 STALE `LATE_START`; the newest tick must be at most 20 s old (`PRICE_STALE`, hr-014). Statuses (the `side` column): LONG (OK) / FLAT (HALF_DAY, NOT_0830) / STALE / NO_SESSION / ERROR. One row per market per eve day in `retail_eve_events`, never "no row".
- Table `retail_eve_events` by migration `scripts/migrate_retail_eve_events_20261215.mjs` ONLY, NOT applied by the builder (the owner applies it, then regenerates `server/schema.sql`).
- `server/services/retailEveOrders.js` turns each LONG event into ONE ordinary `active_setups` row or a GUARD SHADOW twin (cv-125 / cv-127). Reader timeout 300 s (wait to 09:30:00.5 is at most 180.5 s, plus 60 s prep, plus the 8 s inner margin; a unit test asserts it).
- Switch: `enabled:false`; env `RETAIL_EVE_ORDERS_ENABLED=true` at a server start. `scanWhenDisabled:true`, so a rehearsal writes SKIPPED_DISABLED SHADOW twins. The owner turns it on.

## 4. Time gates on the path

Reader window 09:27:00-09:28:30; reader decision 09:30:00.5 (never earlier); `fired_at <= NOW` (09:30:00); entry age cap 60 s (service `SKIPPED_LATE` and the sweep's `RETAIL_EVE_ENTRY_MAX_AGE_SEC`); `isEarlyCloseEntryBlocked` / `isShortSession`; the kill switch; clock exit 15:55:00. The 16:00-18:00 no-new-entries zone is past the exit; the Globex 18:00-18:29 level-fade window is far away.
**RTH-open dead zone 09:30:00-09:34:59 (cv-057): exception taken, entry stays at 09:30:00.** Scoped exactly like the gap-reversal seat's: `isInRthOpenDeadZone()` is NOT changed (a unit test asserts its source names no setup type); the service inserts its row directly, with no `runSetupDetection` / `shadowPersister` / promotion gate in the path, and a switch-exempt type skips `passesSwitchHardSafetyGates`, so nothing on the path reads a time window and `decideEntry` has no time rung. Listed in `docs/TRADE_PREVENTION_REGISTER.md`. Every other entry type keeps the dead zone.

## 5. The five cv-076 places and the other wiring

Resolver (`resolveSetups.js`: never walked on NQ bars, broker-only branch, labels `NO_RET_FEED` / `RETAIL_MISSING_FILL`), expiry (`setupExpiry.js`: MTM null, missing-fill gate, opening-range rule skip), `orderSweep.js` (`MARKET_ENTRY_PREFIXES`, `COLLAR_EXEMPT_PREFIXES`, the 60 s entry age cap, the `sweepExits` expires_at clause), `DESIGNED_TIMEOUT_EXIT_PREFIXES`, `orderEligibility.js` Sim1-only refusal; plus `protection.js` (stop re-measured from the fill on the row's own root tick), `brokerPnlWriter.js` / `brokerPnlResolver.js` / `earlyCloseFlatten.js` (broker P&L, never an NQ price), `sim1SwitchGate.js` (switch-exempt), `strategyOrderCore.js` busy lists (MES list carries `RETAIL_EVE_MES_`, MNQ list `RETAIL_EVE_NQ_`), roster (`trial: true`, `row: 598`, the user's words in `why`), blind registry, the unified account type-date map, `tournament.py` / `leaderboard.py` blind masks, `quick-check.html` non-MNQ prefixes ($5 a point for MES), `detectorHealth.js` item, `server/index.js` start, `release_matrix.py` seat keys (a fading seat cell is flagged), the invariant regexes in `test_invariants.mjs`.
The daily-loss bucket is `EQUITY` (`dllBucketForRoot`), shared with every other index seat.

## 6. Conflicts (reported, not decided)

See TRADE_PREVENTION_REGISTER (RETAIL_EVE entry): with the MES leg open 09:30:00-15:55:00 every other MES seat is refused (max 1 per root, all `allowSameDirectionStack:false`); with `RETAIL_EVE_MNQ_ORDERS=true` every MNQ seat is refused for the day. A combined B0 replay with / without the seat is owed before switch-on (hr-073).

## 7. Next-step tree (co-022)

- Confirm: forward eve days (about 12 a year) fill the row-597 rolling matrix cells RETAIL/ES and RETAIL/NQ DAY_BEFORE; a read at the six-week cap, or earlier on the user's word. N is tiny (about 12 trades a year): no win-rate claim below N=20 (hr-008).
- Fail: the matrix flags the seat cell fading, or the Sim1 trial read is negative: switch off (`RETAIL_EVE_ORDERS_ENABLED=false`), keep the paper rows, write the autopsy in the register.
- Continue: while N < 20 the seat is only a rehearsal of the plumbing (reader on 2027-01-14, twins, a first real eve fill).
