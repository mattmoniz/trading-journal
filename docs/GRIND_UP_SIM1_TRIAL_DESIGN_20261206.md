# Grind-up on Sim1 as a trial (design, written before the build)

**Date:** 2026-12-06 06:48 ET. **Register row:** 336. **Asked by the user:** 2026-12-06 ~06:40, "Can we try this out?", then the choice
"Grind-up only": build its Sim1 orders while the market is closed, check them, one restart before 18:00, results hidden.
**Account:** Sim1 only (simulated money). **Nothing here is evidence for the trade.**

## 1. What changes

`GRIND_UP_LONG` has logged paper trades since 2026-11-30 and never sent an order. From the restart it also sends ONE market
order on Sim1 for the day's first on-time signal. Everything that judges the trade stays as it was: the detector
(`scripts/grind_up/grind_live.py`), the event log (`grind_live_events`), the forward reads and their dates.

## 2. The trade (the tested rule, unchanged; register rows 221 / 247)

- Signal: a second or later strict higher low in a quiet tape, 10:00 to 15:00 ET, long only.
- Entry: at the market when the signal's bar closes (time T).
- Exit: 15:55 ET (13:10 on an early close). No target.
- Stop: far away on purpose, 4 U under the signal price (U = the detector's size unit for the rest of the day). On the
  nine live signals so far U was 46 to 186 points, so the stop sat 370 to 1,490 dollars away on one MNQ. It is a
  disaster stop, not a trade stop: the research trade has no stop at all.
- Size: one MNQ.

## 3. Where it stands as evidence (why this is a trial, not a proven trade)

| Test | Period | Result |
|---|---|---|
| First test, NQ (look 651) | 2023-03 to 2025-05 | +0.226 U an entry, about +25 dollars, not passed |
| Held-back year, NQ (look 656) | 2025-05 to 2026-06 | +0.201 U, about +25 dollars, not passed at its bar |
| ES (looks 668 / 669) | 2023-03 to 2026-06 | +0.126 U, same direction, not passed |
| Older years, NQ (look 776) | 2016 to 2022 | +0.049 U, flat against a quiet-day baseline |
| Live log | 2026-11-30 on | 9 signals in 5 sessions; no result read |

It has never passed a test. It showed about the same size three times on recent data and nothing on 2016 to 2022. By the
roster's joining rule (roster design, section 5) it has NOT earned a seat. It sits on the user's word, labelled a trial.

## 4. How it runs

1. `grind_live.py` writes a signal to `grind_live_events` about 5 to 9 seconds after T (measured on the nine live signals).
2. `server/services/grindUpShadow.js` (polls every 5 s) checks the signal and decides:
   - **ORDER:** it writes an ordinary `active_setups` row (`ACTIVE` / `ACTIVE`) and asks for an order sweep at once.
     `orderSweep.js` sends the market entry, `reconciliation.js` places the broker stop after the fill, `resolveSetups.js`
     walks the stop and the 15:55 timeout on bars (the branch it already uses for this type) and `sweepExits()` flattens.
     No new order-sending or flatten code.
   - **LOG ONLY:** it writes the same SHADOW row as today, with a `GUARD_` reason that says why no order went.
3. Reasons a signal is logged and not ordered, in this order: orders switched off or the service paused itself; not a
   simulated profile; older than 60 s; early-close entry block; kill switch not armed; the day already has an open
   grind-up position; Sim1 holds a short; not on the roster.

## 5. Where Sim1 differs from the tested trade

| Difference | Why | Effect |
|---|---|---|
| One open grind-up position at a time | The table's own unique index allows one open row per type and day | The research counts every signal (1.9 a signal day); Sim1 takes the first, and a later one only if the stop was hit |
| Entry some seconds after T | Detector lag plus a 5 s poll; an order needs a signal under 60 s old | In a quiet tape a small gap; the weekly review reports it |
| A 4 U stop exists | A real order needs a stop | Touched on about 4 in 100 entries by chance (design of 2026-11-30) |
| Skipped while Sim1 holds a short | Sim1 refuses an entry against an open position | Logged `GUARD_SKIPPED_BUSY`; counted by the weekly review |

Sim1 fills are for seeing the trade. **The judged record is the event log**, which no order can change.

## 6. A fault fixed with this build

Two of the nine live signals (2026-12-01 11:28, 2026-12-02 14:56) got no row at all. The server log shows why: the price
check ran 7 to 10 s after T, before the app had stored that minute's bar, and a missing bar was treated as a mismatch for
good. The stored bars now equal the signal price exactly on both. Fix: a missing bar is retried on the next poll while the
signal is still on time; only a real mismatch, or running out of time, skips it. The event log itself lost nothing.

## 7. Self-critique (what could go wrong, and the answer)

| Risk | Answer |
|---|---|
| An order on a real-money profile | Refused in the service (`SKIPPED_NOT_SIM`) and again first in `isOrderEligible` |
| A stale signal is ordered after a sleep or restart | An order needs detection and arrival within 60 s of T; older signals are logged only |
| A wrong-contract price on a roll day | The existing price check against the app's own bar (within 0.5 U) |
| Two orders for one signal | One row per signal (unique on date, type, time); a crash between insert and link re-links |
| Several longs stack in one day | Not possible for this type: one open row per day by the index, and the service checks first |
| A large loss | One MNQ. The disaster stop was 370 to 1,490 dollars away this week; a normal day's swing is about 1 U (90 to 370 dollars). Sim1's 1,000-dollar daily loss limit still applies to new entries after a loss |
| It blocks the proven trades | Same-direction trades stack, so it blocks only shorts. On 2016-10 to 2025-05 (entry clocks only, no result read) a signal came on 51 in 100 sessions, first at about 12:08, and 2.4 in 100 NQ break trades were shorts entered after it (2023-25: 2.7). The strong open enters at 09:59, before any signal |
| It is blocked by them | A break short entered earlier the same day on 40 in 100 signal days, an upper bound: most break trades are out within minutes. Logged, counted weekly |
| It muddies the Sim1 account | Yes, somewhat: an unproven trade adds swings. The weekly review lists it as a trial on its own line |
| A loop of orders | `checkDoubleEntry`, `checkUnflattened` and `checkGenericResolution` pause the service for the day and raise an alarm |

## 8. Interactions (trade-prevention register)

Not a gate. It holds one long from the signal to 15:55, so on Sim1 it blocks short entries of break and run while open and
is skipped while Sim1 holds a short. Order-time gates still apply: kill switch, daily loss limit, event blackout,
capacity, direction. Exempt from the Sim1 day switch and the nightly step-down (judged by its own registered reads). The
main model on paper keeps ignoring the type (demoted in `tournament.py`); its results are hidden in the leaderboard, the
tournament and the paper account from 2026-11-30. Overnight (hr-002): the rule is defined on the 10:00 to 15:00 cash
session only; recorded, not tested overnight.

## 9. The seat (frozen now)

- **Why it sits:** the user's word, as a trial. Not rule (a) and not rule (b) of the roster design.
- **It leaves** when its registered decision read says NOT PASSED, when the harm check flags and the user says stop, at
  the six-week cap on 2027-01-18 unless the user keeps it (no result is read at the cap), or on the user's word.
- **To undo at once:** `GRIND_UP_SHADOW.orders = false` and a flat restart. It keeps logging.

## 10. The reads (unchanged; `docs/GRIND_UP_FORWARD_PREREG_20261130.md`)

Harm check at 60 signals, decision read at 120 signals or 2027-06-30. At the pace so far the decision read falls between
April and June 2027. Counts only until then. Sim1 fills are never the judged record and no extra read is added.
**Power, stated plainly:** the decision read can detect about 0.26 U; if the true size is the 0.05 U of the older years it
will most likely not pass.

## 11. Checks before the restart

`node scripts/test_grind_up_shadow.mjs` (decision table, the retry, both inserts against the real schema, rolled back);
the order-path harness (roster eligibility, market entry, one stop, flatten at the timeout); `scripts/test_sim1_trade_roster.mjs`;
`scripts/test_invariants.mjs` (the GRIND_UP_ wiring block, rewritten from "never an order" to "Sim1 only"); a review-only
pass over the diff. Restart only when truly flat, with `systemctl --user restart trading-journal-server.service`; then one
`node server/index.js`, no KILL in the journal, the service's start line. Sim1 is not re-armed by me.
