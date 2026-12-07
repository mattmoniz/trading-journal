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

## 12. Row 366: wait for the second or third test, and read the volume (registered 2026-12-07 11:56 ET, before any outcome of these rules is read)

The user, after rows 364 and 365 read the first test of a value edge as a coin flip: "maybe not putting the runner on with the initial order, maybe you
add one as a runner if it comes back again? From what I'm seeing, I think you're getting good looks from these charts. It's just sometimes it comes back
once, twice, three times, and if you're not getting in on the first time, but you're waiting for a second or the third time to support it and then if
volume ... is disappearing on one side versus the other, or there's some elements there at the tick level that you can spot something that a human eye
would be able to spot that would allow us to gain conviction and where to enter becomes more nuanced".

Script `scripts/edge_plan/edge_retest.py`; pictures `scripts/edge_plan/edge_retest_examples.py` (after the look); claim `edge_retest_flow_20261207`.

### 12.1 What is already known, said first

- The FIRST test of these edges is a coin flip. Row 365: first target 48.4% against stop 50.7% on the 219 contested value-edge entries; 49.4% against
  49.3% on all 1,031 five-session entries. Row 363: the overnight range, yesterday's value and the first-hour range, first failed test each, not shown.
- Counting the rounds alone did not help where it was tried: at range breaks "reaching 2 / 3 / 4+ rounds does not help" (row 291, a powered null), and in
  row 363's tight-stop shape the later trips were not consistently better than the first.
- Volume alone at a failed push did not help: fading a failed push lost (row 286), a 30-second stalled push was not shown (row 288), and "who got nowhere"
  matched the later break only 47-48% of the time. "Who moved it easily" matched 56.6% / 60.1% (row 291): a lead, never tested as an entry.
- NEW here: a known edge x the number of the test x a tick reading compared with the PREVIOUS test of the same edge. Never tested together.

### 12.2 Mechanism, written before the data

Who is forced to act: at a known edge, sellers pushing under a floor (the attackers) meet buyers resting there (the defenders). A push that trades under
the edge and closes back above it has failed once. Two stories, with opposite predictions:

- **The user's (attackers run out).** If the sellers come back a second or third time with a smaller share of the aggressive volume, they are running out
  of inventory or conviction; late sellers are trapped and must buy back; the defenders then move price away. Prediction: later tests whose attack share
  dried up hold MORE often than a coin flip, and more often than later tests where it rose.
- **The rival (the wall thins).** Every test eats resting buy orders; fewer are left each time; "the more a level is tested the weaker it gets".
  Prediction: later tests hold LESS often.

Either result teaches something, because the two stories disagree on the same number.

### 12.3 Facts read before the rules were fixed (no trade outcome)

- How far must price leave the edge for a return to count as a new test? At 0 / 0.03 / 0.05 of ADR20 the median time between "tests" of the value edge is
  1 / 2-3 / 4-5 minutes (the same visit seen twice). At 0.10 it is 15-16 minutes: a return a person would call a new test. Fixed at 0.10.
