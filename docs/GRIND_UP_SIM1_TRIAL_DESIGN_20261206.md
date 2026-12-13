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
2. `server/services/grindUpShadow.js` (polls every 2 s) checks the signal and decides:
   - **ORDER:** it writes an ordinary `active_setups` row (`ACTIVE` / `ACTIVE`) and asks for an order sweep at once.
     `orderSweep.js` sends the market entry, `reconciliation.js` places the broker stop after the fill, `resolveSetups.js`
     walks the stop and the 15:55 timeout on bars (the branch it already uses for this type) and `sweepExits()` flattens.
     No new order-sending or flatten code.
   - **LOG ONLY:** it writes the same SHADOW row as today, with a `GUARD_` reason that says why no order went.
3. Reasons a signal is logged and not ordered, in this order: orders switched off (`GUARD_SHADOW_ONLY`, the row of before
   the trial); the service paused its own orders (`GUARD_SKIPPED_PAUSED`); not a simulated profile (`_NOT_SIM`); older than
   60 s (`_LATE`); a holiday or half day (`_SHORT_SESSION`); kill switch not armed (`_DISARMED`); the day already has an open
   grind-up position (`_OPEN`); Sim1 holds a short (`_BUSY`); not on the roster (`GUARD_SIM1_ROSTER`). Every check fails
   closed: a value that is missing or unknown logs the signal and sends nothing.

## 5. Where Sim1 differs from the tested trade

| Difference | Why | Effect |
|---|---|---|
| One open grind-up position at a time | The table's own unique index allows one open row per type and day | The research counts every signal (1.9 a signal day); Sim1 takes the first, and a later one only if the stop was hit |
| Entry some seconds after T | Detector lag plus a 2 s poll; an order needs a signal under 60 s old | In a quiet tape a small gap; the weekly review reports it |
| A 4 U stop exists | A real order needs a stop | Touched on about 4 in 100 entries by chance (design of 2026-11-30) |
| Holidays and half days are not ordered | Fewer edge cases around the early flatten | The research rule exits those days at 13:10; Sim1 only logs them |
| The entry is a marketable limit 8 ticks through the last trade (the collar every market entry gets) | A quiet tape gives no reason to exempt it | Fills at once in practice; escalates to a plain market order after 90 s |
| Skipped while Sim1 holds a short | Sim1 refuses an entry against an open position | Logged `GUARD_SKIPPED_BUSY`; counted by the weekly review |

Sim1 fills are for seeing the trade. **The judged record is the event log**, which no order can change.

## 6. A fault fixed with this build

Two of the nine live signals (2026-12-01 11:28, 2026-12-02 14:56) got no row at all. The server log shows why: the price
check ran 7 to 10 s after T, before the app had stored that minute's bar, and a missing bar was treated as a mismatch for
good. The stored bars now equal the signal price exactly on both. Fix: a missing bar is retried on the next poll while the
signal is under 45 s old; only a real mismatch, or running out of time, skips it. The event log itself lost nothing.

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

## 12. Results of the checks (2026-12-06 07:06 ET, before the restart)

- `node scripts/test_grind_up_shadow.mjs`: 13 passed. Includes the whole entry loop on the real tables inside a rolled-back
  transaction: a signal too old for an order is logged, the first fresh one becomes the order row, the next is logged
  `GUARD_SKIPPED_OPEN`, a signal whose bar is missing waits and gets its row on the next pass, one sweep is requested. The
  real order gate on a simulated profile returns eligible for `GRIND_UP_LONG`; off one it is refused first.
- `node scripts/test_order_path_harness.mjs` (fake broker, scratch schema): 96 passed, 0 failed. For `GRIND_UP_LONG`: one
  market entry, exactly one stop at the row's stop price, flat with no stop left after the timeout and after a stop-out, no
  second exit; refused off a simulated profile with its reason on record; not collar-exempt; eligible on the roster.
- `node scripts/test_sim1_trade_roster.mjs`: 11 checks pass (the roster list, exactly one seat marked a trial).
- `node scripts/test_break_run_orders.mjs` 7, `test_open_half_hour_orders.mjs` 9, `test_quiet_wakeup_shadow.mjs` 8: pass
  (the two order services now share one immediate-sweep helper and one short-session helper).
- `node scripts/test_invariants.mjs`: the GRIND_UP_ block (rewritten for the trial) and the STRONG_OPEN_, BREAK_RUN_,
  QUIET_WAKEUP_ and roster blocks are ok. 136 failures remain, all of old data-state kinds (missing stop rows, stop drift,
  frozen stop changes, old backfills); none is a wiring check.
- ESLint on every changed server file: clean. The paper account's hide-results mask covers `GRIND_UP_` from 2026-11-30
  (checked on a small frame); the main model on paper still ignores the type.
