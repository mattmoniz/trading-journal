# Failed breaks the other markets do not join: field-guide situations 1, 2 and 3 (register row 363)

Pre-registration, written 2026-12-07 10:01 ET, BEFORE any outcome of these rules has been read. Family and claim `failed_breaks_20261207`.
Script `scripts/edge_plan/failed_breaks.py` (stages `selftest | power | run | audit | dryrun`). Data: NQ with ES, the Russell (RTY), the
10-year note (ZN) and the euro (6E), 2016-09-09 to 2025-05-16 only (nothing held back, no 2010-2016 vault).

**Why this test exists.** The user, 2026-12-07: "Use documentation as to how to use TPO appropriately. But I also do want you to test Gemini's
one two and three ideas". Situations 1, 2 and 3 are Gemini Hydrogen's (job J223; `docs/FIELD_GUIDE_DECISION_POINTS_20261207.md`). Situation 4
was tested this morning (row 362: not shown). The Market Profile documentation is in section 6; the user's own 5 / 10 day idea gets its own
test (planned row 364) built on that documentation.

## 1. The three situations and their mechanism (written before the data)

All three have one shape: **price breaks out of a range everyone can see, the market that should confirm the break does not, and price closes
back inside. The traders who bought the break are now stuck: their stops sit just past the poke.** The trade goes against the failed break;
it is wrong, cheaply, just past the poke's extreme.

| | The range | The break | The market that should confirm |
|---|---|---|---|
| S1 | overnight, 18:00-09:29 | a trade beyond it, 09:30-09:59 | ES beyond its own overnight range |
| S2 | yesterday's value area | a trade beyond it from inside, 09:30-15:00 | the 10-year note or the euro leaving its last 30 minutes' range |
| S3 | first hour, 09:30-10:29 | a one-minute CLOSE beyond it, 10:30-15:00 | the Russell beyond its own first-hour range |

Gemini's own confidence after costs: low, low, low to medium. The Market Profile guide describes S3's core in its own words: "a failed range
extension shows that the market tried to extend the range past the initial balance ... and failed. After the failure, the market generally
retraces" (CBOT study guide, Part II). S2's core is the guide's "responsive selling above the previous day's value".

## 2. The check list (row 359's), done first

1. **Register and scripts searched.** No row tests "poke past a range, another market refuses, close back inside, fade". Nearest:
   row 322 (after a cross of one edge the race to the far edge is even; includes 2,031 overnight-range breaks), rows 325 / 328 (the break
   trade WITH the break: +25 dollars a trade on 2016-2025, a small loss since May 2025), row 330 ("other markets agree" did not sort break
   trades; slightly backwards), row 334 (yesterday's value area with bond / currency moves: not shown, backwards), row 357 (fading the day's
   high / low on a touch loses), row 308 (plain level touches on 15 years: nothing survives), row 86, row 14, row 136 (registered forward
   shadow), the 80%-rule strategy (negative), row 362 (the refusal did not mark the good dips).
