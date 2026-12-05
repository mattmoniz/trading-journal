# The opening half hour on Sim1: design of the order path

Register row 304. Follows rows 296 (the rule), 297 (paper log), 301 (live reader). Drafted 2026-12-05 08:21 ET.
The user (2026-12-05 ~08:00): "I want to see this fire in Sierra chart and see how it picks its spot graphically", then, after
being shown that Sim1 is busy in that window every day and blocks opposite-direction entries: "Lets do it sim1 for now".

This is live wiring on the SIMULATED account (hr-031: design, build, review-only pass; the restart is the user's go).
It is not the judged record: the judgment stays with the paper log (row 297) at its pre-registered reads.

## 1. What it does

On a cash session, at 09:59:00 New York time, if the frozen rule says the opening is one-sided:
one MNQ at market in the opening's direction on Sim1, a broker stop 0.25 x ADR20 away, an exit when the target (the same
distance the other way) is touched, and an exit at 11:59 if neither. Setup types `STRONG_OPEN_LONG` / `STRONG_OPEN_SHORT`.

## 2. Flow (no new order-submission code)

1. `server/services/openHalfHourOrders.js` starts the live reader (`scripts/edge_plan/opening_half_hour_live.py fire`) at
   09:58:30. The reader loads history, waits for 09:59:00 + 4 s, reads the Sierra file, decides with the frozen functions and
   writes ONE row to `open_half_hour_events` (every state, including NO TRADE), then exits.
2. The service polls that table every 2 s. A fresh LONG / SHORT event becomes one ordinary `active_setups` row (ACTIVE):
   fired_at 09:59:00, expires_at 11:59:00, entry = the 09:58 close, stop and target from it.
3. `orderSweep.sweepEntries` places the MARKET entry (prefix in MARKET_ENTRY_PREFIXES; one immediate sweep is requested).
   `reconciliation` places the broker STOP after the fill. `resolveSetups` walks stop, target and the 11:59 timeout on bars
   (the QUIET_WAKEUP_ branch); a resolved row is flattened by `sweepExits`.

## 3. Gates

- **Applies:** kill switch, daily loss limit, feed freshness, early-close block, opposite-position block and position cap
  (`checkEntryGates`), order idempotency. **Not the market-entry collar (changed 2026-12-05 evening, register row
  319):** a collared entry the price runs away from rests as a limit and is escalated only after 90 seconds, past
  10:00:00, so `STRONG_OPEN_` goes as a plain market order (`orderSweep.COLLAR_EXEMPT_PREFIXES`). Found by the Gemini
  Neon review J217.
- **Exempt (simulated profile only, `DTC_AUTO_REARM_SAFE=true`):** the LIVE_ROSTER / SETUP_STATUS suppression sets
  (`isAmtTellSimExempt`) and the Sim1 on/off switch (`isSim1SwitchExempt`), as for the tell, the liquidity pull and ODTE_ORB.
- **Not in MARKET_MECHANICS_PREFIXES on purpose:** the nightly Sim1 step-down evaluates only that family, and this rule's
  judgment is its pre-registered read, not a nightly cut. About one six-week stretch in three ends down with the edge intact.
- **Tournament / B0:** demoted (`tournament.is_demoted_setup`): the books ignore it, B0 keeps meaning "the main model".
- **Own guards:** an event older than 45 s is not entered (the tested trade is on before 10:00:00); the reader's price must
  agree with the app's own latest bar within half the stop distance (a wrong contract is hundreds of points off); the kill
  switch must be armed. A skipped event still gets a SHADOW row (GUARD_ reason), so the fire is on record.
- **Self-pause:** a generic resolution, a resolved row whose position is still open after 3 minutes, or two open rows pause
  new entries for the day (shared `strategyOrderCore` checks). Exits keep being managed.

## 4. Known interference (accepted by the user, 2026-12-05)

Sim1 stacks same-direction positions and blocks opposite-direction entries. On a fire day (about 2 in 5) this trade blocks the
main model's opposite-direction entries until it exits (up to two hours), and is itself blocked when Sim1 holds the other side
at 09:59 (4 of the last 22 days). Sim1 entered between 09:59 and 11:59 on 22 of the last 22 days (142 entries). So Sim1 is not a
clean copy of the main model on fire days. Logged in `docs/TRADE_PREVENTION_REGISTER.md`.

## 5. What differs from the tested trade

- Entry a few seconds after 09:59:04 at market (a plain market order, fill not capped), not the first trade of 09:59.
- Stop and target are set from the 09:58 close, not from the fill (a few points against about 228).
- The target is not a resting order: the app sees the touch on its one-minute bars and flattens at market, so the exit can be
  a minute late and off the target price. Only the stop draws as an order line on the Sierra chart.
- Skipped when Sim1 holds the other side, on the daily loss limit, or when the feed is stale.

So Sim1 fills are for seeing the trade, not for scoring the rule.

## 6. Failure modes considered (design critique, Claude; Gemini is paused)

| What could go wrong | What happens |
|---|---|
| The reader is slow or dies | No event row: no trade. Alarm OHH_READER (no pause). |
| The reader writes late (after 09:59:45) | SKIPPED_LATE: SHADOW row, no order. |
| The server restarts between 09:58 and 10:00 | The reader is started again only before 09:59:40; a late event is skipped. |
| Wrong contract or scale in the Sierra file | Reader BAD_PRICE / the service's price check: no order. |
| History is stale (the nightly refresh failed) | Reader STALE_HISTORY: no trade. |
| Two rows for one day | Unique (root, trade_date) on the event; the unique touch index on active_setups; the double-entry check. |
| Target touched and stop hit in one bar | Stop first (the resolver's conservative rule). |
| The position is not flattened at 11:59 | The unflattened check alarms and pauses; the generic backstops still apply. |
| A half day | The early-close entry block; expires_at stays 11:59, before any early close. |

## 7. Tests before the restart

Unit test of the service's pure parts and its INSERT against the real schema (rolled back); the order-path harness with a new
scenario (market entry, stop placed, target exit, timeout exit; one-working-stop invariant); the golden replay; the fire_sim and
tournament tests; the invariants; lint. Then a review-only pass over the whole diff.

## 8. Rollback

`STRONG_OPEN_ORDERS.enabled = false` and a restart stops new entries (open rows keep being managed). Removing the type from
the two exemption lists returns it to SHADOW-only.
