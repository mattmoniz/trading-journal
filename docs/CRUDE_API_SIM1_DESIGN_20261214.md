# Crude after the Tuesday 16:30 inventory report on Sim1: design (register row 542)

Written 2026-12-14 13:34 ET.
- The user, 2026-12-14 (after row 542's held-back look): "Yeah, let's have a sim seat for this bad boy, and then we'll have to sort of retrofit the changes if it's on a delayed feed until we get this on a prop live account".
- Sim1 (DTC-Live-Simulator) only, never the prop account.

## 1. The rule (frozen in row 542; nothing re-tuned)
- **Event Tuesday:** a Tuesday whose week has Monday-Thursday all XNYS sessions (`crude_api_overnight.week_ok` / `event_days`; the calendar end is extended as `crude_api_forward.study_context` does).
- **Reaction:** r = P[17:00] - P[16:30] New York, on the front CL contract. P[T] = close of the bar that STARTED at T-1 minute.
- **Entry:** if r != 0, go WITH sign(r), 1 MCL, market order at 18:05:00 New York, after the 17:00-18:00 halt. r = 0 means no trade.
- **Exit:** clock flatten at Wednesday 10:25:00 New York, before the 10:30 government report.

## 2. Why it is wired
- Pick 2011-18: +0.032 ADR20.
- 2019-2025-05 (counted, look 1458): +0.054, p 0.023.
- Held-back months (looks 1460 / 1461): +0.060, n 69, not told apart at 26% power.
- Same sign in three day-disjoint periods; the Monday placebo is negative.
- About +$15-20 net a micro at today's range. The forward paper log (`crude_api_forward.py`) stays the research record.

## 3. The delayed feed, and the retrofit for a live prop feed
- Sierra's CL data here runs about 10 minutes behind (KNOWN_ISSUES). The decision uses only prices up to 17:00, when crude stops trading for an hour.
- The reader runs at **17:15:00 New York**. By then a 10-minute-late feed has every 16:xx bar.
- It requires the newest CL record of the day to be at or after 16:58:00, else STALE (fail closed).
- The timestamps are exchange time: on the delayed DTC instance's bars since 2026-10-21, the busiest Tuesday minute is still 16:30 (audit 2026-12-14, forward plan amendment A1).
- The 18:05 entry is a market order at the broker, and the stop rests at the broker, so neither depends on the feed.
- **Retrofit when the prop live feed arrives:** none needed for correctness.
  - Optional: move the reader to 17:01.
  - Lower the stale allowance only if the feed is shown to be real-time (measure the newest-record age first, cv-142 addendum).
  - Nothing in this design uses the DELAYED_FEED_OK override file the gold seat needs.

## 4. Parts (the gold auction seat's shape: a reader plus a service on `strategyOrderCore.js`)
1. **Reader `scripts/gold_crude/crude_api_live.py`**, stages `decide [--write] [--at ISO] [--dry]` and `selftest`.
   - Builds the day's CL 1-minute bars from the Sierra CL tick files with the SAME builder the forward log uses (`crude_index_roll_forward` / `crude_api_forward`), front contract by the same latched volume roll.
   - Prices by `gold_clock_times.price_at`; ADR20 by `gold_clock_times.adr20` (earlier sessions only, hr-022).
   - Writes ONE row per Tuesday to the new append-only table `crude_api_events` (hr-068).
   - Row kinds: FIRE (side, r, p_1630, p_1700, adr20, stop_pts, cl_contract, mcl_symbol), NO_EVENT (not an event Tuesday), ZERO_REACTION, NEAR_EXPIRY, STALE or ERROR. Any doubt is a non-FIRE row.
2. **Service `server/services/crudeApiOrders.js`.**
   - At 17:15-17:20 New York on Tuesdays it calls the reader.
   - At 18:05:00-18:05:30 it turns that day's FIRE row into one active_setups row `CRUDE_API_LONG` / `CRUDE_API_SHORT` (fired_at 18:05:00 New York, expires_at Wednesday 10:25:00 New York).
   - Every skip writes a SHADOW twin with a `SKIPPED_*` / `GUARD_*` reason (cv-125 / cv-127 / cv-131).
3. **Orders:** no new submission code (cv-078). Market entry through the order sweep, stop from the FILL by protection.js, clock exit through `sweepExits()`.
4. **Entry age cap: 300 s** (operational, not statistical). The hold is 16 hours, so a fill a few minutes late is the same trade; a fill hours late is not.
5. **Hard stop: 0.60 x ADR20 from the fill** (`CRUDE_API_STOP_MULT`).
   - Look 1462 (described, 2019-01..2026-12-08, 345 trades, `scripts/gold_crude/crude_api_stop.py`): the move against the trade reached 0.60 ADR20 on 14% of trades.
   - The average with that stop was +0.060 vs +0.055 with none, so the stop does not cut the edge. The 0.45-0.50 stops measured about the same; 0.60 is taken to touch less.
   - Today: ADR20 3.27 points = about $196 on 1 MCL. No fixed-dollar cap (cv-145: a cap benches the seat silently as ranges rise).
   - Recalibrated from the forward paper log at its read (hr-003).
6. **Placeholder far target** on the right side, as the gold seats do (with their OCO self-pause guard).

## 5. Instrument wiring: MCL is a new root
- `rootOfSetupType` answers 'MCL'.
- `config/instruments.js`: $100 a point, tick 0.01, fee from `contract_specs.json`. hr-005: never copy a constant unchecked; read the spec.
- `contractSymbol.js`: `MCL<letter><year>.<exchange>`, the month taken from the CL contract the reader priced. The exchange comes from `DTC_MCL_EXCHANGE`, default 'NYMEX'. Year digits follow `DTC_SYMBOL_YEAR_DIGITS` (cv-105 / cv-106).
  - UNCONFIRMED (hr-027): nobody has sent an MCL order through this profile. The FIRST fire confirms the symbol / exchange pair or corrects it.
  - A rejection must fail closed, raise a health alarm and leave no position.
- **Reconciliation / position-sample / warm-up symbol lists** must include the MCL symbol (the gold seat had to add MGC; check the same callers). Otherwise the overnight MCL position looks like an unknown broker position and halts the switch (hr-069).
- **Expiry guard (NEAR_EXPIRY):**
  - The reader skips if the Wednesday exit is within 5 CME business days of the chosen CL contract's last trade date. That date comes from the CL rule: 3 business days before the 25th calendar day of the month before the contract month, or 4 if the 25th is not a business day.
  - The builder must VERIFY that rule against the last-bar dates of past CL contracts in the tick / stitched data (outcome-blind) before relying on it.
  - MCL is believed to stop trading earlier than CL (unverified, hr-027). The 5-day margin covers that.
- **Busy family:** MCL. No other seat trades it; still check `isBusyAcrossFamilies`.

## 6. Overnight-specific checks
- **No restart while the MCL position is open (Tue 18:05 -> Wed 10:25).** The flat-restart rule already covers it (live order_placements), but the restart checklists and the 16:24 / 16:36 wake-up jobs must name it.
- **Daily loss limit:** the Sim1 session runs 18:00-16:59. A crude loss counts toward Wednesday's session and could reduce room for Wednesday's NQ seats. The P&L writer must attribute it to the crude row (broker P&L, cv-124 / hr-066).
- **The detector / health card:**
  - WARN on a Tuesday with no event row by 17:25;
  - WARN on a FIRE with no order by 18:10;
  - WARN on an open MCL position after 10:30 Wednesday.

## 7. Considered and not taken
- **Skip federal-holiday weeks (Columbus Day, Veterans Day).** The report moves on those weeks while the exchange is open, so those Tuesdays have no report. The tested rule counted them (a pull toward zero), so the seat keeps the tested rule. The paper log notes them.
- **Exit at 09:30 instead of 10:25** (+0.061 vs +0.054 on 2019-25, +0.057 vs +0.060 held back): no real difference, so the tested exit is kept.
- **Entry at 17:00:** impossible (halt).

## 8. Steps
1. Design critique (an independent read, hr-031).
2. Build (worker, Sonnet medium), AFTER tonight's 16:36 flat restart, so no half-built shared file is loaded.
3. Review-only pass.
4. Order-path harness run ALONE; reader selftest; unit test.
5. Load at Tuesday 12-15's flat restart, before 17:50; exactly one server process after.
6. The first fire (Tue 12-15 18:05) is checked live, at 17:20 (event row), 18:10 (order, fill, stop) and Wed 10:30 (flat, P&L).

## 9. Decided after the design critique (2026-12-14 13:41 ET; Sonnet read-only critique; Claude re-checked B1, B2, B4 and B5 in the code and they are real)
The root cause: the code treats "not MES and not MGC" as MNQ (`instruments.js` `SYMBOL_ROOT_PREFIXES = ['MES','MGC']`, `strategyOrderCore.js` `BUSY_ROOT_OF`, `dllGate.js` `dllBucketForRoot` / `ELSE $2`, `orderSweep.js` collar). A new root silently becomes MNQ. The build therefore does these, in this order:

1. **MCL as a real root, failing closed (B1).**
   - `INSTRUMENTS.MCL` = $100 a point, tick 0.01. `commissionPerRoundTrip` = 2 x `contract_specs.json` `prop_lucid.fee_per_side_usd` (0.50) = 1.00. The research's $3.00 cost adds 2 ticks of slippage on top; the commission field is commission only (hr-005).
   - Add `'MCL'` to `SYMBOL_ROOT_PREFIXES`; `rootOfSetupType` answers 'MCL' for `CRUDE_API_`.
   - `contractSymbolForSetupType` THROWS on a root it does not know, instead of defaulting to MNQ.
   - A unit test walks every consumer of `rootOfSymbol` / `rootOfSetupType` / `tickFor` / `instrumentForSymbol` / `symbolIsRootSql` / `sameRootAsSymbolSql` with an MCL input.
2. **Busy and gates by root (B2).**
   - MCL gets its own entry in `BUSY_ROOT_OF` / `BUSY_SETUP_SQL`, `symbolIsRootSql`, `sameRootAsSymbolSql` and `odteOrbOrders`' root count.
   - An open MCL position must not block an NQ / MES / MGC entry (`checkEntryGates`, isBusyAcrossFamilies), and the reverse.
   - Harness cases in both directions.
3. **Symbol lists across midnight (B3).**
   - Every reconciliation / position-sample / warm-up symbol list includes the symbols of open `order_placements`, plus the crude files for the session date AND the previous date, never today's file alone.
   - A broker position in a symbol not in the reconciled list raises a health alarm.
4. **Daily loss limit (B4).** Gold's precedent: MCL gets its own DLL bucket and limit (`DTC_DLL_LIMIT_MCL_USD`, falling back as MGC's does), its own slippage pool, $100 a point, and exclusion from EQUITY.
   - Decision: a crude loss does NOT cost Wednesday's NQ room on Sim1, same as gold.
   - A missing MCL broker_pnl must not block equity entries.