2. **Cost.** One MNQ, 1.5 points a round trip (0.165% of today's 20-day range; ladder 1 / 1.5 / 2.5 points shown).
3. **The screen fits the mechanism:** a trade with its natural stop, scored only when the signs are present, beside the same moment when the
   other market DID go along.
4. **Arithmetic:** NQ in whole ticks; a short is scored as a mirrored long by row 362's audited exit walk; other markets are read only as
   "inside its own range or not"; every exit is checked against the 15:59 bar.
5. **Outside review before the look** (section 9).
6. **Pre-look routine:** self-test, dry run on made-up bars, no-skill check on random walks, outside review, each a separate passing command.

## 3. Exact signs (each known at the close of the bar that completes it)

Cash session 09:30-15:59 New York, one-minute bars stamped at their start. ADR20 = the average cash range of the 20 sessions before.

- **The poke.** Price goes beyond the edge (S1, S2: any trade beyond it; S3: a one-minute close beyond it) when the bar before closed at or
  inside the edge (S2: inside yesterday's value area). Start window: S1 09:30-09:59; S2 09:30-15:00; S3 10:30-15:00.
- **The reclaim.** The first one-minute close back inside the edge, at most 30 minutes after the poke began (S1, S2: it may be the poke's own bar).
- **The entry.** The next minute's open, against the poke; no entry after 15:30.
- **The stop.** One tick past the poke's extreme (its low for a long, its high for a short). A bar that opens through the stop fills at its open.
- **The target.** Twice the risk. Else out at the 15:59 open. A bar that touches both counts as the stop.
- **The floor on risk.** At least 3% of ADR20 (about 27 points today), so a one-tick wick is not a trade.
- **One trade a session and situation:** the first qualifying poke, either side. A session where both sides give the same entry bar is not used.
- **The edges.** S1: the high and low of 18:00-09:29 (at least 300 one-minute bars). S3: the high and low of 09:30-10:29 (all 60 bars).
  S2: yesterday's cash value area, the prices holding 70% of its volume around the busiest price (the house `compute_profile`; the CBOT
  guide calls the volume 70% range "the most precise measure of the value area").
- **Refused or joined, read from the poke's first bar through the reclaim bar:**
  - S1: ES trades beyond its own overnight extreme on the poke's side = JOINED; else REFUSED.
  - S3: the Russell trades beyond its own first-hour extreme on the poke's side = JOINED; else REFUSED (needs 45 Russell bars in its first hour).
  - S2: the 10-year note AND the euro each stay inside their own range of the 30 minutes before the poke = REFUSED; either one leaves = JOINED.
  - A missing reading = "no reading" (not scored in either arm).

## 4. What is counted (3 tests, Holm at 0.10)

One test a situation: **the REFUSED arm's average after costs is above zero** (whole days as the unit, the house day-block method, `L.verdict`).

- **PASS** needs all of: Holm p at most 0.10 over the 3; the excess over the JOINED arm above zero with p at most 0.10; both halves
  (before / from 2021-01-01) above zero.
- **LEAN:** raw p at most 0.10, excess above zero, both halves above zero.
- **NOT SHOWN** otherwise.

Shown beside, counted 0 (a dozen side numbers a situation; none can become a finding from this look): the JOINED arm; every failed poke
whatever the other market did; floor minus ceiling; value migrating WITH the poke minus AGAINST it (the user's sign; read from the developing
value area's middle against 60 minutes earlier, not before 10:00, so S1 has no reading); the fade read against yesterday's value as the CBOT
guide does (responsive minus initiating); inside a 5-session balance or not; stop only (no target); 2016-19 / 2020-22 / 2023-25; the cost
ladder; cost at each day's own range. Dollars are today's (ADR20 910.4, one MNQ), with what a winner makes and a loser costs.

**No runner, no other target, no other window.** None is requested and none will be added after the look.

## 5. Power and odds, read before any outcome (stage `power`: entries, stops and signs only)

2,165 usable sessions. Counts by arm, the median risk, and the smallest true edge each test would find 8 times in 10:

| | Refused | Joined | No reading | Median risk (refused) | Finds from |
|---|---|---|---|---|---|
| S1 | 706 | 532 | 0 | 7.3% of ADR | 0.0133 of ADR, about 24 dollars a trade |
| S2 | 712 | 676 | 0 | 6.0% | 0.0102, about 19 dollars |
| S3 | 841 | 720 | 139 | 7.4% | 0.0106, about 19 dollars |

- Refused cases by year run 54 to 131 a situation in every full year; no year is empty. S3 starts in 2017 (the Russell's data).
- Median time from poke to reclaim: 1 minute (S1, S2), 3 minutes (S3).
- **These are powered tests** (each finds from under 0.015 of ADR): a miss here is a real "not shown", and it counts toward the two-null rule.
  For scale, the break trade made about 25 dollars a trade on the same years.
- The excess over JOINED is a weaker test (two arms): it finds a gap from about 0.015 to 0.019 of ADR (27 to 34 dollars).
- **Odds, said before the look.** PASS: about 1 in 10 for S1 and S3, 1 in 15 for S2. At least one LEAN or better among the three: about
  1 in 4. All three NOT SHOWN: about 2 in 3. Why low: on our record "the others have not joined" has not sorted breaks (rows 330, 334,
  362), fades of plain levels have lost (rows 308, 357), and going WITH the first break is what paid. What is new here is the close back
  inside and the stop just past the poke.

## 6. Market Profile (TPO) by the documentation

Sources, both read on 2026-12-07 before this plan was written:

- **Sierra Chart, "TPO Profile Chart" study page** (how the chart the user looks at is built).
  https://www.sierrachart.com/index.php?page=doc/StudiesReference/TimePriceOpportunityCharts.html
- **CBOT, "A Six-Part Study Guide to Market Profile"** (how the method says to read it).

**How a TPO profile is built (Sierra).** Each half hour gets a letter; a letter is printed at every price row the market traded in that half
hour. The **point of control** is the row with the most letters; a tie goes to the row nearest the middle of the profile, then to the lower
one. The **TPO value area** is 70% of all letters: start at the point of control, look at the row above and the row below, add the one with
more letters, keep the other for the next comparison; when the two are equal add both; stop when the total reaches or exceeds 70%.
(This one-row step is Sierra's standard calculation; Sierra also offers a second method, the input "Count 2 Levels at a Time for Value
Area", the classic two-rows-at-a-time count. Which one the user's chart uses is not known.) The
**initial balance** is the first two half hours. Sierra's page is a settings reference; it gives no trading advice. The user's own settings
(row size, session) are not known to us.

**How the guide says to use it (CBOT).**
1. Read today against **yesterday's value area**. "Initiating activity is buying above value and selling below value; responsive activity is
   selling above and buying below value." Initiating activity that brings in more trade moves value; responsive activity defends it.
2. The longer-term pattern is "1) imbalance, 2) balance, 3) test and 4) imbalance in the same direction or imbalance in a new direction".
   Value that is "unchanged" from day to day is a market in **balance**.
3. "The market bounces off the tops and bottoms of value areas ... The market can trade through or reverse." The edge is a place to WATCH,
   and the guide judges it by what happens there: follow-through (trade is "facilitated", value follows) or no follow-through (a failed
   range extension, a single-print extreme that "shows price rejection").
4. The volume 70% range is "the most precise measure of the value area"; the letter count is the stand-in when volume is not available.
5. These are "just general guidelines ... understand the concept, not ... the number of ticks".

**What that means for the user's idea** ("the 5 single day and 10 single day TPO rotations ... the market keeps having a hard time moving
value past a certain level"). By the book this is a multi-day balance whose edge has been tested and refused more than once, and the trade is
taken when a new test FAILS there, not on a blind touch. Two things follow:

- In THIS look the idea appears in its strictest form only: all of the last 5 sessions' value areas (or at least 8 of the last 10) share a
  price, and price pokes past the top or bottom of that balance and closes back inside. **That is rare: 20 and 5 cases in 8.6 years.** Under
  30 cases a described arm is reported as a count only; no average will be quoted.
- So the idea gets **its own test, planned as row 364**, built on letter-count value areas by Sierra's rule and a looser reading (a value
  edge at least two sessions old that later sessions tested without value following). A first outcome-blind count put that at 37 to 124
  days in 8.6 years. Its plan, power and odds will be told to the user before that look.

Our own record, to be said with it: levels have not acted as walls or magnets on the two Sim1 trades (2016-2025). A level made by value
failing REPEATEDLY across days is a new claim and has not been tested here.

## 7. Next steps, fixed now

- **A PASS on any situation:** one check on data it was not found on (the held-back year, with the user's go), then paper, then Sim1. Picture
  examples and a live flag (Models tab, log only) for that situation.
- **A LEAN:** picture examples and a forward paper log; no build, no orders. Judged on forward days only.
- **NOT SHOWN:** powered null number 1 for that situation. Picture examples for the field guide, the autopsy (which sign failed, with a
  number), and the next situation. It is parked, not retired; a second powered null on fresh data would retire it.
- **Retire rule:** two pre-registered nulls, each able to find 0.015 of ADR or less.
- Whatever the result: no other window, floor, target, reclaim time or other-market reading for these three on 2016-09 to 2025-05.

## 8. Limits

- One-minute bars: a poke and its reclaim inside one minute are read from that bar's low / high and close. A fill at the next open is assumed.
- The 10-year note and the euro are stitched front contracts read as floats; only "inside its own range" is taken from them.
- The Nasdaq share-count feed in Gemini's situation 3 exists only since May 2026 and is not used.
- Volume value area, cash session only; the user's chart may be set differently.
- 2016-2025 has been mined heavily for other ideas; these three combinations have not been looked at.

## 9. Build notes and checks before the look

- Self-test: 30 of 30. One case was MY error, found before any real number: I expected a loss of 83 ticks when a bar steps past the stop,
  but that bar OPENS through the stop, so the short fills at its open (150 ticks; cv-030; the code was right). The case was corrected and a
  separate case added for a bar that trades up to the stop without opening through it (83 ticks).
- Dry run on made-up bars: passes end to end. The 20-case floor on each scored arm is a named setting (`ARM_MIN`), relaxed only inside the
  dry run because made-up markets are unrelated and "joined" is rare there. On real data every scored arm has at least 532 cases.
- No-skill check on random walks whose bar highs and lows are true extremes (no market data). 16 seeds, normal steps: R +0.037 (S1, se 0.049),
  +0.070 (S2, se 0.033), +0.008 (S3, se 0.022). Because S2 read 2 standard errors high, it was repeated on 24 new seeds with an exact
  one-tick walk (no price can be jumped, so any average other than zero would be a code bias): R -0.035 (se 0.039), +0.030 (se 0.026),
  -0.019 (se 0.018); the no-target variant flipped sign between the two sets. Target reached 32 to 35% (no skill = 33%). No bias found.
- Described arms under 30 cases report a count only (`DESC_MIN`).
- Outside review: section 10.

## 10. Outside review and amendment A1 (2026-12-07 10:12 ET, before the look; no outcome of these rules has been read)

**Gemini Hydrogen High, job J225, review only, no data: `ROW 363: SAFE TO SPEND`, no required fixes** (`scratch/hydrogen_queue_reports/J225.md`).
Data guards, lookahead, mirrored shorts, statistics and crash paths: none found. What was taken from it:

1. **Faithfulness (its point 4).** It says each departure from its own wording makes the test HARDER, never easier: no order-flow sign, no
   trend-day filter, and a reclaim allowed up to 30 minutes where it wrote "within two minutes". Two of these can be read before the entry
   and were added as DESCRIBED splits of the refused arm, counted 0 (**amendment A1**):
   - **quick:** the reclaim came within 2 minutes of the poke. Refused cases: S1 575 quick / 131 slow, S2 612 / 100, S3 415 / 426.
   - **order flow turned:** on the reclaim bar the aggressive volume sided with the fade (more buying than selling for a long). Refused
     cases: S1 406 yes / 300 no, S2 484 / 228, S3 782 / 59.
   A trend-day filter cannot be known before the trade and is not added. The counted tests, the events and the power are unchanged
   (the power stage was re-run after the amendment: arms, sides, years and "finds from" identical).
2. **Self-test blind spots (its point 7)** answered with a stronger check than more toy cases: **every one of the 4,326 events of S1, S2
   and S3 was rebuilt by a second method on the raw float files** (real long / short logic with no mirrored frame, clock strings, own
   overnight and first-hour ranges, the first qualifying poke found again from scratch, both sides, the risk floor, the 15:30 cut-off)
   **and so was each event's refused / joined reading** from the raw ES, Russell, 10-year note and euro files. Outcome-blind: nothing
   after the entry bar's open is read. Result: 0 mismatches of 1,238 / 1,388 / 1,700 events and 0 mismatches of their arms.
3. **Market Profile summary (its point 8).** Its claim that Sierra's standard value area steps two rows at a time is NOT what Sierra's page
   says (the standard calculation is "one row up and one row down"; two at a time is the optional input); the note was added to section 6.
   Taken as fair caveats: the initial balance is the first hour of the session the chart is set to (here the cash session); Market Profile
   reads acceptance by TIME at a price (letters) and rejection by single-print tails, while S2 uses the volume value area; and the guide
   reads responsive and initiating activity together with the open and the day's structure, not alone.

Checks after the amendment, each a separate passing command: self-test 30 of 30; dry run on made-up bars; the power stage.

**Sierra-rule TPO value areas were also built** (`scratch/worker_tpo/tpo_sierra.py`, 8 hand-made cases pass) for the user's 5 / 10 day idea
(planned row 364). Outcome-blind facts: Sierra's rule and the one-row-no-tie rule agree on both edges on 40% of days but differ by a median of
0.4% of ADR (ties are common with 13 letters); the letter-count value area and the volume value area differ by a median of 2.7% of ADR
(about 24 points today) and 13.5% on the worst tenth of days.

## 11. RESULT (look 1020, run once 2026-12-07 10:14 ET; written 10:17 after the audits)

**NOT SHOWN on all three counted tests.** NQ, 2016-09-09 to 2025-05-16, one MNQ, after 1.5 points of cost, today's dollars (ADR20 910.4).
"Average" below = over all trades of the arm, winners and losers together, after costs.

| | Refused cases | Average a trade | Target reached (no skill 33%) | A winner / a loser | p | Against JOINED |
|---|---|---|---|---|---|---|
| S1 opening break fails, ES did not join | 706 | -$10.55 (-0.0058 of ADR; 90% -0.0160 to +0.0045) | 31.7% | +$341 / -$176 | 0.846 | -0.0196 (p 0.949): backwards |
| S2 out of yesterday's value, bonds and euro ignore it | 712 | -$12.24 (-0.0067; -0.0143 to +0.0008) | 32.2% | +$263 / -$144 | 0.948 | -0.0046 (p 0.715) |
| S3 first-hour break fails, Russell did not join | 841 | +$0.76 (+0.0004; -0.0075 to +0.0083) | 34.4% | +$294 / -$163 | 0.475 | +0.0064 (p 0.221) |

Holm p 1.0 for all three. Realized "finds from": 0.0174 (S1), 0.0128 (S2), 0.0135 (S3) of ADR. **S2 and S3 are powered nulls (number 1 each).
S1's realized spread was wider than planned, so S1 is parked, not a powered null.**

- By period (after costs, of ADR): S1 -0.0185 / +0.0018 / +0.0029 (2016-19 / 2020-22 / 2023-25); S2 -0.0142 / -0.0010 / -0.0038;
  S3 -0.0047 / +0.0073 / -0.0035. Nothing in 2023-25 either.
- No target (stop only, held to the close): +0.0018 / -0.0009 / +0.0037. Cost ladder changes nothing.
- The multi-day balance edge (B5, B10): 20 and 5 cases, too few to read, no average quoted.

### 11.1 Side numbers (about 50 in all, counted 0; none is a finding)

- **"The other market did not join" did not mark the good fades.** S1: the cases ES DID join made +$25.13 a trade (532 cases, p 0.081)
  against -$10.55 when it refused; without its best 10 trades the joined arm is +$1.47, so it is not a find either. S2: joined -$3.88.
  S3: joined -$10.83, refused +$0.76 (the right way, small). This is the fourth test where the refusal did not sort (rows 330, 334, 362).
- **Value migrating** with the poke against it: no difference (S2 +0.0005, p 0.49; S3 +0.0030, p 0.38; S1 has no reading that early).
- **The CBOT reading** (responsive minus initiating against yesterday's value): S1 +0.0120 (p 0.25), S3 -0.0061 (p 0.72). Nothing.
- **Order flow turning on the reclaim bar:** S1 -0.0106, S2 -0.0002, S3 -0.0165. Nothing; if anything backwards.
- **A quick reclaim (within 2 minutes), the review's addition.** S1 quick -$3.26, S2 quick -$10.36. **S3 quick +$18.92 a trade
  (415 cases, target reached 38.8%, p 0.028; quick minus slow +0.0197, p 0.018).** Looked at more closely from the saved events: the
  first half of the years is slightly negative (-0.0021 / +0.0191), most of it is 2020-22, and without its best 10 trades it is +$5.
  The narrowest slice, the reclaim on the very next bar (286 cases), reads +$23.43 with both halves and all three periods above zero
  (target 39.9%, a winner +$232, a loser -$119), and +$5 without its best 10. **This is a slice of a slice found after the fact among
  about 50 side numbers: a lead to watch, not a finding.** The same quick cut did nothing in S1 or S2, and nothing when the Russell joined
  (-$15.50).

### 11.2 Autopsy (which sign failed, with a number)

1. **The stop just past the poke is not a cheap place to be wrong.** With the target at twice the risk, a market with no memory reaches it
   33% of the time; these reached it 31.7%, 32.2% and 34.4%. A failed break, once reclaimed, goes back out past the poke as often as chance.
2. **Another market's refusal carries no information here.** In S1 it was worse than nothing: a break that ES joined and that still failed
   was the better fade. One reading: when both markets tried and failed, a real attempt was rejected; when only NQ poked, nothing was tested.
3. **Speed mattered only in S3.** A first-hour break undone by the very next bar leaned the right way; the same break undone 3 to 30
   minutes later lost (-$16.93 a trade, 426 cases).

### 11.3 Audits

- Before the look: all 4,326 events and their arms rebuilt by a second method, 0 mismatches (section 10).
- After the look: **every scored trade (1,238 + 1,388 + 1,700, and the 25 balance cases) rebuilt by the second method on the raw float
  files from the poke's first bar (reclaim, entry, stop, exit, result): 0 mismatches** (`audit.json`).
- No-skill check on random walks: no bias (section 9). The no-skill target rate, 32 to 35%, brackets all three results.

### 11.4 Next steps (as fixed in section 7)

- S2 and S3: powered null number 1. S1: parked. No other window, floor, target, reclaim time or other-market reading on 2016-09 to 2025-05.
- The S3 one-bar lead: no build, no orders. Its only honest check is on days it was not found on. About 33 cases a year: the held-back
  year would give some 35 to 50 cases, which finds an edge only from about $49 a trade against the $19 to $23 seen, so even that look
  (the user's go needed) would be weak. Otherwise a forward paper log, read at 100 cases.
- Real cases become the field guide's picture examples, winners and losers in true proportion.
- Next: the user's 5 / 10 day TPO idea as its own test (row 364), plan, power and odds to the user first.

### 11.5 A fidelity check prompted by a picture (described; 12 more side numbers, about 62 in all; none is a finding)

One picture (2021-02-23, S3) showed the rule catching a SECOND poke at an edge the market had already broken and lost earlier that day. The
rule as registered takes the first RECLAIMED poke, which need not be the day's first trip past the edge. From the saved events:

| Refused arm | First trip past the edge | A later re-poke |
|---|---|---|
| S1 | 648 cases, -$13.12 a trade, target 31.2% | 58 cases, +$18.15 (p 0.33) |
| S2 | 256 cases, -$24.33, target 29.3% | 456 cases, -$5.46 |
| S3 | 698 cases, +$4.25 (p 0.35), target 34.5% | 143 cases, -$16.26 |

Keeping only the day's first trip changes no verdict. The S3 one-bar lead is the same on first trips (245 cases, +$23.17) and re-pokes
(41 cases, +$25.01). The joined arm of S1 on first trips reads +$32.14 a trade (479 cases, p 0.040, both halves above zero): the same
backwards side number as in 11.1, a little firmer, still carried by a few large winners, still not a finding.
