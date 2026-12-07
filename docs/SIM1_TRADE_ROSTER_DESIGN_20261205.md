# Sim1 trades a short roster, everything else logs (DESIGN + PREREG, row 319)

**Written 2026-12-05 16:41 ET, before any code and before any replay number.** Family / claim `sim1_trade_roster_20261205`.
User, 2026-12-05 ~16:25, on the recommendation "the strong open trades; the Globex VWAP fade short finishes its read; every
other setup that can still send a Sim1 order becomes log-only": "Ok lets switch sim1 away from b0 only to these sets up and
review them weekly to make sure positive ev setups are firing in sim1".

## 1. The change

Until now Sim1 traded the main model (B0): every real fire that got through the trade-prevention gates. From this change
Sim1 trades a named roster and nothing else. The main model keeps running on paper (its account replay and the tournament
are unchanged), so it stays the yardstick the roster is compared with.

**The roster (`SIM1_TRADE_ROSTER` in `server/services/setupEligibility.js`, the one list every check reads):**

| Setup | Why it trades | Period of the evidence | It leaves the roster when |
|---|---|---|---|
| `STRONG_OPEN_LONG` / `_SHORT` (09:59 entry after a one-sided opening half hour) | The only setup that held on history it had never seen: +0.098 on 2011 to 2016 (every year positive), +0.089 on 2016 to 2025 | Weaker lately: +0.030 on May 2025 to Dec 2026, and -0.078 on the last six months (51 events) | its paper log reads WEAKER or NEGATIVE, or the 10:00 push count reads GONE (rules frozen in `docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md`) |
| `GLOBEX_VWAP_FADE_SHORT` (LEFT the roster 2026-12-06 22:16 on its read: BACK TO SHADOW; section 12) | Not for an edge shown on history (round 2 read it flat on ten years). It is 2 fills from its one registered read (58 of 60), so it finishes | Sim1 fills since 2026-11-12, result hidden | its read at 60 filled entries: kept or dropped by the frozen rule (A30b), on the user's go |
| `BREAK_RUN_ON_LONG` / `_ON_SHORT` / `_IB_LONG` / `_IB_SHORT` (added 2026-12-05 evening, register row 328; first break of the overnight range from 09:30 or of the first-hour range from 10:30, entry with the break) | Rule (a): the break trade held on history it was not chosen on (register row 325: 2010 to 2016, +20.03 a trade on one MNQ at ADR20 910.4, p 0.019) | 2010 to 2025 joined +22.91 a trade, 14 of 16 years; recent years 2023 -11.5, 2024 +49.4, 2025 +4.0 | its one forward read (60 paper trades or 2027-01-18) says NEGATIVE, or the six-week cap unless the user keeps it (`docs/BREAK_RUN_SIM1_DESIGN_20261205.md` sections 7, 8) |
| `GRIND_UP_LONG` (added 2026-12-06 as a TRIAL, register row 336; long at a second or later higher low in a quiet tape, 10:00 to 15:00, one open position at a time, out 15:55) | The user's word (2026-12-06: 'Can we try this out?', then 'Grind-up only'). NOT rule (a) or (b): it has never passed a test | About +25 dollars an entry on NQ in 2023-03 to 2025-05 and again in 2025-05 to 2026-06, same direction on ES, none passed; flat on 2016 to 2022 (rows 221, 225, 247) | its registered decision read says NOT PASSED (120 logged signals or 2027-06-30), a harm flag plus the user's word, the six-week cap 2027-01-18 unless the user keeps it, or the user's word (`docs/GRIND_UP_SIM1_TRIAL_DESIGN_20261206.md` section 9) |

**Everything else is log-only on Sim1:** the row is still written and still resolves (cv-125 / cv-127), no order is sent.
That covers the day switch's promotions (opening drives, TRT, A / C, VWAP magnets, gap fill, failed auction, sweep
reversals, flushes, POC rotation join, stack volume break and the rest), ODTE ORB, and the other hidden-result forward
tests. The level fades, the tell, the liquidity pull and the overnight order-flow setups were already off.

## 2. Amendment to the hidden-result forward tests (written before the change, no result seen)

