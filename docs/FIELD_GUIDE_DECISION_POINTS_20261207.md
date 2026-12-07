# Field guide: eight decision points experienced traders look for

Written 2026-12-07 for the user, who asked for help learning to spot "market mechanisms where traders need to make a decision and there
could be great risk reward at certain points based on what the market is showing you".

- **Who wrote what.** The eight situations are Gemini Hydrogen's (job J223, thinking only, no data read; its full text is in
  `scratch/hydrogen_queue_reports/J223.md`). The plain wording and every "what our own data says" line are Claude's, checked against
  the research register.
- **What this is.** Trader lore, written down so it can be learned, watched live and then tested. **Situations 1, 2, 3 and 4 were tested on 2026-12-07 (none shown; see each entry), and so was the user's 5 / 10 day TPO value-edge idea (row 364, not shown; see the TPO section). The other four
  combinations have not been tested here.** The confidence labels are Gemini's own.
- **The shape of every one.** (1) Someone is stuck or forced. (2) The market shows it, usually because another market refuses to go
  along. (3) A nearby price proves the read wrong. The small distance to that price is where the reward-to-risk comes from.

Words used: **overnight range** = the high and low from 18:00 to 09:30 New York. **First-hour range** = the high and low of
09:30-10:30. **VWAP** = the day's average price, weighted by how much traded at each price. **ES** = the S&P 500 future. **Russell** =
the small-company future. **VX** = the VIX future, a gauge of fear. **Value area** = the prices where about 70% of yesterday's volume
traded; **point of control** = the single busiest price.

---

## 1. The opening break that fails

- **Who is stuck:** traders who bought the break above the overnight high (or sold below the low) just after 09:30.
- **What you see, in order:** NQ pokes through the overnight high on heavy trading that goes nowhere; within two minutes ES has NOT
  broken its own overnight high; NQ closes a one-minute bar back inside the range.