- Weekly review dry run (`--no-flags --no-file`): lists `GRIND_UP_LONG` with its trial wording; no "NOT ON THE ROSTER" line.
- `node scripts/test_replay_golden.mjs`: 0 of 7 passes replay identically, the SAME lines on the code before this change
  (run on a stash of it). Its recordings date from 2026-11-15 / 16 and are stale; not caused by this change, not fixed here.

**Review-only pass (2026-12-06 07:06, by Claude; no outside reviewer: Gemini is paused and no agents are spawned).**
Changed during the pass: the off-simulated refusal moved to the top of `isOrderEligible` (my first placement pushed four
neighbouring wiring checks out of their windows); the decision table was made fail-closed with every context value read
up front; the short-session test and the immediate-sweep helper became one shared copy each. Checked and left:
`scripts/fire_sim/missed_fill_gap.py` still leaves `GRIND_UP_` rows out of its entry-intent count (a nightly script, not
edited); the weekly review lists the seat but has no grind-up execution section (its library is run by cron: the user's
call); live gate resets in `acdRiskGates.js` still ignore grind-up rows (fades are off Sim1); `GRIND_UP_LONG` has
SETUP_STATUS rows from the weekly pipeline, which cannot hold it (sim-exempt types are removed from the suppression sets).

**Restart done 2026-12-06 07:07:04** (flat: no open position, no working order, no open row, market closed; the user's go was
the chosen option, which named one restart before 18:00): one `node server/index.js`, no KILL in the journal,
`[grindUpShadow] started (poll 2000 ms; rows for every on-time event, Sim1 trial orders=true)`, boot self-test passed, Sim1
re-armed by itself at 07:07:13 after a clean reconcile, health item `grindShadow` OK ("trial orders on (0 sent)"). Monday
from 10:00: each `grind_live_events` row has its `active_setups` row (ACTIVE, or SHADOW with its `GUARD_` reason); entry
time and fill gap only.

## 13. Trial orders OFF (2026-12-06 22:16)

The user, 2026-12-06 evening: 'Go' to four decisions after the outside review J218, one of them grind-up back to log only (the review:
its ten-year history was not confirmed and a Sim1 trial of a few weeks cannot tell an edge from none). `GRIND_UP_SHADOW.orders = false`
(section 9, 'to undo at once'), commit 84bac7fe, live since the 2026-12-06 22:16:04 flat restart, which was the fade short's authorized
restart (my call to ship both in one restart rather than ask for a second one). The start line reads `Sim1 trial orders=false`. No trial
order was ever sent (0 entry orders; the first possible was Monday 2026-12-07 from 10:00). Every on-time event still gets its SHADOW row
with `GUARD_SHADOW_ONLY`, the path that wrote the 7 rows before the trial; the entry loop under `orders: false` has its own test case
(`scripts/test_grind_up_shadow.mjs`, runs 00:05 to 15:50 ET). The seat stays in the roster map marked `trial`. The forward read is unchanged
(120 signals, `docs/GRIND_UP_FORWARD_PREREG_20261130.md`). To turn the trial on again: `orders: true` + a flat restart, on the user's word.
Owed (cv-127): Monday after 10:00 the first on-time event wrote a SHADOW row (entry time and counts only).

## 14. Trial orders ON again (2026-12-12 15:28 ET, code only)

The user, 2026-12-12: "Yea set orders back to true" (after I explained it had been log-only since 12-06 on their 'Go' after J218).
`GRIND_UP_SHADOW.orders = true`; roster `why` text and `scripts/test_grind_up_shadow.mjs` updated (14 passed; order-path harness 108/0).
LIVE since the flat systemd restart 2026-12-12 16:05:23 ET (start line `Sim1 trial orders=true`; boot selftest passed; DTC-Live-Simulator auto-armed
after a clean reconcile; one node process). The contract-roll fix is still owed separately
before Mon 2026-12-14 09:30. Owed (cv-127) Monday after 10:00, the first on-time
event either sent the trial order or wrote a SHADOW row with its GUARD_ reason (entry time, counts and fill gap only; results stay hidden).
Note: `scripts/test_sim1_trade_roster.mjs` currently fails on the uncommitted OOB_ORB trial seats from another session (its expected list
lacks them), not on this change.


**2026-12-12 21:57 ET note:** orders were switched OFF again at 19:18 by the user's prop-mirror go (`docs/SIM1_PROP_MIRROR_DESIGN_20261212.md`: the 4 U stop, median $640, does not fit a $2,000 trailing limit); shadow logging continues. Section 14's LIVE state lasted 16:05-20:34 (the restart that took the new lineup live).