- The value edge alone gives 1,086 later tests on 521 days. Halved by a volume reading, the test could only confirm a hold rate from about 58 in 100.
  Widened, before any outcome, to four known edges (the 5-session value range, yesterday's value area, the overnight range, the first-hour range):
  11,816 tests, 5,224 later tests with a reading on 1,563 days (one entry bar and side counted once).
- A visit lasts ONE minute at the median (poke and reclaim in the same bar). A reading over the visit alone is one minute's flow. The reading window was
  widened to the five minutes into the test plus the visit: median 6 minutes, 9,792 contracts (10th percentile 3,655).
- The attackers' share is 0.515 at the median, and on 44% of later tests it moved by under 0.02 from the previous test. "Smaller than last time" would
  call a coin-noise move a signal on almost half the tests. DRIED UP was therefore fixed as a CLEAR drop: the bottom third of the changes, judged against
  earlier dates only (no fixed cutoff, no lookahead).
- Tick files: aligned with the minute bars on 99.82% of tests (the ticks of the poke minute span the bar's own range); the two clocks agree on 100%.

### 12.4 Exact rules

1. **Edges**, each known before it is used: V5 the highest value-area high and lowest value-area low of the prior 5 sessions (row 364); S2 yesterday's
   value area; S1 the overnight range (18:00-09:29; tests 09:30-09:59); S3 the first-hour range (tests from 10:30). Tests may start until 15:00.
2. **A test** of a floor (a ceiling is the mirror): a bar trades under the edge when the bar before closed inside the range, and a bar closes back above
   the edge within 30 minutes.
3. **Numbering**: tests of one edge are numbered through the day. A new test needs price to have moved at least 0.10 of ADR20 away from the edge since
   the previous visit ended; otherwise it is the same visit. The sequence ends at a poke that is not reclaimed within 30 minutes (the edge gave way).
4. **Entry**: the open of the bar after the reclaim, by 15:30, with the defenders (long at a floor, short at a ceiling). One contract.
5. **The tick reading**: over the approach and the visit (from 5 minutes before the poke bar, not earlier than the previous test's entry, up to this
   entry): attackers' aggressive contracts / all aggressive contracts (sells at a floor, buys at a ceiling). Its change from the previous test of the same
   edge is ranked against the changes on earlier dates (at least 200 of them): bottom third = DRIED UP, top third = CLEAR RISE.
6. **Outcome**: from the entry, which comes first: 0.15 of ADR20 with the defenders (the edge held) or 0.15 against (it broke; a bar touching both
   counts as broke; a bar opening through fills at its open); neither by 15:59 = out at that bar's open. Costs 1.5 points a contract.
7. **Baseline**: the same entry taken the other way. The same entry bar and side reached through two kinds of edge counts once (V5, S2, S1, S3 order).
8. NQ cash sessions 2016-09-09 to 2025-05-16. Nothing after 2025-05-16 and nothing before 2016-09-09 is read. Ticks are read only up to each entry.

### 12.5 What is counted

Family `tpo_value_edge_20261207`: its counted tests 4 and 5, so both p values are multiplied by 5 against 0.10.

- **T1 (the user's rule):** later tests (2nd on) whose attack share dried up. SHOWN: average after costs above zero, family p at most 0.10, above the
  same entries taken the other way (gap p at most 0.10), both halves above zero (split 2021-01-01). LEAN: the same with the raw p. Otherwise NOT SHOWN.
- **T2 (does the tick reading sort):** dried-up later tests minus clear-rise later tests, before costs. SHOWN: gap above zero, family p at most 0.10.
  LEAN: raw p. Otherwise NOT SHOWN.

Described, fixed now (30 groups, 32 after review J229, each: count, how often it held / broke, dollars a trade, a winner, a loser, the other way): tests 1, 2, 3, 4+; all
later tests; the three thirds; share smaller than last time or not (any size); defenders or attackers the aggressors (later, and first tests); the
visit-only share smaller or not; the approach-only share smaller or not (added on review J229, before the look); attack volume a minute fell or not; T1 by side, by kind of edge, by era; the third test or later with a dried-up share.

### 12.6 Power and odds, before any outcome

- T1: 1,593 tests on 981 days. It finds a hold rate from about 54.6 in 100 (about 22 dollars a trade on one micro today).
  In the house unit that is a smallest findable move of 0.0139 of ADR20 (outcome spread 0.15 by construction, days as the unit): inside the 0.015
  bar, so a NOT SHOWN here counts as a powered null (the first for this idea).
- T2 finds a gap in the hold rate from about 6.6 points.
- What the plan needs: row 365's stop, first target and runner pay from a hold rate of about 52 in 100. An entry right 52 or 53 times in 100 would be
  real money and this test would NOT see it.
- Odds, shaded for how often leads have failed on fresh data here: T1 SHOWN about 1 in 12; LEAN about 1 in 8; T2 sorts about 1 in 8; a described lead
  worth a forward log (most likely the easy-mover reading or the third test) about 1 in 4; most likely, about 2 in 3: hold rates between 47 and 53 on
  both, not shown.

### 12.7 Next steps, fixed now

- **T1 SHOWN or LEAN:** not a trade yet. One check on data it was not found on: a live flag that logs every later test with its reading (log only),
  judged forward; in parallel the user's stop / first target / runner plan is put on these entries on paper. Sim1 only after the forward check.
- **T2 SHOWN or LEAN, T1 not:** the reading sorts but the entry does not pay on its own: keep the reading as the filter of the live watch flag.
- **Both NOT SHOWN:** parked. Autopsy = which story the numbers favoured (the hold rate by test number and by third). Not to be re-cut on these years:
  another separation, reading window, distance, third or list of edges. The live watch flag can still be built for learning if the user wants it.
- Retire rule (co-025): never on this test alone.

### 12.8 Checks before the look (no market outcome read)

- Self-test: 50 cases pass (the test sequence, both sides, by two methods; the tick sums by two methods; the clock; the causal thirds; the exit rule
  against the house walker on mirrored prices).
- Every edge-day's test sequence rebuilt by a second method on real prices with the two sides written out: 17,186 edge-days, 0 mismatches. Every tick
  sum rebuilt by a second method: 0 mismatches.
- No-skill check on exact random walks (the minute highs and lows are true extremes of a finer walk): 24 walks, 28,653 tests: test 1 +0.009 of the distance (standard error over walks 0.008), test 2 -0.003 (0.011), test 3 and later +0.018 (0.017); held 49.8% to 50.7% in every group; later tests by kind of edge all within 1.6 standard errors of zero. So a later test existing does not by itself tilt the result. 57,306 results rebuilt by the second method, 0 mismatches. (Run before the clear-drop rule was fixed; 16 further walks with the final labels are added below before the look.)
- The same check on 16 further walks with the final labels (19,236 tests; 38,472 results rebuilt, 0 mismatches): test 1 -0.001 of the distance
  (0.010), test 2 -0.008 (0.016), test 3 and later -0.016 (0.019); dried up -0.027 (0.033), clear rise +0.006 (0.017); by kind of edge +0.031,
  -0.046, +0.026, -0.009, the largest 1.8 standard errors from zero (yesterday's value; -0.013 on the first 24 walks). Read as noise: nothing
  repeats in sign across the two batches. Yardstick for the real result: a no-skill world reads within about 0.03 of the distance of zero.
- Dry run of the whole path on made-up walks with made-up flow: runs to the end, every group near zero, both tests NOT SHOWN.

### 12.9 Outside review (J229, Gemini Hydrogen High, 2026-12-07; before the look)

`scratch/hydrogen_queue_reports/J229.md`: **SAFE TO SPEND, no required fix.** Found sound: the test sequence and its numbering (no lookahead); the causal
thirds; the tick window (nothing at or after the entry); the first-passage outcome as a fair first screen; the selection question (a later test existing
does not tilt a memoryless walk; the random-walk check covers it); the statistics and the x5 step; no crash path on real data.

Taken, all before the look:

1. LEAN in the code now asks for the gap over the other way at p 0.10 as well, as 12.5 says (the code had the looser house form).
2. Every tick sum of the visit-only and approach-only windows is rebuilt by the second method too (the main window already was).
3. The 16 walks with the final labels were run and recorded (12.8).

Its trade-thinking point, and what was done with it (hr-035: the diagnosis is taken, the remedy is mine): the reading window ends at the entry, so it
includes the reclaim itself; strong buying on the reclaim lowers the attackers' share just as absent sellers do. A veteran would read the approach alone
(the five minutes before the poke bar). The counted reading is NOT changed after registration (the reviewer's own caution: a late change adds a degree of
freedom); the approach-only share is added as a described reading (smaller than on the previous test, or not), so the result will say whether the two
readings disagree. Its caution on pooling (the overnight range, tested only 09:30-09:59, is the least like the value-edge charts) is answered by the
described split of T1 by kind of edge.

Limits it listed, kept as limits: both methods share the edge levels, the clock, the tick side convention and the exit rules by design (each is
self-tested or was audited in rows 363 / 364); the audit stage rebuilds the test list and every scored result, not the statistics.

### 12.10 RESULT (look 1025, run once 2026-12-07 12:02 ET; written 12:05 after the audit)

**Both NOT SHOWN. T1 came out on the wrong side of zero, on both halves. A powered null for the user's rule (the first).**

| Counted test | n | Result | Verdict |
|---|---|---|---|
| T1: later tests, attack share dried up | 1,593 on 981 days | held 46.2%, broke 51.6%; -18.47 dollars a trade after costs (90% -29.94 to -6.88; p 0.996); halves -0.0113 / -0.0092 of ADR20; the same entries the other way +11.79, gap -30.26 (p 0.98); a winner +267, a loser -272; -20.33 without the best ten | NOT SHOWN |
| T2: dried up minus clear rise | 1,593 / 1,525 | -3.03 dollars (90% -16.40 to +9.71; p 0.66) | NOT SHOWN |

Dollars are one micro at today's range (ADR20 910.4), an average over all trades, winners and losers together, after costs.

**The autopsy the plan asked for: which story did the numbers favour?** The rival one, mildly: the more often an edge was tested, the less it held.

| Test of the edge | n | Held | Broke | Dollars a trade | The other way |
|---|---|---|---|---|---|
| 1st | 5,874 | 48.6% | 50.3% | -7.79 | +1.51 |
| 2nd | 2,887 | 48.0% | 50.6% | -10.38 | +4.19 |
| 3rd | 1,376 | 47.6% | 50.5% | -11.22 | +5.22 |
| 4th or later | 1,207 (524 days) | 44.5% | 52.7% | -26.76 | +19.85 |
| all later | 5,422 | 47.1% | 51.0% | -14.30 | +8.00 |

**The tick readings did not sort holds from breaks.** Dried up 46.2% held, in between 48.3%, clear rise 47.0%. Share smaller than last time (any
size) 46.3% against 47.8%. The visit-only share smaller 45.8% against 48.2% (the wrong way round for the idea). The approach-only share (review J229)
46.9% against 46.3%. Attack volume a minute fell 47.1% against 46.9%. Defenders the aggressors 48.0% against 46.7% (later tests); on first tests
47.6% against 48.8%.

**T1 split (described).** Floor longs 48.9% held / 50.1% broke, -5.89; ceiling shorts 43.3% / 53.2%, -32.09 (the other way +25.38): most of the
gap is at ceilings, in years when the market rose. By edge: 5-day value -18.23 (271), yesterday's value -17.25 (520), overnight range -14.14 (225),
first-hour range -21.38 (577): the same sign on all four, so the pooling did not hide a value-edge effect. By period: 2016-19 -35.47 (the other way
+29.47), 2020-22 +3.26 (-10.27), 2023-25 -23.01 (+15.90). Third test or later with a dried-up share: 45.7% held, -18.94 (714).

**What it means.** Waiting for the second or third test did not make the fade better, with or without the volume reading; the fade of these edges
held between 44 and 49 times in 100 in every group, and the user's stop / target / runner plan needs about 52. Adding a contract when price "comes
back again" is this same later-test entry: it adds risk at a slightly worse entry than the first. The other side (trading WITH the break on a later
test) read +8 dollars a trade over all later tests and +20 from the fourth test on, but it was NOT a registered test, it is absent in 2020-22, and
much of it is the market's own rise at ceilings: a lean to watch forward, not a finding.

**Audit (the same care as for a good result).** Every scored result rebuilt by the second method on real prices with the two sides written out:
23,632 results, 0 mismatches. The test list rebuilt: 11,816 tests, identical. Before the look: 17,186 edge-days rebuilt, 0 mismatches; every tick sum
rebuilt, 0 mismatches. Yardstick: a no-skill world read within about 0.03 of the distance; T1 read -0.054 (46.2% - 51.6%).

**My error, caught before anything was sent:** the picture script first drew its cases from a list built in a different order (the reading applied
before the one-entry-bar rule: 1,599 trades, not the counted 1,593). Fixed to use the counted list itself; the four pictures were redrawn from it.
Pictures: `scratch/edge_plan/edge_retest/examples/` (seed 366, 4 drawn, all 4 sent; 2 held, 2 broke; the population holds 46.2%).

**Next steps (as fixed in 12.7).** PARKED. A powered null (smallest findable move 0.0139 of ADR20, stated before the look): the first for "a later
test with the attackers' volume drying up holds". Not to be re-cut on 2016-09 to 2025-05: another separation, reading window, distance, third or
list of edges. Open to the user: a live watch flag that logs every test of the day's edges with its number and reading (log only), which would also
be the forward check of "a level tested four times gives way".

## 13. Row 367: the live watch flag, every test of the day's edges with its number (registered 2026-12-07 12:22 ET; log only, no orders)

The user was offered, after row 366: "A live watch flag on the Models tab that marks each test of the day's edges with its number (log only, no
orders)" and answered "Yes to 1 and 2" (1 = the restart for the Sim1 break-trade fix, 2 = this flag).

Script `scripts/edge_plan/edge_test_watch.py`; driver `server/services/edgeTestWatch.js`; tables `edge_test_log`, `edge_test_days`; claim
`edge_test_watch_live_20261207`.

### 13.1 What it is for, said plainly

A learning aid first. While the day unfolds it shows which known edge is being tested and whether this is its 1st, 2nd, 3rd or 4th-or-later test, next
to what 2016-2025 said about that test number (row 366). It is NOT a signal: no order, no `active_setups` row, nothing reads it to decide anything.

It is also the only fair way to ever check row 366's untested lean ("from the fourth test on, the edge more often gives way"), and that check is SLOW:
see 13.4.

### 13.2 Rules: the same functions as row 366 (hr-022)

- Edges, a test, the numbering, the entry bar: section 12.4 rules 1 to 4, through `edge_retest.find_all` (-> `tests`), `tpo_value_edge.day_table` /
  `edges_for` and `failed_breaks.refs`, imported, not copied. Separation 0.10 of ADR20; a poke not reclaimed in 30 minutes ends that edge's sequence.
- Bars: the prior sessions from the nightly stitched minute file (the research source); today's minutes from the app's bar feed, where a minute is
  visible only after it has ended. Today's partial session is marked usable so the research functions give its edges; nothing else is changed.
- The live state of an edge (not tested / held n times / being tested now / gave way) comes from one small walker in the watch script that must
  reproduce `edge_retest.tests` exactly on every run (asserted), so the number shown is the research number.
- The tick reading of row 366 is NOT shown or logged live: it did not sort (T2 not shown, five variants).

### 13.3 What is stored (no outcome column anywhere)

- `edge_test_log`: one row a numbered test, frozen at its first insert: date, kind of edge, side, level, test number, poke minute, reclaim minute, entry
  minute, the entry bar's open, how far price had left the edge since the previous visit, ADR20, when it was logged and how many minutes late. Also one
  row when an edge gives way (with how many tests had held before).
- `edge_test_days`: one row a day: the day's edges, ADR20, how many runs, the last bar seen; and, on the next day's first run, the day rebuilt from the
  stitched file with the count of tests that differ from the live log.
- The card's data: key `edgeTests` merged into `public/learning_monitor.json` (its own key only), already served to the Models tab.

### 13.4 The forward read, fixed now, and its power

- 2016-2025: the edge held 48.6 / 48.0 / 47.6 / 44.5 in 100 on its 1st / 2nd / 3rd / 4th-or-later test; from the 4th test on it broke 52.7 in 100.
- To tell that 4th-test gap (8.2 points) from a coin flip, one-sided 0.10 with 80% power, needs about 670 fourth-or-later tests. 2016-2025 had 1,207 in
  8.7 years, 139 a year: about 4.8 years of logging, before allowing for same-day clustering. Nothing shorter can settle it.
- ONE scored read is allowed, at 670 fourth-or-later tests on time (logged within 3 minutes of the entry bar): the trade of 12.4 rule 6 taken WITH the
  break, costs taken, a FORWARD look logged first, family p against 0.10. The script refuses a scored read before that count and refuses a second one.
- Until then, Saturday reviews read counts only (tests by number, late rows, days without a run, rebuilt-day mismatches). No outcome is computed.

**13.4 WITHDRAWN 2026-12-07 (before any forward entry was scored; the log held 3 late rows of 2026-12-07):** the single forward read is now register row 376's pooled read (`docs/BREAK_LEAN_VAULT_PREREG_20261207.md` section 11: rows 366 / 83 / 369 with the break, one read at 930 pooled entries, about 2.4 years). The 4th-test-on trade is its arm A1. `edge_test_watch.py read` points there.

### 13.5 Next steps, fixed now

- **Confirm** (the read shows the break side above zero and above the fade side): a paper log of "with the break from the 4th test on", then Sim1.
- **Fail** (not shown): the flag stays as a learning aid or is switched off, the user's call; the lean is dropped.
- **Continue** (before the read): keep logging. If the user finds the card useful for their own reading, nothing more is needed. If the user wants a
  faster answer, the only honest route is more edges or more markets, each a new registered test.
- Switch off: `EDGE_TEST_WATCH.enabled = false` and a flat restart. Never retired on an estimate (co-025).

### 13.6 Failure autopsy (what would make the log useless; checked at each Saturday review)

- Live numbering differs from the research numbering: the next day's first run rebuilds the day from the stitched file and stores the mismatch count.
  More than 2 in 100 tests differing = fix the logger before any read; differing rows are excluded from the read.
- Late rows (over 3 minutes after the entry bar: a restart, an outage, a stale feed): kept, flagged by `late_min`, excluded from the read.
- A day with no run has no `edge_test_days` row and is listed as missing, not silently absent.
- The stitched file not refreshed overnight: the run says "edges not available" on the card (a visible failure) and logs nothing that day.

### 13.7 Built, checked and reviewed (2026-12-07 12:45 ET); logging today from a session-bound loop since 12:49; the daily driver waits for a flat restart

Checks, none of which reads an outcome:

- Self-test: 3,616 cases pass (hand cases for the walk, the roll-day rule and the card's sentences; on 300 random walks a longer run of bars never
  changes an earlier test and the state only moves one way). One hand case of mine was wrong and was corrected before anything else ran: the bar
  that closes back inside counts toward "price left the edge" (its own high is included), as in the research walk.
- Parity replay on the last 20 stored sessions, each cut at 18 clock times: the pass as of the cut lists exactly the whole-session run's tests whose
  entry bar is at or before the cut. Before the review: 342 cuts, 99 numbered tests, 0 mismatching cuts. After the review's fixes: 20 sessions (1 without edges), 342 cuts, 99 numbered tests, 0 mismatching cuts (finished 12:53); the same run asserts the yesterday's-value fallback equals the research value on every stored session.
- The app's bars against the stitched bars on the last 10 stored dates: 0 differing prices in the minutes both hold; the same numbered tests from
  both sources on all 9 sessions (one date was a holiday).
- Driver: 16 checks pass (the child stubbed). Frontend lint clean, build passes. Both cards opened in a real browser with a dry pass's card put in:
  0 page errors (`scripts/edge_plan/edge_test_watch_page_check.mjs`).
- Invariant suite: only the standing data alerts on other setups (135), none on these tables or files.

Outside review J230 (Gemini Hydrogen High, review only): FIX FIRST, three required fixes. All three diagnoses were right and were taken:

1. **Roll days.** The app's bar feed shows ONE contract a calendar date, chosen by volume and re-chosen at every ingest. So last evening's bars and
   today's can be two contracts, and the feed can switch all of today's bars to another contract during the session; my cash-bars-only check saw
   neither. Now: more than one contract in the session's bars from 18:00, or a contract different from the one stored at the day's first pass, makes
   the day `ROLL_DAY`, and it stays one (`roll_reason()`; `edge_test_days.contract`). The card also says when the contract changed since the last
   session (yesterday's levels are then in the old contract's prices, as they are in the research sessions). Its remedy "read `price_bars`
   instead" was not taken: one feed stays the source; the two detections it also named were.
2. **Yesterday's value could be missing for a just-opened session.** `failed_breaks.refs` lists "yesterday's value area" for a session only once
   that session has a volume profile of its own (its bars span 3 price levels). Its remedy (edit `refs`) was NOT taken (hr-035): looks already spent
   rest on that function. Instead the watch script fills the value with `prior_value()`: the same function on the same bars, asserted against what
   `refs` reports on the session before at every use, and against `refs` on every replayed session.
3. **A failed card write passed silently.** It now fails the pass, and the driver records the failure.

Its smaller points, taken: the database being down shows on the card; no "stopped updating" banner at a weekend; plainer words for "no bars" and
for an early close; the count that triggers the read leaves out half days, days whose rebuild differed and days without edges; file handles closed.
Recorded, not changed: the card shows a test whose entry would come after 15:30, the log leaves it out (the research population does too).

The read rule of 13.4, made exact at the reviewer's request: family `edge_test_watch_forward`, ONE counted test. Population: rows with event TEST,
number 4 or more, logged on time (`late_min` at most 3), one entry bar and side counted once (V5, S2, S1, S3 order), on days with state OK, at
least 300 cash-hours bars and no rebuild mismatch. SHOWN: the with-the-break trade's average after costs above zero with p at most 0.10, and
above the same entries faded (gap p at most 0.10). Anything else: NOT SHOWN.

Known limits: the first pass after a restart logs the day's earlier tests as late; half days are logged and dropped at the read; the edges of the
day after a contract roll are in the old contract's prices.

Running today, 2026-12-07 (added 12:53): the server's per-minute driver only starts with a restart, and Sim1 has been in a break trade since 12:34, so for today the same logger (`edge_test_watch.py log`, unchanged) runs once a minute from a loop tied to the working session until 16:02 New York, then ends by itself. First pass 12:49: the day line reads OK, contract NQZ26, 8 edges; the two tests the day had already made (overnight low, entry 09:46; first-hour low, entry 12:40) were written and correctly marked late (182 and 8 minutes), so neither counts toward the read. The card reaches the phone page and the app through the existing summary path with no restart. One wording slip seen on the real card ('1 pts') was fixed with two new self-test cases. From tomorrow the flag runs only after the flat restart; until then the card says truthfully when it last updated.

### 13.8 LIVE since the 2026-12-07 13:24 ET flat restart

The user: "Go ahead and restart". Sim1 was flat (the break trade closed 13:13; no working order; broker position messages 0; no unconfirmed close); the
session-bound loop was stopped first. `systemctl --user restart trading-journal-server.service` 13:24:26; one server process; boot self-test passed; the
switch re-armed itself after a clean fresh reconcile (13:24:35); log line `[edgeTestWatch] started`; the driver's first pass by itself 13:24:37 and one a
minute after (checked to 13:33); no duplicate break row for today. From here the flag runs every cash session without a session. Owed: the first pass on
2026-12-08 rebuilds 2026-12-07 from the stitched file and stores the comparison.

## 14. Row 368: how an edge is defended, the larger direction, and the break out of the channel (registered 2026-12-07 13:20 ET, before any outcome of these rules is read)

The user, after row 366's result and the watch flag (row 367): "With regards to how many times it takes to break, you need to see I guess at the point
where it's coming back a second and third time, is it making higher lows or lower lows? How is it being defended? Is it being defended with a lot more
volume or no? Does volume sort of show up and then disappear? ... it's not going to be defended every day ... After the market has expanded one day, you
should probably expect it to expand a little bit more either up or down. So trying to play defended values against the larger market direction, the
four-hour chart or the one-day chart ... doesn't make sense ... maybe even consider getting in at the break of the new level. So if a certain level is
being supported, but it's kind of in a channel, once it breaks to the upside of that channel, it's probably gonna run. So hopping on right as it breaks,
if it's possible to tell at that moment if there's a jolt of some kind that's bigger than the previous two or three jolts in that channel ... the third
or fourth time that the volume has greatly increased or ... the delta cumulative tick has sort of increased gradually to one direction".

Script `scripts/edge_plan/edge_defence.py`; pictures `scripts/edge_plan/edge_defence_examples.py` (after the look); claim `edge_defence_20261207`.

### 14.1 What is already known, said first

- Nothing here is "already working". Row 366 (this morning): later tests of these edges held 48.0 / 47.6 / 44.5 in 100 on the 2nd / 3rd / 4th-or-later
  test, the fade lost, and the attackers' share of the volume (four forms: whole window, visit only, approach only, raw volume) did not sort it. So Q1 and
  Q2 ask whether a new reading SORTS a losing fade into a tradeable part and a part to stand aside from; they cannot "improve a working trade".
- Higher lows: row 221 (long at the 2nd+ higher low in a quiet tape) leaning, not shown, flat 2016-22, a Sim1 trial; row 362 not shown. Never read at a
  known edge against the previous test of that edge.
- The larger direction: row 345, the break trade earned more after a down week (a lean, +23 dollars, forward only). Never read on the defence of an edge.
- Volume and delta before a break: row 293, the cumulative bought-at-ask against sold-at-bid called the break side overnight (61 to 62 in 100) and NOT in
  the US session (53.6 / 47.5); row 291, counting the rounds did not help at breaks, "who moved it easily" stayed a warm lead; rows 332 / 358, speed into
  the break closed as a helper of break and run (a different break: the first-hour and overnight range; speed in absolute terms, not against the
  channel's own earlier pushes).
- Break and run itself: held on 2010-2016, faded in 2023-25, a small loss on May 2025 to December 2026, live costs unmeasured.
- NEW here: (a) the low of a later test against the low of the previous test; (b) the side of the defence against the 5-day direction; (c) the break out
  of the channel that forms above a twice-defended edge, with the jolt, the volume and the delta read against that channel's own earlier minutes.

### 14.2 Mechanism, written before the data

- **Q1, the shape.** At a floor, buyers who step in earlier each time (a higher low) show a defence gaining strength; sellers who get deeper each time
  (a lower low) show it eroding, and the stops under the last low get run. Rival story (the "spring"): a deeper poke that is still reclaimed has cleared
  more stops and trapped more late sellers, so IT is the better long. The two stories disagree on the same number.
- **Q2, the larger direction.** With it, the defenders are the larger players adding on a pullback; against it, they stand in front of a trend and the
  trend's own players sell the bounce. Rival: five daily closes carry little information for the next few hours; a floor / ceiling gap is only the
  market's drift (row 366: ceiling shorts -32, floor longs -6). The side is therefore taken out of the comparison.
- **Q3, the channel break.** Sellers have failed twice at the floor; their stops and the breakout buyers sit above the bounce highs; a close above forces
  covering. Rival: that close is where the bounce is most stretched, and in row 366 price reached the far side DOWN slightly more often than up after a
  later test.

### 14.3 Facts read before the rules were fixed (no trade outcome)

- Later tests (2nd on), one entry bar and side once: 5,422 on 1,626 days. Higher low 2,919 on 1,374 days; lower low 2,336 on 1,224 days; the same tick 167.
- With the 5-day direction 2,439 on 1,012 days; against 2,974 on 1,089 days. The 2 x 2: with + higher low 1,302, with + lower low 1,071, against + higher low 1,614, against + lower low 1,261. After an expansion day 2,226, after a narrow day 1,321.
- Channel breaks after 2 held tests: 1,408 on 1,027 days (162.2 a year); the channel is 0.155 of ADR20 tall at the median and the break comes 14 minutes after the second test's reclaim. At 2 tests 1,009, at 3 268, at 4 or more 131. By era 506 / 525 / 377.
- With a jolt (minute form) 324 on 302 days (37.3 a year); the 30-second form on trades 211. A tick reading exists for 1,405 of the 1,408 breaks.
- The user's 'bigger than the previous two or three jolts' needs 3 or more tests for two earlier pushes; that leaves about 400 breaks, and with the jolt far fewer. The counted population is therefore every break after 2 held tests; the count of tests and the jolt are read-outs.

### 14.4 Exact rules

1. **The tests** are row 366's, unchanged and imported (the same 11,816; `edge_retest.find_all`): four known edges, a new test needs price to have left
   the edge by 0.10 of ADR20, the sequence ends at a poke not reclaimed within 30 minutes. Everything below is in the side's own frame (a ceiling is the
   mirror of a floor).
2. **Higher low / lower low** (`hl`): the lowest tick of a later test, from its poke bar through its reclaim bar, against the lowest tick of the previous
   numbered test of the same edge that day. Higher = +1, lower = -1, the same tick = 0 (left out of Q1). Known at the reclaim, before the entry.
3. **The larger direction** (`with5`): sign of yesterday's cash close minus the cash close 5 sessions before it. A floor defence after an up reading, or
   a ceiling defence after a down reading, is WITH; the opposite is AGAINST. Known before the open. One horizon only, fixed now: the user named the
   4-hour, 12-hour and daily charts; 5 daily closes is the plainest "daily chart direction" and is the horizon of row 345's lean.
4. **After an expansion day** (`exp_y`, described only): yesterday's cash range over its own ADR20, ranked against the 250 sessions before it (at least
   100): top third = expansion, bottom third = narrow.
5. **The channel break** (`channel_break`): once an edge has held 2 numbered tests, the channel top is the highest high since the first test's reclaim
   bar. The break bar is the first minute, after the second test's reclaim, that CLOSES above every high so far, while the edge is still defended (a
   poke not reclaimed within 30 minutes ends the channel; a minute that belongs to a poke is never the break bar and its high joins the top). Entry at
   the next minute's open, by 15:30, WITH the break. One per edge, side and day; one entry bar and side counted once.
