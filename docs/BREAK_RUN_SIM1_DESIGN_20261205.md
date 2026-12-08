# Break and run on Sim1: design, self-critique and forward read

Register row 328. Family / claim `break_run_forward_20261205`. Service `server/services/breakRunOrders.js`, table
`break_run_events`, tests `scripts/test_break_run_orders.mjs`. Written 2026-12-05 21:52 ET. User, 2026-12-05 about 20:02,
in reply to "Build the break trade's paper log and Sim1 detector? ... It is a live change, so it needs your go and a flat
restart": "Yea lets build it for sim 1." Sections 2, 7 and 8 are frozen at the commit that adds this file.

## 1. What changes

Sim1 (the simulated account) gets a third thing to trade: the cash-hours break trade that held on 2010-2016 (register row
325, look 941). Setup types `BREAK_RUN_ON_LONG` / `_ON_SHORT` (overnight range) and `BREAK_RUN_IB_LONG` / `_IB_SHORT` (first
hour range). Name on screens: "Break and run". Nothing changes for any other setup or for the main model on paper.

## 2. The trade (frozen; row 325 unchanged)

- **Overnight range (ON):** high and low of 18:00-09:29, at least 300 bars; watched from 09:30.
- **First hour range (IB):** high and low of 09:30-10:29, all 60 bars; watched from 10:30.
- **Break:** the first bar that trades a tick beyond an edge while the prior close was inside, before 15:00. A bar that
  breaks both edges is not traded. One trade a range a session.
- **Entry:** the open of the next bar, WITH the break, at market.
- **D** = entry back to the far edge. **Target** = D beyond the entry. **Stop** = a quarter of D. Both moved away from the
  entry to the tick grid. Out at the 15:59 close.
- Range under 1 point, a mixed-contract session, a thin night or an incomplete first hour = no trade, recorded.

## 3. How it runs

1. `breakRunOrders.js` polls every 2 s on weekdays, each range from its own watch start (09:30 / 10:30) until it has its
   reading (15:06 at the latest). It reads the session's one-minute bars from
   `price_bars_primary` (18:00 the day before up to now) and applies the rule above in Node (`detectBreaks`, a mirror of
   `range_traverse.first_cross` and `globex_break_run.trades`).
2. A break is recorded once its bar has closed (a later bar has arrived, or 20 s after its minute ended). One row per
   range per session goes to `break_run_events`, whatever the reading (OK, NO_BREAK, TWO_AT_ONCE, THIN_NIGHT, ...).
