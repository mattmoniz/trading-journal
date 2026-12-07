# J230 (Gemini Hydrogen High): REVIEW ONLY, before a restart. A new LOG-ONLY live watch flag (no order path)

Nothing here trades. The code is written and tested but NOT running: it starts with the next server restart. You are asked to find what is wrong
with it before that restart. Do not edit any file except your report. Do not run anything that touches the database or the live server.

## What it is (register row 367; plan `docs/TPO_VALUE_EDGE_PREREG_20261207.md` section 13)

The trader asked for "a live watch flag on the Models tab that marks each test of the day's edges with its number (log only, no orders)". It follows
register row 366 (same plan, section 12), a test on 2016-2025 that asked whether waiting for the 2nd / 3rd test of a known edge and reading the tick
volume gives a fade entry: NOT SHOWN (the edge held 48.6 / 48.0 / 47.6 / 44.5 in 100 on its 1st / 2nd / 3rd / 4th-or-later test). The flag is a
learning aid: it shows, live, which edge is being tested and which test it is. It is also the only fair forward check of the untested lean "from the
4th test on the edge gives way", which needs about 670 fourth-or-later tests, about 4.8 years (plan 13.4).

## The pieces (all new unless said)

- `scripts/edge_plan/edge_test_watch.py`: the logger. `pipeline()` runs row 366's own functions (`edge_retest.find_all` -> `tests`,
  `tpo_value_edge.day_table` / `edges_for`, `failed_breaks.refs`) on the prior sessions from the nightly stitched minute file plus today's minutes
  from the app's bar feed (`feed()`); today's partial session is marked usable so those functions list its edges. `walk()` is `edge_retest.tests`'
  walk plus the live state (open / pending / gave way), asserted equal to `edge_retest.tests` on every pass. `one_pass()` builds the card and the
  rows; `log_stage()` writes them (`edge_test_log`, `edge_test_days`, ON CONFLICT DO NOTHING for the test rows) and merges key `edgeTests` into
  `public/learning_monitor.json` through `scripts/lib/monitorFileMerge.mjs`. `rebuild_logged()` rebuilds a logged day from the stitched file on a
  later day and stores how many tests differ. Checks: `selftest`, `replay`, `feedparity`.
- `scripts/edge_plan/edge_retest.py`: one constant added (`NAME`, the plain edge names). Nothing else changed.
- `server/services/edgeTestWatch.js`: the driver. One pass a minute 09:31-16:02 New York on weekdays, one child at a time, 50 s hard timeout.
  Wired in `server/index.js` next to `startBreakRunOrders()`. Tests `scripts/test_edge_test_watch.mjs`.
- `scripts/migrate_edge_test_log_20261207.mjs`: the two tables (already created, empty).
- The card: `edgeTestsBox()` in `server/public/quick-check.html` and `src/components/dashboard/EdgeTestsSection.jsx` (mounted in
  `src/views/LearningMonitorView.jsx`).

## Results of my own checks (you do not need to re-run the last two)

- `scratch/.venv/bin/python -I -W ignore scripts/edge_plan/edge_test_watch.py selftest`: 3,605 cases pass (5 hand cases; on 300 random walks the
  prefix property: a longer prefix never changes an earlier test, and the state only moves one way).
- `node scripts/test_edge_test_watch.mjs`: 16 checks pass (the child is stubbed).
- `feedparity` on the last 10 stored sessions: 0 differing prices in the minutes both sources hold; the same numbered tests from both on all 9
  sessions that had one (one date was a holiday).
- `replay` (20 stored sessions, each cut at 18 clock times: the pass as of the cut must list exactly the whole-session run's tests whose entry bar is at or
  before the cut): still running when this brief was written; its result goes into plan section 13.7.
- Frontend lint clean, build passes.

## What I want you to attack

1. **Causality.** Can a row stored at pass time t be different from what a pass at a later time would compute for the same test (the "frozen at
   its first insert" claim)? Is `walk()`'s pending / gave-way rule right at exactly 30 minutes? Is there any use of a bar that has not ended?
2. **Marking today usable** (`T.loc[day, 'usable'] = True` in `pipeline()`): can it change today's ADR20, today's edges or an earlier session's
   numbers versus the plain research run? Read `screen_lib.sessions`, `failed_breaks.refs`, `tpo_value_edge.day_table`. The volume floor of 1 in
   `feed()`: is my claim right that a session's own value area is never used for its own edges?
3. **Failure modes.** A stale stitched file, a contract roll day, a half day (the research leaves out sessions under 300 cash bars; the live log
   keeps them and the read is meant to drop them), the database down, the feed behind, a hung child, low memory, the shared JSON file being
   rewritten by another writer. Which of these fails silently?
4. **Server safety.** Can `edgeTestWatch.js` throw into the server, leak children, or overlap passes? Is there ANY path from this code to an
   order, to `active_setups`, or to anything a trading decision reads?
5. **The card.** Any historical number typed by hand instead of read from the saved result? Any wording a trader could take as a signal to trade?
6. **The forward read rule** (plan 13.4 to 13.6): is anything in it unfair, or a way to peek early?

## Rules

- Read-only. You may run ONLY these two commands: the `selftest` line above and `node scripts/test_edge_test_watch.mjs`. Do NOT run the stages
  `log`, `dry`, `replay`, `feedparity`, `counts` (they use the database), no SQL, no curl to the server, no restart, no git commands that write.
- Do not open anything under `scratch/onoff_journal/`, `public/regime_forward.json`, `scratch/edge_plan/break_run_held_back/` or any forward-test
  result file. Do not read market data files.
- Write your report to `scratch/hydrogen_queue_reports/J230.md`, at most 70 lines: a verdict line first (SAFE TO DEPLOY / FIX FIRST), then
  required fixes (each with file, line and why), then optional points. Say plainly what you did not check.
