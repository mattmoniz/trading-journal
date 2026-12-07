# A multi-day TPO value edge that keeps refusing price: the user's 5 / 10 day idea (register row 364)

Pre-registration, written 2026-12-07 10:34 ET, BEFORE any outcome of these rules has been read. Family and claim `tpo_value_edge_20261207`.
Script `scripts/edge_plan/tpo_value_edge.py` (stages `selftest | power | precheck | run | audit | dryrun`). NQ cash sessions, 2016-09-09 to
2025-05-16 only (nothing held back, no 2010-2016 vault).

**The idea, in the user's words (2026-12-07):** "keep an eye on the 5 single day and 10 single day TPO rotations to see if the market keeps
having a hard time moving value past a certain level, it might be a good spot to go long or short from a larger market perspective", and
"Use documentation as to how to use TPO appropriately". Told the size and the odds first; the user: "Im fine with 1".

## 1. Mechanism (written before the data)

When price has gone past a price and value did not follow, someone was willing to trade against the move there in size. If they are still
there, the next test of that price should fail more often than a test of a value edge nobody has tested yet, and fading a failed test there
should pay. Our own record to hold against it: levels have not acted as walls or magnets on the two Sim1 trades (2016-2025), and yesterday's
value edge alone did not hold this morning (row 363, situation 2). A level made by value REPEATEDLY failing across days is a new claim.

## 2. TPO by the documentation