5. **Sweep (B5).**
   - `CRUDE_API_` goes in `MARKET_ENTRY_PREFIXES` and `COLLAR_EXEMPT_PREFIXES`.
   - The NQ-feed freshness gate becomes a ROOT allowlist (only MNQ / MES rows are judged on NQ bars).
   - Contract gate and `trade_date` argument as MGC.
   - A 300 s entry age cap (`CRUDE_API_ENTRY_MAX_AGE_SEC`), with the generic lookback not used.
   - `sweepExits` flattens a filled ACTIVE crude row at expires_at.
6. **Stop from the fill (B6):** an explicit crude branch in `protection.js` with `tickFor('MCL')`. Never the reader's level.
7. **What Sim1 measures on a delayed feed (B7).**
   - Each fill row also stores the CL tape price at 18:05:00 and 10:25:00 (from the bars, once available), and the row is tagged `DELAYED_FEED` while the override is in force.
   - The seat is judged on the tape and the paper log, not the Sim P&L, until the feed is real-time. This is the part to retrofit when the prop live feed arrives: drop the tag and judge on fills.
8. **Symbol check before the first order (B8).**
   - A read-only SecurityDefinition request (`priceMultiplier.getPriceMultiplier`) for the MCL symbol runs on the build's first evening (Mon 12-14 after the restart, if the builder's code is loaded) and at 17:15 every Tuesday.
   - A null answer gives a loud alarm and a `SKIPPED_SYMBOL` twin before 18:05.
   - Months regex = all twelve, `FGHJKMNQUVXZ`; year digits from the ACTIVE profile (`.env` is 2, `sim1.env` is 1: check which loads).
