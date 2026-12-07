# Field guide: eight decision points experienced traders look for

Written 2026-12-07 for the user, who asked for help learning to spot "market mechanisms where traders need to make a decision and there
could be great risk reward at certain points based on what the market is showing you".

- **Who wrote what.** The eight situations are Gemini Hydrogen's (job J223, thinking only, no data read; its full text is in
  `scratch/hydrogen_queue_reports/J223.md`). The plain wording and every "what our own data says" line are Claude's, checked against
  the research register.
- **What this is.** Trader lore, written down so it can be learned, watched live and then tested. **Situation 4 was tested on 2026-12-07 (not shown; see its entry). The other seven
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

## 2. A push into yesterday's value edge that bonds ignore

- **Who is stuck:** traders pushing NQ into yesterday's value-area high or low with no support from rates.
- **What you see:** NQ thrusts into the edge; the 10-year note and the euro sit inside their last half hour's range; NQ's buying turns
  to selling and it closes back inside value.
- **Act:** first one-minute close back inside value. **Wrong:** past the spike (8-12% of the day's range).
- **It pays:** yesterday's point of control or VWAP, about 2 to 1.
- **How it fails:** news that only moves technology shares. **Best / worst:** balanced day / inflation or Fed day. **Confidence:** low.
- **What our own data says:** bond and currency moves did not sort the break trade (row 334, backwards); the 10-year note did not
  forecast NQ around news (row 315); plain level fades over 15 years did not hold (row 308). Not tested: this combination.

## 3. A break of the first hour that only the giants carry

- **Who is stuck:** traders who chased a break of the 09:30-10:30 range when only the biggest shares were moving.
- **What you see:** after 10:30 NQ closes outside the first-hour range; the Russell stays inside its own, and the count of rising
  minus falling Nasdaq shares is flat or the other way; NQ closes back inside.
- **Act:** first close back inside. **Wrong:** past the failed break (10-15% of the day's range). **It pays:** the middle of the first
  hour or its far edge, 2 to 2.5 to 1.
- **How it fails:** a day when the giants trend all day. **Confidence:** low to medium.
- **What our own data says:** as in situation 1, "the others have not joined" did not sort first-hour breaks either. The share-count feed exists
  only since May 2026, so that sign can only be watched going forward.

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