3. A fresh OK row becomes ONE `active_setups` row (ACTIVE) and an immediate entry sweep: a plain MARKET order, exempt from
   the 8-tick collar. The broker STOP goes on after the fill (reconciliation). The resolver walks stop, target and the
   16:00 timeout on bars (`resolveSetups.js`, the strong open's branch); `sweepExits()` flattens.
4. A break that cannot be ordered (late, the next bar not there yet, disarmed, other side held, price check, early close,
   off a simulated profile, service off, off the roster) still writes its row, as a SHADOW twin with a `GUARD_` reason (cv-125, cv-127).
5. Detection always records; only the order is gated.

## 4. Where Sim1 differs from the tested trade

- **Target exit:** the test fills at the target price; Sim1 exits at market after the resolver sees the bar that touched
  it (up to a minute late, either way). The paper log (section 8) is the judged record, not Sim1's fills.
- **Entry:** the test enters at the next bar's open; Sim1's market order goes a few seconds into that bar.
- **Opposite sides:** Sim1 refuses an entry against an open position. If the overnight-range trade is still open and the
  first hour breaks the other way, the second trade is logged, not ordered (`SKIPPED_BUSY`). Two trades the same way stack.
- **Mixed-contract sessions** (roll days as the bar calendar sees them) are skipped live (`MIXED_CONTRACT`): about 3 to 4
  sessions a year that the research traded. **Thin-front sessions** are not known live and are traded.
- **Holidays and half days are recorded and never traded** (`SHORT_SESSION`, from the market calendar:
  `marketCalendar.entryCutoffEtMin(date) != null`). The research needs a full cash session, so it never traded them either.
- **The opening dead zone (09:30-09:34) is NOT applied.** 749 of the 2,031 overnight-range breaks of 2016-2025 entered
  before 09:35 and are part of the tested trade. The dead zone was the user's rule of 2026-09-25 for the main model's
  setups; this is flagged to the user.
  **Decided 2026-12-05 23:16 (the user: 'Do what you think is best on 1-3'): it stays NOT applied.** On NQ, all breaks of 2016-2025, the
  entries inside 09:30:00-09:34:59 made about the same a trade as the rest and more in 2023-25 (figures in register row 332 and
  `docs/BREAK_RULE_OLDER_YEARS_PREREG_20261205.md` section 8.4). The weekly review reads their entry time and fill gap.

## 5. Self-critique (what could go wrong, and the answer)

| Risk | Answer |
|---|---|
| The Node detector disagrees with the research rule | Unit tests on built bars for every state; parity against the saved research events on real sessions (section 9). |
| A stale or lagging bar feed fires a break late | An event older than 30 s is logged, not ordered (`SKIPPED_LATE`). As first built an order needed the entry bar itself (`SKIPPED_NO_NEXT_BAR`); since 2026-12-07 the complete break bar is enough (section 11: the feed shows a minute only after it ends). The reference price must agree with the latest bar close within half the stop distance (`SKIPPED_PRICE_CHECK`). A range is final only once the feed has moved past its end (or 5 minutes by the clock), so a feed a few seconds behind cannot write a wrong permanent reading. |
| A restart in the middle of a session | The service rereads the session's bars and the rows already written; a break whose bar closed more than 30 s ago is logged, not ordered. |
| Two rows for one break | Unique key (root, session, range) on the event; a crash between insert and link re-links, never duplicates. |
| An order on a real-money profile | Refused in `decideEntry` (`SKIPPED_NOT_SIM`) and again first in `isOrderEligible`. |
| It blocks the strong open | Possible: a break trade open against the 09:59 signal makes the strong open log `SKIPPED_BUSY`. Mostly they agree in direction (both go with the morning's push). The weekly review counts every such skip; if it costs the strong open's clean-trade run, the user decides the order of priority. |
| Losses stack | Two stops a day are about 430 to 540 dollars on one MNQ at today's range, inside the 1,000-dollar daily loss limit, which still applies to every Sim1 order. |
| A self-inflicted loop of orders | One event a range a session; `checkDoubleEntry`, `checkUnflattened` and `checkGenericResolution` self-pause the service and raise an alarm. |

## 6. Interactions (trade-prevention register)

Not a gate. It holds up to two positions between 09:31 and 16:00, so on Sim1 it blocks opposite-direction entries of the
strong open and of the Globex VWAP fade short while open, and is blocked by them. Order-time gates still apply to it: kill
switch, daily loss limit (`GUARD_DLL`), event blackout (`GUARD_EVENT`), capacity (10 positions) and direction; a stale
feed is the service's own job (section 5). Same-direction trades stack: the overnight-range trade, the strong open and
the first-hour trade can be three MNQ one way. Exempt from the Sim1 day switch and the
nightly step-down (judged by its own read). On the roster, so the roster does not hold it. The main model on paper ignores
the type (demoted in `tournament.py`); its results are hidden in the leaderboard, the tournament and the paper account
until the read (section 8). Globex (hr-002): the same shape overnight was tested in row 323 and not shown; cash hours only.

## 7. The roster seat (frozen)

- **Why it sits:** rule (a) of the roster design, section 5: a pre-registered test on history that held on years it was not
  chosen on (row 325: 2010-2016, +20.03 a trade, p 0.019), with its recent stretch reported (2023-25: 2023 -11.5, 2024
  +49.4, 2025 +4.0), and the user's word.
- **It leaves** on the read of section 8 saying NEGATIVE, or at the six-week cap unless the user keeps it, or on the user's
  word. To undo at once: `BREAK_RUN_ORDERS.enabled = false` and a flat restart (it keeps logging).

## 8. The forward read (frozen; counts only until then)

- **Paper log:** every session from 2026-12-07, the frozen research functions on that day's bars, one row per trade in
  `break_run_forward` (`scripts/edge_plan/break_run_forward.py log`; a row is frozen at its first insert; it can be filled
  later from the bars, nothing is lost). No result is shown before the read: counts only, in the weekly review and on the
  Models card.
- **ONE read:** at 60 paper trades or on 2027-01-18 (six weeks), whichever comes first. Dollars a trade on one MNQ at that
  day's ADR20 after a 1-point cost.
- **NEGATIVE** = the mean is under -100 dollars a trade (about 1.65 standard errors under zero at 60 trades; a true edge of
  +23 reads that low about 1 time in 50). The seat is given up. **CONTINUE** = anything else.
- **Power, stated plainly:** 60 trades cannot confirm an edge of 23 dollars a trade (standard error about 60 dollars). The
  read can only catch a breakdown. The evidence for the trade is the sixteen years of history, not these six weeks.
- **Execution check (no result):** each Sim1 entry within 30 s of the bar after the break, a plain market order with one
  working stop; the fill gap against the reference; the count of each `SKIPPED_` reason.
- **The picker (row 327, Test 2):** each paper trade also gets TAKEN or SKIPPED from the frozen weights
  (`scripts/edge_plan/stacked_picker.py`). Logged only. Sixty trades cannot judge it (standard error of the gap about 130
  dollars); it is not a size rule on Sim1.

## 9. Checks before the restart

`node scripts/test_break_run_orders.mjs`; the order-path harness (`scripts/test_order_path_harness.mjs`: roster
eligibility, entry + one stop + flatten for a long and a short, no collar); `scripts/test_sim1_trade_roster.mjs`;
`scripts/test_invariants.mjs` (the BREAK_RUN_ wiring block); parity of `detectBreaks` on stored bars against the saved
research events (break bar, edge, range); a review-only pass over the diff.

**Review-only pass (2026-12-05 22:09, by Claude; no outside reviewer, Gemini is paused):** three changes, all tested: no bar
query between the overnight reading and 10:30; an order needs the entry bar (`SKIPPED_NO_NEXT_BAR`); range readings wait
for the feed. Checked and left: the bar view labels one contract a calendar day (a roll session reads `MIXED_CONTRACT`,
ordinary sessions never do); the two bar queries take about 40 ms; the opening dead zone is not enforced at order time;
every file that names the strong open's type also names this one, except the weekly review and the leads watch (section 10).

**Parity result** (`scripts/edge_plan/break_run_parity.mjs`, no outcome read; 246 sessions 2024-06-03..2025-05-16, two
ranges each): identical break bar, edge and range on 443 readings; 2 differ in price level only (2024-06-17, same break
bars and edges, the stored bars are roll-adjusted differently); 18 are holidays or half days on both sides
(`SHORT_SESSION`); 23 have no break on both sides; 6 are traded by the research and skipped live as `MIXED_CONTRACT`
(2024-09-16, 2024-12-17, 2025-03-18). No reading where live trades and the research does not.

**Restart done 2026-12-05 22:11:27** (flat: no working order, no open row, market closed): one `node server/index.js`, no
KILL in the journal, `[breakRunOrders] started`, boot self-test passed, Sim1 re-armed by itself at 22:11:35 after a clean
reconcile, health item `breakRun` OK. The rule that was followed:

Restart only when truly flat, with
`systemctl --user restart trading-journal-server.service`; then one `node server/index.js`, no KILL in the journal, the
service's start line. Sim1 is not re-armed by me. Monday from 09:30: each `break_run_events` row has its `active_setups`
row (ACTIVE or SHADOW twin), entry time and fill gap only.

## 10. The paper log and its screens (built 2026-12-05 22:18)

- **Runner** `scripts/edge_plan/break_run_forward.py` (table `break_run_forward`, migration
  `scripts/migrate_break_run_forward_20261205.mjs`): row 325's own functions (`older_years_checks.book`) on the stitched
  minutes from 2026-07-01 (never the held-back year), completed sessions from 2026-12-07 only; each trade tagged by row
  327's frozen picker and, since 2026-12-05 22:36, with row 329's plain rule (`rule_near_half`: the break bar closed in the
  half of yesterday's cash range on the break's side; NULL when yesterday's range is not known; counts `rule_true` /
  `rule_false`; logged only, the read prints its split as a description). Stages `log`, `dry`, `read`, `counts`, `selftest` (9 of 9). `read` logs a FORWARD look first, counts
  the first 60 trades in time order, and refuses a second read (`scratch/edge_plan/break_run_forward/read.json`).
- **Wiring check with no outcome shown** (`dry`, sessions 2026-12-01..04): 7 trades found; on 2026-12-03 and 2026-12-04
  the break bars and sides are the ones the live service reads from the app's bars (10:57 and 10:31 long; 10:08 and 13:07
  short).
- **Card:** "Break and run" in Leads to watch (Models; `scripts/lib/leadsWatch.mjs`, history numbers read from the result
  file, forward counts from the blind counts key `breakRun`), with its next-step tree. It shows after the next nightly
  build of `learning_monitor.json`.
- **Weekly review:** section 3b of `scripts/lib/sim1RosterReview.mjs`: two readings a session, every break has its row;
  FAIL flags `br_reader` / `br_unlinked`. Blind registry: `breakRun` and the four Sim1 types (and the strong open's two).
- **DONE 2026-12-06 (user: 'Yes on 1'):** the nightly line is in `scripts/run_daily_calibration.sh`, right after the strong open's log. Text as planned then:
- (was: not done, the user's call) the nightly line in `scripts/run_daily_calibration.sh` (a script cron runs), right after
  the strong open's log: `scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore
  scripts/edge_plan/break_run_forward.py log`. Until then the log is run by hand in a session.

## 11. The order rule changed 2026-12-07: order on the complete break bar (user: "Do the sim1 break trade fix")

**What was wrong.** The first live break (2026-12-07, overnight range, break bar 09:30) was detected at 09:31:21 and logged
`SKIPPED_NO_NEXT_BAR`: no order. Cause, measured twice that day (16 bars: 09:34-09:36 and 11:21-11:27): the app's bar table
shows a one-minute bar only AFTER its minute has ended, 5.5 to about 10 seconds later; the forming minute is never visible; no
bar changed after it was first seen. The rule of section 5 ("an order needs the entry bar itself") therefore could never be
met: the entry bar appears about 67 s after the tested entry, past the 30 s freshness limit. As wired, no break could be ordered.

**The change (one rule, one switch).** `BREAK_RUN_ORDERS.orderOnBreakBar: true`. `decideEntry` no longer skips an event whose
reference is the complete break bar's close (`px_from BREAK_CLOSE`). Every other guard is unchanged and still runs: off, not a
simulated profile, `SKIPPED_LATE` (over 30 s), early close, disarmed, price check, busy, roster. Detection, the 20 s
completeness grace, stop and target arithmetic, the order sweep, the stop placement and the resolver are untouched. Way back:
`orderOnBreakBar: false` and a flat restart (every break is then logged with its SHADOW row, not ordered).

**What it means for the trade.** The market order goes out about 20 to 22 seconds after the tested entry (the break bar ends at
m+1:00 and is treated as final at m+1:20), with stop and target measured from the break bar's close in place of the entry bar's
open. Sim1's stated job for this trade is to measure entry time and fill gap (section 8): this is now the gap being measured.

**Limits recorded (none a blocker on a simulated account; review J228 agrees):**

1. The price check is empty on this path: the reference and the newest bar close are the same bar, so `SKIPPED_PRICE_CHECK` can
   only catch a missing close. Price can move for about 21 s before the fill while stop and target stay anchored to the
   reference. Worst case, a fill already past the stop level: `protection.js resolveStopPrice` keeps the stop DISTANCE and
   measures it from the real fill (checked in code, not assumed).
2. The resolver counts the whole entry bar (`resolveSetups.js`: `ts >= fired_at`), so a stop or target touched in the ~21 s
   before the fill closes the row and `sweepExits()` flattens a position that never traded that price. Rare (the stop is a
   quarter of the range away), most likely on 09:30-09:34 breaks. Count such rows at each review (`resolved_at = fired_at`).
3. The 20 s grace rests on 16 bars of one day. Not shortened until more days are measured (a shorter grace cannot bring the
   entry bar back in time anyway; it would only cut the lag from about 21 s to about 10 s).

**Checks (2026-12-07, before any restart).** `node scripts/test_break_run_orders.mjs`: 7 checks pass (new: a fresh break-bar
event ends LINKED / ACTIVE with one sweep; break-bar path keeps every other guard; the switch off, in the unit cases and
through the whole loop). The test's database loop no longer touches real rows (root 'ZZ', ids above a baseline, one rolled-back
transaction): the day's first real BREAK_RUN row had made the old version un-runnable. `scripts/test_sim1_trade_roster.mjs`:
12 checks pass. Order-path harness: the BREAK_RUN scenarios pass; ONE unrelated scenario (J146 9, overnight profit lock) failed
twice, cause found: its made-up bar was exactly 5 minutes old, past the stale-feed limit that applies only while the futures
feed is open, so it fails in market hours and passes at night and on weekends; the scenario's bar was moved to 4 minutes.
`scripts/test_invariants.mjs`: block [26] (BREAK_RUN_ wiring) ok; its 137 failures are data alerts on other setups (missing or
frozen stop rows and the like), none on this trade. Outside review-only pass J228 (Gemini Hydrogen High,
`scratch/hydrogen_queue_reports/J228.md`): SAFE TO DEPLOY, no required fix; claims re-checked by me: `BREAK_CLOSE` only when the
break bar is the newest bar; an inverted stop is re-measured from the fill; the market-entry feed gate allows a bar up to 15
minutes old; the switch is read in one place. Its optional test case (the switch off through the whole loop) was added.

**Live since the 2026-12-07 12:16 ET flat restart (the user's go: 'Yes to 1 and 2'; one server process, broker connection live, reconcile clean, the Sim1 switch re-armed itself).** FIRST ORDER VERIFIED 2026-12-07 12:34: the first-hour low broke on the 12:33 bar (close 26,402.50); the order went 12:34:20, 20 seconds after the tested entry; filled short 1 at 26,383.25; one working stop; broker position -1 = expected -1; reconcile clean. The fill was 19.25 pts past the break bar's close, 28% of the 69.25-pt stop distance (ONE fill; the yardstick of section 11 is the median at 20 fills). After it: on the next break confirm an ACTIVE row, an order, a fill and
exactly one working stop; a skipped break must still write its SHADOW row (cv-127); then resolve OPEN_DECISION
`break_run_sim1_no_order_feed_one_minute_late_20261207`.

**Next steps.** Entry time and fill gap are read at the Saturday reviews (counts, entry time, fill gap only: the stream is
blind for P&L until its one read, section 8). If the fill gap's median is over a quarter of the stop distance at 20 fills:
measure the feed's arrival on those days and shorten the grace. If orders still do not go out on a fresh break: the state
written on the event row says which guard refused; fix that guard's input, not the guard.

## 12. The prior-close filter on LONGS (built 2026-12-08; user: "Ok go"; register row 391)

- **Rule:** a LONG break is not ordered when its broken high sits at most 0.16829 x ADR20 above the prior trade date's last close (`BREAK_RUN_ORDERS.longPriorCloseFilter`, `longMinAbovePriorClose`). Shorts unchanged. Evidence: row 390 (2016-2025: -6.48 vs +53.87 a trade) and row 391's one 2010-2016 look (look 1058, CONFIRMED: -24.05 vs +66.49, p 0.0005, both halves, both ranges, ES). Not checked on the months after 2025-05-16 (spent).
- **Reading:** ADR20 = the mean full-session high-low of the 20 trade dates before (18:00-16:59 ET; the contract with the most bars each day), the research `quiet_wakeup.adr20`; prior close = that trade date's last bar. `priorDays()` reads `price_bars_primary` with both time bounds once a day (about 1.5 s, cached per trade date). Fail-closed: fewer than 20 dates, the prior day on another contract (a roll), or a failed read = `SKIPPED_NO_PRIOR_CLOSE`.
- **Where:** `decideEntry`, after the busy check and before the roster check; every skip writes its SHADOW twin (`GUARD_SKIPPED_PRIOR_CLOSE` / `GUARD_SKIPPED_NO_PRIOR_CLOSE`) and a log line with the reading.
- **Parity:** on the 61 long breaks of 2026-09-01..12-07 the live reading equals the research reading (largest difference 0.002 ADR20, no break on the other side of the cut-off). Tests: `scripts/test_break_run_orders.mjs` 8/8 (new: every branch of the filter, the switch, the roll and fewer-than-20 cases, a failed read, the whole loop on the real schema rolled back); order-path harness 96 passed, 0 failed (the order path itself is unchanged).
- **The judged record is unchanged:** the paper log (row 328) is rebuilt from bars and keeps every break; its read on 2027-01-18 judges the trade as registered. The filter's own forward record = the SHADOW rows plus row 389's `place` tag.
- **Interactions:** a skipped long holds no position, so an opposite-direction entry (the strong open short at 09:59, a first-hour short break) is no longer blocked by it; this moves Sim1 closer to the tested book (the two ranges were tested independently). Not on the B0 replay: the main model is on paper and break and run is a roster trade outside it.
- **Off:** `longPriorCloseFilter: false` + a flat restart.
