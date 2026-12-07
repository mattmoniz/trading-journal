# The shakeout in a quiet grind up, and value migrating as a sign. Pre-registration (row 362)

Frozen 2026-12-07 09:03 ET, before any outcome of this rule was read. The user, 2026-12-07, picking from the field guide
(`docs/FIELD_GUIDE_DECISION_POINTS_20261207.md`, situation 4): **"4 sounds good. Also for some of these keep an eye on value migrating
to confirm certain moves or not."** Family / claim `grind_shakeout_20261207`. Script `scripts/edge_plan/grind_shakeout.py` (shared
loader `scripts/edge_plan/screen_lib.py`).

## 1. The situation and its mechanism (written before the data)

On a day that grinds up with defended pullbacks, a sudden dip below the day's average price (VWAP) invites late sellers. If the wider
market does not go with the dip (the S&P future holds its low, the VIX future does not jump), the sellers are alone. When price closes
back above VWAP they are stuck short under a rising market and must buy back. The read is plainly wrong just under the dip's low, so
the risk is small against the room above.

- **Who is stuck:** shorts who sold the dip below VWAP. **What shows it:** the other markets refuse. **Where it is wrong:** one tick
  under the dip's low.
- This is a SITUATION, not a clock time: it is taken only when all its signs are present.

## 2. The check list (row 359's), done first

| Check | Result |
|---|---|
| Register and `scripts/` searched for the market with the mechanism | The grind-up state itself: row 221 (long at the 2nd+ higher low in a quiet tape: LEANING, not shown, +0.226 U, p 0.066; flat on 2016-2022), row 224 (VIX state leaning, not passed; hold to the close), rows 336 / 340 (Sim1 trial; day shape no help). VWAP rows 11, 38, 56, 72, 257 are other ideas. **No row tests a flush below VWAP and reclaim inside a grind, with or without another market's refusal.** |
| On Lucid's list; cost first | MNQ, yes. 1.5 NQ points a round trip = 0.165% of today's range (ADR20 910.4); against a median risk of 5.3% of the range that is 0.026 of the risk. |
| Screen matched to the mechanism | A tight-stop, far-target trade: target-before-stop against its no-skill rate (a third), in the trade's own risk units, with the result as a share of the range and the stop-only version beside. |
| Tick arithmetic, session ends | Integer quarter points; entries by 15:30, out by the open of the 15:59 bar; self-test. |
| No-skill yardstick checked | On 24 made-up random-walk series with true bar extremes (6,270 trades) the trade form averages +0.010 R (standard error 0.018) and reaches its target 33.5% of the time. The first six series read +0.08 (chance). The library's made-up bars add wicks that are not on the path and read -0.18: an artifact of those bars, so they are used only to exercise the code. |

## 3. Exact signs (each known at the close of the bar that completes it)

- **Data:** NQ and ES one-minute bars, the front VIX future's one-minute bars, 2016-09-09..2025-05-16. Nothing later is read.
- **State:** the grind-up rule's own state is on: the latest confirmed swing low today is a 2nd or later strict higher low in a quiet
  tape. Reused unchanged from the grind-up rule's outcome-blind event file (`scratch/grind_up/events_10y.parquet`; hr-022).
- **Flush:** between 10:00 and 15:00 New York a one-minute bar closes below the cash session's VWAP after a close at or above it.
- **Reclaim:** within 30 minutes of the flush start a bar closes back above VWAP.
- **Refusal (both needed), read from the flush start through the reclaim bar:** ES does not undercut its lowest low of the hour before
  the flush; the front VIX future does not exceed its highest high of the half hour before.
- **Trade:** long at the open of the next minute (by 15:30). Wrong one tick under the flush low. Target twice the risk. Otherwise out
  at the open of the 15:59 bar. A bar that touches target and stop counts as the stop; a bar that opens through the stop fills at its open.
