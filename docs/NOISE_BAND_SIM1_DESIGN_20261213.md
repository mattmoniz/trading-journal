# Noise-band trend rule on Sim1: seat design (2026-12-13)

**Status:** design, nothing applied. Written for the lead's audit; the shared order-path wiring and any switch-on are the lead's. The seat ships **OFF** behind its own switch (`enabled: false`, `scanWhenDisabled: true`), so every decision leaves a SHADOW row: a dress rehearsal.
Companion files: the live reader `scripts/edge_plan/noise_band_live.py` (built, selftest 38/38, parity 18/18, section 3); the wiring inventory `scratch/noise_band_seat/WIRING_SITES.md` (see the note in section 11: it was written before the stop spec changed).
Rule and evidence: `docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md` (sections 2, 8, 9, 10, 11). The judged record is NOT Sim1: it is the nightly paper log (register row 501, `scripts/edge_plan/noise_band_forward.py`, read at 60 NQ trades or 2027-03-31).

## 0. The lead's decisions (2026-12-13 22:44 ET). Where a later section differs, this section wins

The user, late evening 2026-12-13: "Wire it in with the optimal stop." The 200-dollar constraint is lifted for this seat. Evidence: prereg `docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md` sections 11.5-11.7 (register row 505).

| Topic | Decision |
|---|---|
| **Stop (changed)** | ADR-scaled: distance in points = `stopAdrShare` 0.25 x the READER's `adr20` for that check (the rule's own cash-hours 20-session range), rounded to the 0.25 tick, measured from the entry FILL. Fixed on the row when the entry is written. No fixed-dollar stop, no range guard, no stat-book ADR read: `stopUsd`, `SKIPPED_RANGE_GUARD` and `SKIPPED_ADR_STALE` are removed. A non-OK reader status or a non-finite / non-positive `adr20` fails closed |
| **Daily cap** | `dailyStopOutCap` 2: no new entry after the 2nd price stop-out of the session (prereg 11.7: the frozen rule picked 2) |
| **Time-based exit** | none (tested, NOT SHOWN, prereg 11.7) |
| **Q1 overlap** | option A: the house helper `isBusyAcrossFamilies(direction, { root: 'NQ' })`; `NOISE_BAND_` joins the MNQ busy-row list; no priority rule. The combined-book replay (option E) is owed before the seat is judged, not before it is rehearsed |
| **Q2 rule-exit label** | new `resolution_method` `RULE_EXIT`, admitted wherever `TIMEOUT_EXIT` is a real exit; never `MARK_TO_MARKET` |
| **Q3 failed check while holding** | touch nothing (broker stop + 16:00 clock protect); event row with the status + alarm |
| **Q4 unfilled entry** | closed through the resolver's unfilled path at the next check; harness scenario |
| **Q5 extra daily loss cap** | none; the shared daily loss limit gate stays |
| **Q6 range reference** | every range figure the seat uses is the reader's cash-hours `adr20`. The stat book's full-session ADR20 is about 1.37x larger and is never mixed in (the units slip in prereg 11.2 came from exactly that) |
| **Q7 cushion** | NB is not in the cushion equity and never scales: 1 micro always. Its stop is above the mirror seats' 200-dollar cap by the user's choice; it is not part of the mirror's cap |
| **Q8 events writer** | the service; the reader stays DB-free. The event row stores the reader's `adr20` and the stop distance used |
| **Q9 / Q10** | fail closed as designed |
| **Q11 rehearsal** | accepted: one rehearsal session with the seat OFF, events compared with the paper log, before any switch-on |
| **Q12** | confirmed: no second reader call for a seat waiting for flat |
| **Switch-on** | Sim1 only, never the prop account; only after tests, the lead's audit, the review-only pass and the rehearsal; at a restart when the account is truly flat |

## 1. What was asked, and the spec as it now stands (points 1 and 4 are superseded by section 0)

- The user, 2026-12-13: wants the published whole-day trend rule as a real Sim1 order seat, and asked for a 200-dollar stop ("Does $200 work?"). Register row 505 (prereg section 11 + addendum) tested the stop; its figures are the lead's to cite (hr-019: none are typed here).
- **Spec change from the coordinator (this replaces my first assumption of a 0.50 x ADR20 safety stop outside the mirror).** The seven points, each with where this document covers it:

| # | Point | Covered in |
|---|---|---|
| 1 | SUPERSEDED (section 0): was a fixed 200-dollar stop; now 0.25 x the reader's cash-hours `adr20` from the entry FILL | 0, 2, 5 |
| 2 | After a stop-out the rule is flat and may enter again at a later check, either side | 4, 5 |
| 3 | Daily cap: no entries after the 2nd PRICE stop-out of a session; count rebuilt from stored rows | 5, 6 |
| 4 | SUPERSEDED (section 0): no range guard (an ADR-scaled stop needs none, cv-145) | 0 |
| 5 | The rule's own exits as published: close or reverse at a check, flat at 16:00 ET | 2, 4 |
| 6 | Inside the mirror: how the existing seats behave on a shared account, the conflict cases, options for the lead, cushion sizing | 8, 9 |
| 7 | Ships OFF behind its own switch; no switch flipped, no restart, no orders, no commit | 10, 12 |