9. **trade_date (S1):** the crude row's `trade_date` = the session it trades in (Wednesday); the event row keeps the Tuesday. A harness case crosses midnight (expiry, busy check, broker P&L resolver, phone card).
10. **Wiring sites (S2):** gold's full list (setupExpiry incl. markToMarketPnl, resolveSetups, brokerPnlWriter / Resolver, orderEligibility, sim1SwitchGate, setupEligibility roster, earlyCloseFlatten, quick-check `NON_MNQ_SETUP_PREFIXES`, blindRegistry, test_invariants, harness).
    - The quick-check deny list gets `CRUDE_API_` added (surgical; another agent edits that file).
    - Inverting it to an allow list is a separate follow-up (OPEN_THREADS).
11. **Reader retries (S3):** at 17:15, 17:30 and 17:45; the first answer other than STALE / ERROR wins (ERROR made retryable by the 2026-12-14 review: a transient reader failure at 17:15 no longer ends the day). Health "no event row" check at 17:50.
12. **The exit without the server (S4).**
    - The GTC stop rests at the broker all night.
    - A 10:26 Wednesday check outside the server process (the error-watcher service, or a user crontab script reading the DB) alarms if an MCL position or ACTIVE crude row is still open.
    - A harness case asserts `placeExitOrder` is not blocked by a HALTED kill switch.