6. **Outcome**, the same yardstick as row 366 so the numbers compare: first passage to 0.15 of ADR20 either way from the entry, a bar touching both
   counts against, else the 15:59 open; one contract, costs taken. Q1 and Q2 score the fade (row 366's own trades: the results must equal row 366's saved
   results, asserted in the audit); Q3 scores the trade with the break. Baseline: the same entry taken the other way.
7. **Read-outs at the break, from the tick store, described only** (`tick_readings`): the jolt (the break bar's open-to-close move bigger than every
   earlier minute's in the channel; and its 30-second form on trades); the cumulative delta (aggressor contracts with the break minus against, over all,
   through the channel) and the volume surge (the break minute's contracts over the channel's contracts a minute), each ranked in thirds against earlier
   dates. No tick is read past the break minute.

### 14.5 What is counted

Three tests, the family's 6th, 7th and 8th (tpo_value_edge_20261207; x8 at 0.10; months resampled together):

- **Q1** the gap, higher-low later tests minus lower-low later tests. SHOWN: gap above zero and 8 x p at or under 0.10; LEAN: raw p at or under 0.10.
  The p for the opposite sign is printed beside it (if lower lows hold more, that is said as described, not as a pass).
- **Q2** the gap, WITH minus AGAINST, each side's own mean taken out first. Same words.
- **Q3** all channel breaks, after costs: mean above zero, both halves above zero, better than the same entries taken the other way (p at or under
  0.10), 8 x p at or under 0.10 (LEAN: the raw p).