## 2. The seat in one page

| Item | Value |
|---|---|
| Setup types | `NOISE_BAND_LONG` / `NOISE_BAND_SHORT` (prefix `NOISE_BAND_`; no collision found, WIRING_SITES.md A1) |
| Instrument | 1 MNQ, Sim1 only (`DTC_AUTO_REARM_SAFE`), no MES seat. $2 a point, $2 round trip (hr-005; from `instruments.js`, never a literal) |
| Rule | row 500 unchanged: checks on the half hour 10:00..15:30 ET; flat -> long above the upper band, short below the lower; a long reverses below the lower band, else closes below max(upper band, session VWAP); short mirrored; flat at 16:00:00 |
| Price at check T | close of the 1-minute bar that STARTS at T-1 minute (cv-118); the order goes out a few seconds after T (a market entry, orders fill at about the open of the bar starting at T) |
| Stop | section 0: `stopAdrShare` 0.25 x the reader's `adr20`, on the 0.25 tick, from the actual ENTRY FILL (`protection.js` measures `|entry_zone_low - stop_level|` from the fill; the row carries px_ref and px_ref -/+ that distance). Where sections 5-7 below say "100 points", read "the row's stop distance" |
| Exit | the rule's checks (an exit or a reversal marks the row RESOLVED so `sweepExits()` flattens), the broker stop, and the 16:00:00 clock; never a price walk on NQ bars (the app's NQ bars may sit on NQZ26 while orders go to MNQH27) |
| Size | 1 always (`resolveEntryQuantity` returns `default_1` for any type outside `isPropPortfolioSetup`, section 9) |
| Account | Sim1, INSIDE the prop mirror's account (the user's choice after row 505). Not in cushion sizing (section 9) |

## 3. Data path: the reader

`scripts/edge_plan/noise_band_live.py` (built; no DB access; never prints an exit price or a profit).

- **Grid:** the earlier days = the last 25 sessions of the nightly stitched store (`noise_band_forward.load_window`, thin-front sessions dropped, `scratch/quant/roll/stitched_1m_NQ.parquet`); the LAST day = today's regular-hours 1-minute bars read from the Sierra `.scid` through `oob_orb_live.find_active_scid()` + `read_rth_1m_window()` (the audited path `expiry_week_live.py` uses). Only bars that START before the check minute go on the grid (nothing at or after T can move the answer; selftest proves features() at check k ignores every live bar from minute T on).
- **The rule is never re-implemented (hr-022):** `noise_band_momentum.features()`, `walk()` and `adr20()` are called unchanged. Two details, both proved in the selftest: (a) `features()` computes a band only for sessions with `nbars >= 380`, so the partial live day's `nbars` is set to the full count (its band uses the 14 PRIOR days, the open and yesterday's close only); (b) `walk()` forward-fills later checks, so only the state at check k is read: the position after k = the side of the trade whose entry check is <= k and whose exit check is later than k or is the close (the state machine is causal, so truncating is exact).
- **Seat state (new, needed because of the stop):** a price stop-out leaves the seat flat while the published rule may still hold. `decide --state flat|long|short` steps the SAME `walk()` from the seat's own position by feeding it a forced-state session (a prefix of inert checks that puts the machine in that state, then the day's real inputs); selftest proves it equals the full walk at 624 random-day steps and equals the rule text on a hand oracle (27 cases). The reader returns both `target_position` (published rule) and `seat_target` / `seat_transition` (the seat's own step).
- **Output:** ONE JSON line: date, at, root, contract (the .scid code) and file, prior (stitched) contract, `gap_term`, `target_position`, `transition` (enter / exit / reverse / null), price used, upper, lower, VWAP, 09:30 open, `adr20`, bars read, tick age (s), `status`, `why`, `prior_position`, `seat_state`, `seat_target`, `seat_transition`. Any status other than OK means both targets null.
- **Statuses (fail closed):** `BAD_AT`, `NOT_TRADING_DAY`, `SHORT_SESSION` (NYSE calendar; the rule is for full sessions), `CALENDAR_UNAVAILABLE`, `NO_SCID`, `BANDS_STALE` (the stitched store's last session is not the trading day before the date), `OPEN_MISSING` (no 09:30 bar), `TOO_EARLY` (before check minute + 3 s), `STALE` (no tick within 120 s, or the bar that starts at T-1 is missing; live only), `NO_BAND` (fewer than 14 full prior sessions), `BAD_STATE`.
- **Contract names (judgement call, stated plainly):** the stitched store and the .scid file both say `NQZ26`, but the app's bars may be on NQZ26 while orders go to MNQH27. Names are normalised (micro prefix `MNQ`->`NQ`, `.scid`/`.CME`/`-CME` suffix, 1-digit year resolved to the year nearest the trading date, cv-133). The gap term (max / min of the open and yesterday's close) is used ONLY when yesterday's normalised contract equals today's; unequal, unknown or unrecognisable names mean NO gap term (the rule says none across a roll; unknown is the safe side). Proven in the selftest on a day with a 40-point gap. Not proven on a real roll: the Z26 -> H27 roll week is untested (section 12, Q9).
- **`adr20` in the output is the RTH ADR20 of `noise_band_momentum.adr20` (09:30-15:59 range), NOT the stat book's full-session ADR20.** Seen on real data: 12-10 reads about 624 (RTH) against the stat book's 889.6 (full session, `adr20_next.json`, based on 12-11). SUPERSEDED (section 0): the seat's stop uses THIS number (the reader's `adr20`), which is the same function the backtest multiplied its stop share by; the stat book's number is not used anywhere in the seat. The reader carries an `adr20_basis` field.
- **Parity (run, reported in the hand-off):** replay transitions equal `noise_band_momentum.trades()` from the stitched store alone for 2026-11-16..12-11 (section 7). Both are NQZ26, so no contract difference arose.
- **Cost:** a replay of one completed day (all 12 checks) took about 4 s wall clock (the ticks are streamed in 500k-record chunks, hr-028); peak memory was not measured. Twelve live runs a day instead of the expiry seat's one: measure under `guard.sh` (cv-136: a free-memory floor of about 1500, never two at once) before switch-on.

