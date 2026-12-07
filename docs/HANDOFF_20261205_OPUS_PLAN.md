# Handoff plan for an Opus session (written Sat 2026-12-05 by the Fable session)

You are picking up a trading-research project mid-stream. The user asked the previous session to "set up a plan for opus to carry
on later". This file is that plan. It is written so that you can execute it without the earlier conversation.

**How the work is split.** The design decisions below are already made and written down ("frozen"). Your job is to run the checks
on time, verify, keep the books, review, and report plainly. You are not asked to invent new tests, change a frozen rule, or change
live trading logic on your own judgement. Where a step says **STOP**, stop and tell the user what you found and what you recommend.

**Read in this order:** `CLAUDE.md` (loaded for you), the top six entries of `docs/OPEN_THREADS.md`, then this file. The memory
index is loaded too; the entry "leads map" is the state of the research.

## 1. Where things stand (Sat 2026-12-05 16:05 New York time)

- **Goal (user's words):** "a tradeable edge... $100 a day is fine"; "a basehit and an occasional home run when it works".
  Everything trades on **Sim1, a simulated account**. The user has no prop or evaluation account yet.
- **The good list is one setup: the strong open** (`STRONG_OPEN_LONG` / `_SHORT`, register row 304). At 09:59 it reads the
  opening half hour; on a one-sided open it enters at market before 10:00:00 with one stop, and exits on stop, target or 11:59.
  **First live session: Mon 2026-12-07.** It is judged on (changed 2026-12-06): 40 to 60 live Sim1 trades with measured costs (10 clean in a row = the plumbing check only), the nightly paper log not WEAKER, the
  push count not GONE.
- **Level fades are log-only on Sim1** since the restart at 14:18:26 today (`SIM1_FADE_LOG_ONLY` in
  `server/services/setupEligibility.js`, reason `GUARD_FADE_LOG_ONLY`, register row 316). The forward-test types that are on Sim1
  still trade (7 of the 13; 4 of them are fades). No market session has run with it yet: Sunday 18:00 is its first.
- **Every library trigger has now been judged on ten years of bars** (rows 310, 317, 318; 28 cells in round 2): none joins the
  good list. Row 318 was re-run after the review with three corrections and did not change. One setup has no ten-year verdict
  (stack volume break, see W2 and section 7).
- **Sierra's order link is DOWN** (connect timeouts to 172.27.192.1:11199 since 11:32 today). Sim1 reads DISARMED and re-arms
  itself only when the link reconnects and reconciles clean. Only the user can bring Sierra back.
- **Two Opus reviews ran on 12-05** (the live fade gate; the row 318 research code). Their findings, what was checked and what
  was done are in section 6. Two items from them are open and wait on the user.

## 2. Lines you do not cross without the user's own words in your session

1. **No restart, no re-arm.** A restart needs the user's go and a truly flat account; use
   `systemctl --user restart trading-journal-server.service`, never `./restart.sh`. Never arm Sim1 yourself.
2. **No held-back data.** Bars after 2025-05-16 are held back for one-time tests; 2010-2016 is a vault. Any read of either needs
   the user's go for that specific use. The 2011-2016 look of family `good_list_r2b_20261205` is unspent: do not spend it.
3. **Blind streams: counts only, never P&L.** This covers the 13 types in `SIM_FORWARD_TEST` (note it includes
   `MAJOR_PIVOT_DEFENDED_BREAK_SHORT`), the `open_half_hour_forward` paper log, and the `STRONG_OPEN_*` rows (entry time and
   fill gap only). Do not select `actual_pnl`, `ride` or `gross_pts` for them, not even "just to check".
4. **Git:** never `git commit -a`. `git add` exact files, then `git diff --cached --stat`. Six modified data files stay
   uncommitted (they are listed in memory "NEVER git commit -a").
5. **No change to a scheduled job or to a script cron runs.** No new agents unless the user asks. Gemini is paused.
6. **Before any script reads outcomes,** it logs a look in the ledger, and a new test is registered first (plan, look, claim,
   register row, index). If a task here would need that and does not say how, **STOP**.
7. **Clock times** come from `date`, never from memory. DB access: read the password from `.env` (CLAUDE.md shows how).

## 3. Time-bound checks (do these first; each is read-only)

**UPDATE 2026-12-05 17:18: Sim1 now trades a short roster (register row 319, `docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md`).**
Only `STRONG_OPEN_LONG` / `_SHORT` and `GLOBEX_VWAP_FADE_SHORT` send Sim1 orders; every other setup logs. Live from the flat
restart at 17:17:47. This replaces "Sim1 trades the main model" everywhere below. Extra check, with T2: after Sun 18:30 and
again Mon after 16:00 run `node scripts/sim1_roster_weekly_review.mjs --at '2026-12-07 12:00:00' --no-flags --no-file`
(counts only): no line may say NOT ON THE ROSTER and the bench must be non-zero. At T3 the strong open's entry is now a plain
MARKET order (`client_order_id` E<id>, no trailing C): the collar no longer applies to it. The Saturday 08:00 cron writes
`reports/sim1_roster_review_<week end>.md` and raises a pending decision on a FAIL or READ DUE. The roster's joining and
leaving rules are in the design's section 5; do not add or drop a setup from a week's counts.

**T1. Sierra link, before Sun 2026-12-06 18:00.**
`journalctl --user -u trading-journal-server.service --since "-10 min" --no-pager | grep connectionManager | tail -2` and
`curl -s localhost:3002/api/sierra-chart/summary | head -2`. If it still says DISARMED or `connect failed`: tell the user at the
top of your first message. Nothing else you can do. If it says ARMED: note the time it reconnected.

**T2. The fade gate's first session, any time after Sun 18:30 and again Mon after 16:00.**
`node scripts/handoff/check_fade_gate_live.mjs '2026-12-06 18:00'` (counts only).
- **Working looks like this:** "LOG-ONLY fades: rows" well above zero (fades are still being logged), "with an ENTRY order 0",
  `RESULT: PASS`. The line "relabelled by this gate" will normally read **0** and that is correct: with the roster empty a fade
  is logged SHADOW and used to reach Sim1 only by being promoted; the gate refuses the promotion without rewriting the row.
- `RESULT: FAIL` = a log-only fade got an order. **STOP**: report the setup ids it prints. The kill switch is
  `SIM1_FADE_LOG_ONLY.enabled = false` plus a restart, which is the user's call.
- "LOG-ONLY fades: rows 0" after a full session = fades stopped being written at all (cv-127): a defect, report it.
- "FORWARD-TEST fades" should still show rows and some entry orders (those four types trade on purpose).
- To say WHICH fades the gate removed, use the replay, not the reason string:
  `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/fire_sim/fade_log_only_replay.py describe` (read its header first).

**T3. First live strong open, Mon 2026-12-07 09:58-10:05.**
`journalctl --user -u trading-journal-server.service --since "09:58" --no-pager | grep openHalfHour` should show
`reader started` at 09:58:30 and a `reader finished` line. Then, counts and times only:
`SELECT id, state, action, dir, fired_at, setup_id, link_status FROM open_half_hour_events WHERE trade_date = '2026-12-07';`
- `action` NO TRADE: nothing more to check; say so. Most days are no-trade days.
- LONG or SHORT: `SELECT id, setup_type, status, origin_status, fired_at FROM active_setups WHERE id = <setup_id>;` and
  `SELECT purpose, order_type, status, submitted_at, avg_fill_price FROM order_placements WHERE setup_id = <setup_id> ORDER BY id;`
  Clean = one MARKET ENTRY submitted before 10:00:00, exactly ONE working STOP, exit by stop, target or 11:59. Report entry
  time and fill gap. Do not report its P&L.
- If the link is down (T1) there will be an event row and no order: report it as "would have fired, Sim1 disarmed".

**T4. Monday night or Tuesday morning.**
`scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_live.py check 2026-12-07`
and `SELECT root, trade_date, is_event FROM open_half_hour_forward WHERE trade_date = '2026-12-07';` (NQ and ES rows expected;
RTY bars were lagging on 12-05). Health item `openHalfHour` should be OK on the phone page's Health tab.

**T5. A hidden-result read is two fills away.** `node scripts/handoff/forward_test_counts.mjs` prints every stream's count (the
app's own counter; counts only). `Globex VWAP fade short` stood at 58 of 60 on 12-05. When its line shows `READ DUE`:
1. THE GO IS ALREADY GIVEN (user, 2026-12-05 17:34 ET: "Go", quoting "Your go for the Globex VWAP fade short's one read when it
   reaches 60 fills"). It covers this one read of this one stream, nothing else. Do not ask again; run step 2 when the line shows READ DUE.
   A starter exists (`scripts/handoff/fade_short_read_when_due.mjs`, one attempt ever, raises the pending decision `gvfs_forward_read_result`); its crontab line WAS INSTALLED 18:10 on the user's ask (first try: NOT
   installed (the permission check refused it; the user's one command is in `docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md` section 12). If `crontab -l` shows it, the read runs by itself.
2. On the go: `node scripts/handoff/sim_forward_read.mjs GLOBEX_VWAP_FADE_SHORT --user-go "<the user's words>"`. The script was
   written before any of that stream's P&L was seen. It refuses below 60, refuses a second run, logs its ledger look first, prints
   the verdict by the frozen rule (KEEP ON SIM1 if the mean is above zero, the 90% day-block interval is above zero and the
   total is still positive without the five best days; otherwise BACK TO SHADOW), saves `reports/sim_forward_reads/`, and
   records the claim. `--dry` shows the gate without reading.
3. Report the verdict. BACK TO SHADOW means taking the type off the Sim1 roster and out of `SIM_FORWARD_TEST` (it then falls under
   the fade gate): a live change. THE GO FOR IT IS ON FILE (user, 2026-12-05 18:15: 'Lets give it a go now', after I offered: if it says back to log-only, take it off at the next flat moment): do it at the next flat
   moment, restart included, by the steps in `docs/SIM1_TRADE_ROSTER_DESIGN_20261205.md` section 12. The go covers only that. Commit the result file and update `OPEN_THREADS`.
The script covers this one stream only. For any other stream nearing its read: **STOP** and tell the user (each has its own
start time and rule to check against `docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md` first).

## 4. Work queue (after the checks, in this order)

**W1. Finish what the reviews found, only on the user's go.** Section 6 lists two OPEN items; both change live order code. A fix to live order code is a
three-step job (hr-031): say what you will change and why, make the change with a test in `scripts/test_*.mjs`, then a
review-only read of your own diff. It goes live only at a restart, which is the user's call. Judge any gate change on the
combined replay (hr-073, `docs/TRADE_PREVENTION_REGISTER.md`).

**W2. Stack volume break: the one library setup with no ten-year verdict.** State as of this writing is in section 7 (the
previous session read its own five-month record). The ten-year test needs the app's full daily level table (59-77 levels a day)
rebuilt for 2016-2025 from `scripts/compute_levels.js`, which reads the database, not files. That is a build of several hours with
many ways to drift from live. **Do not start it on your own.** If the user asks for it: write the plan first as a new section in
`docs/GOOD_LIST_R2B_PREREG_20261205.md` (sub-batch B2c, same recipe and survivor rule as section 1 there), and check your level
table against the app's own `level_prices` rows for the recent months before scoring anything (names and prices, no outcomes).

**W3. Weekly upkeep the stop hook will ask for:** `node scripts/check_research_organized.mjs`, `.claude/hooks/check-docs-drift.sh`,
and `docs/OPEN_THREADS.md` updated before your session ends (strike what you resolved with "Resolved <date>").

## 5. Waiting on the user (raise these once, at the top of your first report; do not act on them)

- Bring Sierra back up (T1).
- ~~The go for the Globex VWAP fade short's one read once its count shows READ DUE (T5).~~ GIVEN 2026-12-05 17:34 ("Go"); run it at READ DUE.
- The two open review items in section 6 (a per-row trace for the fade gate; tightening its exemption). Both need a restart.
- Whether to rebuild the level table for the stack volume break (W2).
- Row 314's next test: using the round-time push as a timing rule for entries already taken. It needs the user's go because it
  reads held-back trades.
- A release calendar (row 315 could not test scheduled announcements properly without one).
- The weekly research run: the user said "Ignore the weekly runs for now". Do not raise it again unless asked.
- Lucid plan facts, a readiness tag and a scorecard for the 40 to 60 live trades (was: 10 clean trades; changed 2026-12-06): offered, not yet asked for.

## 6. Opus review findings (two review-only passes on 2026-12-05; every point was checked before acting; written 16:17)

**A. The live fade gate** (full table: `docs/FADE_LOG_ONLY_REPLAY_PREREG_20261205.md` section 8). Safe to run: no path lets a
log-only fade get a Sim1 order.
- DONE: the account replay's "as of" line now applies the refusal from its date (`scripts/fire_sim/unified_account.py`); three
  harness scenarios run with the gate off so they test what they name (harness 92 of 92, fade suite 4 of 4); the T2 check and
  the docs say what the gate really does.
- OPEN, the user's call (both flagged; `node scripts/flag_decision.mjs --list`):
  1. `fade_gate_silent_refusal_trace_20261205`: the gate leaves no per-row trace of the fades it removed. Proposal: one
     `gated_candidates` row per fade that would otherwise have been promoted. Live order code, so W1's three steps and a restart.
  2. `fade_gate_exempts_sim1_false_types_20261205`: the exemption also covers four forward-test fades that are switched off Sim1.
     Harmless while the roster is empty. A one-line tightening if the user wants it.
- Expected, not a defect: the B0-versus-Sim1 parity report lists the 21 fade orders of 11-25..12-04 as Sim1-only.

**B. The row 318 research code** (`docs/GOOD_LIST_R2B_PREREG_20261205.md` sections 11 and 12). Nothing faked the results. Three
places where a cell was not what live fires were corrected and re-run (look 926): the failed auction evaluated from 11:00 as
live does; one open pivot-break row per date and direction; pivots ended at a contract switch. **No verdict changed.**
- Logged, not fixed: `getNqRollWeekDates` returns no roll week for a contract month that starts on a Friday
  (`docs/KNOWN_ISSUES.md`, flag `roll_week_dates_empty_for_friday_months_20261205`). No live effect before 2028-09.

## 7. Stack volume break: its own record so far (read 2026-12-05 16:04, look 925)

132 resolved real rows on 57 days since July 2026, all in cash hours: -$3.04 a trade per MNQ [90% -17.03, +11.91]; long +$9.34,
short -$14.70; last six weeks +$13.11 [-9.84, +36.68]; negative in every slice once the five best days are removed. **No edge
shown.** Full table: `docs/GOOD_LIST_R2B_PREREG_20261205.md` section 10. The previous session's recommendation to the user: do not
spend the hours on the level-table rebuild; let the setup keep logging. To refresh the figures: `node
scripts/edge_plan/stack_vol_own_record.mjs` (it logs a ledger look each run, so run it only when asked or monthly).

## 8. Parked leads (recorded so nobody re-derives them; do not restart without the user)

- **Cash-hours LONG major pivot breaks** (row 318 autopsy): +3.7% of ADR20 over a control with a 12-hour hold, a slice chosen
  after the fact; flat by 16:55 it is nothing since 2023. About 55 fires a year, so no data we have can confirm it within a
  year. The app logs every such row anyway. Its SHORT twin is a blind forward test: never read that one.
- **Monthly open overnight, break side** (row 317): passed on 2016-2025, scored 0.000 on 2011-2016.
- **Round-time clock push** (row 314): real at six round times, about $1.50 per MNQ at an average fill, fading. Not a trade by
  itself.
- **POC rotation join** (row 318): real, about $1.68 a trade before slippage. Too small alone.

## 9. How to report to this user

- Plain, direct answer first; the period attached to every figure ("on 2016-2025", "since 2023"); the most recent stretch beside
  any pooled number, because edges fade.
- Audit before you report. Never hand over a promising number and take it back in the next message.
- Do not roll-call earlier failed tests. Say what was found, what it means for trading, and what is next.
- Before offering any one-time look, state its power and the odds of each outcome.
- Names a person can read at a glance, not internal labels.