Described only, no verdict word: the jolt, delta and volume read-outs; the number of tests at the break; eras (2016-19, 2020-22, 2023-25); side; kind of
edge; after an expansion / narrow day; the 2 x 2 of Q1 and Q2; how far price went against first. Six described gaps at a raw 0.10 give a false
"shown" more often than not (seen on random walks in the dry run), so none carries a verdict.
Row 83's both-edges test, if the user confirms its definition, would be the family's 9th.

### 14.6 Power and odds, before any outcome

House convention (row 366): a standard deviation of 0.15 of ADR20 a DAY, one-sided 0.10 / 8, 80% power. Smallest findable: Q1 0.0182 of ADR20 (6.1 in 100 of hold rate); Q2 0.0202 of ADR20 (6.7 in 100 of hold rate); Q3 0.0144 of ADR20 (4.8 in 100 of hold rate), inside the 0.015 line of a powered null. Described only: breaks with a jolt above zero 0.0266 of ADR20 (8.9 in 100 of hold rate); jolt minus no jolt 0.0310 of ADR20 (10.3 in 100 of hold rate).
In dollars on one micro at today's ADR20 (655.5 points): Q1 about 24, Q2 about 26, Q3 about 19 a trade; the jolt alone about 35, more than the break trade showed in its good years. For Q1 and Q2 a gap smaller than 6 in 100 would be missed, and would not make a 48-in-100 fade tradeable anyway.