## 4. When the service calls it

A new service `server/services/noiseBandOrders.js` (name proposed) on `createStrategyService()` (`strategyOrderCore.js`), modelled on `expiryWeekOrders.js` / `volControlCloseOrders.js`.

- **Schedule:** at each check T in {10:00, 10:30, ..., 15:30} the poll starts the reader at T + 2 s (it waits to T + 3 s itself, at most 60 s), once per (root, ET date, check). `readerTimeoutMs` 90 s with the inner `timeout` kill, `guard.sh` wrapper, exactly as `readerArgs()` in `expiryWeekOrders.js`. Weekdays only, sim profile only, never on a short session; with `scanWhenDisabled` the reader runs even when the seat is off.
- **Seat state before the call (from stored rows, never memory):** `long` / `short` = the side of the NB row whose ENTRY order has a fill and whose position is open (`order_placements.purpose='ENTRY' AND filled_quantity > 0 AND position_open`), else `flat`. An ACTIVE NB row with no fill yet is neither (Q4).
- **One audit row per check:** `noise_band_events` (DDL sketch in section 6), UNIQUE (root, trade_date, check_min); every check writes one, including "hold" and every fail-closed status (hr-001, cv-125: the audit trail never has a hole). The service writes it (the reader stays DB-free; Q8).
- **Each event then does one of:** nothing (hold); an entry (ladder, section 5); an exit (marks the row RESOLVED); a reversal (exit, then the entry leg once the account is flat).
- **Clock exit:** every NB row carries `expires_at` = 16:00:00 of its trade date; the watcher marks a FILLED open row RESOLVED / TIME_EXPIRED at `expires_at` and `sweepExits()` flattens (cv-078), exactly like the expiry Friday short.

## 5. The order path: zero new order-submission code (cv-078)

