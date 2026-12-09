# NQ's net buying ahead of the stocks at a fresh extreme: does the run continue? (register row 413; family / claim `flow_ahead_of_stocks_20261209`)

Parent: row 412 (`docs/INFLECTION_ANATOMY_PREREG_20261209.md`), the user's idea of 2026-12-09: "look at the histories inflection points
and compare the the market statistics data to again our bid ask size volume". Written BEFORE the second half is read for it. Script
`scripts/edge_plan/inflection_anatomy.py` (`lead explore | lead confirm --dry | lead confirm --go`).

## Where it comes from (and why that makes it a lead, not a finding)
Row 412's three written-down tests showed nothing on the search half (2016-10..2020-12). Among its 21 description readings ONE stood
out, and it is the comparison the user asked for: NQ's own net buying over the last 15 minutes (ask minus bid volume as a share of
volume, against the same minute of the prior 20 sessions, signed with the run) MINUS the advance-decline line's 15-minute change
(Nasdaq-100, same scaling, signed with the run). High = futures buyers are pushing harder than the stocks are following.

Search half, 4,045 real-time candidates on 1,048 sessions (a fresh 60-minute closing extreme after a run of 0.25 x ADR20, one position
at a time; turn = 0.25 x ADR20 against before 0.25 x ADR20 beyond):
- When the reading is high the run CONTINUES more often: turn rate 43.9 percent in its top third against 51.0 in its bottom third
  (all events 47.8). Slope -2.6 points of turn rate per standard deviation, t -3.09 with NQ's own state in the regression.
- Same sign in both parts (t -2.28 / -1.99), every year 2017-2020 (t -0.8, -2.2, -1.0, -1.8), up runs and down runs (-2.2 / -2.1),
  before and after 12:30 (-2.4 / -2.0).
- Both legs carry it, in opposite directions: more net buying with the run = fewer turns (t -1.96); the stocks' advance-decline
  already surging with the run = MORE turns (t +2.60). With the stocks' leg taken from a different session the reading falls to
  t -0.98 on average (placebo p 0.007): the same-day stock data matters.
- As a causal rule (follow the run when the reading is in the top third of the previous 500 events): 44.6 percent turns,
  +1.66 dollars a trade after 4 dollars at that period's range (about 103 points a day, a 52 dollar barrier), +0.026 x ADR20 a trade
  before cost. Day-level t +0.99. Without its five best days it made 146 dollars in four years.

Why it is only a lead: it is the best of 21 readings (a t of 3.1 is about what the best of 21 looks like one time in 25 when nothing
is there); it is weaker at other barrier sizes (0.15 x ADR20: t -1.50; 0.40: t -1.26) and on the plain 60-minute move (t -1.21);
and its dollars in the search half are close to nothing.

## The mechanism, written before the look
Futures move first and the stocks follow about a minute later (row 407's lead-lag check). When buyers in the futures push to a new
extreme faster than the stocks' advance-decline line is rising, the stocks have not finished catching up, and that catching-up is
what carries the index further. When the advance-decline line has already surged with the run, everyone is already in. This is the
opposite of the textbook "a rally the stocks do not confirm fails", which row 406 also found no support for.

## The ONE test (2021-01-01..2025-05-16, read once for this family)
- Same events, same reading, same code, nothing re-fitted. `lead confirm --dry` must reproduce the search half first.
- Statistic: slope of TURN on the standardised reading with NQ's own state (run size, clock, realised volatility, the day's move,
  session extreme, straightness, the last 15 minutes, side), standard errors clustered by session, ONE-SIDED (higher reading = fewer
  turns), p < 0.05, AND the same sign in both parts (split 2023-03-01).