Said to the user before the look (same session, before the tick pass): Q1 shown about 1 in 6, Q2 about 1 in 8, Q3 about 1 in 5; most likely none clearly shown. The jolt has too few
cases for a verdict (it could only confirm an edge larger than the break trade ever showed): a read-out. The rarer the rule, the stronger it must be for
history to confirm it and the longer a forward check takes.

### 14.7 Next steps, fixed now

- **Q1 or Q2 shown or leaning**: the reading becomes a logged field of the watch flag (row 367; an addendum registered first, log only) and the forward
  log is its check on data it was not found on. The fade stays untraded until then. **Not shown**: the reading stays off the card. Parked, not to be
  re-cut on 2016-09..2025-05: another way to compare the lows (all lows rising, depth in points), another horizon for the direction (1, 10, 20 days,
  today so far).
- **Q3 shown or leaning**: ONE check on data it was not found on before any paper trade. The 2010-2016 years are closed to break-trade variants and the
  held-back year needs the user's go, so the default is forward: the channel top goes on the watch card and each break is logged without an outcome,
  read once at a count fixed in that addendum. **Not shown**: parked; not to be re-cut on these years: another number of tests, another top, another
  separation. The read-outs cannot rescue it by themselves.
- Never retired on this test alone (co-025). A powered null counts as the first for each question it is powered on.

### 14.8 What would make the result misleading (checked in the write-up)

- The fade's pooled outcome on these tests is already known (row 366); only the new readings are unseen. A sort that appears in one era only is said so.
- A channel top far above the edge is "a new high since the first defence", not a tight channel: the result is shown by channel height.
- A break entered on the next minute's open after a jolt fills worse live (Sim1's first live break order today filled 19 points past the break bar's
  close). Any jolt figure is shown with that warning; the tested costs are the house costs.

### 14.9 Checks before the look (no market outcome read)