- **An entry is one ordinary `active_setups` row** (ACTIVE / ACTIVE, `fired_at` = HH:MM:00 of the check so `idx_as_unique_touch_instant` never collides, `expires_at` = 16:00:00, `entry_zone_low` = `entry_zone_high` = px_ref = the T-1 close, `stop_level` = px_ref -/+ 100 points, `bet_class` via `getBetClass`). `orderSweep.js` sends the MARKET entry (`NOISE_BAND_` in `MARKET_ENTRY_PREFIXES`); `protection.js` places the resting STOP at fill -/+ 100 points (a `resolveStopPrice` branch for the new prefix: distance from the FILL, on the MNQ 0.25 tick). The target is a far PLACEHOLDER on the correct side exactly as `expiryWeekOrders.js` does (`resolveDirection()` needs `t1_level`; nothing reads it; the service self-pauses if `SIERRA_USE_OCO_BRACKET` is on).
- **The stop is computed from the actual fill, never from the signal price.** Today the app's NQ bars can sit on NQZ26 while orders go to MNQH27 (about 280 points apart): a stop priced off px_ref would rest in the wrong place; `resolveStopPrice` keeps only the DISTANCE (100 points) and re-measures it from the fill.
- **A rule exit or reversal marks the row RESOLVED** (service UPDATE with the `status = 'ACTIVE'` guard, `resolved_at` set, then `requestImmediateSweep`); `sweepExits()` flattens. `resolution_method` for a RULE exit is a labelling question (Q2): `TIMEOUT_EXIT` is what the expiry clock exit uses; it must not be `MARK_TO_MARKET` (`checkGenericResolution` would pause the seat). Broker P&L is written in the closing transaction by `recordBrokerPnlForSetup` (entry and exit FILLS at the fill's own symbol, $2 a point; branch for the new prefix next to `isExpiryTradeType`), never a bar price (cv-069, cv-124).
- **A reversal enters the other side only after the account is flat (cv-115 invariant: one working stop).** Sequence: (1) mark the old row RESOLVED + immediate sweep; (2) wait, 2 s polls, until the old row's ENTRY has `position_open = FALSE`; (3) re-check freshness from the check time (the age limit below); (4) run the ladder for the new side and INSERT. Never insert the new row while the old position is open: the strict `checkDoubleEntry` alarm (more than one ACTIVE NB row) would pause the seat, and `checkEntryGates` would hold the new row and retry it every sweep (not convert it), so it could fill late at a stale price (hr-013). The wait is persisted on the event row (`AWAIT_FLAT`) so a restart cannot lose it. If the account is not flat inside the age limit the entry leg is a `SKIPPED_NOT_FLAT` twin and the next check decides again from the rule.
- **Clock exit at 16:00:00:** the same watcher as the expiry Friday short (RESOLVED / TIME_EXPIRED at `expires_at`, then `sweepExits`), and `sweepExits` has its own `expires_at` clause so the flatten does not depend on this poll.
- **Stop-outs are not seat-managed:** a broker stop fill closes the position and (`reconciliation.js`) writes the row RESOLVED / STOP_HIT with the broker P&L. The seat is then flat; at the next check the rule's flat logic applies (point 2).

### The decideEntry ladder (entry leg of an entry or a reversal), in order

Same shape as `expiryWeekOrders.decideEntry`: each refusal writes a GUARD_ SHADOW twin through `guardShadowSql()` (cv-125 / cv-127), never "no row". `NONE` = nothing to trade (the state is recorded on the event only).

| # | Refusal | State (twin `suppression_reason` = `GUARD_<state>`) | Note |
|---|---|---|---|
| 0 | reader status not OK | event state only (`STALE`, `NO_SCID`, ...) plus alarm | no row; a held position is NOT touched (Q3) |
| 0b | geometry (stop on the wrong side, non-positive prices) | `SKIPPED_GEOMETRY` (NONE) | |
| 1 | seat disabled or service self-paused | `SKIPPED_DISABLED` | the rehearsal state while shipped OFF |
| 2 | not a sim profile | `SKIPPED_NOT_SIM` | |
| 3 | late: event older than `maxAgeSec` (60 s) at insert | `SKIPPED_LATE` | |
| 4 | early close / short session | `SKIPPED_EARLY_CLOSE` | |
| 5 | kill switch disarmed | `SKIPPED_DISARMED` | |
| 6 | REMOVED (section 0). A bad reader `adr20` is rung 0 (fail closed) | | |
| 7 | REMOVED (section 0) | | |
| 8 | daily cap: 2 or more price stop-outs already today | `SKIPPED_DAILY_CAP` | counted from rows (section 6); applies to every entry leg incl. a reversal's |
| 9 | account not flat (reversal leg only) | `SKIPPED_NOT_FLAT` | |
| 10 | busy against another position (section 9: the rule is the lead's decision) | `SKIPPED_BUSY` | |
| 11 | roster log-only | `SIM1_TRADE_ROSTER.reason` | `isSim1RosterLogOnly` |
| 12 | INSERT | | |

Order rationale (hr-064: a later block silently wins): the stale/guard reasons that explain WHY the day is benched (6, 7, 8) sit before the position-dependent ones (9, 10), so the audit shows the primary reason; the cap sits after the range guard because a benched day (guard) is not a stop-out day. Rule exits are NOT in the ladder: they only mark the held row resolved and work (like the 16:00 flatten) whenever the sweep can place the order.

## 6. State rebuilt from stored rows (it must survive a restart)

- **Stop-out count (point 3):** price stop-outs today = `SELECT COUNT(DISTINCT a.id) FROM active_setups a JOIN order_placements o ON o.setup_id = a.id AND o.purpose = 'STOP' AND o.status = 'FILLED' WHERE a.setup_type LIKE 'NOISE\_BAND\_%' AND a.trade_date = CURRENT_DATE AND a.origin_status = 'ACTIVE'`. The broker's own FILLED STOP row is the truth (a stop that fills as the rule also closes still counts, the conservative side); the rule's own closes, reversals and the clock exit never count. No in-memory counter.
- **Seat state:** section 4. **The wait for flat:** the event row's `AWAIT_FLAT`. **Entry freshness:** `age_sec` from `fired_at`.
- **Event table** (DDL sketch; the lead writes the real `sql/noise_band_events_*.sql`): `noise_band_events(id, root, trade_date, check_min SMALLINT, at_time, state, status_why, contract, prior_contract, gap_term, price, upper, lower, vwap, open_px, adr20_rth, bars, tick_age_s, prior_position, target_position, transition, seat_state, seat_target, seat_transition, fired_at, expires_at, setup_id, link_status, linked_at, detected_at)` with `UNIQUE (root, trade_date, check_min)` and VARCHAR widths checked against the strings written (cv-071: `expiry_week_events.state` and `link_status` are VARCHAR(24); the longest state in the ladder is 19 characters; `active_setups.suppression_reason` is TEXT, `resolution` and `resolution_method` are VARCHAR(20)). Every check writes exactly one row.
- **Nothing is hand-typed (hr-019):** the stop dollars, the 0.075 guard, the cap N and the age limits are one config object; the cap N = 2 and the 0.075 come from row 505 and its addendum (the lead cites the figures).

## 7. Tests to write

- **Reader (done, `noise_band_live.py selftest`, 38 checks):** truncation rule, nbars detail, band by hand, causality, decide == full walk at every check == `trades()` on an up day and a reversal day, seat step == full walk and == the rule text, every fail-closed status (target null), contract names, gap term on/off.
- **Reader parity (done, `parity`):** for each session 2026-11-16..12-11 the reader's transitions equal `noise_band_momentum.trades()` from the stitched store alone: 18 of 18 compared, 0 mismatches (the one skipped session, 11-27, is a half day the stitched truth also drops). 11 of the 18 sessions had at least one transition (32 transitions in all, the 16:00 closes included), so it is not a flat-days match. Add a roll-week replay once the first roll is in the .scid files (Q9).
- **Unit (`scripts/test_noise_band_orders.mjs`, new, modelled on `test_expiry_week_orders.mjs`):** config shape (shipped OFF, `scanWhenDisabled`), ladder order and each refusal state with its twin, stop geometry from the fill (long below, short above, 0.25 tick, 100 points), the stop-out count query (survives a fresh process: seed rows, new module state), the range guard at ADR20 1,333 / 1,334 / 889.6, the staleness refusal, reversal sequencing (no insert before flat), `TYPE_LIKE` pattern, label lengths (VARCHAR 100), `idx_as_unique_touch_instant` (12 distinct `fired_at`).
- **Order-path harness (cv-115, `scripts/test_order_path_harness.mjs`, scratch schema `harness`, fake DTC; every scenario ends with the one-working-stop invariant):** (1) entry then stop from the fill then clock flatten at 16:00:00; (2) entry then rule exit at a check (row RESOLVED, flatten, stop cancelled); (3) reversal long->short (old row resolved, flat, new row, one working stop at every instant); (4) stop-out then re-entry at a later check, either side; (5) second stop-out then `SKIPPED_DAILY_CAP` twin, and the count survives a restart; (6) range guard day writes the twin; (7) busy against an opposite STRONG_OPEN / OOB_ORB position and a same-side one (section 9) plus MES position not blocking; (8) disarmed, stale ADR, late; (9) reversal where the account does not go flat; (10) OFF: every transition leaves a `SKIPPED_DISABLED` twin and no order. The expiry harness block (`test_order_path_harness.mjs` ~4021-4180) is the template.
- **Invariants / roster / wiring:** a new `test_invariants.mjs` check next to [26] pinning the five places (WIRING_SITES.md section H), `test_sim1_trade_roster.mjs` roster + trial lists, `test_contract_symbol`. Existing suites stay green: `test_order_path_harness`, `test_expiry_week_orders`, `test_sim1_trade_roster`, `test_gold_month_orders`, `test_oob_orb_orders`, `test_replay_golden` (no `acd.js` change).

## 8. How the existing seats behave when another seat already holds a position (from the code)

All four seats that matter (STRONG_OPEN, OOB_ORB, VOL_CONTROL_CLOSE, and the expiry / gold seats) call the same helper, `isBusyAcrossFamilies(direction, { root })` (`server/services/strategyOrderCore.js:55-70`; callers: `openHalfHourOrders.js:162` (default root NQ), `oobOrbOrders.js:213`, `volControlCloseOrders.js:223`, `expiryWeekOrders.js` `busyFn`). What it does, root by root (MNQ, MES, MGC never block each other):
1. **Rows:** any ACTIVE / ACTIVE row of the MNQ busy list whose side is not the wanted side (an opposite or unclassifiable row). The MNQ list is `VACUUM_EXP_`, `AMT_TELL_`, `ODTE_ORB_`, `OOB_ORB_` (not MES). **`STRONG_OPEN_`, `VOL_CONTROL_CLOSE_`, `BREAK_RUN_`, `GRIND_UP_`, `EXPIRY_` and any `NOISE_BAND_` row are NOT in it** (they are seen only through the broker position, after the fill; WIRING_SITES.md I1 / K4).
2. **Broker position:** any `order_placements` row with `position_open = TRUE` on the root that is not an ENTRY, or an ENTRY on the opposite side. A SAME-side open entry does not block.
3. **Result:** busy -> the arriving seat writes `SKIPPED_BUSY`, which becomes a GUARD_SKIPPED_BUSY SHADOW twin (`guardShadowSql`), no order. The first holder is never touched (nothing flattens it, nothing re-queues). Not busy -> the arriving seat inserts its row and the sweep places it.
4. **A second gate at order time:** `orderSweep.js:568` calls `checkEntryGates()` (`reconciliation.js:1276-1293`): an OPPOSITE-direction open ENTRY on the same root blocks the entry, which is logged and retried every sweep, NOT converted to SHADOW; capacity is `MAX_CONCURRENT_POSITIONS = 10`. Same-direction stacking is allowed.
5. **So today the rule is:** whoever holds a position first keeps it; an opposite-side arrival yields (its own SHADOW twin); a same-side arrival stacks, with its own 1-lot stop, up to 10 positions. Nothing in the code gives any seat priority.

## 9. Conflict cases for this seat, options (the lead decides) and cushion sizing

NB holds a position on roughly half of the sessions, for hours (prereg section 4: 60% of sessions trade, median hold 60 minutes, but a reversal chain can fill the day). The three mirror trades sit inside its window:

| Mirror trade | Window | NB arrives second (who yields under rule 5 above) | NB arrives first |
|---|---|---|---|
| STRONG_OPEN MNQ (stop <= 200) | one entry at 09:59, holds to 11:59 or its exit | NB's 10:00 / 10:30 / 11:00 / 11:30 entry or reversal on the OPPOSITE side is `SKIPPED_BUSY` (NB flat while the rule is on the other side); SAME side: both hold, 2 MNQ one way | cannot happen: STRONG_OPEN fires at 09:59, before NB's first check; so STRONG_OPEN is never the one skipped by NB |
| OOB_ORB MNQ (stop <= 200, runner to 3R) | entries 10:00-11:29 (first completed bar closing outside the opening range), held to 15:55 or its stop / target | OOB holds, NB wants the opposite side: `SKIPPED_BUSY`; NB's reversal exits its row but the entry leg is refused while OOB's position keeps the account non-flat (also `SKIPPED_NOT_FLAT`), so NB ends flat while the published rule is on the other side; same side: stacks | NB holds, OOB fires opposite: OOB is `SKIPPED_BUSY` (the mirror loses a trade it would otherwise have taken); same side: stacks (2 MNQ, plus cushion sizing on OOB can make it 3) |
| VOL_CONTROL_CLOSE MNQ (stop <= 200) | reader 15:49, entry about 15:50, exit 16:00 | NB's last check is 15:30, so NB is never the second arrival | NB holds to 16:00:00 at the latest; an opposite VCC is `SKIPPED_BUSY`; same side stacks until the 16:00 flatten (both flatten at 16:00) |

Other couplings: the shared $1,000 daily loss limit (`dllGate`, register C) counts every NB leg and blocks all new entries after it (`GUARD_DLL`); an open NB row force-SHADOWs opposite-direction NQ candidates of the main model (`acdRiskGates.isOppositeDirectionOpen`, WIRING_SITES.md K9); the prop account's -2,000 end-of-day trailing limit sees the SUM of whatever is open: with NB, OOB and STRONG_OPEN all long the open stop risk is three 200-dollar stops (600), more with cushion sizing on the OOB side. NB's own bound is two price stop-outs a day (400 dollars plus slippage) but NOT a bound on its rule-exit losses (each is under the 100-point stop distance in principle, since the stop would have been hit otherwise, but up to about 11 can occur in a session): Q5.

**Options for the lead (no priority rule is chosen here):**
- **A. Today's behaviour for every seat (first holder keeps, opposite yields, same side stacks).** NB uses `isBusyAcrossFamilies(dir, { root: 'NQ' })` and nothing else changes. Cheapest and the same as the other seats; the account can hold 2-3 MNQ one way; NB removes mirror trades on its opposite-side days.
- **B. No stacking for NB.** NB's own extra rung: busy while ANY MNQ row or position is open (`isBusyAcrossFamilies(null, ...)`, whose `direction == null` branch returns true on any open row or position). NB then never adds to a mirror position; but the mirror seats still stack onto NB on the same side and still yield to NB on the opposite side, so the asymmetry stays.
- **C. Mirror first.** B plus: NB never arrives while STRONG_OPEN or OOB_ORB could still enter (no NB entries until 11:30 when OOB's window closes), which changes the rule's own entries and so needs its own test; not recommended without evidence.
- **D. NB first.** The mirror seats become busy whenever NB holds either side (a change to shared busy code and three seats): NB takes the account on its days.
- **E. Judge on the combined book first.** The register rule (hr-073): replay the three mirror trades with and without NB on the B0 Sim1-parity replay (`scripts/fire_sim/unified_account.py`) and read the overlap before choosing among A-D. A replay needs NB's historical trades per day: the paper-log scripts and `noise_band_momentum.trades()` give those only up to the explore window and the held-back months already read once; no new look is implied by this document.

**Prop cushion sizing (`server/services/sierraChart/propCushionSizing.js`) and this seat:**
- `resolveEntryQuantity(setupType)` returns the default (1, reason `default_1`) for anything outside `isPropPortfolioSetup()` (`propCushionSizing.js:29-35`: OOB_ORB, STRONG_OPEN / opening half hour, VOL_CONTROL_CLOSE MNQ). `NOISE_BAND_*` is in none of them, so **it is 1 micro always without any code change**, which matches the default for this seat.
- The cushion's equity (`getPropCushionState`, :150-167) sums realized P&L of only those three families, so **NB's wins and losses do NOT move the 1 -> 2 micro scale-up (+1,200 / -900) of the other seats**, and NB never scales. Counting NB in that equity would need NB added to that `LIKE` list (and NOT to `isPropPortfolioSetup`, or NB itself would scale to 2). Whether it should count is Q7.
- The reverse coupling: when the cushion has scaled OOB_ORB or STRONG_OPEN to 2 micros, a same-side NB stacks a 3rd; opposite-side NB is skipped as busy.

## 10. Rollout

1. Build (the lead's wiring): service, events table, the five wiring places (WIRING_SITES.md), config `enabled: false`, `scanWhenDisabled: true`. No other switch touched.
2. Unit, harness, invariant and reader parity green; selftest of the reader (done) stays green.
3. The lead's audit; a review-only pass (hr-031 phase 3); the TRADE_PREVENTION_REGISTER row and the interaction paragraph (hr-073; register "Known interactions" gets the section 9 table).
4. Restart only when truly flat, with the user's OK (cv-102: a restart disarms the Sierra switch; re-arm only on the user's go).
5. **Dress rehearsal while OFF** (one or more sessions): each check writes an event; each published-rule transition becomes a `SKIPPED_DISABLED` twin. Rehearsal limits, stated: with the seat off there is no fill, hence no stop-out, no seat-state path and no daily cap in the twins (they follow the published rule from `target_position`, the paper-log's own trades); the stop / cap / re-entry path is exercised only by the harness and, after switch-on, live. Review the events table against the paper log (`noise_band_forward.py log`) after each session: same transitions.
6. Switch-on is the user's call. Then confirm: the first live order's symbol (MNQH27 once the roll is in), its fill, the stop at fill -/+ 100 points, the one-working-stop invariant, the flatten at 16:00:00.

## 11. hr-002, hr-073, and the wiring inventory

- **hr-002 (RTH and Globex):** regular hours only, by construction: the rule is defined from the 09:30 open, checks run 10:00-15:30, and the reader reads only the 09:30-15:59 bars. No Globex analogue exists or is tested (hr-039: RTH-validated momentum signals can REVERSE overnight); recorded as "does not apply overnight", not an untested gap.
- **hr-073:** the seat belongs to the trade-prevention family through its busy rung, the daily cap, the range guard and `SKIPPED_NOT_FLAT`. New register rows: `SKIPPED_RANGE_GUARD`, `SKIPPED_DAILY_CAP`, `SKIPPED_NOT_FLAT`, `SKIPPED_ADR_STALE`, the reader statuses (`STALE`, `NO_SCID`, `BANDS_STALE`, `OPEN_MISSING`, `NO_BAND`, `SHORT_SESSION`), and the section 9 interaction. Shared gates unchanged: kill switch, sim profile, early close, roster log-only, DLL, event blackout (applies at order time to a market entry). The 09:30-09:34 dead zone (cv-057) does not apply (first entry 10:00); the 16:00-18:00 zone does not apply (the 16:00 exit is a flatten, not an entry).
- **WIRING_SITES.md** (`scratch/noise_band_seat/`, 216 lines, written by a forked helper and audited only in part by me): the five-place inventory (cv-076) with sites the expiry seats missed (section I) and the multi-decision clash map (section K). **It was written before the stop spec changed:** where it says a 0.50 x ADR20 stop from `server/config/noiseBandTrades.json` (H2), read instead a fixed 100-point / 200-dollar stop (`stopUsd`), and add the three new refusals (range guard, daily cap, stat-ADR staleness) to the harness list; the per-site wiring lines are otherwise unaffected. Its open questions M1-M8 are folded into section 12.

## 12. Open questions and judgement calls (marked for the lead)

- **Q1 (point 6, the lead's decision): overlap policy with STRONG_OPEN / OOB_ORB / VOL_CONTROL_CLOSE:** options A-E in section 9. Nothing is built that assumes one.
- **Q2: `resolution_method` for a RULE exit** (not a timeout): reuse `TIMEOUT_EXIT` (no invariant change, but misleading) or a new label of at most 20 characters added to invariant [26]'s accepted pairs and the broker-P&L writer's COALESCE expectations. Never `MARK_TO_MARKET`.
- **Q3: a failed check while the seat holds a position** (`STALE`, `NO_SCID`, `BANDS_STALE`, ...): as designed nothing is touched: the 100-point broker stop and the 16:00 clock still protect, and the next good check decides. Alternative: flatten on a failed check. The rule's own exit is missed in the meantime.
- **Q4: an ACTIVE NB row whose market entry never fills** (gate refusal, retried every sweep): `expires_at` is 16:00, so an unfilled row would hold the seat busy all day unless cleaned. Proposed: at the next check mark it RESOLVED / NOT_FILLED through the resolver's unfilled path; the lead to confirm which path (`resolveSetups.js` PRIMARY_UNFILLED) accepts it.
- **Q5: no daily REALIZED-LOSS cap** in the spec (only the stop-out count). Rule exits can lose up to about the stop distance each, up to about 11 times a session. Add a cap (and a derived, not hand-typed, threshold, hr-003)?
- **Q6: the 0.075 guard (ADR20 above about 1,333), the 200 dollars and N = 2 are dated row-505 values.** hr-003 wants a scheduled recalibration (the paper log's one read, 60 NQ trades or 2027-03-31, is the natural point). Also: the guard compares against the stat book's FULL-SESSION ADR20, while the reader's `adr20` is the RTH one (they differ by about 40% on real data); confirm the guard is meant on the stat book's number as specified.
- **Q7: should NB's P&L count in the mirror's cushion equity** (default: no; section 9)?
- **Q8: who writes the events row:** the service (my design: reader stays DB-free, one writer) or a `--write` flag in the reader as `expiry_week_live.py` has.
- **Q9: roll week and thin contracts.** The Z26 -> H27 roll is imminent; `NQH27.scid` was last written 12-03 and the Sierra charts record only NQZ26 until the user moves them (the expiry design's known blocker). On Z26 after its volume leaves, a missing T-1 minute bar makes the reader `STALE` (fail closed), and a stitched-store contract flip makes the gap term drop (correct by the rule). Not tested on a real roll. Orders go to MNQH27 per `contractSymbol.js`; the rule is read on the .scid contract, the stop is measured from the fill, so the 280-point difference does not enter the order, but the BANDS come from the Z26 series.
- **Q10: BANDS_STALE across a thin-front session or half day:** the previous session is dropped by `load_window`, so the day after one reads `BANDS_STALE` (fail closed; the day after Thanksgiving is itself a half day, skipped as `SHORT_SESSION`). The calendar is NYSE (as `scripts/msm/store.py`), not CME: a day NYSE is closed but CME trades is `NOT_TRADING_DAY`.
- **Q11: rehearsal fidelity** (section 10 step 5): twins follow the published rule, not the seat's stop path; acceptable?
- **Q12: reader `--state` for an `AWAIT_FLAT` seat** (exit just issued, flat not yet confirmed): the reversal path above does not call the reader again (the event already holds `seat_target`); confirm.
- **Judgement calls I made:** (a) the reader serves both the published rule and the seat's own state, via `walk()` unchanged on a forced-state session rather than a copy of the transition table; (b) status names beyond the five you listed (`BAD_AT`, `SHORT_SESSION`, `NOT_TRADING_DAY`, `CALENDAR_UNAVAILABLE`, `TOO_EARLY`, `NO_BAND`, `BAD_STATE`); (c) a `parity` stage in the reader; (d) `adr20_basis` field; (e) the stop-out count from the broker's FILLED STOP row, not from `resolution = 'STOP_HIT'`.

## 13. Build audit and review-only pass (2026-12-13 23:19 ET)

**Build** (Sonnet, medium effort): `server/services/noiseBandOrders.js`, `sql/noise_band_events_20261213.sql` (applied: new empty table), `scripts/test_noise_band_orders.mjs`, the shared wiring listed in `ARCHITECTURE.md` (Noise-band row), 11 NOISE_BAND scenarios in the order-path harness, invariant [26] NOISE_BAND_ block. Ships `enabled: false`.

**The lead's own re-run of every test** (not the builder's output): seat unit tests 22 checks pass; order-path harness 133 passed / 0 failed (11 NOISE_BAND scenarios among them); expiry 12, roster 12, OOB 6, gold 12, prop cushion 7 pass; `test_invariants.mjs` 151 failures = the pre-build baseline, same lines after masking numbers (none new, NOISE_BAND_ block ok); eslint clean on the touched server files; real `import()` of the new exports; reader self-test 38 of 38 and parity 18 of 18 sessions (2026-11-16..12-11). `test_replay_golden.mjs` fails 0 of 7 on this tree AND on a clean HEAD (its 2026-11-16 recordings predate later `acd.js` reads such as SIM1_STEPDOWN): a stale-recording problem that predates this build and cannot vouch for the one-line `acd.js` edit either way (the harness and invariant [26] cover that line).

**Review-only pass** (Gemini Hydrogen Medium, read-only, independent of the builder; `scratch/antigravity_response_20261213_2318_nb_seat_review.md`): VERDICT ship-off OK; switch-on OK; no blocker, no should-fix. The lead re-read the code behind four of its answers (A, B, G, I) and they hold:
- A stop that filled at the broker but is not yet processed when a rule exit arrives: `placeExitOrder` returns ALREADY_CLOSED_BY_STOP if the STOP row is FILLED; otherwise `brokerExitDecision` refuses an exit unless the broker shows a position on the entry's side at least as large, and the app-expected net must match; a flat broker retires the exit. No sell onto a flat account.
- Reversal: the new row waits (AWAIT_FLAT) while the seat's ENTRY has `position_open`; `placeExitOrder` cancels the resting stop ahead of the flatten.
- Off: only `GUARD_SKIPPED_DISABLED` SHADOW twins; they resolve NOT_FILLED / NO_NB_FEED at 16:00 in the resolver's broker-only branch.
- Opposite sides: `insertPendingOrder` refuses an ENTRY while an opposite-side ENTRY on the same root has `position_open`.

**Accepted limits (notes, none blocks; each to re-read before a size increase):**
1. An entry that fills in the same instant its row is closed as unfilled at the next check: the position is flattened and the real P&L written, but the row keeps the NOT_FILLED / PRIMARY_UNFILLED labels. Needs a market order to sit unfilled for 30 minutes and fill within the same second; not fixed.
2. The stop-out count reads FILLED STOP rows; a stop fill recorded late (after the seat was retired as flat) could let the count read one low for that moment.
3. `STRONG_OPEN_`, `VOL_CONTROL_CLOSE_`, `BREAK_RUN_`, `EXPIRY_*` rows are not in the MNQ busy-row list: another seat sees a NOISE_BAND row before its fill, but NOISE_BAND sees those seats only once their entry holds a position. The order layer still refuses an opposite-side entry.
4. No harness scenario for: the flat-broker exit refusal on a NOISE_BAND row, the same-instant fill race, the 16:00 resolution of the OFF twins, and a live reader call (the first real one is the rehearsal session).

**Next:** flat restart with the seat OFF, one rehearsal session (compare `noise_band_events` with the paper log, row 501; roll week: the reader's chart contract and the stitched store can differ), then the user's choice between real Sim1 orders and log-only (decision `noise_band_seat_orders_or_log_only_20261213`).
