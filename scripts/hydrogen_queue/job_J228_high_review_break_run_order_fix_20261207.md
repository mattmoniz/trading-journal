# J228 (Gemini Hydrogen High): REVIEW ONLY, before a restart. One rule change in the simulated-account break trade's order path

The account is a SIMULATOR (Sim1, fake money). Nothing here touches a real-money account. The change is written and unit-tested but NOT deployed.

## What happened

`server/services/breakRunOrders.js` sends a MARKET order when NQ first breaks the overnight range or the first-hour range ("break and run"). The tested
entry is the open of the bar AFTER the break bar. The service was written to order only once that entry bar is visible (`px_from NEXT_OPEN`).

Measured today on the live feed (two samples, 16 bars): the app's bar table shows a one-minute bar only AFTER its minute has ended, 5.5 to about 10
seconds later; the forming minute is never visible; a bar never changed after it was first seen. So the entry bar cannot be seen until about 67 seconds
after the tested entry, past the freshness limit (`maxAgeSec` 30). Today's first live break was logged `SKIPPED_NO_NEXT_BAR`, no order. As wired, no
break can ever be ordered.

## The change (the trader said: "Do the sim1 break trade fix")

`git diff -- server/services/breakRunOrders.js scripts/test_break_run_orders.mjs` shows all of it. In short:

- New config key `orderOnBreakBar: true`.
- `decideEntry`: `px_from BREAK_CLOSE` (the break bar is complete, the entry bar has not arrived) is no longer skipped when that key is true. Every
  other guard is unchanged and still runs: off, not-simulated, `SKIPPED_LATE` (`late_sec` or `age_sec` over 30), early close, disarmed, price check,
  busy, roster.
- Nothing else: `detectBreaks`, `completeGraceSec` (20), stop / target arithmetic, the order sweep, the stop placement, the resolver are untouched.

Effect: a break bar of minute m is complete at m+1:20 (ends m+1:00, plus the 20 s grace), so the market order goes out about 20 to 22 seconds after
the tested entry, with stop and target measured from the break bar's CLOSE in place of the entry bar's open.

## Read

- `server/services/breakRunOrders.js` (all, 275 lines) and the diff above
- `scripts/test_break_run_orders.mjs` (the unit cases and the rolled-back database loop)
- `docs/BREAK_RUN_SIM1_DESIGN_20261205.md` sections 3, 4, 5 and 9
- `server/services/resolveSetups.js` lines 430 to 475 (the branch that scores the trade on bars: note `ts >= fired_at`)
- `server/services/sierraChart/orderSweep.js` and `server/services/sierraChart/reconciliation.js` only as far as needed for questions 3 and 4

## Questions (at most 110 words each; cite function names and line numbers; say "None found" when that is the answer)

1. **Wrong or stale reference.** Any path where the new rule sends an order on a break that is not fresh: a restart, a catch-up after an outage, a
   feed that stalls and then delivers several bars at once, an old event row, a break bar that is not the newest minute? Check the arithmetic of
   `late_sec`, `age_sec`, `firedAt` and `isComplete`.
2. **A bar seen before it is final.** The 20 s grace is the only protection against acting on a break bar the feed later revises. Given the
   measurement (arrives 5.5 to 10 s after its minute, never changed after), is 20 s enough, too much, or should it be left alone until more days
   are measured?
3. **The price check is empty on this path.** `priceMismatch` compares the reference with the newest bar close; on the new path both are the break
   bar's close, so it can only catch a missing close. Price can move for about 21 s before the fill, and the stop and target stay anchored to the
   reference. Is a live-price check REQUIRED before deploying this on a simulated account whose stated purpose is to measure entry time and fill
   gap, or is "measure the gap first" acceptable? What is the worst case (for example a fill already beyond the stop level)? Does the order path
   handle a stop that is through the market when it is placed?
4. **The resolver counts the whole entry bar.** `resolveSetups.js` walks bars with `ts >= fired_at`, so the entry bar's first ~21 s (before the
   fill) count: a stop or target touched there closes the row and `sweepExits()` flattens a position that never traded that price. Is this a blocker
   on a simulated account, a limit to record, or wrong in a way I have not seen? The same holds, by about 3 s, for the path as first designed.
5. **The switch.** Is `orderOnBreakBar: false` a complete way back to the old behaviour? Is the key read anywhere it could be undefined (tests pass
   a spread copy of the config)?
6. **The tests.** Do the changed unit cases and the database loop (root 'ZZ', rows above a baseline id, one rolled-back transaction) really prove
   the new path and leave no real row touched? Anything they can no longer catch that the old version caught?
7. **Design.** Is ordering on the complete break bar the right minimal fix, or is there a clearly better one of the same size (for example a
   shorter grace, or anchoring stop and target to the fill)? Name it only if it is safer, not just different.

Finish with exactly one line: `J228: SAFE TO DEPLOY` or `J228: DO NOT DEPLOY`, then (if any) a numbered list of REQUIRED fixes, then (separately)
optional ones.

## Rules

- READ ONLY. You may run `git diff` on the two files and `node --check` on them. Do NOT run any test or script, do NOT query the database, do NOT
  call any local HTTP endpoint, do NOT restart anything.
- Do NOT open anything under `scratch/edge_plan/`, `scratch/onoff_journal/`, `reports/sim_forward_reads/` or `public/`, and no parquet or data file.
- Do NOT edit any file in the repository. Write ONE file only: `scratch/hydrogen_queue_reports/J228.md`. Do not start other agents or jobs.
- Length cap: 900 words in total.