- **Floor:** the risk must be at least 3% of ADR20 (smaller dips are noise around VWAP, and the cost would be a large share of the risk).
- **One event a session:** the first that qualifies.
- **Value migrating (the user's sign):** the cash session's developing value area (the app's own profile function: each bar's volume
  spread over its range, 70% of volume around the busiest price) at the flush start, against the same 60 minutes earlier (or at 10:00).
  Its middle higher = value migrating UP.

The windows (30 minutes to reclaim, the hour and half hour of the refusals, 60 minutes for value, the 3% floor, 2 to 1) are my reading
of Gemini's page and of the user's words, fixed here before the data. They are not tuned and will not be re-cut on these years.

## 4. What is counted (2 tests, Holm at 0.10)

- **T1, the situation:** REFUSED events (state on, flush, both refusals, reclaim). The mean result after today's cost, as a share of
  ADR20, above zero (one-sided, the larger of the day-block and month-block bootstrap p).
  - PASSES: Holm p at or under 0.10, AND above the JOINED events (same flush and reclaim in a grind where ES or the VIX future did
    not refuse; difference above zero with p at or under 0.10), AND both halves (to 2020, from 2021) above zero.
  - LEAN: unadjusted p at or under 0.10, above JOINED, both halves above zero. Otherwise NOT SHOWN.
- **T2, value migrating:** among all grind flush-and-reclaims, value-up minus not-up above zero (months resampled together) and the
  value-up group itself above zero after costs. PASSES at Holm p 0.10, LEAN at unadjusted 0.10, otherwise NOT SHOWN.
- **Beside, counted 0:** the same flush and reclaim with the grind state OFF (does the state matter); each refusal alone; value above
  yesterday's value-area high; target / stop / timed shares; the result in risk units; the stop-only version held to the close; the
  cost at each session's own range; cost ladder 1 / 1.5 / 2.5 points; eras 2016-19, 2020-22, 2023-25.

## 5. Power, read before any outcome (stage `power`: entries, stops and signs only)

| | Count |
|---|---|
| Grind flush-and-reclaims, 8.7 years | 346 (about 40 a year) |
| REFUSED (the situation) / JOINED | 192 / 154 (the situation: about 22 a year, 8 to 30 in each year) |
| Value migrating up / not | 255 / 91 |
| Same flush and reclaim with the state off | 1,680 (1,193 refused) |
| Median risk, the situation | 5.3% of ADR20 (about 49 points, 97 dollars on one MNQ today) |
| Median minutes under VWAP | 3 |

- **T1 finds (80% of the time) an average of 0.22 of the risk a trade** (0.0152 of ADR20, about 28 dollars a trade today). With a
  2-to-1 target that is a win rate of about 41% against the no-skill 33%. A real but smaller edge (36 to 38% winners) would be missed.
- **T2 finds a gap of about 0.4 of the risk** between value-up and not-up (only 91 not-up events): it can see only a large difference.
- The cost is 0.026 of the risk at today's range, so costs do not decide this one.

**Odds, said now:** T1 passes about 1 in 12; T1 a lean or better about 1 in 6; T2 a lean or better about 1 in 10; anything at all,
about 1 in 5. Shaded down because the grind-up itself only leaned (and was flat on 2016-2022), and several leads here failed on fresh
data. Gemini's own confidence for this situation: medium, the highest of its eight.

## 6. Next steps, fixed now

- Whatever the verdict, the look's real cases (winners and losers in true proportion) become the picture examples of the field guide,
  and the situation gets a live flag in the app (Models tab, log only, no orders) so it can be watched as it forms.
- PASSES or LEAN: one check on data it was not found on before anything else (the months after 2025-05-16 need the user's go; the
  grind-up family's own held-back year is spent, so this would be a new go), then paper, then Sim1.
- NOT SHOWN: parked with the autopsy (was the situation no better than no skill, or better but too small to see). No other window,
  floor, target, refusal lookback or clock on these years.
- Retire rule (co-025): a second powered pre-registered null on this mechanism retires it; this test is NOT powered in that sense
  (it finds from 0.0152 of ADR20, just above the 0.015 line), so a miss parks it.

## 7. Limits

- One-minute bars: "heavy selling" inside the flush and "buyers in control" on the reclaim are not required (they need trade-level
  data); the close below and back above VWAP stand in for them. Gemini's page names them; a miss here does not test them.
- The grind state exists only from 10:00 (the rule's own window), so earlier dips are not events.
- Breadth signs are not used: the feed exists only since May 2026, inside held-back months.
- Fills are bar opens; a market order one minute after the reclaim is realistic for one MNQ, but no live fills back it yet.
- About 1,020 looks have been logged in this project; one positive result here is a lead until it holds on data it was not found on.

## 8. Build notes

- Self-test 16 of 16: the state turns on only when its confirmation is known; VWAP uses no later bar; a hand-made flush is found with
  its entry, stop and risk; target, stop, both-in-one-bar, open-through-the-stop and the 15:59 exit; no lookahead past the entry bar;
  the risk floor; the refusal arms and their windows; the value sign on a toy session; planning power; cost; the loader's date guard.
- Dry run of the whole path on made-up bars, made-up grind confirmations and a made-up VIX future: executes end to end.
- Events are built outcome-blind; outcomes are scored only after the look is logged; the run refuses if any counted arm has under 20
  events or a result file exists.

## 9. Amendment A1 (2026-12-07 09:18 ET, before the look; no outcome of this rule has been read)

Two reasons. The user, 2026-12-07: **"It might be helpful in adding a runner if the system has the ability to determine that an
extension is likely."** And the outside review (Gemini Hydrogen High, J224, `scratch/hydrogen_queue_reports/J224.md`): SAFE TO SPEND,
no data-guard or lookahead fault, with the findings listed below.

**What does NOT change:** the situation, its windows, the arms, the trade, T1 and T2 and their pass rules. The event set is the same
before and after (346 grind flush-and-reclaims; 192 refused, 154 joined; the same count in every year).

### 9.1 Fixes taken from the review

| Review finding | What was done |
|---|---|
| No marker that a look was started (a kill mid-run would allow a second look) | `look.txt` is written right after the look is logged; `run` refuses if it exists. |
| The value sign compared a profile with itself for a flush at exactly 10:00, and with one only minutes older until 10:30, leaning it to "not up" | No reading unless at least 30 minutes separate the two profiles (so a flush before 10:30 has no value reading). Counts now: **241 up, 79 not, 26 no reading** (were 255 / 91). T2 uses the events that have a reading; it finds a gap of about 0.39 of the risk (unchanged in practice). |
| The rule is "unfairly hard": no check that the dip held the grind's last higher low; no check of heavy selling then buyers; a one-tick stop; ES's hour low, not its swing low; a 30-minute reclaim admits slow chops | Taken as DESCRIBED splits, not as changes to the counted rule (a reviewer's diagnosis does not oblige its remedy, hr-035; changing the counted rule after its power was read would be a second design). Two splits added, counted 0: **the dip's low held above the last confirmed higher low** (136 held, 210 broke it) and **sellers heavier during the dip, buyers heavier on the reclaim minute**, from the one-minute at-bid and at-ask volume (277 yes, 69 no: it is nearly always true, so it can sort little). The stop, ES's window and the reclaim window stay as frozen. |
| The script prints "PASSES THE RAW SCREEN" where this page says "PASSES" | Same thing; the page's word is the verdict. |
| Self-test blind spots (scoring, runner, boundaries) | Self-test grown from 16 to 25 cases (below). |

### 9.2 The runner (the user's addition). Described, counted 0

On one contract a runner cannot be "leave part on". It is one of two things, both tradeable, both only for a trade that reaches its target:

- **Stay in (room runner):** the target order is not used. When the target price trades, the stop moves up to entry + 1 x the risk,
  and the trade is held to the open of the 15:59 bar. It can give back half of the banked gain.
- **Take the target, buy back on strength:** the target is taken. If that minute then closes above the target, the trade is bought
  back at the next minute's open (by 15:30) with its stop at the target, held to the 15:59 open. It pays a second round trip (charged).
  It risks the distance from the buy-back price down to the target.

A correction, made before any real number: my first draft of the second version kept the target when the minute closed under it and
stayed in when it closed above. That choice is made after the fact and cannot be traded on one contract. It was replaced by the
buy-back above (it had only been run on made-up bars).

**"Is an extension likely"**, read at the moment the target is reached, from bars closed before it:
value still migrating up (the same rule as the value sign); the grind state still on; the target reached before noon.

**Reported for three groups:** the situation's trades (192); all grind flush-and-reclaims (346); every flush-and-reclaim, grind or not
(2,026). With no skill a third of trades reach the target: about 64, 115 and 675 trades.

**Power, said now.** On made-up random walks one target trade's runner result swings by about 3.4 times the risk. So the runner must add
this much per target trade to be seen 80% of the time: **about 0.9 of the risk in the situation alone, 0.67 in all grind events,
0.28 across every flush-and-reclaim.** A "sign" must separate its two groups by about 0.56 of the risk in the widest group. In the
situation alone the runner can only be described.

**How it will be read.** There are about 15 described runner numbers, so one or two will show p under 0.10 by chance. Only the same
direction in all three groups counts as a lead, and a lead gets its own check on data it was not found on before anything is built.
**Odds, said now:** the room runner clearly better than taking the target, about 1 in 8 (on this project's record exits have not been
the edge, and for grind-ups no exit rule beat holding to the close); a sign that sorts it, about 1 in 10.

### 9.3 Checks after the amendment (each a separate passing command, before the look)

- Self-test 25 of 25: the earlier 16, plus both runner versions on five hand-made paths (price holds, runs on, falls back through
  the target, falls to +1 x risk, the target minute closes back under the target), a trade that never reaches its target, the
  extension signs reading only closed bars, no value reading before 10:30, and the last higher low carried into the event.
- Dry run of the whole path on made-up bars: executes end to end.
- No-skill check of the runners on 24 made-up random-walk series with true bar extremes (6,290 trades, 2,135 reached the target):
  room runner -0.018 of the risk a target trade (standard error 0.073); the buy-back -0.007 before its cost (0.025), -0.019 after.
  Neither has a built-in lean.
- Power re-run (entries, stops and signs only): counts above.

### 9.4 Second review, of the amendment itself (Opus, review only; 2026-12-07 09:26 ET, still before the look)

Report `scratch/worker_review/A1_review.md`: **SAFE TO RUN.** The counted trade is unchanged (old against new exit code on 8,000 made-up
trades: 0 mismatches in the result, its reason and the stop-only version); no lookahead in the new signs; nothing outcome-dependent
runs before the look is logged; no crash path found after it.

| Its finding (all on described numbers only) | What was done |
|---|---|
| The buy-back skipped the case where the next minute opens at or under the target; live, the order is already sent | Now counted: it fills, is stopped at once, no gain, and pays its round trip. |
| The room runner stayed alive when the target minute dipped under +1 x risk and closed back above; live it may have been stopped | A target minute that opens above +1 x risk and trades under it now counts as stopped there (the cautious reading, like "target and stop in one bar = the stop"). |
| "The dip held the last higher low" compares two bar files that could differ on roll days | Checked without any result: of 12,656 low confirmations, the two files differ by more than a tick on 6, all on 2016-09-09, before the first possible event. No change needed. |
| Wording of the 10:00 value fix | Corrected in 9.1. |

After these two changes: self-test 27 of 27; dry run executes end to end; no-skill check again (same 24 series): room runner -0.034 of the
risk a target trade (standard error 0.072), buy-back -0.007 before its cost (0.025). The events and the counted tests are untouched,
so the power counts stand.

## 10. RESULT (look 1019, run once 2026-12-07 09:26 ET; written 09:31 after the audits)

**Both counted tests: NOT SHOWN.** Period: 2016-09 to 2025-05. Averages are over all trades, winners and losers together, after costs.

| | The situation (192 trades) |
|---|---|
| Average after costs | +0.0010 of ADR20 (90% range -0.0112 to +0.0141), p 0.465 |
| In today's dollars, one MNQ | about +2 a trade (a winner +260, a loser -107) |
| Winners | 29.7% of trades; the target was reached 28.1% (no skill reaches it 33.5%) |
| In risk units | -0.13 of the risk a trade |
| Halves / eras | +0.0014, +0.0005 / 2016-19 +0.0074, 2020-22 -0.0035, 2023-25 +0.0028 |
| The test could find | 0.0214 of ADR20 (the real spread was wider than planned), so this is NOT a powered null |

- **T1, the situation:** not shown. The piece that makes it a "situation" did not help: the same dip-and-reclaim where ES or the VIX
  future WENT ALONG with the dip (154 trades) did +0.0105, better than where they refused (excess -0.0096, p 0.73). The grind state
  did not help either: the same refused dip with the state off (1,193 trades) did +0.0072 (p 0.050; one of a dozen side numbers,
  so not a finding).
- **T2, value migrating up:** not shown, leaning the wrong way. Value up (241): -0.0027. Not up (79): +0.0132. Difference -0.0143
  (p 0.774). Beside: value already above yesterday's value-area high did worse by 0.0333 (172 against 174 trades; read after the fact).
- **Described splits:** the dip held the last higher low: -0.0027 against the dips that broke it (no). Sellers heavier in the dip,
  buyers on the reclaim: +0.0035 (no). ES alone, the VIX future alone: both the wrong way.
- **Without the target (stop only, held to the close):** +0.0101 after costs, about +18 dollars a trade today. Described, no test.

### 10.1 The runner (described only; read by the rule fixed in 9.2)

| Group | Reached the target | Stay in (stop to +1 x risk) | Take it, buy back |
|---|---|---|---|
| The situation | 54 of 192 | +0.30 of the risk a target trade (p 0.20) | +0.08 (24 times) |
| All grind dips | 106 of 346 | +0.04 (p 0.45) | +0.07 (43) |
| Every dip-and-reclaim | 669 of 2,026 | +0.03 (p 0.40) | -0.01 (293) |

- Staying in was better in about a quarter of target trades and worse in three quarters: most give back to +1 x risk, a few run far.
  On average, across all 669, it changed nothing (about +4 dollars a trade over all trades, inside the noise).
- **Signs that an extension is likely:** value still migrating up leaned the WRONG way in all three groups. Before noon: nothing.
  **The grind state on at the target:** +0.38 of the risk a target trade against -0.05 with it off (123 against 546 trades, p 0.02),
  the same direction in all three groups. By the rule in 9.2 that is a LEAD. Its limits, from the audit: the groups are nested, not
  independent; the median state-on trade is -1.0 (it gives back); without its best 5 trades the average is +0.085; by era -0.26
  (2016-19), +0.45 (2020-22), +1.28 (2023-25, 30 trades). It is the grind-up rule's own lean seen again (row 221: buying in the grind
  state and holding to the close leaned positive, flat before 2023), not a second confirmation.

### 10.2 Autopsy

The situation was no better than no skill (it reached its target less often than a random walk does), so this is "the mechanism was
not there in this form", not "there but too small to see". What the pieces say: a dip under VWAP that is reclaimed is a coin flip on
these years; ES holding and the VIX future staying calm did not mark the good ones on grind days; value having already moved up was,
if anything, a sign the move was late. What paid, where anything did, was TIME IN THE TRADE on grind days (no target, or the runner
with the state on), which is the grind-up rule's own lean.

### 10.3 Audits

- The script's audit: 120 events rebuilt from raw prices, 0 mismatches.
- The runner rebuilt by a second method for all 669 target trades: 0 mismatches. The state at the target: 2 of 669 differ (the target
  came in the entry minute; the script reads the bar before it, which is right).
- Winners' share and dollar figures re-derived from the saved events: match.

### 10.4 Next steps (as fixed in section 6)

- PARKED. No other window, floor, target, refusal lookback or clock for this situation on these years.
- The picture examples are drawn from the real cases by a fixed random seed in true proportion (3 targets, 6 stops, and 1 "joined"
  case): `scratch/edge_plan/grind_shakeout/examples/` (`scripts/edge_plan/grind_shakeout_examples.py`).
- The runner lead needs data it was not found on. The GRIND_UP_LONG trial on Sim1 already logs the same bet forward (hold in the
  grind state to the close; read at 120 signals), so no new test and no runner on any trade on this evidence.
- The live flag (Models tab, log only): section 6 promised it whatever the verdict. Given a clean "no better than no skill", Claude's
  recommendation to the user is to NOT build a flag for this form and to spend the build on the next situation; the user decides.