Six types of the registered Sim1 forward test stop sending orders now: `STOP_SWEEP_LONG` / `_SHORT`, `OPEN_DRIVE_LONG`,
`IB_HIGH_FADE_SHORT`, `FLOOR_R1_FADE_SHORT_OVERNIGHT`, `PD_LOW_FADE_SHORT`. Nobody has seen any stream's result.

- They stay in `SIM_FORWARD_TEST`, so their results stay hidden in every summary.
- Their filled counts freeze where they are (counts on 2026-12-05: stop sweep 29, floor R1 overnight 12, IB high 4, open
  drive long 4, PD low 0). This is the same treatment the six streams switched off on 2026-11-23 got.
- On 2027-01-04 the six-week cap rule applies as written (`docs/FORWARD_TEST_SIX_WEEK_CAP_AMENDMENT_20261123.md`): under 20
  filled entries is TOO RARE TO JUDGE on the count alone; 20 or more gets the blind futility check that prints only
  CONTINUE or STOPPED. With the counts frozen, only the stop sweep reaches the futility check. A CONTINUE there does not put
  it back on Sim1 by itself: it comes back only by the roster's joining rule (section 5).
- Why now and not at the cap: the same ideas read flat on ten years of bars (rows 310, 317, 318); Sim1 blocks an entry
  against an open position, so a morning fill from one of them can block the strong open at 09:59 (4 of the last 22 days);
  and each extra setup makes the Sim1 account harder to read. The cost is stated plainly: five of the six lose the chance
  to reach a judged read on Sim1.

## 3. Where it is enforced (one predicate, `isSim1RosterLogOnly(type)`)

1. **When the row is created.** `isSimForwardTest` and `isMarketMechanicsSimExempt` return false for a type off the roster,
   so it falls back to the ordinary LIVE_ROSTER gate and is written SHADOW (the roster is empty). Without this the stop
   sweep and the open drive would still be written live through the market-mechanics exemption.