- Self-test: 20 hand cases pass (the channel break as a floor and mirrored into a ceiling, a wick that does not close above, a poke that gives way, the last-entry time, the day readings, the tick read-outs by hand). One of my own hand cases was wrong (I expected the reclaim bar itself as the break bar; by the rule a minute that belongs to a poke is never the break bar): corrected and recorded in the file before any real number was read.
- Dry run on made-up random walks: the whole path runs; Q1, Q2, Q3 all NOT SHOWN, as they must. Two of six described gaps came out under a raw 0.10 on made-up readings: the reason described gaps carry no verdict word.
- No-skill check on 120 exact random walks (142,325 tests, 17,209 breaks; 319,068 results rebuilt by the second method, 0 mismatches). On the 80 walks of the longer run every arm reads about zero before costs: higher low +0.0003 of the distance, lower low +0.0010, with +0.0000, against +0.0011, all channel breaks -0.0117 (the same-bar rule's small cost), jolt breaks +0.0061, breaks with the direction +0.0084; none beyond 1.5 standard errors. (On the first 40 walks 'breaks with the direction' read -0.051, 2.4 standard errors; it did not repeat.)
- Real data, outcome-blind: 11,816 tests (row 366's own) with their lows and day readings, 6,149 edge-day-sides searched for a channel break, 1,405 tick read-outs, each rebuilt by a second method (raw bars with explicit floor / ceiling inequalities; pandas shift / rolling for the day readings; group-by and as-of joins for the ticks): 0 mismatches.
- Outside review J231 (Gemini Hydrogen High): BEFORE the look; its findings are recorded in 14.10.

### 14.10 Outside review (J231, Gemini Hydrogen High, 2026-12-07; before the look)

Verdict: **ROW 368: SAFE TO SPEND**, no required fix. Its findings, each checked against the code:

- No lookahead found in the lows, the day readings (`day_context`, `rolling_third`), the channel break or the tick read-outs; the statistics match 14.5;
  the argument order of `diff_boot` is right; no crash path found after the look is logged.
- Optional 1, TAKEN before the look: the jolt is now rebuilt on the raw bars inside `find_breaks` as well (the second method had checked the break bar,
  the count of tests and the top, not the jolt). The break file is byte-for-byte unchanged by the added check (1,408 events).
- Optional 2, a note for the write-up: at the overnight range (S1) tests are numbered only 09:30-09:59, so `n` there counts only those, although the
  channel is followed until 15:30.
- A veteran's other readings, recorded and NOT taken (they would be a different rule; 14.7 bars re-cutting): the lows against the LOWEST earlier test
  (95, 99, 97 reads "lower low" here although 97 is above 95) or against the swing lows between tests; the direction from the overnight / gap structure
  as well as the daily closes; the jolt against the last 2 or 3 pushes only; the delta as a gradual build, not a channel total; the volume against the
  earlier pushes' peaks.
- Inherited from row 366 and unchanged: a later test at one kind of edge is kept when the same entry bar is a first test at another kind.
- Limits of the second method it named: both methods take the tests from `find_all`; the session closes and ranges come from the same day table; the
  tick clock and the 10-second marks are shared. (The tests themselves were rebuilt by row 366's own second method.)

### 14.11 RESULT (look 1026, run once 2026-12-07 13:27 ET; written 13:34 after the audit)

**NOT SHOWN on all three counted tests.** Q3 is a powered null (smallest findable 0.0144 of ADR20), the first for the channel break. Dollars are one micro at
the house ADR20 (910.4 points); in brackets at today's ADR20 (655.5). A winner makes about +267 (+192), a loser costs about -273 (-197).

| Counted test | Trades | Result | p (x8) |
|---|---|---|---|
| Q1 higher low minus lower low (the fade) | 2,919 / 2,336 | gap -0.71 (-0.5), -0.1 in 100 of hold rate; 90% -12.2 to +10.7 | 0.55 (1.0) |
| Q2 with minus against the 5-day direction, side taken out | 2,439 / 2,974 | gap +7.19 (+5.2), +1.3 in 100; 90% -11.1 to +24.7 | 0.25 (1.0) |
| Q3 every channel break, with the break | 1,408 on 1,027 days | -5.68 (-4.1) a trade; ran 48.6, failed 49.7; halves -0.0025 / -0.0037; no better than the other way | 0.79 (1.0) |

Described (no verdict word; six gaps were fixed before the look):

- The fade by shape: higher low held 46.8 in 100 (-15.00), lower low 47.3 (-14.29); the same at test 2 and at test 3+, on floors and on ceilings.
- The fade by direction: with 47.9 (-9.09), against 46.4 (-18.51). By side: ceilings AGAINST (shorting a ceiling in an up week) held 43.4 (-33.68), the worst
  cell; floors AGAINST (buying a floor in a down week) held 50.1 (+0.06), the best. One side fits the user's rule, the other reverses it: the market's drift.
- Eras, every fade arm: about -12 to -31 in 2016-19, about -3 to +8 in 2020-22, about -22 to -26 in 2023-25.
- Channel breaks by era: -1.03 / -13.21 / -1.42. By the number of tests at the break: 2 tests -8.17 (1,009), 3 tests +3.31 (268), 4 or more -4.84 (131).
- Read-outs at the break: jolt (minute) +3.99 on 324 against -8.57 without (gap +12.55, raw p 0.22); the 30-second jolt on trades -3.12 on 211; cumulative
  delta top third +0.83, middle -14.04, bottom +4.68 (no sort); volume surge top third +8.23 against bottom -10.10 (gap +18.33, raw p 0.17).
- **Two described leads, the user's own conditions applied to the break instead of the fade:** WITH the 5-day direction +10.69 (+7.7) on 656, ran 51.2 /
  failed 46.5, against -20.00 on 750 (gap +30.69, raw p 0.0185); the day after a NARROW day +32.80 (+23.6) on 337, ran 54.6 / failed 41.5, after a middle
  day -27.52 on 419, after an expansion day -13.23 on 595 (expansion minus narrow -46.03, raw p for the opposite sign 0.008). Jolt and with the direction
  +32.46 on 133. With six gaps looked at, a raw 0.0185 is about 0.11 and a raw 0.008 about 0.05 after the count: leads, not results. The second runs
  AGAINST the user's "after an expansion day expect more expansion" for this trade (the fade read the mirror image, weakly: held 48.9 after an expansion
  day, 45.6 after a narrow day).
- How far against first: the median winner went 0.33 to 0.35 of the stop distance against the trade before it worked (about 33 points today).

Audit: 23,632 fade results and 2,816 break results rebuilt by the second method, 0 mismatches; the 11,816 fade results equal row 366's saved results;
the 1,408 break events rebuilt from the bars, equal.

**Post-look fairness audit (described; `scripts/edge_plan/edge_defence_late_audit.py`).** A picture example showed the rule entering late after a fast
rejection: the rule waits for a close beyond EVERY extreme the channel has printed, and a minute that belongs to a poke is never the break bar. Measured,
without results: in 826 of 1,408 events the channel boundary at the break is exactly the swing between tests 1 and 2; in 263 a close beyond that swing came
earlier than the rule's break bar (126 by 1-2 minutes, 74 by 3-10, 63 by more than 10; 21 on the second test's reclaim bar itself); the entry is 0.03 of
ADR20 past the swing at the median, 0.093 at the 90th percentile. Then, with results: on-time entries 1,145, ran 48.5 / failed 49.6, -5.60; late entries
263, -6.03. The late entries did not cause the null. On-time and with the direction +11.82 on 531; on-time after a narrow day +32.09 on 281: the two
leads are not an artefact of lateness either.

Pictures: four cases drawn by seed 368 from the 1,408 (`scratch/edge_plan/edge_defence/examples/`), all sent; 3 of the 4 ran against 48.6 in 100 overall,
said with them.

Consequences (14.7): Q1 and Q2 stay off the watch card; parked, not to be re-cut on 2016-09..2025-05: another way to compare the lows, another horizon
for the direction. Q3 parked; not to be re-cut on these years: another number of tests, another top, another separation. The two described leads are
UNTESTED leans, checkable only on data they were not found on; at 75 and 39 trades a year a forward confirmation takes years, and the with-direction
lead (+8 dollars today) is smaller than one live fill gap after a break (19 points on Sim1's first live break order today).

## 15. Row 83: fading the tested edge on a range-bound day (registered 2026-12-07 13:54 ET, before any outcome of these rules is read)

The user, 2026-12-07, when asked what a balance day is: "You can probably read about balance days by referencing volume profile shapes and TPO profile
shapes. You probably get good information there about balance days better than me I think an easy way to put it is that it's a range bound day." And
earlier the same day (row 368): "it's not going to be defended every day ... The market moves up and then it moves down and then it stays in balance
for a few days". The definition is therefore mine to write from the documentation, and the system may knowingly step away on the other days.

What the documentation says (Market Profile day types): a NORMAL day keeps the whole session inside the first hour's range (the initial balance); a
NON-TREND day is narrow and stays inside it; a NEUTRAL day extends on both sides and closes near the middle; a NORMAL VARIATION day extends on one side;
a TREND day has a small first hour and an extension that is never covered back. Range-bound (balance) = normal, non-trend, neutral. All of these are
known only at the close, so the test uses what is known at the moment an edge is tested.

Script `scripts/edge_plan/edge_balance.py`; claim `edge_balance_20261207`; the tests and the fade are row 366's (imported, hr-022).

### 15.1 What is already known, said first

- Nothing here is "already working". Row 366: the fade of these edges held 48.6 / 48.0 / 47.6 / 44.5 in 100 on the 1st / 2nd / 3rd / 4th-or-later
  test and lost 8 to 27 dollars a trade. B1 to B3 ask whether the day's state SORTS that losing fade into a part worth trading and a part to stand aside
  from. They cannot "improve a working trade".
- Row 357 (2026-12-06): fading the session's high or low when the Brk model said "rangebound": not shown, closed. A different state (a model's reading)
  and a different edge (the running session extreme). Here the state is the documented one (the first-hour range still holds) and the edges are the
  four known ones.
- Row 83's own earlier note: defended edges used only to CALL a balance day did not help. Row 89's day-type log is forward only (not read).
- Row 368 (described): the fade held 45.6 in 100 the day after a narrow day and 48.9 after an expansion day; no sort.
- NEW here: (a) the fade only while the day has made no real move outside its first-hour range; (b) the fade of a later test once BOTH edges of the same
  range have been tested and held.

### 15.2 Mechanism, written before the data

- **Range-bound so far.** When the larger players agree on value nobody initiates; a push outside the first hour's range finds no follow-through and
  the responsive side sells the top and buys the bottom back to the middle. Rival: every trend day was "range-bound so far" until its first push out,
  so the reading at 10:30 or later says little about the rest of the day; row 366's first-test fade already lost.
- **Both edges defended.** The user's words (row 83): "tests a low, makes a high, defends both; then fade the edges". Two failed auctions, one each
  way, are the documented mark of a balanced (neutral or normal) day. Rival: by the time both edges have held, the later test is the 3rd or 4th
  visit, and in row 366 later visits held LESS.

### 15.3 Facts read before the rules were fixed (no trade outcome)

On 2016-09-09..2025-05-16 (2,238 days of row 366's tests; `count` stage, no outcome read):

| Group | Tests | Days | A year |
|---|---|---|---|
| Tests from 10:30 on, one entry bar once | 6,524 | 1,925 | 752 |
| Range-bound so far (B1) | 4,102 | 1,837 | 473 |
| ... 1st test / later tests | 2,218 / 1,884 | | |
| ... at the first-hour range / yesterday's value / 5-day value / overnight range | 2,869 / 786 / 447 / 0 | | |
| Already extended | 2,422 | 854 | 279 |
| ... extended on BOTH sides (neutral so far) | 218 | 76 | 25 |
| Both edges defended, later tests (B3) | 868 | 395 | 100 |
| ... at yesterday's value / the first-hour range / the overnight range / 5-day value | 560 / 288 / 16 / 4 | | |
| ... and range-bound so far | 268 | 162 | 31 |

The overnight range has no test from 10:30 on (its tests come in the first half hour), so it is absent from B1 and B2.

### 15.4 Exact rules

1. **The tests** are row 366's, unchanged (the same 11,816; four known edges; side's own frame).
2. **How far outside the first hour** (`ext`): the first-hour range is the cash session's high and low from 09:30 through 10:29. For a test whose poke
   begins at 10:30 or later, `ext` is the furthest price has traded above that high or below that low, on either side, from the open through the bar
   BEFORE the poke bar, over ADR20. Nothing at or after the poke is read.
3. **Range-bound so far** (`bal`): poke at 10:30 or later and `ext` at most 0.10 of ADR20. The 0.10 is the family's own unit for "price has left the
   edge" (row 366), fixed before any outcome; under it an excursion is a poke, over it a move. **Already extended**: the rest of the tests from 10:30.
4. **Both edges defended** (`both`): a 2nd-or-later test of an edge when the OTHER edge of the same range (same kind, other side) already has a held
   test whose reclaim bar comes before this test's poke bar.
5. **The trade and its outcome**: row 366's fade and yardstick, unchanged (enter at the open of the bar after the reclaim; first passage to 0.15 of
   ADR20 either way, a bar touching both counts against, else the 15:59 open; one contract, costs taken). One entry bar and side counts once. The
   results must equal row 366's saved results (asserted in the audit).