Sources and the full reading: `docs/FAILED_BREAKS_PREREG_20261207.md` section 6 (Sierra Chart's "TPO Profile Chart" page; the CBOT "Six-Part
Study Guide to Market Profile"). What is used here:

- **The profile (Sierra's rule).** A letter each half hour of the cash session (13 letters, 09:30-15:59) at every price row traded. Point of
  control = the row with the most letters (tie: nearest the middle of the profile, then the lower). Value area = 70% of the letters, grown
  from the point of control one row above against one row below; the larger joins, the other is kept for the next comparison; equal rows
  both join; stop when the total reaches or exceeds 70%. This is Sierra's standard calculation.
- **The reading (CBOT).** Value that stays in place from day to day is balance; its top and bottom are where the market "can trade through
  or reverse"; the test is judged by follow-through (value moves) or the lack of it.
- **What is not known:** the user's own chart settings. A price row here is 0.4% of ADR20 (about 3.75 points today), so the profile has the
  same grain in 2016 as in 2025; the session is the cash session; Sierra's optional two-rows-at-a-time count is not used.

## 3. Exact definitions (each known before it is used)

- **The 5-session (10-session) value range.** From the 5 (10) usable cash sessions before today: CEILING = the highest value-area high,
  FLOOR = the lowest value-area low.
- **CONTESTED edge:** a later session of that window traded past the edge. Its own value, by construction, stayed inside: price went there,
  value did not follow. **FRESH edge:** set at least two sessions ago and not traded past since. **YESTERDAY's edge:** set by yesterday's
  value (shown beside only).
- **Reached today:** the first one-minute bar, 09:30-15:00, that trades past the edge when the bar before closed inside the value range.
- **The trade (row 363's shape):** price trades past the edge from inside, a one-minute bar closes back inside within 30 minutes, in at the
  next open against the poke (no entry after 15:30), wrong one tick past the poke's extreme, target twice the risk, else out at the 15:59
  open; risk at least 3% of ADR20; the first qualifying failed test of each edge a session. Cost 1.5 points.
- **Value did not follow (the premise's outcome):** today's own value area ends at or inside the edge (the ceiling: today's value-area high
  at or under it; the floor: today's value-area low at or above it). The same notion that defines "contested".

## 4. What is counted (2 tests on the 5-session view, Holm at 0.10)

1. **The premise.** Among days when an old edge is reached, value fails to follow MORE often at a CONTESTED edge than at a FRESH one.
   Compared like for like: inside the same time of day of the first trade past the edge (first hour / to 13:00 / later) and the same
   distance of the open from the edge (nearer or farther than the median), averaged with Cochran-Mantel-Haenszel weights; p from resampling
   calendar months. PASS: gap above zero, Holm p at most 0.10, both halves above zero. LEAN: raw p at most 0.10 and both halves.
2. **The trade.** Fading a failed test of a CONTESTED edge makes money after costs. PASS: Holm p at most 0.10, an excess over the FRESH
   arm above zero with p at most 0.10, both halves above zero (`L.verdict`). LEAN: raw p at most 0.10, excess above zero, both halves.

Described, counted 0: the 10-session view (both tests); floor and ceiling apart; edges tested twice or more (36 and 24 trades: counts only
under 30); the fresh and yesterday arms; every old edge; stop only (held to the close, the nearest thing to "a larger perspective" a
day trade allows); periods; cost ladder; the same trade on the volume value area (223 contested trades). No runner, no other target.

## 5. Power and odds, read before any outcome

2,150 sessions with a value area.

| 5-session view | Contested | Fresh | Finds from |
|---|---|---|---|
| Days the edge was reached (premise) | 245 | 269 | a gap of about 8 to 9 points in how often value fails to follow |
| Failed-test trades | 219 (102 floor, 117 ceiling) | 236 | about 53 dollars a trade (0.0289 of ADR) |

10-session view: 173 / 208 reached, 147 / 192 trades (finds from about 76 dollars). About 25 contested trades a year on the 5-session view,
every full year between 21 and 32.

- **The trade test is weak.** It sees an edge only from about 53 dollars a trade; the break trade made about 25 on these years. Told to
  the user before the look.
- **Odds, said before the look.** Premise: PASS about 1 in 8. Trade: PASS about 1 in 15. Both NOT SHOWN: about 3 in 4, and for the trade
  a miss means "cannot tell", not "no".

## 6. Next steps, fixed now

- **Premise PASS or LEAN, trade not:** the level matters but this entry does not capture it. A live flag (Models tab, log only) marking
  contested edges, and one differently-shaped entry tested on fresh days only.
- **Trade PASS:** one check on data it was not found on (the held-back year, with the user's go), then paper, then Sim1.
- **Both NOT SHOWN:** parked (the trade test is not a powered null). No other window, row size, lookback, target or edge definition on
  2016-09 to 2025-05.

## 7. Limits

- The user's chart settings are unknown; a different row size or session moves the value area a little (letter count against volume value
  area: a median of 2.7% of ADR apart).
- "Value did not follow" is read from the value-area high or low, the same line that defines the edge. On random walks it happens on about
  one reached day in four.
- Usable sessions only: a window skips half days and thin roll days.
- On 10 sessions in 8.6 years both edges give a trade the same day; each is scored on its own.

## 8. Build notes and checks before the look

- Self-test 26 of 26 (Sierra's rule on hand-made profiles, the edge and its count of refusals, a toy session through the finder, the scoring
  and the second method). Dry run on made-up bars: passes end to end.
- **No-skill check on exact random walks (24 seeds, no market data):** a walk has no memory, so both tests must read zero. Premise gap
  -0.009 (noise 0.032) on the 5-session view and -0.001 (0.028) on the 10-session view; the trade at a contested edge +0.016 R (noise 0.081),
  target reached 33.3%. No bias built into either statistic. (Finer distance groups: -0.03, inside the noise.)
- **Every day's value area (2,150), every edge (8,570), every reached event (895) and every trade (1,794) rebuilt by a second method on the
  raw float files** (letters as a set of pairs, the value area grown over a dictionary, real long / short logic, clock strings): 0
  mismatches. Outcome-blind.
- Outside review: section 9.

## 9. Outside review (before the look; no outcome of these rules has been read)

**Gemini Hydrogen High, job J226, review only, no data: `ROW 364: SAFE TO SPEND`, no required fixes**
(`scratch/hydrogen_queue_reports/J226.md`). Data guards, lookahead (a session's own value area is used only as the premise's outcome), the
TPO construction against Sierra's rule, the statistics and the crash paths: none found. Its notes, kept as limits and not acted on:

- The premise comparison: the remaining built-in lean, from the coarse distance split, pushes the gap DOWN (conservative). That agrees with
  the random-walk check (-0.009 with two distance groups, -0.03 with four or eight).
- The definition is a fair reading, and each thing a veteran would miss makes the tests HARDER, not easier: no requirement that the days'
  value areas overlap or cluster at one shelf; one poke of one tick counts as a refusal; the trade is an intraday scalp with a tight stop,
  not a swing "from a larger market perspective".

## 10. RESULT (look 1021, run once 2026-12-07 10:36 ET; written 10:39 after the audit)

**NOT SHOWN on both counted tests.** NQ cash sessions, 2016-09-09 to 2025-05-16, one MNQ, after 1.5 points of cost, today's dollars.

**1. The premise (does a value edge that already refused price refuse again more often?). No.**

| 5-session view | Days the edge was reached | Value did NOT follow |
|---|---|---|
| Contested edge (already traded past once or more, value stayed inside) | 245 | 25.7% |
| Fresh edge (old, not tested since it was set) | 269 | 27.1% |

Like-for-like gap +0.4 of a point (90% -5.9 to +6.8), p 0.46, Holm 0.93; halves -2.5 / +2.9 points. The test would have found a gap from
about 8 points. 10-session view (described): 20.8% against 26.4%, gap -5.5 points, the wrong way.
**The number worth remembering: when price trades past a multi-day value edge, value follows about three times in four (73 to 79%),
whether or not that edge had turned price back before. A walk with no memory gives the same (73 to 75% on the random-walk check).**

**2. The trade (fade a failed test of a contested edge). Not shown, on a weak test.**

219 trades in 8.6 years. Average over all trades, winners and losers together: **-$13.56 a trade** (-0.0074 of ADR; 90% -0.0258 to +0.0109),
p 0.75, Holm 0.93. Target reached 31.1% (no skill 33%); a winner +$319, a loser -$187. Against the fresh arm: +0.0001 (fresh: -$13.78 over 236
trades), no difference. Realized "finds from" 0.0312 of ADR (about 57 dollars), so this is "cannot tell below 57 dollars", but the estimate
sits on the losing side and equals the untested edges'. Periods: +0.0162 / -0.0279 / -0.0175 of ADR (2016-19 / 2020-22 / 2023-25).

Described, counted 0 (about 25 side numbers; none is a finding):
- 10-session view: -$44.47 a trade over 147 trades.
- Floor (long) -$22.17 over 102, ceiling (short) -$6.06 over 117; no difference.
- Edges tested twice or more: 36 trades, +$33.97 (p 0.28), and -$141 without its best ten: a few large days.
- Held to the close with the stop and no target ("a larger perspective" as far as a day trade allows): +$35 a trade over the 219 (p 0.25),
  81% stopped, first half of the years below zero, -$84 without its best ten trades: a lottery ticket, not an edge. The fresh arm: -$10.
- Yesterday's edge: -$20.67 over 576. Every old edge: -$13.67 over 455.
- The same trade with the volume value area: -$12.38 over 223.

### 10.1 Autopsy

1. **The premise failed at the root, on a test that was sized to see it:** a contested edge was passed by value as easily as a fresh one.
   "Price went there before and value did not follow" carried no memory into the next test on these years.
2. **The trade lost for the same reason as row 363's:** a failed poke, once reclaimed, goes back out past its extreme two times in three.
3. **What this does not cover** (the review's points and the limits in section 7): the user's own chart settings; a stricter picture where
   several days' value areas cluster at one shelf (rare: 20 cases as a 5-day overlap, row 363); a multi-day swing instead of a day trade.

### 10.2 Audits

- Before the look: every value area (2,150), edge (8,570), reached event (895) and trade (1,794) rebuilt by a second method, 0 mismatches.
- After the look: the same rebuild plus **every trade's result and every reached event's outcome: 0 mismatches** (`audit.json`).
- No-skill check on exact random walks: both statistics read zero (section 8).

### 10.3 Next steps (as fixed in section 6)

Both not shown: PARKED. The trade test is not a powered null. No other window, row size, lookback, target or edge definition on 2016-09 to
2025-05 unless the user brings a different reading of their own chart (settings, or what they look at when they say value "has a hard time").

### 10.4 A check prompted by the user's reading of the pictures (2026-12-07 10:50, look 1023, DESCRIBED, counted 0)

The user saw two of the four picture cases and said "those images of charts look pretty good trades". **My error:** I sent the target case and
ONE of the three stop cases, and that stop case (2022-06-29) is the one where the market rallied 110 points after the stop. The two not sent
were plain losers (2017-01-24: price went 17.6 times the risk against and closed 33.5 points against; 2017-06-01: stopped, touched the old
target later, closed 14.75 points against). All four were sent after this check. Lesson: send every case drawn, never a subset.

What the eye saw is real, so it was measured on the SAME trades (`scripts/edge_plan/tpo_value_edge_nostop.py`, saved
`trades_nostop.parquet`, `nostop.json`; no new events; every saved result reproduced exactly before anything was read; the no-stop exit
found by two methods):

| 5-session view | refused before (219) | fresh (236) |
|---|---|---|
| price touched the old target level at some point in the day | 66.7% | 68.2% |
| price touched the stop level at some point in the day | 81.3% | 86.9% |
| both | 51.6% | 56.4% |
| stopped trades that touched the target later | 54.5% of 143 | 55.0% of 160 |
| stopped trades that closed on the right side of the entry | 33.6% | 40.0% |
| NO stop, NO target, held to the 15:59 open: average after costs | -$61.83 | -$31.81 |
| ... 90% band | -$195 to +$72 | -$158 to +$96 |
| ... winners / a winner / a loser | 43.8% / +$855 / -$778 | 47.0% / +$866 / -$829 |
| furthest against / for, median, in multiples of the risk | 4.25 / 3.28 | 4.45 / 3.81 |

- No stop, by period (refused before): -$59 / +$2 / -$150 (2016-19 / 2020-22 / 2023-25); halves -0.0228 / -0.0450 of ADR; -$223 without its
  best ten. By side: bought at the floor -$15 (102, winners 48.0%), sold at the ceiling -$103 (117, winners 40.2%; NQ drifted up in these years).
- 10-session view, no stop: refused before -$103 (147, winners 38.1%), fresh -$30 (192).
- Refused before minus fresh, no stop: -$30 (90% band -$227 to +$166, p 0.60).

**Reading.** The stop is small beside the day's range (median 7% of ADR20), so on most days price visits both sides of the entry: the old target
level is touched on two days in three, which is why a picture of the whole day tends to look like a good trade. But the stop level is touched on
four days in five and it came first about two times in three. With no stop at all the direction was right on 44% of the days and the average
was below zero inside a wide band: the direction was no better than a coin flip, so no stop width between "one tick past the poke" and "none"
can be expected to turn it positive on these years. Not a lead. The first try of this script logged no look (the ledger keeps one row per `ref`
and mine repeated look 1021's) and stopped on its own assert at the first trade, before any statistic; fixed with a `ref` of its own and a
refusal when no look id comes back.

## 11. Row 365: the user's trade management on the same entries (registered 2026-12-07 11:06 ET, before any outcome of these rules is read)

The user, after seeing the pictures and the stop sizes: "Can we try making the stop 25 points or some ATR basis of points, and for these can we
consider using a runner and then once the first order fills or hits a target, the second order moves to break even and then the point to get out
is where it [sits] a lot of time at a certain point or reverting quite a bit and that's when you get out of the runner".

### 11.1 What is already known, said first

Nothing is working on these entries yet. With the tight stop and a target at twice the risk: -$14 a trade (look 1021). With no stop and no target,
held to the close: -$62 a trade, 44% winners, a 90% band of -$195 to +$72 (look 1023): the direction was a coin flip.

### 11.2 Mechanism, written before the data

Management cannot create direction. On a path with no drift, every plan of stops, targets and runners averages zero before costs; it only changes
the SHAPE of the results (many small ones and a few large), which is the user's stated aim ("a basehit and an occasional home run"). The plan
can pay only if the path after a failed test of a contested edge has structure a stop and a runner can use: the reversal, once it has travelled
one stop-distance, tends to keep going, while the failures stay small. That is the claim under test.

### 11.3 Facts read before the rules were fixed (no trade outcome)

- 25 points as a share of the 20-day average daily range: 54 to 58% in 2016-17, 26 to 29% in 2018-19, 12 to 14% in 2020-21, 8 to 12% in 2022-24,
  7% in 2025, **2.7% at today's range (910 points)**. On the median trade day of these 219 trades: **15%**.
- One minute's bar: median 3.9% of ADR20 (mean 4.7%; 7% in the first half hour). So 25 points TODAY is less than one average minute's range.
- Hence the ATR basis: **D = 0.15 of ADR20** (about 137 points today, $273 a contract). It is about twice the old stop (median 7%).
- Resolution floor (hr-044): a stop of 0.07 of ADR20 is NOT scored. At 1.4 times one minute's range the runner's same-bar rule alone costs
  -0.17 R a trade on exact random walks (null stage, 64 seeds). The sizes scored are 0.15, 0.30 and a flat 25 points.

### 11.4 Exact rules (script `scripts/edge_plan/tpo_value_edge_managed.py`)

Same entries as look 1021 (the saved trade table: a poke past the 5-session value edge, a close back inside within 30 minutes, in at the next open).
TWO contracts (the user trades one MNQ today; a runner needs two):

1. **Stop:** both contracts, D from the entry. A bar that opens through it fills at its open (cv-030).
2. **First contract:** out at a target D from the entry (one stop-distance). A bar that touches stop and target counts as the stop.
3. **Runner:** from the target touch its stop is at breakeven and then follows D behind the best price since the target (it starts exactly at
   breakeven; "reverting quite a bit" = giving back one stop-distance). It also leaves at the next open after **30 full minutes (one TPO letter)
   with no new best price** ("a lot of time at a certain point"). Otherwise the 15:59 open.
4. A bar that sets the runner's stop and also trades down to it counts as stopped there (the order inside one minute is unknown; this is the
   reading against the trade). A target inside the entry bar therefore ends the runner in that bar.
5. Costs: 1.5 points a contract at today's range, two contracts.

The user's second possible meaning ("the point where it tends to stop a lot of the time", a typical-distance target) is not scored: a target set
from the same trades' own best excursion is a tautology (cv-022). The runner's distance reached is reported (median, 90th percentile) instead.

### 11.5 What is counted

ONE test, the family's third (Holm x3 at 0.10): the plan at D = 0.15 of ADR20 on the 219 contested trades of the 5-session view; the average after
costs for two contracts, in ADR20, calendar-month block bootstrap. Baseline in the same pass (cv-029): **the same plan taken the other way at the
same entry**, a placebo that shares every rule and has no information. PASS needs average > 0, Holm p <= 0.10, plan minus placebo > 0 with
p <= 0.10, and both halves of the years > 0. LEAN the same with the raw p.

Described, counted 0 (about 50 numbers): D = 0.30 and a flat 25 points (contested, and all 1,031 trades of the 5-session view); the plan on the
fresh, yesterday and all-edges arms and on the 10-session contested arm; controls with the same stop (both contracts out at the target; both held
to the close; the other way); runner variants (giveback only, stall only, breakeven only); the payoff shape (full stop, no target by the close,
target with the runner about flat / paid / ran), periods, the result without its best ten.

### 11.6 Power and odds, before any outcome

From exact random walks the plan's spread is about 2.06 R a two-contract trade. With 219 trades that is a standard error near 0.021 of ADR20 ($38),
so the test finds an average from about 0.044 of ADR20 = **$81 a two-contract trade (about $40 a contract)** four times in five. The no-stop result
puts the truth near a coin flip. My odds: about 90% NOT SHOWN, about 10% a LEAN or better (most of that chance alone at this alpha), about 3% a
pass. What the run gives for certain is the shape of the results.

### 11.7 Next steps, fixed now

- PASS or LEAN: not tradeable. It would be the fourth read of the same 219 trades. One check on 2010-2016 (not spent for this family; the user's
  go), then paper with two contracts.
- NOT SHOWN: parked. No other stop size, target multiple, stall window or giveback distance for this entry on 2016-09 to 2025-05. It cannot be
  retired here (the test cannot reach a finds-from of 0.015 of ADR20).
- Either way the shape table goes to the field guide: it is the teaching content of this test.

### 11.8 Checks before the look (no market outcome read)

- **Self-test 40/40** on hand-built bars (stop, gap through the stop, stop and target in one bar, target then giveback, breakeven, stall and its
  clock restart, the runner gapping under its stop, a target inside the entry bar, 15:59, a short, the stop distance, and 24 agreements of the
  second method). **Four of my hand-built cases were wrong at first:** each forgot the same-bar rule (a bar that sets the runner's stop and
  also trades down to it). The cases were corrected; the code did not change.
- **Second method** (`_second`: raw unmirrored bars, long and short written out): 0 mismatches on 107,459 results from random walks.
- **No-skill check on exact random walks** (minute highs and lows are the true extremes of a one-tick walk; 64 seeds in three batches, 5,671
  trades of the 5-session view), in R (one stop-distance) for two contracts: the plan at 0.15 read -0.045 / +0.022 / -0.068 (pooled -0.03, noise
  about 0.03); the same plan the other way +0.016; at 0.30 -0.02. A held-to-the-close lean of -0.07 at the widest stop in the first two batches
  turned to +0.05 on the third: noise. So no built-in bias beyond, at most, about -0.03 R (about -$8 a two-contract trade at today's range)
  from the same-bar rule, which is against the trade.
- **Dry run** of the statistics and printing path on made-up bars: OK.
- Outside review: J227 (Gemini Hydrogen High), section 11.9.

### 11.9 Outside review (J227, Gemini Hydrogen High, 2026-12-07 11:10; before the look)

**ROW 365: SAFE TO SPEND, no required fix.** Report `scratch/hydrogen_queue_reports/J227.md`. It edited no file. Its points, each checked by me:

1. No lookahead and no fill better than a real order could get. Two caveats, both kept as limits: (a) in a bar that travels two stop-distances
   or more after touching the target, the runner is credited the new trailing level, not breakeven (kinder), which at this stop size almost
   never happens; the same-bar rule as a whole still reads against the trade on exact walks (-0.03 R); (b) the stall clock counts bars, not
   clock minutes (the same thing unless a minute has no trade).
2. Same-bar handling fair and slightly conservative at 0.15 of ADR20. **The flat 25 points is under one minute's bar in the latest years and
   carries the harsh bias there: it is a described number only and is flagged as such in the result.**
3. A fair reading of the trader's words. A veteran might scale out at 1.5 to 2 times the stop, trail under swing lows or hold overnight; tuning
   any of that after the fact would make the test unfairly EASY. The 1:1 first target and the 15:59 cut can clip trend runners (a limit).
4. The placebo is fair. The 102 long / 117 short split with NQ's upward drift makes the placebo net long, so the gap is slightly conservative.
5. Two-contract money and costs consistent; the Holm step is right. **One mismatch found: section 11.5 says a LEAN needs the placebo gap's p
   as well, the house function `verdict` does not ask for it. The plan's stricter wording binds:** a LEAN from the function is reported as
   NOT SHOWN unless plan minus placebo also has p <= 0.10. (Checked: `screen_lib.verdict` LEAN = average > 0, raw p, gap > 0, both halves.)
6. The second method is independent on mirroring and on the two phases; it shares the same-bar rule and the bar-count stall by design, and
   compares the total only (the labels come from the same walk as the total).
7. No crash path found after the look is logged.

### 11.10 RESULT (look 1024, run once 2026-12-07 11:11 ET; written 11:12 after the audit)

**NOT SHOWN.** The user's plan on the 219 contested trades, two contracts, stop 0.15 of ADR20 ($273 a contract at today's range):

| | |
|---|---|
| Average after costs, all trades, winners and losers together | **-$29.34 a two-contract trade** (-$14.67 a contract; -0.0161 of ADR20) |
| 90% band / p / Holm | -$93 to +$32 / 0.79 / 1.0 |
| Winners / a winner / a loser | 49.3% / +$508 / -$552 |
| Halves of the years | +0.0222 / -0.0540 of ADR20 (+$40 / -$98) |
| Periods (2016-19 / 2020-22 / 2023-25) | +$89 (88) / -$155 (74) / -$49 (57) |
| Without its best ten | -$82 |
| The same plan taken the other way (placebo) | -$5.65; plan minus placebo -$23.68 (p 0.62) |
| Realized finds-from | $80 a two-contract trade (0.044 of ADR20): not a powered null |

**The shape (two contracts, today's range, before the $6 of costs):**

| What happened | How often | Money |
|---|---|---|
| Full stop, both contracts | 50.7% | -$546 |
| First target, runner about flat (under half a stop-distance) | 19.2% | +$334 |
| First target, runner paid (up to 2 stop-distances) | 23.3% | +$546 |
| First target, runner ran (2 stop-distances or more) | 5.9% (13 trades) | +$1,037 |
| No target by the close | 0.9% | +$112 |

- The first target was reached on 48.4% of the trades and the stop on 50.7%: a coin flip, as the no-stop check said.
- When the target was reached the runner made +$249 on average (0.91 stop-distances; median 0.67, 90th percentile 2.23, best 3.96). A market with
  no memory gives 1.0. So there was no extra follow-through after the first stop-distance.
- Runner exits: gave back one stop-distance 89.6%, stalled 30 minutes 7.5%, the close 1.9%, exactly breakeven 0.9%. Median time in the trade:
  19 minutes. A trail of one stop-distance is about four minutes of ordinary range, so few runners survive long enough to run.
- **What the plan needs:** it pays about +$522 when the target is reached and costs $546 when it is not, so it needs the target reached about
  52% of the time. These entries gave 48%.

Described, counted 0 (41 numbers; none is a finding):
- Controls on the same 219, same stop: both contracts out at the target -$17.78; both held to the close with the stop -$59.07.
  Runner variants: giveback only -$27.88, stall only -$41.45, breakeven only (held to the close) -$25.25.
- Stop 0.30 of ADR20 ($546 a contract): -$101.44 (target 39.3%, stop 45.7%). A flat 25 points: -$48.19 (flagged: under one minute's bar in the
  latest years, section 11.9 point 2).
- Other arms at 0.15: fresh -$38.33 (236), yesterday -$18.93 (576), 10-session contested -$60.85 (147).
- All 1,031 trades of the 5-session view at 0.15: -$25.58 (90% -$54 to +$2; target 49.4%, stop 49.3%); both out at the target -$5.64.
  At 0.30: -$75.26. Flat 25 points: -$78.19.

**Autopsy.** (1) The entry carries no direction, and no stop, target or runner can add it: the first target was a coin flip. (2) The runner's
premise (once it has gone one stop-distance it tends to keep going) did not hold: 0.91 against the 1.0 of a market with no memory. (3) The
picture of 2022-06-29 shows the cost of a close trail: the runner was out at +1.5 points minutes before a 150-point run; but the wider stop
and trail (0.30) did worse on average, not better.

**Audits.** Every one of the 16,146 results (the plan, the placebo and the runner variants on all 1,794 trades and three sizes) rebuilt by the
second method on raw bars: 0 mismatches (`managed_audit.json`). The first contract's result equals the plain target trade on every row (asserted).

**Next steps (as fixed in 11.7).** PARKED. No other stop size, target multiple, stall window or giveback distance for this entry on 2016-09 to
2025-05. The plan itself is a sound shape and can be put on any entry that is right more than about 52% of the time; this entry is not one.
Pictures: the same four seed-drawn cases redrawn with the plan, `scratch/edge_plan/tpo_value_edge/examples_managed/` (3 of the 4 won; the
sample rate is 48%); all four were sent.
