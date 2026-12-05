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
  **First live session: Mon 2026-12-07.** It is judged on: 10 clean Sim1 trades in a row, the nightly paper log not WEAKER, the
  push count not GONE.
- **Level fades are log-only on Sim1** since the restart at 14:18:26 today (`SIM1_FADE_LOG_ONLY` in
  `server/services/setupEligibility.js`, reason `GUARD_FADE_LOG_ONLY`, register row 316). The 13 forward-test types still trade.
  No market session has run with it yet: Sunday 18:00 is its first.
- **Every library trigger has now been judged on ten years of bars** (rows 310, 317, 318; 28 cells in round 2): none joins the
  good list. One has no verdict (stack volume break, see W2).
- **Sierra's order link is DOWN** (connect timeouts to 172.27.192.1:11199 since 11:32 today). Sim1 reads DISARMED and re-arms
  itself only when the link reconnects and reconciles clean. Only the user can bring Sierra back.
- **Two Opus review agents were started at 15:58** (the live fade gate; the row 318 research code). Their findings and what was
  done about each are in section 6 of this file. If section 6 still says "pending", they had not reported when this was written.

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

**T1. Sierra link, before Sun 2026-12-06 18:00.**
`journalctl --user -u trading-journal-server.service --since "-10 min" --no-pager | grep connectionManager | tail -2` and
`curl -s localhost:3002/api/sierra-chart/summary | head -2`. If it still says DISARMED or `connect failed`: tell the user at the
top of your first message. Nothing else you can do. If it says ARMED: note the time it reconnected.

**T2. The fade gate's first session, any time after Sun 18:30 and again Mon after 16:00.**
`node scripts/handoff/check_fade_gate_live.mjs '2026-12-06 18:00'` (counts only).
- `RESULT: PASS` and "converted by this gate" above zero by Monday evening = working (about 12 fades a week used to trade).
- `RESULT: FAIL` = a log-only fade got an order. **STOP**: report the setup ids it prints. The kill switch is
  `SIM1_FADE_LOG_ONLY.enabled = false` plus a restart, which is the user's call.
- A WARN ("origin ACTIVE with no entry order"): look at those rows' `status` and `suppression_reason`, report, do not fix.
- Also confirm fades still LOG: "LOG-ONLY fades: rows" must not be 0 after a full session (cv-127). Zero = the detector stopped
  writing rows, which is a defect to report.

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

**T5. A forward read is nearly due.** `GLOBEX_VWAP_FADE_SHORT` had 58 filled-and-resolved trades at 13:27 on 12-05 against a read
at 60. When the count reaches 60: **STOP and tell the user it is due.** Its rule is frozen (keep if mean P&L > 0 with the 90%
day-block interval above zero and still positive without the 5 best days; otherwise back to SHADOW). The read is one-time and
the user decides when; do not peek before or after.

## 4. Work queue (after the checks, in this order)

**W1. Finish what the reviews found.** See section 6. Anything marked OPEN there comes first. A fix to live order code is a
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
- Whether to rebuild the level table for the stack volume break (W2).
- Row 314's next test: using the round-time push as a timing rule for entries already taken. It needs the user's go because it
  reads held-back trades.
- A release calendar (row 315 could not test scheduled announcements properly without one).
- The weekly research run: the user said "Ignore the weekly runs for now". Do not raise it again unless asked.
- Lucid plan facts, a readiness tag and a scorecard for the 10 clean trades: offered, not yet asked for.

## 6. Opus review findings (filled in by the session that started them)

PENDING at the time of writing. If this still says pending, the two reviews did not report before the previous session ended:
run them again only if the user asks.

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