6. **Cash session only.** The first-hour range is a cash-session object. The overnight twin (the Asian range holding through London) is row 360's
   ground, closed 2026-12-07; recorded here as "does not apply overnight" (hr-002).

### 15.5 What is counted

Three tests, the family's 9th, 10th and 11th (tpo_value_edge_20261207; x11 at 0.10; months resampled together):

- **B1** the fade on range-bound-so-far tests, after costs: mean above zero, both halves above zero, better than the same entries taken the other way
  (p at or under 0.10), 11 x p at or under 0.10 (LEAN: the raw p).
- **B2** the gap, range-bound-so-far minus already-extended. SHOWN: gap above zero and 11 x p at or under 0.10; LEAN: raw p at or under 0.10. The p
  for the opposite sign is printed beside it.
- **B3** the fade on both-edges-defended later tests: the same words as B1.

Described only, no verdict word: by kind of edge, test number, side, era (2016-19, 2020-22, 2023-25), extended one side against both sides, both
edges defended AND range-bound so far, after a narrow / expansion day, with / against the 5-day direction, how far price went against first.

### 15.6 Power and odds, before any outcome

Yardstick as in row 366: a day's results vary by about 0.15 of ADR20; x11; 80 times in 100.

| Test | Smallest effect the look can find | In plain terms |
|---|---|---|
| B1 range-bound so far, above zero | 0.0112 of ADR20 | a hold rate from about 53.7 in 100 (about 20 dollars a trade at ADR 910.4) |
| B2 range-bound minus extended | 0.0199 of ADR20 | a gap of about 6.6 in 100 |
| B3 both edges defended, above zero | 0.0242 of ADR20 | a hold rate from about 58.1 in 100 |

Said to the user before the build (same session): range-bound so far shown about 1 in 10, both edges defended about 1 in 8. Most likely outcome:
none shown. B1 is powered (a null would be a powered null, the first for this question); B3 is not (it can only see a hold rate of about 58 in 100 or
better, far above anything these edges have shown): the user asked for it, so it is run and its null will not count as powered.
The rarer the rule, the stronger it must be for history to confirm it, and the longer a forward check takes.

### 15.7 Next steps, fixed now

- **B1 or B2 shown or leaning**: the day's state ("range-bound so far" / "extended") becomes a logged field on the watch card (row 367; an addendum
  registered first, log only) and the forward log is its check on data it was not found on. The fade stays untraded until then.
- **B3 shown or leaning**: the same, with "the other edge has held today" as the logged field.
- **Not shown**: parked, the state stays off the card. Not to be re-cut on 2016-09..2025-05: another threshold for "outside" (0.05, 0.15, 0.20),
  another start time, the range of another window (first 30 minutes, overnight), a close-in-the-middle rule, another count of held tests for "both".
- Retire rule (register row 83, co-025): two pre-registered nulls, each able to see 0.015 of ADR20. A powered null on B1 is the first.

### 15.8 What would make the result misleading (checked in the write-up)

- A first test of the first-hour range's own edge is range-bound by construction (the poke is the first move out). The result is shown by kind of edge
  and by test number so that this group cannot hide or carry the others.
- "So far" is what a trader knows at that minute: a day that ends as a trend day is counted range-bound at its first push out. That is the honest form;
  an end-of-day label would be lookahead (hr-020).
- The fade's pooled outcome on these tests is already known (row 366); only the split is unseen. A sort that appears in one era only is said so.

### 15.9 Checks before the look (no market outcome read)

