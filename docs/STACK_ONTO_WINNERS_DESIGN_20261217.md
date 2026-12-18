# Stack onto winners, with a tight stop (Sim1, MNQ): design, 2026-12-17

**Status:** switch ON since 2026-12-17 13:45 ET (user 'Yes'; `STACK_ONTO_WINNERS.enabled = true` in `server/services/stackOntoWinners.js`), live from the 12-17 evening flat restart. Review-only pass done (below). From the same restart the noise band seat trades a fixed 2 MNQ (`SEAT_FIXED_QTY`, row 654), so a stack can hold up to 2 MNQ more than before. OPEN_DECISION `stack_winners_tight_stop_build_20261217` resolved. Off again = `enabled: false` + a restart.

**Asked by the user (12-17):** "I do think we should turn on same direction trades that are doing well. Maybe we should consider a tight stop if the price has moved a lot from the original positive trade", then "Yes build it".

**Evidence:** register row 651, look 1735, `scripts/edge_plan/prop_book_brk_stack_winners.py`, claim `prop_book_brk_stack_winners_20261217` (PROVISIONAL). The test raced the six-seat prop-mirror book (row 579's five seats plus down-week break and run) through the 3-month 50K race (`CB.run_race`, FRESH haircut shares).

| Book | $/session | Worst fall | Pass / fail |
|---|---|---|---|
| Live one-position rule, 5 seats (row 579) | +62 | 8,601 | 30.6% / 66.7% |
| + down-week break and run, one position (Q1) | +65 | 10,251 | 30.7% / 68.8% |
| Q1, stack onto winners, no tight stop (Q2) | +102 | 9,412 | 32.2% / 67.8% |
| **Q1, stack onto winners, tight stop 0.10 ADR20 when the first trade is up >= 0.10 ADR20 (built)** | **+92** | **9,396** | **33.1% / 66.8%** |
| Q1, always stack the same side | +111 | 9,933 | 31.3% / 68.7% |

The built cell holds in both halves. Two of the seven stacking cells pass the frozen bar (this one, and trigger 0.20 with the same 0.10 stop: 33.0 / 67.0). A tight stop on EVERY stack (trigger 0.00) loses money; 0.05 stops are weaker. Row 650 (12-17) showed stacking "unless the first trade is losing by more than X" does NOT beat the one-position rule. Only stacking onto trades that are already ahead, with the tight stop, does.

## The rule (live)

An opted-in seat on the MNQ root may open a SAME-side MNQ position while others are open, only when ALL of these hold:

1. No open MNQ row on the busy list (`BUSY_SETUP_SQL.MNQ`) is on the other side, and every open row is one of the six seats (a vacuum / tell / ODTE / expiry / payrolls / retail-eve holder keeps the one-position rule: `OTHER_FAMILY_HOLDER`, review 12-17; the tested book had only the six).
2. Every open MNQ broker position (`order_placements` ENTRY, `position_open`) is an entry on the same side.
3. Every one of those positions is FILLED with a recorded fill price (a fill whose price is not written yet counts as pending, review 12-17), and its row is still ACTIVE on the busy list. A working entry, or a position whose row has resolved (exit in flight), blocks.
4. A fresh NQ price exists (the last minute close, at most 3 minutes old, hr-014).
5. ADR20 is known.
6. **Every holder is winning:** its open result at that price is > 0 points.

**Tight stop:** if any holder is up >= 0.10 x ADR20, the ADDED trade's stop moves to 0.10 x ADR20 from its entry level, on the tick, and never looser than its own stop. The holders' stops are untouched.

Anything else is busy, the old one-position answer, and every failure fails closed:

| Reason | When |
|---|---|
| `NO_DIRECTION` | The entry has no side |
| `OPPOSITE_ROW` | An open MNQ row on the busy list is on the other side |
| `OPPOSITE_OR_EXIT_POSITION` | An open position is on the other side, or is not an entry |
| `PENDING_ENTRY` | A row or position has no fill yet |
| `EXITING_POSITION` | A position's row is no longer ACTIVE (exit in flight) |
| `STALE_PRICE` | No NQ price 3 minutes old or newer |
| `NO_ADR` | ADR20 is unknown |
| `HOLDER_NOT_WINNING` | A holder is at or below its fill |
| `OTHER_FAMILY_HOLDER` | An open row is not one of the six seats |
| `ERROR` | The check itself failed |
| `NOT_MNQ` | The root is not MNQ |

**Seats** (`STACK_SEAT_PREFIXES`; each service also passes `stackOntoWinners: cfg.stackOntoWinners === true`): `NOISE_BAND_`, `STRONG_OPEN_`, `OOB_ORB_`, `VOL_CONTROL_CLOSE_`, `GAP_REVERSAL_`, `BREAK_RUN_`. MNQ only: the MES twins (`OOB_ORB_MES_`, `VOL_CONTROL_CLOSE_MES_`, ...) never stack. Other families keep their own busy rules.

**ADR20 source** (`bookAdr20`, hr-022): today's noise band reader value, `noise_band_events.adr20`, written by `noise_band_live.py` at each half-hour check from 10:00. Before the first check it falls back to `rthAdr20()`, a SQL 20-session RTH range that runs about 0.35% from the reader (653.84 vs 651.53 on 12-17). The source is recorded per entry (`adr20_source`).

## Wiring

- `strategyOrderCore.isBusyAcrossFamilies(dir, { allowSameDirection:false, stackOntoWinners:true })`: with the switch ON and the MNQ root, the answer comes from `stackCheck(dir)`. With it OFF, nothing changes.
- `orderSweep.processEntryCandidate`, just before sizing: `stackStopFn(row)` = `applyStackTightStop(row)`.
  - For an opted-in seat with open positions beside it, it re-checks at order time, excluding the row itself.
  - It writes `active_setups.stop_level` (tightened) and `active_setups.stack_entry` (jsonb: reason, holders with fill and open points, price and its timestamp, adr20 and its source, max_pnl_pts, trigger_pts, tight_pts, stop_before, stop_after, note).
  - The update runs `WHERE status = 'ACTIVE'`.
  - If the re-check no longer finds a stack (any reason other than FLAT / STACK / STACK_TIGHT), the entry is REFUSED: the row becomes SHADOW `GUARD_STACK_RECHECK` (`convertGuardSkipToShadow`, the DLL path), no order. Review 12-17: the sweep retries a skipped row for up to `ENTRY_LOOKBACK_MINUTES` (3 min), so the seat's approval can be minutes old.
  - `protection.js` then places the stop exactly as for any entry. `NOISE_BAND_` and `GAP_REVERSAL_` re-measure the distance from the FILL (exactly 0.10 ADR20 from the fill); `STRONG_OPEN_`, `OOB_ORB_`, `VOL_CONTROL_CLOSE_` and `BREAK_RUN_` keep the absolute stop price, so market-entry slippage past the entry level comes off the ~65-point stop (deviation 6).
- Column `active_setups.stack_entry jsonb`: `scripts/migrate_active_setups_stack_entry_20261217.mjs` (applied 12-17). `server/schema.sql` regenerated.
- `BREAK_RUN_` was added to `BUSY_SETUP_SQL.MNQ` the same day (the user's one-position rule for break and run). Other seats now see a break trade from its ACTIVE row, not only once it fills.

## Deviations from the tested walk (stated, not hidden)

1. **One seat's legs.** The study skipped a holder from the SAME seat (`h[0] == s`), so break and run's overnight-range leg and first-hour leg could both be held unchecked. Live, the second break leg must pass the same winner check as any other add (`BREAK_RUN_` is on the busy list).
2. **Order-time re-check.** The seat decides at its check; the sweep re-checks before the order (seconds later, or up to 3 minutes on a retried row). If the holders no longer qualify then, the entry is REFUSED (SHADOW `GUARD_STACK_RECHECK`). So a few adds the study would have taken (holder ahead at the seat's check, behind by order time) are not taken; never the reverse.
3. **The price for "winning".** Live, it is the last complete NQ minute close (3-minute freshness cap). The study used the entry bar's price. The fills are MNQ, at the same price.
4. **OOB ORB's profit lock** measures R from the entry and the stop. A tightened stop on an OOB add makes its R smaller, so its lock steps come sooner than in the study. This affects the add only, and only when it is an OOB row.
5. **A holder's position whose row has resolved** (exit in flight) blocks the add (`EXITING_POSITION`). The study had no such state.
6. **Stop anchor for four types.** The study measured the tight stop from the entry bar's price. `STRONG_OPEN_`, `OOB_ORB_`, `VOL_CONTROL_CLOSE_` and `BREAK_RUN_` keep the absolute stop price, so slippage past the entry level shortens their ~65-point stop (a few points on a market entry); `NOISE_BAND_` / `GAP_REVERSAL_` measure it from the fill.

## Review-only pass (2026-12-17, independent agent, read-only)

No blocker; with the switch OFF the seats and the sweep behave as before. Fixed the same day:

- (should-fix 1) an unpriced fill read as a winning long: now pending;
- (should-fix 2) the order-time re-check now refuses instead of entering with the wide stop;
- (3) a null stop never becomes 0;
- (5) the hook checks the UPDATE hit an ACTIVE row before reporting a tighten;
- (6) other families' holders now block (`OTHER_FAMILY_HOLDER`);
- (7) the watch query splits on `stacked`;
- (8) a harness scenario now drives `isBusyAcrossFamilies` with the switch ON (flat = free; a holder with no fresh price = busy), plus the refusal path end to end.

Kept as a stated deviation: (4) the stop anchor for four types (deviation 6).

Noted, not changed:

- At 16:00 several seats flatten at once and the exit guard can refuse a flatten for a sweep while the broker's net differs from the app's (transient, retried each sweep; a seat self-pauses only after 3 minutes).
- In break and run, `SKIPPED_BUSY` is checked before the down-week gate, so a busy up-week break is labelled BUSY (labelling only).

## Switch and rollback

- **On:** `STACK_ONTO_WINNERS.enabled = true`, then a flat restart (restart only when truly flat, hr-017 / hr-071).
- **Off:** set it to false and restart. The one-position rule is back exactly; `isBusyAcrossFamilies` skips the branch, and `applyStackTightStop` returns null before reading anything.
- **One seat off:** set that seat's `cfg.stackOntoWinners = false`.

## Tests

| File | Covers | Result |
|---|---|---|
| `scripts/test_stack_onto_winners.mjs` | Every reason in order. STACK vs STACK_TIGHT at the trigger, longs and shorts. A missing or zero price never reads as 0: the build caught a short that looked hugely winning on a null price. The tight stop is never looser. The seat list. The order-time hook (tightens and records; not stacked = own stop; a failed write leaves the stop). An error = busy. The shipped switch is OFF. Real-DB, read-only: `bookAdr20` = today's reader value; the SQL fallback is within 1% | 8 groups pass |
| `scripts/test_order_path_harness.mjs` scenario "STACK ONTO WINNERS" (cv-115) | A filled, winning noise band long (27780, stop 27624), then a STRONG_OPEN_LONG at 27900 with the price at 27900 and ADR20 624. ON: the add's stop is 27837.5 at the broker, `stack_entry` = STACK_TIGHT with the holder id. OFF: stop 27500, no record. Stacked invariant (one stop per open setup, together covering the position) | Pass |
| `test_break_run_orders.mjs`, `test_noise_band_orders.mjs`, `test_oob_orb_orders.mjs`, `test_gap_reversal_orders.mjs` | Seat behaviour after the change | Pass |

`test_open_half_hour_orders.mjs`, `test_vol_control_close_orders.mjs` and `test_prop_cushion_sizing.mjs` fail on real-data leaks that predate this change:

- strong open now has real rows that the test assumes are absent;
- vol control's rolled-back wipe deletes a real row that `order_placements` references;
- the prop cushion check sums real prop trades.

These are noted in OPEN_THREADS.

## Next-step tree (co-022)

- **Watch:** every stacked entry carries `stack_entry` (`SELECT ... WHERE stack_entry->>'stacked' = 'true'`); refused re-checks are SHADOW rows with `suppression_reason = 'GUARD_STACK_RECHECK'`. Count adds, their broker P&L, and how often the tight stop is hit vs the add running to its own exit.
- **Confirm:**
  - The test priced the adds at about +$30/session over Q1 (+92 vs +65).
  - Forward, after 40 stacked adds or 2027-03-17, whichever comes first: the adds' total broker P&L is above zero, and no single day's adds lose more than the book's worst backtest day.
  - Then keep it running.
- **Fail:**
  - At 40 adds, total add P&L below zero with the day-blocked CI upper bound below +$10 per add: switch it off.
  - Also switch it off, at once, if any day's adds draw down more than $1,000.
- **Continue:** fewer than 40 adds by 2027-03-17 means too few to judge; keep it running and judge at 40.
- **Failure autopsy, if it fails:** split by seat pair and by tight vs plain, and check the order-time re-check notes (deviation 2) and the ADR source.