- Money hurdle (row 412's, unchanged): following the run when the reading is in the top third of the previous 500 events must show a
  turn rate of 45 percent or less AND positive dollars after 4 dollars a round trip at that half's own range.
- Verdict words, fixed now: **SHOWN** = statistic and money hurdle; **STATISTIC SHOWN, TOO SMALL TO TRADE** = statistic only;
  **LEAN** = right sign at t -1.3 or beyond; **NOT SHOWN** otherwise.
- Reported with it, description only: the different-session placebo for the stocks' leg, the two legs together, by year, by side,
  the 60-minute move, the middle and bottom thirds.
- This half has been read by five other breadth studies (rows 405, 406, 407, 409, 410), never for these events. It is not called
  untouched. The months after 2025-05-16 are not read.

## Power and odds, before the look
About 3,900 resolved events are expected, so the slope's standard error is about 0.8 points. If the true effect is what the search
half showed (-2.6) the statistic passes about 9 times in 10; if it is half of that (the usual fate of a best-of-21) about 4 in 10;
if nothing is there, 1 in 25. My odds: **SHOWN about 13 percent; STATISTIC SHOWN, TOO SMALL about 15 percent; LEAN or NOT SHOWN about
72 percent.**

## Tree
- SHOWN: a counts-only paper log of the candidates with the reading (the WATCH bar; needs the live TICK / advance-decline feed the
  open-lean log already reads); read at 40 / 80 / 160 followed events; no order and no Sim1 seat from history alone.
- STATISTIC SHOWN, TOO SMALL: recorded as context ("futures ahead of the stocks at a new extreme = do not fade it"); a tag on the
  phone only if the user wants it; nothing traded.
- LEAN / NOT SHOWN: recorded with both halves' numbers; the reading is not re-tested on 2016-2025 in other shapes (other barriers,
  windows, thirds). The minute-level turning-point question is closed; next is breadth as a day-type label.

## Wiring
Ledger look before the outcome (`log_look.mjs`, family `flow_ahead_of_stocks_20261209`, group `breadth_2016_2025`); the result file
`scratch/breadth/inflection/lead_confirmation.json` blocks a second run; claim via
`scripts/edge_plan/record_claim_flow_ahead_of_stocks_20261209.mjs`.

## Result of the one look (2026-12-09; 2021-01-01..2025-05-16; look 1136)
**NOT SHOWN.** `lead confirm --dry` reproduced the search half first (t -3.0871 both times).
- Events: 4,171 candidates on 1,089 sessions; 1,832 turned, 1,971 continued, 2 ties, 366 open at the close; turn rate 48.2 percent.
- The statistic: slope -0.39 points of turn rate per standard deviation (search half -2.60), t -0.43, one-sided p 0.33 (needed
  0.05). Parts t -1.30 / +0.65 (needed both negative). By year t 0.0, -1.8, +0.2, +0.2, +0.3: one year of five.
- Money hurdle: the top third turned 46.9 percent (needed 45 or less). Following it made +3.37 dollars a trade on 1,339 trades at that
  half's range (about 245 points a day), day-level t +1.02; the middle third -0.39, the bottom third -3.04, all events -0.18: the
  thirds are not reliably different.
- The stocks' leg: placebo p 0.19 (search half 0.007); with both legs in the regression neither carries a sign (flow t +0.77,
  stocks t +0.79). Up runs t -1.39, down runs t +0.88. The 60-minute move t -0.24.

Autopsy. The search-half reading was the best of 21 and it behaved like one: about a seventh of its size on new data, one supporting
year in five, and the two legs that both "carried it" on 2016-2020 carry nothing on 2021-2025. The warning signs written down before
the look (weaker at other barrier sizes and on the 60-minute move, dollars near nothing) were the right ones. Per the tree: recorded,
not re-tested in other shapes on 2016-2025. The minute-level turning-point question is closed for the stock statistics and NQ's bid /
ask volume; the remaining breadth question is the slow one (breadth as a label for the kind of day).

Second, independent method (`scripts/edge_plan/inflection_anatomy_recheck.py`, look 1137: own loader, own events on plain full
sessions, mean / standard deviation scaling, no controls). Search half: 3,993 events, turn rate 47.9 percent, top third 45.4 against
bottom third 50.0, session-clustered t -3.78 (main: 4,045, 47.8, 43.9 / 51.0, raw t -3.64). Second half: 4,143 events, turn rate
48.5, top third 47.2 against bottom third 49.5, t -1.51 (main: 4,171, 48.2, 47.2 / 48.7, raw t -0.74, with NQ's own state -0.43).
Same events and the same picture: on 2021-2025 the sign is right, the spread is about 2 points of turn rate against 5 to 7 on the
search half, and the top third is nowhere near the 45 percent hurdle under either method. The registered statistic decides: NOT SHOWN.