- Self-test: 3 hand cases (the running move outside the first hour; a session with no first-hour bar; the other edge's reclaim must come before this poke).
- The day state of all 11,816 tests rebuilt by a second method (pandas running extremes by day; a merge for the other edge): equal.
- No-skill check on 120 exact random walks (142,325 tests; 284,650 results rebuilt by the second method, 0 mismatches): range-bound so far -0.0012 of
  the distance (standard error 0.0045), already extended +0.0065 (0.0048), both edges defended -0.0078 (0.0082), later tests without the other edge
  -0.0029 (0.0046); held 49.3 to 50.1 in 100. The conditioning alone moves nothing.
- Dry run of the statistics on made-up walks, end to end (nothing saved).
- Outside review J232 (Gemini Hydrogen High) before the look: section 15.10.

### 15.10 Outside review (J232, Gemini Hydrogen High, 2026-12-07; before the look)

Verdict: **ROW 83: SAFE TO SPEND**, no required fix. Report `scratch/hydrogen_queue_reports/J232.md`; every claim below was checked against the code.

- Nothing at or after the poke bar is read; "both edges" has no lookahead; the two B2 groups cannot share an entry; the statistics and the x11 step
  match 15.5; `diff_boot` is in the right order; no crash path found after the look is logged; the random-walk check covers the selection concern.
- **Its warning on B2, accepted as a reading caution (no rule changed):** the range-bound group is mostly first tests and first-hour-range tests, the
  extended group mostly later tests at value edges, and row 366 showed later tests holding less. A B2 gap can therefore be the test number and the kind
  of edge, not the day's state. Optional 1 taken before the look: the extended group is also shown by test number and by kind of edge.
- Optional 2 taken: an assert that the bar before a 10:30-or-later poke is in the same session (it holds on all tests; the saved test list is
  byte-identical after the change).
- Noted, "both edges" stays true when the other edge has since given way (600 of the 868 are not range-bound so far): shown as its own described line
  ("both edges defended and range-bound so far", 268).
- Its trade thinking, recorded and not taken (each would be a different rule): a veteran also reads the WIDTH of the first hour (a narrow first hour
  breaks more often) and whether price keeps rotating through the day's point of control or hugs one edge. The second is close to what the user sent
  the same hour ("follow the ending point of control"), which becomes its own test.

### 15.11 RESULT (look 1027, run once 2026-12-07 14:01 ET; written 14:02 after the audit)

**All three NOT SHOWN, each on the wrong side of zero. B1 is a powered null (the first for the balance-day question).**

| Counted test | n | Result | Verdict |
|---|---|---|---|
| B1: the fade while range-bound so far | 4,102 on 1,837 days | held 46.3%, broke 51.5%; -17.42 dollars a trade after costs (90% -26.08 to -8.81; p 0.999); halves -0.0120 / -0.0072 of ADR20; the same entries the other way +11.29; -18.14 without the best ten | NOT SHOWN |
| B2: range-bound minus already extended | 4,102 / 2,422 | -9.19 dollars (90% -24.54 to +6.44; p 0.83; the opposite sign p 0.17) | NOT SHOWN |
| B3: the fade once both edges have held | 868 on 395 days | held 43.5%, broke 53.6%; -30.94 dollars (90% -48.81 to -13.21; p 0.998); halves -0.0106 / -0.0226; the other way +24.94; -34.50 without the best ten | NOT SHOWN |

Dollars are one micro at ADR20 910.4 (x0.72 for today's range), an average over all trades, winners and losers together, after costs (3 dollars). A
winner made about +266, a loser cost about -272.

**Described, no verdict word (the plan's read-outs).**

| Group | n | Held | Broke | Fade, dollars | The other way |
|---|---|---|---|---|---|
| All tests from 10:30 on | 6,524 | 46.8% | 50.6% | -14.01 | +7.68 |
| Range-bound so far: 1st test / later tests | 2,218 / 1,884 | 47.9% / 44.5% | 50.4% / 52.8% | -9.87 / -26.31 | +3.62 / +20.31 |
| Already extended: 1st test / later tests | 730 / 1,692 | 48.2% / 47.3% | 48.1% / 49.8% | -2.54 / -10.69 | -3.46 / +3.72 |
| Extended one side only | 2,204 | 47.0% | 49.7% | -11.16 | +4.66 |
| Extended on BOTH sides (neutral so far) | 218 on 76 days | 53.7% | 44.5% | +21.29 | -29.80 |
| Both edges defended AND range-bound so far | 268 on 162 days | 39.6% | 56.7% | -50.48 | +44.48 |
| Later tests without the other edge held | 4,613 | 47.7% | 50.6% | -11.29 | +4.94 |
| Range-bound: floors / ceilings | 1,919 / 2,183 | 48.9% / 44.1% | 49.8% / 53.0% | -4.59 / -28.70 | -1.41 / +22.45 |
| Range-bound: after a narrow day / after an expansion day | 1,248 / 1,394 | 43.7% / 49.3% | 53.0% / 49.4% | -28.84 / -3.40 | +22.40 / -2.60 |
| Range-bound: with / against the 5-day direction | 1,848 / 2,243 | 47.8% / 45.1% | 50.4% / 52.3% | -9.88 / -23.83 | +3.58 / +17.83 |
| Range-bound at the 5-day value / yesterday's value / first-hour range | 447 / 786 / 2,869 | 41.8% / 48.0% / 46.6% | | -40.43 / -10.38 / -15.77 | +34.43 / +4.38 / +9.58 |
| Extended at the 5-day value / yesterday's value / first-hour range | 617 / 903 / 902 | 46.0% / 46.6% / 49.6% | | -14.82 / -12.75 / +0.79 | +7.93 / +5.54 / -6.79 |
| Range-bound by era 2016-19 / 2020-22 / 2023-25 | 1,507 / 1,428 / 1,167 | 45.6% / 46.8% / 46.8% | | -19.99 / -16.13 / -15.69 | +13.99 / +9.74 / +9.69 |
| Extended by era | 874 / 869 / 679 | 45.0% / 51.9% / 45.4% | | -20.46 / +15.27 / -22.58 | +13.83 / -21.90 / +15.78 |
| Both edges by era | 273 / 353 / 242 | 44.0% / 44.8% / 41.3% | | -28.51 / -22.53 / -45.93 | +22.51 / +16.53 / +39.93 |
| Both edges at yesterday's value / the first-hour range | 560 / 288 | 42.9% / 44.4% | | -34.42 / -26.12 | +28.42 / +20.12 |

Winners went against the trade by about 0.3 of the stop distance first (the median).

**What it means.** The documented balance day, read as it is known at the minute of the trade, did not make the fade pay: while the day was still
inside its first hour's range the edges held 46 times in 100, slightly LESS than on days that had already extended, and the same in all three periods.
The user's "defends both, then fade the edges" read the wrong way round: once both edges had held, the next test held only 43.5 times in 100 (39.6
when the day was also still range-bound). The review's caution applies to B2 (the range-bound group is not test-number-matched), and the like-for-like
rows agree with the headline: first tests 47.9 against 48.2, later tests 44.5 against 47.3.

**Two things the read-outs point at, neither a finding.**

1. *The break side.* After both edges have held, the same entries taken WITH the break read +24.94 dollars a trade (868 trades on 395 days; +22.51 /
   +16.53 / +39.93 in the three periods; about a 90% band of +7 to +43). It is the mirror of a failed counted test, it was not registered, and it
   overlaps the earlier "with the break on a later test" lean (row 366: +8 on later tests, +20 from the fourth). It matches the user's own sentence the
   same hour, "the inevitable break one way or the other". Status: an untested lean; it needs ONE check on data it was not found on before anything
   else. The live watch log (row 367) already records every numbered test of both edges, so "the other edge has held today" can be read from it without
   a new field; the alternatives (the 2010-2016 years, unspent for this family; the held-back year) need the user's go.
2. *Neutral so far.* On the 76 days that had already extended on BOTH sides, the fade held 53.7 times in 100 (+21.29, 218 tests). That is the
   documented neutral day and the right sign, on far too few days to say anything (a single good month could make it).

**Audit (the same care as for a good result).** 23,632 results rebuilt by the second method on real prices, 0 mismatches; the fade results equal row
366's saved results on all 11,816 tests; the day states rebuilt, equal. No-skill yardstick: about zero within 0.005 of the distance on random walks;
B1 read -0.052 (46.3% - 51.5%).

**Status.** Row 83: NOT SHOWN x3; B1 a powered null, the first (a second, pre-registered and as well powered, would retire the one-day balance fade,
co-025). PARKED per 15.7: the day's state stays off the watch card; not to be re-cut on 2016-09..2025-05 (another threshold for "outside", another
start time, another window's range, a close-in-the-middle rule, another count for "both"). The multi-day reading the user sent the same hour (follow
the ending point of control; congestion; the break) is a different object and gets its own registration.