13. **Stop size (S5):** no dollar ceiling on Sim1, like the gap seat (cv-145).
    - The card shows the day's stop in dollars.
    - The 0.60 came from look 1462 over 2019-01..2026-12-08, including the held-back months (described, not counted); stated in the register.
    - The prop account's size is a separate decision with the user.
14. **Contract (S6).**
    - Business days from the NYMEX / CME calendar (`exchange_calendars` CMES), verified against past CL last-bar dates.
    - MCL's termination is checked against the same data if MCL files exist, else treated as CL's with the 5-day margin.
    - Each event records the CL month priced and the MCL month ordered. The first fills are compared with the front MCL's spread.
    - NEAR_EXPIRY is tested both latched and not latched.
15. **Gold's review list again (S7):** `SKIPPED_ACCOUNT` (`globexAccountMatches`: an 18:05 row routes to the Globex account), `SKIPPED_DISARMED`, `SKIPPED_STOP_MULT` with a non-pausing GEOMETRY alarm, and a health WARN on STALE / ERROR days.
16. **Nit N1:** the `loadPause` restore keys on the session date, not CURRENT_DATE.
17. **Health list (adds):**
    - the STALE / ERROR / NEAR_EXPIRY rate;
    - the SecurityDefinition check;
    - the stop WORKING at 18:15 and after midnight;
    - an unlisted MCL broker position;
    - disarmed at 18:05 shown;
    - fill vs tape;
    - the 10:26 flat check;
    - the DLL bucket after the crude close.

Schedule unchanged: build after tonight's 16:36 restart; review + full harness alone Tuesday morning; load at Tuesday's flat restart before 17:50.
- If the build or review is not clean by 16:30 Tuesday, the first fire moves to Tue 12-22 and the paper log covers 12-15.

## Size (decided 2026-12-14 14:17 ET; the user deferred to Claude: "Ill defer to your judgement")
- **1 MCL, on Sim1 and on the prop account.**
- Why not 2: the race put 2 micros at 58.7 / 33.2 against 56.5 / 34.0 for 1. That is about 2 points of pass odds, inside a 63-session race's noise. It doubles a stop-out (0.60 x ADR20, about $200 a micro at today's range) against a $2,000 trailing limit, and the held-back look was not told apart (n 69, 26% power).
- Revisit at 20 forward trades, from the paper log and Sim1 together: same sign as history and no fill / feed surprise -> 2 MCL.

## 2026-12-15 08:58 ET: PAPER by the user's word
The user: 'leave delayed feed setups on paper'. Code default off (env switch default 'false'); the reader and paper log keep running. Back on only with real-time exchange data (prop feed or Sierra exchange fee), then a live round-trip rehearsal (cv-115 addendum).