- **Act:** at the close of that bar, against the break.
- **You are wrong:** just past the poke's extreme (about 5-10% of the day's range away).
- **It pays:** back toward VWAP or the middle of the overnight range; a veteran expects 2 or 3 to 1.
- **How it fails:** ES breaks out a moment later. The look-alike: a real opening drive, where everything goes together.
- **Best / worst day:** a balanced day / a trend day. **Gemini's confidence after costs:** low.
- **What our own data says:** going WITH the first break is the trade Sim1 takes (break and run: +25 dollars a trade on 2016-2025,
  held on 2010-2016, a small loss since May 2025). When that trade's results were sorted by "have ES and the Russell broken too",
  the sort did not help: it came out slightly backwards and was ahead in 1 year of 8 (row 330's bench). So on our record "the others
  have not joined" has not, by itself, marked the bad breaks. Fading the day's high or low on a touch lost (row 357).
  **Not tested: the full picture, with the close back inside.**
- **TESTED 2026-12-07 (row 363, one look, 2016-09 to 2025-05): NOT SHOWN.** 706 cases where ES did not join. The target (twice the
  risk) was reached 31.7% of the time; a market with no memory reaches it 33%. After costs -11 dollars a trade today (a winner +341,
  a loser -176). What the pictures teach:
  1. **A lonely break is not a reason to fade.** The breaks ES DID join, and that still failed, were the better fade (+25 dollars a
     trade over 532 cases; most of it from ten trades, so not a find either). When both markets try and fail, something real was
     rejected; when only NQ pokes, nothing was tested.
  2. **The stop just past the poke gets hit about as often as chance says.** A reclaimed break goes back out two times in three.
  Pictures (2 winners, 4 losers, 1 joined case): `scratch/edge_plan/failed_breaks/examples/S1_*.png`.

## 2. A push into yesterday's value edge that bonds ignore

- **Who is stuck:** traders pushing NQ into yesterday's value-area high or low with no support from rates.
- **What you see:** NQ thrusts into the edge; the 10-year note and the euro sit inside their last half hour's range; NQ's buying turns
  to selling and it closes back inside value.
- **Act:** first one-minute close back inside value. **Wrong:** past the spike (8-12% of the day's range).
- **It pays:** yesterday's point of control or VWAP, about 2 to 1.
- **How it fails:** news that only moves technology shares. **Best / worst:** balanced day / inflation or Fed day. **Confidence:** low.
- **What our own data says:** bond and currency moves did not sort the break trade (row 334, backwards); the 10-year note did not
  forecast NQ around news (row 315); plain level fades over 15 years did not hold (row 308). Not tested: this combination.
- **TESTED 2026-12-07 (row 363): NOT SHOWN, and a well-sized test** (712 cases; it would have seen an edge of 23 dollars a trade).
  Target reached 32.2%; after costs -12 dollars a trade (a winner +263, a loser -144). Bonds and the euro sitting still made no
  difference (when they moved: -4 dollars). Value migrating with or against the push: no difference. Lesson: **yesterday's value
  edge, by itself, is not a wall**; the Market Profile guide says the same ("the market can trade through or reverse").
  Pictures: `scratch/edge_plan/failed_breaks/examples/S2_*.png`.

## 3. A break of the first hour that only the giants carry

- **Who is stuck:** traders who chased a break of the 09:30-10:30 range when only the biggest shares were moving.
- **What you see:** after 10:30 NQ closes outside the first-hour range; the Russell stays inside its own, and the count of rising
  minus falling Nasdaq shares is flat or the other way; NQ closes back inside.
- **Act:** first close back inside. **Wrong:** past the failed break (10-15% of the day's range). **It pays:** the middle of the first
  hour or its far edge, 2 to 2.5 to 1.
- **How it fails:** a day when the giants trend all day. **Confidence:** low to medium.
- **What our own data says:** as in situation 1, "the others have not joined" did not sort first-hour breaks either. The share-count feed exists
  only since May 2026, so that sign can only be watched going forward.
- **TESTED 2026-12-07 (row 363): NOT SHOWN, and a well-sized test** (841 cases where the Russell did not join). Target reached 34.4%;
  after costs +1 dollar a trade (a winner +294, a loser -163). The Russell not joining leaned the right way but weakly (the joined
  breaks: -11 dollars).
  **One thing to watch, not a finding:** when the break was undone by the VERY NEXT one-minute bar (286 cases), the fade made +23
  dollars a trade, reached its target 40% of the time and was above zero in every period; undone 3 to 30 minutes later it lost
  (-17 dollars). It was noticed after the fact among about 50 side numbers, and it shrinks to +5 dollars without its ten best trades.
  Lesson to carry: **speed of rejection**. A break that is refused at once is a different event from one that drifts back.
  Pictures: `scratch/edge_plan/failed_breaks/examples/S3_*.png`.

## 4. The shakeout in a quiet grind up

- **Who is stuck:** late sellers who shorted a dip below VWAP on a day that has been grinding up with defended pullbacks.
- **What you see:** during a run of higher lows, NQ flushes below VWAP on heavy selling; VX does NOT make a new half-hour high and ES
  holds its last low; NQ closes back above VWAP with buyers in control.
- **Act:** first close back above VWAP. **Wrong:** below the flush low (10-15% of the day's range). **It pays:** the prior high, or
  twice the risk.
- **How it fails:** VX spikes next. The beginner's mistake: buying the drop before the close back above.
- **Best / worst day:** a grind-up day / a news sell-off. **Confidence:** medium (the highest of the eight).
- **What our own data says:** this is your own read of 2026-11-30 (up moves grind, pullbacks are defended). Buying higher lows in a
  quiet tape LEANED the right way without passing (row 221; flat on 2016-2022); the VIX state leaned too, not passed (row 224).
  Not tested: the shakeout-and-reclaim entry with VX calm.
- **TESTED 2026-12-07 (row 362, one look, 2016-09 to 2025-05): NOT SHOWN.** 192 cases in 8.7 years. The target (twice the risk) was
  reached 28% of the time; a coin-flip market reaches it 33%. After costs about +2 dollars a trade today (a winner +260, a loser
  -107), which is nothing. Three things the pictures teach:
  1. **"The others refuse" did not mark the good dips.** The dips ES or the VIX future went along with did a little better.
  2. **Value already migrated up was not a green light.** If anything the dip came late in the move (the wrong way, not significant).
  3. **How it fails is how Gemini said:** the dip is reclaimed, then half an hour later ES and the VIX future turn and the low goes.
  What did lean the right way was time in the trade on grind days (no target, or a runner while the grind is still on), which is
  the grind-up lean we already log forward. Pictures of real cases, winners and losers in true proportion (3 and 6):
  `scratch/edge_plan/grind_shakeout/examples/`. Full result: `docs/GRIND_SHAKEOUT_PREREG_20261207.md` section 10.

## 5. An overnight poke on a thin book that ES and the euro ignore

- **Who is stuck:** traders chasing NQ past the Asian session's high or low when few orders are resting.
- **What you see:** the poke on thin depth; ES misses its own Asian extreme within three minutes and the euro stalls; NQ closes back
  inside.
- **Act / wrong / pays:** close back inside; past the poke (8-12%); overnight VWAP or the Asian middle, about 2 to 1.
- **Confidence:** low. **Our data:** overnight breaks and fades were not shown (rows 321, 323); depth history is only about 100 sessions.

## 6. The afternoon second push that gets soaked up

- **Who is stuck:** afternoon traders pressing a second test of the morning's high or low into heavy resting orders.
- **What you see:** after 13:00 the retest trades heavily and makes no progress; ES makes a weaker swing; NQ breaks its last
  15-minute pullback point.
- **Act / wrong / pays:** the break of that point; past the double extreme (8-12%); the day's busiest price or VWAP, 2 or 3 to 1.
- **Confidence:** low to medium. **Our data:** a stalled push and absorption did not pay alone (rows 286, 288, 291).

## 7. The panic low after fear has already peaked

- **Who is stuck:** late shorts selling a fresh low when hedging demand is already fading.
- **What you see:** a new session low on fast selling; VX makes a LOWER high; selling dries up and a bar closes above the prior three
  highs.
- **Act / wrong / pays:** that close; below the panic low (12-18%, the widest stop here); the shelf it broke from or VWAP, about 2 to 1.
- **Confidence:** low to medium. **Our data:** capitulation rules and VX as a trigger did not pay alone (rows 30, 42, 205, 287).

## 8. The late break that has no time left

- **Who is stuck:** traders who chase a break after 15:00 and must be flat by the close.
- **What you see:** NQ pushes out of its 13:00-15:00 range into a value edge; ES stays inside its own; NQ closes back inside.
- **Act / wrong / pays:** close back inside; past the rejection (6-10%); the day's busiest price or VWAP, about 2 to 1.
- **Confidence:** low. **Our data:** late-day clock trades showed nothing (rows 259, 314, 361). Row 361 saw big days give a little back
  in the last ten minutes, noticed after the fact: not a finding.

---

## Reading a TPO (Market Profile) chart by the book

Sources: Sierra Chart's "TPO Profile Chart" page (how the chart is built) and the CBOT's "Six-Part Study Guide to Market Profile"
(how to read it). Fuller notes: `docs/FAILED_BREAKS_PREREG_20261207.md`, section 6.

- **How it is built.** Each half hour gets a letter, printed at every price the market traded in that half hour. The row with the most
  letters is the **point of control**. The **value area** is the 70% of letters around it: from the point of control, compare the row
  above with the row below, take the fatter one, repeat. The **initial balance** is the first hour.
- **Read today against yesterday's value.** Buying above value or selling below it is **initiating** (someone is trying to move the
  market). Selling above value or buying below it is **responsive** (someone is defending the old price).
- **Balance, test, then a decision.** When value sits in the same place day after day the market is in **balance**. Sooner or later it
  tests an edge of that balance. The guide's point: **the edge is where you watch, not where you act.** If the test brings in more
  trade and value follows, the market is leaving. If there is no follow-through (a failed push past the first hour's range, a thin tail
  of single letters), the test failed and the market usually goes back across.
- **Time is the vote.** A price visited in one half hour only was rejected; a price that collects many letters was accepted.
- **What our data adds so far (2016-2025):** yesterday's value edge alone did not hold (situation 2), and a 5-day balance where every
  day's value overlaps is rare (20 cases in 8.6 years).
- **TESTED 2026-12-07 (row 364, look 1021, NQ 2016-09 to 2025-05): the user's 5 / 10 day idea, a value edge that later days traded
  past without value following. NOT SHOWN on both questions; parked, not retired.**
  - *Does a refused edge keep refusing?* When price reached the 5-day value ceiling or floor, the day's value stayed inside it
    25.7% of the time at an edge that had already refused once or more (245 cases) and 27.1% at an edge nothing had tested (269
    cases). Like for like the gap is +0.4 of a point (p 0.46). On the 10-day view 20.8% against 26.4%. **The number to remember:
    once price trades past a multi-day value edge, value follows about three times in four, whether or not that edge refused
    before.** A market with no memory (made-up random walks) gives the same 25 to 27%.
  - *Does fading a failed test there pay?* Poke past the edge, a close back inside within 30 minutes, fade, stop one tick past the
    poke, target twice the risk: 219 trades, an average over all trades, winners and losers together, after costs, of -$14 at
    today's range (a winner made about +$319, a loser cost about -$187, the target was hit 31.1% of the time, where 33.3% is break
    even before costs). The same trade at a fresh edge: -$14. No difference.
  - *Limits, so the idea is not written off:* the user's own chart settings are unknown (letters per row, 70% rule, session); a
    one-tick poke counts as "traded past"; this was a day trade out by the close, not a multi-day swing from the edge; no
    requirement that the days overlap or cluster. A different reading of the user's chart is a different test.
  - *Why a picture of the day can look like a good trade (checked after the user said two of the pictures looked like good trades):*
    the stop is small beside the day's range, so price visits both sides of the entry. On these 219 trades price touched the target
    level at some point on 67% of the days, and the stop level on 81%. More than half of the stopped trades touched the target later.
    What decides the trade is which comes first, and the stop came first two times in three. With no stop at all, held to the close,
    the direction was right 44% of the time and the average was -$62 a trade (a winner +$855, a loser -$778): a coin flip. **When a
    chart 'would have worked', ask how far it went against first: here the median was more than four times the stop.**
  - Pictures (drawn by a fixed seed in true proportion, 1 target and 3 stops): `scratch/edge_plan/tpo_value_edge/examples/`.
    Plan and full result: `docs/TPO_VALUE_EDGE_PREREG_20261207.md`.

## Managing a trade: stop, first target, runner (the user's plan, tested 2026-12-07, row 365)

The user's plan: a wider stop ("25 points or some ATR basis"), two contracts, the first off at a target, the second moved to breakeven and
held as a runner until price stalls or gives back a lot. Tested on the 219 TPO value-edge trades above (NQ, 2016-09 to 2025-05). **Not shown:
-$29 a two-contract trade after costs.** What it teaches:

- **Size the stop to the day, not in points.** 25 points was 15% of a day's range on the typical day in this history and is under 3% of
  today's range (about 910 points): less than one average minute's bar. A stop inside one minute's range is hit at random. The test used 15%
  of the 20-day average daily range, about 137 points today ($273 a contract, $546 for two).
- **The shape the plan gives** (two contracts, today's range):

  | What happened | How often | Money |
  |---|---|---|
  | Full stop | 51% | -$546 |
  | Target, runner about flat | 19% | +$334 |
  | Target, runner paid | 23% | +$546 |
  | Target, runner ran | 6% | +$1,037 |

  This is the "base hit and an occasional home run" shape. It is what the plan gives on a coin flip too.
- **What the plan needs from the entry:** it makes about $522 when the first target is reached and loses $546 when it is not, so the entry
  must be right about 52% of the time. These entries were right 48%. **Management shapes the results; only the entry can make them positive.**
- **The runner:** once the first target was reached, the runner made 0.91 stop-distances on average, where a market with no memory gives 1.0.
  Nine runners in ten left by giving back one stop-distance, and the typical trade was over in 19 minutes: a trail one stop-distance wide is
  about four minutes of ordinary range. A wider stop and trail (30% of the day's range) did worse, not better.
- Pictures: the same four cases redrawn with the plan, `scratch/edge_plan/tpo_value_edge/examples_managed/` (on 2022-06-29 the runner was
  out near breakeven minutes before a 150-point run). Full result: `docs/TPO_VALUE_EDGE_PREREG_20261207.md` section 11.

## A level tested again: third time lucky, or the wall wearing thin? (the user's idea, tested 2026-12-07, row 366)

**The idea.** Do not fade the first test of an edge. Wait for the second or third time price comes back to it, and take it when the attacking
side's volume is drying up.

**How to see a "test".** Price trades through a known edge (the 5-day value edge, yesterday's value area, the overnight range, the first-hour
range) and a bar closes back inside within 30 minutes. It only counts as a NEW test if price first left the edge by about a tenth of an average
day's range: in practice about 15 minutes later. Anything sooner is the same visit.

**What 8.7 years say (2016-09 to 2025-05, 11,816 tests).**

| Test of the edge | Held | Broke |
|---|---|---|
| 1st | 48.6% | 50.3% |
| 2nd | 48.0% | 50.6% |
| 3rd | 47.6% | 50.5% |
| 4th or later | 44.5% | 52.7% |

"Held" = price went 0.15 of the day's range away from the edge before it went the same distance through it.

- A later test is not a better fade. Each return makes the edge a little MORE likely to give way: the old saying "the more a level is tested, the
  weaker it gets" fits better than "third time lucky".
- The volume reading did not help. When the attackers' share of the aggressive volume clearly dropped against the previous test, the edge held
  46.2% of the time; when it clearly rose, 47.0%. Reading the approach alone, the visit alone, or raw volume gave the same answer.
- So a fourth visit to a level you wanted to fade is a warning, not a confirmation. Whether it is a break TRADE is not tested (it was a described
  number, absent in 2020-22, and partly the market's own rise at ceilings).
- Adding a contract "when it comes back again" is the later-test entry: more risk at a slightly worse spot.

**Watch it live (register row 367, built 2026-12-07).** The Models tab, section Now, has a card "Edge tests today": for each of the day's known edges (first-hour range, overnight range, yesterday's value area, the 5-day value range) it says whether the edge is being tested right now, how many tests have held and when, or that it gave way, with what 2016-2025 said about each test number beside it. It is a learning aid: it places no order and nothing reads it to decide. The one open question it can ever answer (from the 4th test on, does the edge give way more often?) needs about 670 such tests, about 4.8 years of logging.

## A single print: the half-hour that left and was not answered (the user's idea, tested 2026-12-07, rows 369 and 370)

**What it is.** A stretch of prices that only ONE half-hour traded: price left the last four hours' range in one push and the next hour did not
trade back through it. On a 4-hour chart it shows as a gap between two bars; on a TPO profile as a column one letter wide. On NQ, 2016-2025: 274 a
year, on two days in three; one in five 09:30 half-hours makes one, an overnight half-hour about one in 55.

**What it looks like trade by trade** (row 370, 2,338 of them against ordinary half-hours at the same clock):

| | Single print | Ordinary push |
|---|---|---|
| Size | 55 points | 30 points |
| Lasts | 24 minutes | 16 minutes |
| Worst pullback inside it | a quarter of it | a third of it |
| Contracts a second | 15.7 | 10.9 |
| Points per 1,000 contracts | 3.1 | 4.2 |
| The minute before, and the first 10 seconds | the same | the same |

It is not a hole in the book: it moves LESS per contract than an ordinary push. It is an ordinary push that keeps getting traded and does not get
its usual pullback. Nothing marks its start, and nothing marks its end.

**What to do with it** (row 369; one micro, after costs, dollars at an ADR of 910 points):

| After a single print | Tests | Held | A trade |
|---|---|---|---|
| Fade a return to the zone's own edge | 2,389 | 49 in 100 | -$7 |
| Fade the range edge on the zone's side (with the fast move) | 1,458 | 51 in 100 | +$8 |
| Fade the range's far side (against the fast move) | 1,484 | 44 in 100 | -$28 |

Neither fade passes. The reading to keep: **the single print marks the side in control for the rest of the day.** The range's far side gives way
more often than it holds, more with each test (third test or later: held 38 in 100). "With the break of the far side" is an untested lean, not a
rule: it is the mirror of a losing trade on the years it was seen in.

**Can you see one coming?** (row 371) Not to a high probability. Flagging the likeliest half-hours ahead of time gets about one in five. Nearly
all of what can be known is the clock and one piece of geometry:

| The 09:30 half-hour made a single print (2019 on) | In 100 |
|---|---|
| after a TIGHT last four hours | 23 |
| after a WIDE last four hours | 13 |
| after a last hour QUIETER than usual | 22 |
| after a last hour BUSIER than usual | 14 |
| any 10:00 half-hour | about 11 |
| any overnight half-hour | about 2 |

Yesterday's range, an earlier single print the same day and a multi-day build (bunched ending points of control) did not move these numbers. When
one comes it is on the side price was already leaning on 81 times in 100, but when none comes price turns back 55 times in 100, so the side is a
coin before the fact.

**How a veteran would say it:** do not lean against the side that left a single print; if you must fade, fade toward it, early, and only the first
test; the third test of the far side is a warning.

## A multi-day build: bunched ending points of control, then the break (the user's read, described 2026-12-07, row 372)

**What it is.** The last three days' ending points of control sit close together (within about 0.4 of a day's range): the market keeps coming back
to the same price. The box is those three days' high and low. On NQ about 80 such days a year.

| | A build | Any other three days |
|---|---|---|
| Closes outside the box within 5 days | 94 in 100 | 85 to 89 in 100 |
| After that close: back inside within 3 days | 44 in 100 | 45 in 100 |
| The day after goes with the break | 51 in 100 | 51 in 100 |
| Fade of a tested box edge holds | 48 in 100 | 46 to 51 in 100 |
| The point of control repeats yesterday's move (all days) | 53 in 100 | |

**What to take from it.** The break is close to certain, and soon, but mostly because a tight box is easy to leave. The first close outside it is
not a signal: it fails nearly as often as it follows through, exactly like a break of any three-day range. The side is not called by where the
points of control sat. A build day itself is a little quieter than usual. Seeing the build is seeing where the market is balanced; it does not say
when or which way to act.

## Gemini's ranking, and the three it would teach first

1, 3 and 4: they hang on fixed chart landmarks (overnight range, first-hour range, VWAP), need no data we lack, and the "refusal" by
another market unfolds slowly enough to read.

**Claude's note on that order:** on our record, 4 is the only one whose pieces leaned the right way, and it is the user's own read.
For 1 and 3 the one piece we have checked (do the other markets join the break) did not separate good breaks from bad. So the
weight falls on the other sign, the close back inside, and on learning to tell 1 from a real opening drive; a lonely break is not,
by itself, a reason to fade.

## The drill (how to practise seeing them before risking anything)

Replay 20 cash sessions bar by bar, NQ beside ES, the Russell, the 10-year note and VX. Mark the overnight high and low, the first-hour
range, yesterday's value edges and VWAP. Each time NQ breaks one, pause and write down: who looks stuck; do the other markets go along
or refuse; where you would act and where you would be wrong (as a share of the day's range); the target; and afterwards, which
look-alike fooled you.

## What happens next (nothing is run until the user picks)

1. The user picks one situation. Claude writes its plan: exact signs, the comparison (the same moment WITHOUT the refusal), power and
   odds, before any result. Costs and one check on unseen data apply as always.
2. One look. Its real cases, winners and losers in true proportion, become the picture examples for this guide.
3. A live flag in the app (Models tab, log only, no orders) so the situation can be watched as it forms.