2. **The stand-alone order services.** `odteOrbOrders.decideEntry` writes SHADOW `GUARD_SIM1_ROSTER` as its LAST check (so
   every other skip keeps its own label; a refused first try counts as a try, as the regime gate's does). The tell, the
   liquidity pull and the turn are already demoted at their own source.
3. **The Sim1 switch.** `isPromotableShadowRow` refuses silently (no SHADOW row of an off-roster type is ever promoted);
   `passesSwitchHardSafetyGates` refuses with the reason; `evaluateSwitchDecision` refuses an off-roster type that is
   switch-exempt at once, and any other off-roster type as its LAST check, after the day switch, off-for-the-day, the L1
   gate and the fade gate (a fire another gate holds keeps that gate's reason).
4. **The sweep.** A live row of an off-roster type that still reaches `sweepEntries` is turned into a SHADOW row with
   `GUARD_SIM1_ROSTER` (exempt types included).
5. **The order gate.** `isOrderEligible` refuses an off-roster type first, on a simulated profile, before the kill switch.
6. **The paper account.** `export_sim1_refusals.mjs` marks an off-roster type refused with the roster's reason only when no
   other refusal applies. `unified_account.compute_sim1_refused_mask` uses it in the as-of line (what Sim1 was allowed to
   trade, from 2026-12-05) and NOT in the main line, which stays the main model on paper over the whole window.

Order and precedence (hr-064 / hr-065): the roster is the last block everywhere it shares a function with another gate, and
it reads its own flag, never another gate's reason string. Kill switch: `SIM1_TRADE_ROSTER.enabled = false` and a restart
puts Sim1 back on the main model. Off a simulated profile the roster does nothing (the LIVE_ROSTER gate governs there).

## 4. One order-path fix that ships with it: the strong open enters at market, without the collar

Found by the Gemini Neon review (job J217) and confirmed in the code: every market entry on Sim1 is sent as a limit 8 ticks
(2 points) through the last trade (`MARKET_ENTRY_COLLAR`, live since 2026-11-27). If the price runs more than 2 points
before the order lands, the limit rests; it is turned into a market order only after 90 seconds, and not at all when the
price is more than 8 points away. For the strong open that is the wrong shape: the tested trade is on before 10:00:00, and
the misses would be the fastest pushes in its favour. So `STRONG_OPEN_` entries skip the collar and go as plain market
orders (`COLLAR_EXEMPT_PREFIXES` in `orderSweep.js`). The cost is that the fill is not capped; the weekly review reports the
gap between the 09:58 close and the fill. Every other setup keeps the collar.

## 5. Joining and leaving (frozen now, so the weekly review cannot become a slow peek)

- **A setup joins** only by (a) a pre-registered test on history that holds on a period it was not chosen on, with its
  recent stretch reported beside the pooled figure, or (b) passing its own registered forward read. Never from a good week
  or month on the bench.
- **A setup leaves** by its own frozen rule (column 4 of the table), or on the user's word.
- **The weekly review reports and flags; it never adds or drops by itself.**
- **Trial seats (added 2026-12-06 on the user's word, before any result of the trial was read).** The user may seat a setup that has not met (a) or (b) as a labelled TRIAL. A trial is not evidence and is never called a proven trade: it trades one MNQ, its results stay hidden, its own registered read still decides it, and it ends at the six-week cap unless the user keeps it. A trial is seated only on the user's own word, never from a week's counts and never by the weekly review. First trial: `GRIND_UP_LONG` (register row 336).

## 6. The weekly review (`scripts/sim1_roster_weekly_review.mjs`, card "Sim1 roster" in Models)

One week = Sunday 18:00 ET to Friday 17:00 ET. Counts and status words only; no setup's result is printed.

1. **Only the roster traded.** Every Sim1 entry order of the week, by setup. Any order from a setup off the roster is a
   FAIL (a leak).
2. **The roster did trade.** For each roster setup: triggers, orders, fills, and each miss with its recorded reason
   (opposite position open, disarmed, link down, daily loss limit, stale feed). A trigger with no order and no recorded
   reason is a FAIL.
3. **Execution of the strong open.** Entry time (on before 10:00:00 or not), the gap between the 09:58 close and the fill,
   one working stop. Clean trades in a row toward 10 (the plumbing check), and live trades toward 40 (the bar to pay for an
   evaluation since 2026-12-06: 40 to 60 live trades with measured costs; `docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md`).
4. **Is each roster setup still worth trading.** Its own frozen monitor's status word: the strong open's paper log
   (TRACKING / WEAKER / NEGATIVE) and push count (INTACT / GONE); the Globex VWAP fade short's count toward 60 and READ DUE.
5. **The bench.** Log-only setups with their fire counts for the week and each registered forward test's next read.
6. **The account.** No total is printed (changed while building, before any number: with one or two hidden-result
   setups trading, any weekly total is their own result; the balance is in Sierra). A total comes back when the roster
   holds a setup whose result is open.
7. **Flags.** A FAIL, a READ DUE, or a monitor reading WEAKER / NEGATIVE / GONE raises a pending decision
   (`flag_decision.mjs`), so the next session and the board show it.

Next-step tree (co-022): all green = no action; a leak = find the path and close it the same day; a missed trigger = fix
the cause before the next session; READ DUE = ask the user for the go and run the frozen read once; WEAKER / NEGATIVE /
GONE = the setup comes off the roster by its rule and the user is told; six weeks with no roster trigger at all = check
the reader and the Sierra link, then the trigger rate against history.

## 7. The combined check (trade-prevention register, rule 2)

Runner `scripts/fire_sim/sim1_roster_replay.py`, on the champion's own engine with every live gate in place and the roster
as the lowest-precedence block (`extra_stand_down_ids`). Reported: fires and trades removed, how many another gate already
held (overlap), side effects on roster fires (entries no longer blocked by an opposite position), and the result of the
removed trades as ONE group **outside the hidden-result types** (whole window, last 30 days, since 2026-11-26), with a 90%
day-block interval. The account's after-change total is NOT printed: after the change the paper account holds one
hidden-result setup, so that total would be its own result.

Reading, fixed now. The switch is the user's decision on the ten-year results, and the replay cannot overturn it: a few
hundred trades see only a change of about 2,000 USD or more. If the removed group's interval is **above zero** on the last
30 days (they clearly paid as a group), that is reported at the top and those families are the first candidates for a
registered test under section 5; the switch still goes ahead. More than 10 roster fires changing state as a side effect is
looked at before the restart.

Starvation: every fire still writes its row, so the forward trackers, the day-switch producer and the tournament keep their
feed. The nightly Sim1 step-down gets no new fills for the benched types; its demotions are sticky and nothing reads it for
a roster decision.

## 8. What is not changed

The main model's paper account and the tournament; every hidden-result rule and read date; the strong open's own design
(`docs/OPENING_HALF_HOUR_SIM1_DESIGN_20261205.md`) apart from the collar; real money (nothing here touches it).

## 9. Result of the combined check (look 927 logged 2026-12-05 16:59; final print 17:01)

Counts first (no outcome): 10,667 recorded fires on 107 sessions (2026-07-09 to 2026-12-04); 10,392 are off the roster,
across 273 setup types. The main model takes 344 trades in that window; 313 of them are off the roster (104 from
hidden-result types, 209 from the rest). In the last 30 days that is 58 trades on 22 sessions, about 2.6 a session.

- **The roster removes 313 paper trades.** 10,079 off-roster fires were already held by another gate (day switch 7,994,
  earlier Sim1 refusals 1,497, demotions 379, off-for-the-day 158, opposite position 43, the L1 gate 8). No off-roster
  fire is still taken after the change.
- **Side effects on roster fires:** 6 become trades because no opposite position is in the way any more, 1 stops being
  one. Under the limit of 10 set in section 7.
- **The removed trades outside the hidden-result types, as one group:** whole window -798 USD on 209 trades (-3.8 a
  trade), 90% interval -4,815 to +3,433; last 30 days +209 USD on 51 trades, interval -2,348 to +2,867; since 2026-11-26
  +109 USD on 7 trades, interval -433 to +707. **No clear result either way in any window.** By the reading fixed in
  section 7 nothing there argues against the switch, and no family is singled out for a test.
- The main model's own paper account over the window, for scale: -51 USD on 344 trades, deepest dip -3,731 USD.

**Honest record of the run.** The runner printed three times under look 927. The first two prints still counted tell
shorts, which Sim1 stopped trading on 2026-12-02: the paper engine took every tell fire before it looked at a refusal
(`flip_stale_engine.simulate_session`), and a refusal never reached a tell fire on a benched day
(`j146_ovn_combined_replay.run_live_like_book`). The project's own nightly parity check had been showing this as
`LIVE_SUPPRESSED:GUARD_SIM1_DEMOTED` (8 rows). Both were fixed (a tell fire now honours `SIM1_REFUSED` and the roster's
reason; a benched tell is still taken, as before) and the third print is the one above. The first print's group figure
was -1,103 USD on 226 trades, also spanning zero. No reading changed.

**What moved on the paper account card.** The main line is now -51 USD on 344 trades (deepest dip -3,731). It was +638
USD on 597 trades when last generated on 2026-12-04, before this morning's fade gate and the tell fix took 253 trades
out of "today's rules over the whole window". The as-of line (what Sim1 was allowed to trade at the time) is -2,586 USD
on 793 trades and stops growing with the main model's trades from 2026-12-07. The nightly parity check now compares
Sim1's orders with the as-of line: 28 matched and 28 mismatched on 2026-11-25 to 2026-12-04, against 27 and 37 before;
the two classes this work touched (`GUARD_SIM1_DEMOTED` 8, `SIM1_REFUSED` 30) are gone.

## 10. Checks before the restart

- `scripts/test_sim1_trade_roster.mjs`: 9 of 9 (the roster, row creation, the switch, ODTE, the order gate, the weekly
  review's clean-trade rule and its leak / missed-trigger / reader flags).
- `scripts/test_order_path_harness.mjs`: 96 of 96, with four new scenarios (off-roster rows never trade and the same
  rows do trade with the roster off; a roster type still trades; the strong open goes at market with the collar on while
  a control type is collared; ODTE writes SHADOW with the roster reason).
- Fade gate 4 of 4, switch 9 of 9, L1 6 of 6, step-down 9 of 9, ODTE 36 and 5, live roster 64 (one stale check in it
  repaired: its typed list had kept a type switched off on 2026-11-23). Paper engine: five suites pass.
- Invariants: a new check guards the roster's eleven wiring points; the other failures are the standing calibration
  items, unchanged.
- Golden detection replay: 0 of 7, and 0 of 7 with the roster switched off, so it was already stale (its recordings are
  from 2026-11-16 and the code has added reads since). The roster adds the expected difference in two passes: a type that
  was live when recorded is now written log-only, and the row is still written. New recordings need live passes.
- Review-only pass (Claude; Gemini and Opus are per-request): every consumer of the refusal list goes through
  `unified_account.load_sim1_refusals`; no exempt service can leave a live row without an order (tell, liquidity pull
  and turn are demoted at their source, ODTE writes SHADOW itself, the sweep converts anything else).

## 11. What the Gemini Neon review (J217) said about this, and what was done

Neon agreed with the roster and asked for four things. (1) Fix the collar on the strong open: confirmed in the code and
done (section 4). (2) Turn the tell short off: already off since 2026-12-02 (step-down demotion; the order service
writes a SHADOW twin); Neon read the service's `enabled` flag and missed the demotion. What it did uncover was the paper
account still counting them (section 9). (3) ODTE ORB in expansion: its own call was "keep four weeks or log-only, both
safe"; it is log-only here, with Amendment 4 in its prereg so both of its reads keep their arms. (4) Freeze the other
forward tests' fill counts in writing: section 2.

**Neon's other points, checked or parked (report: `scratch/hydrogen_queue_reports/J217.md`; five claims re-checked, hr-034).**
- Checked and true: the collar path for `STRONG_OPEN_` (fixed above); the forward monitor's own weakness (the 40-event
  read rings on about 17% of dead edges, as `docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md` already says).
- Checked and wrong: "the tell short is live and switch-exempt" (demoted 2026-12-02).
- Plausible from the code, not fully checked: `scripts/edge_plan/good_list_r2.py` has no contract-roll guard in
  `events_b` / `events_c` (round 1's script has one), and the monthly-open overnight cell can fire minutes after the
  monthly open prints. Both touch null results and one already-dropped lead; no verdict changes. Logged for whoever
  re-runs row 317.
- Neon's own judgment, for the user: it puts the odds that the strong open has a real edge today at 40 to 45%, and
  says 10 clean Sim1 trades prove the plumbing, not the edge: before paying for an evaluation it would want 40 to 60
  events with a positive net result. The user's bar (10 clean trades + paper log not WEAKER + push not GONE) is
  unchanged here; this is raised as a decision for the user. **DECIDED 2026-12-06 (the user: 'Go', after J218 repeated
  it): the bar to pay is 40 to 60 live trades with measured costs; the 10 clean trades are the plumbing check only.**
- Neon's three next tests (not started, not checked): the daily lean of row 279 as a flat-by-close position; NQ + ES +
  RTY moving together with VX against, at 09:59 and early afternoon; the minutes around the 16:00 close.


## 12. The fade short's read: the go is on file, and a starter that can run it by itself (2026-12-05 17:56)

- **The go.** User, 17:34: "Go", quoting "Your go for the Globex VWAP fade short's one read when it reaches 60 fills". It covers
  that one read. A BACK TO SHADOW verdict is a live change and still needs its own go and a flat restart.
- **The starter** (user, about 17:42: "Ok do your suggestions"; I had offered to run the read on a schedule):
  `scripts/handoff/fade_short_read_when_due.mjs`. Each run asks the frozen read script for its count gate (a count, nothing
  else). While the gate is closed it does nothing and prints nothing. When 60 entries have filled and resolved it writes
  `scratch/fade_short_read_attempt.json` first, then starts `scripts/handoff/sim_forward_read.mjs` once, then raises the pending
  decision `gvfs_forward_read_result` (KEEP, BACK TO SHADOW, or "did not finish"). One attempt, ever: after a result or an
  attempt it never starts the read again, so a crash cannot log a second look.
- **SCHEDULED 18:10 the same evening** (user: "Can you try the command"; the crontab line below is installed, every 15 minutes). Earlier note, kept for the record: not scheduled yet. Adding its line to the crontab was refused by the session's permission check, so the schedule is the
  user's one command (below). Until then the read is run by hand, in a session, when the count shows READ DUE.
  `( crontab -l; echo "*/15 * * * * cd /home/mmoniz/trading-journal && /usr/bin/node scripts/handoff/fade_short_read_when_due.mjs >> /home/mmoniz/trading-journal/scratch/fade_short_read_when_due.log 2>&1" ) | crontab -`
- **The weekly review** shows the verdict word once the result file exists (`forwardReadMonitor` in
  `scripts/lib/sim1RosterReview.mjs`): KEEP shows with no flag; BACK TO SHADOW raises a DUE flag while the type is still on the
  roster. Tests: `scripts/test_sim1_trade_roster.mjs` (11 checks).
- **The go to act on a negative verdict is on file too** (user, 2026-12-05 18:15: 'Lets give it a go now', after I offered: if it says back to log-only, take it off at the next flat moment). It covers exactly this: if the one read says BACK TO SHADOW,
  take `GLOBEX_VWAP_FADE_SHORT` off Sim1 at the next flat moment, restart included, without asking again. It covers nothing
  else, and nothing happens on a KEEP verdict or if the read did not finish. It is done in a session, never by the scheduled job.
  Steps: (1) read `reports/sim_forward_reads/GLOBEX_VWAP_FADE_SHORT.json` and confirm the verdict word; (2) remove the type from
  `SIM1_TRADE_ROSTER.types` and from `SIM_FORWARD_TEST` in `server/services/setupEligibility.js` (it then falls under the fade
  log-only gate; hr-064: read the other overrides first); (3) run `scripts/test_sim1_trade_roster.mjs` (its roster-list check
  must be updated to the strong open alone), `scripts/test_live_roster.mjs`, `scripts/test_fade_log_only_gate.mjs`,
  `scripts/test_order_path_harness.mjs` and `scripts/test_invariants.mjs`; (4) restart only when truly flat (no active rows, no
  live orders, no open position), with `systemctl --user restart trading-journal-server.service`, then one
  `node server/index.js`, no KILL in the journal, boot self-test passed; (5) after the next trigger of the type, confirm in the DB
  that a SHADOW row was written and no order went out (cv-127); (6) changelog, register row 319, trade-prevention register,
  `OPEN_THREADS`, resolve the pending decision `gvfs_forward_read_result`, commit.
- **DONE 2026-12-06 22:16.** The starter ran the read at 21:15 ET (look 1011): 60 fills on 17 days, +3.95 dollars a trade after costs (90% -7.05 to
  +14.12), 23 wins, halves +3.23 / +4.68, without its best 5 days -371: BACK TO SHADOW. Steps 1 to 4 and 6 done in a session: commit 84bac7fe,
  outside review J220 (no order path found; three test findings fixed), flat check 22:15:55 (broker 0 orders, 0 positions, reconcile clean,
  no open live row), `systemctl --user restart` at 22:16:04, one `node server/index.js`, boot self-test PASSED, re-armed by itself after a
  clean reconcile. Step 5 (the next trigger writes a SHADOW row and no order) is owed. Grind-up's trial orders went off in the same restart
  (the user's 'Go' of 2026-12-06 evening; `docs/GRIND_UP_SIM1_TRIAL_DESIGN_20261206.md` section 13). The roster orders the strong open and
  break and run. Left for the user (scripts cron runs): the weekly review's leak check will show the type's 3 own orders of Sunday evening
  as a false LEAK on 2026-12-12, and the refusal export dates its exit 2026-12-05 (`docs/KNOWN_ISSUES.md`).
- **2026-12-07, the two scheduled scripts (the user's go).** `SIM1_TRADE_ROSTER.left` records a type that was on the roster and left it (leave time, first session off it). The weekly review
  (`scripts/lib/sim1RosterReview.mjs`) counts its orders as a leak only from the leave time; the refusal export (`scripts/fire_sim/export_sim1_refusals.mjs`) refuses it on paper from its first
  session off the roster. No order path reads the map; no restart was needed.
