# Single prints as a zone defended the same day, and the range that forms beside them (register row 369)

STATUS: REGISTERED 2026-12-07 14:24 ET, before any outcome of these rules is read. Family `single_print_20261207` (two counted tests, x2 at 0.10).
Script `scripts/edge_plan/single_print.py`; claim `single_print_20261207`. NQ, 2016-09-09..2025-05-16, all hours. Nothing is live.

## 1. The user's idea (2026-12-07)

> "One other thing we should consider is, which is something you can do research on, is called single prints and you tend to see them in four-hour
> charts or in larger timeframe charts where the next sort of bar from the previous one kind of breaks away and basically the theory is that there was
> so much pressure at that moment that you tend to see this in Globex that the next bar has broken so far away that it just prints a bar with a gap in
> between and that gap is called a single print and very often on that day the single print is going to be defended because there was so much volume
> there to create it. So like today, if you look at the four hour chart, there was a single print between I think the Globex bar and another Globex bar
> and there's just a gap between them. This morning there's been a few kind of upwards touches of the range that hit the bottom side of that single
> print and then they've been forced down. Those would also be good places to short from. Because not only is it the top part of a range, an arbitrary
> range, it now has a single print above it and it's been defended to a three times just a thought"

Later the same hour, with three charts (daily TPO profiles, 4-hour, daily): "the arrows were single prints on the daily chart only. i cant see singles
on the others". The daily-chart single print (a gap between one day's bar and the next) is a multi-day object and is NOT this test; it belongs with
the user's multi-day read (follow the ending point of control, congestion, the break), registered separately.

## 2. What the documentation says, and what the repository already tested

- A single print is a price traded in only ONE time bracket of a TPO profile (the profile is one letter wide there). In the middle of a profile it
  marks a fast, one-sided move that got no second auction. The texts give both outcomes: the zone's edge can act as support or resistance, or the zone
  gets filled later; "neither the hold nor the fill is guaranteed".
- Already tested here: the PRIOR day's single-print zones as carried levels (`docs/IB_TIGHTEN_LEVELS_PREREG_20261104.md` part C, 2026-11-04): nothing
  from poor highs / lows or single prints. Fades of known edges (rows 364, 366, 368, 83; today): held 44 to 49 times in 100, lost.
- NOT tested before: a strip left by a fast move THE SAME DAY, known an hour later, at any hour; and the range that forms beside it.
- Nothing here is "already working": both tests ask whether a new situation makes a losing kind of trade (a fade) pay.

## 3. The user's own example, read on the real bars (2026-12-07; events only, not counted, outside the test window)

The 4-hour chart (bars from the 18:00 ET session open; the user's charts are in Central time, which confirms the anchor) showed the 02:00 bar's low
at 26,764.50 and the 10:00 bar's high at 26,679.00 with the 06:00 bar falling between them: the gap the user called the single print. On one-minute
bars the 07:00 half-hour was the fast one. Right after it price bounced to 26,721.25 (07:36), which the 4-hour chart hides inside the big bar. So:

- The strip only the 07:00 half-hour traded is 26,721.25 to 26,756.75, known at 08:30. Price never came back to it: the textbook rule (P1) takes
  nothing that morning.
- Under it a range formed. Its first standing top was 26,650.00 (confirmed 08:45, after a pullback of a tenth of the day's range). The rally to
  26,660.25 at 09:22 and the rallies to 26,652.25 (10:07) and 26,679.00 (10:11) each poked above that top and closed back under it: three tests. The
  range rule (P2) sells at 09:24, 10:08 and 10:12. These are the user's "touches ... forced down".

That is why there are two tests: the user's sentence about the zone itself, and the user's own trades, which were at the range under the zone.

## 4. Mechanism, written before the data

- **P1, the zone itself.** The side that drove price through the strip in one half-hour is still there; a return to the strip's near edge meets it
  again and is turned back the same day. Rival (also in the texts): a strip is thin, almost nothing traded there, so once price pokes in there is
  little to stop it and it travels through (the fill). And today's four tests of known edges all had the edge breaking as often as it held.
- **P2, the range beside the zone.** After a fast drop the sellers are in control; rallies that poke above the range's standing top and fail are
  late buyers being trapped under the zone, and price returns into the range or lower. This trades WITH the fast move. Rival: a failed poke of a
  range top is the same later-test fade that lost at every known edge today; and the strip adds nothing to an "arbitrary range" (the P2x read-out
  measures that: the same rule at the range's other side).

## 5. Facts read before the rules were fixed (no trade outcome)

On 2016-09-09..2025-05-16, all hours (`count` stage; 15,059 second-method rebuilds of strips, standing levels and test sequences, 0 mismatches):

| Group | n | Days | A year |
|---|---|---|---|
| Strips at least 0.05 of ADR20 tall | 2,376 | 1,340 | 274 |
| ... left by a drop / by a pop | 1,132 / 1,244 | | |
| ... fast half-hour in Globex / in cash hours | 1,019 / 1,357 | | |
| ... the zone itself tested the same trade date | 1,195 | 919 | 138 |
| ... a standing range edge formed beside the zone | 1,697 | 1,039 | 196 |
| ... that range edge tested | 927 | 689 | 107 |
| P1 tests of the zone's edge, one entry bar once | 2,389 | 919 | 275 |
| ... entry in cash hours / in Globex | 1,652 / 737 | | |
| ... 1st / 2nd / 3rd-or-later test | 1,195 / 564 / 630 | | |
| P2 tests of the range edge beside the zone | 1,458 | 668 | 168 |
| ... entry in cash hours / in Globex | 1,103 / 355 | | |
| ... 1st / 2nd / 3rd-or-later test | 849 / 335 / 274 | | |
| ... the fade is a short (after a drop) / a long (after a pop) | 845 / 613 | | |
| P2x tests of the range's other side (described) | 1,484 | 649 | 171 |

Strip height: median 0.107 of ADR20 (90th percentile 0.291). The range edge sits a median 0.19 of ADR20 from the zone. Fast half-hours cluster at
09:30-10:59 (783 of 2,376), 08:00 (171, the data releases) and 03:00 (194, the London open).

## 6. Exact rules

Written for a strip above price after a drop; a pop is the mirror. Prices in ticks, the side's own frame.

1. **Letter**: a 30-minute period of the trade date (18:00 to 17:00 ET).
2. **Strip**: after a letter P, the prices that neither the 8 letters before P (four hours) nor the 2 letters after P traded, at least 0.05 of ADR20
   tall; every one of those 11 letters has at least 20 one-minute bars; one contract on the trade date. KNOWN at the first bar after the second
   letter after P. Its **edge** is the highest price of the two letters after P.
3. **P1**: row 366's numbered test (`edge_retest.tests`, imported) of the edge, from the bar the strip is known: a minute trades into the strip and a
   close back out comes within 30 minutes; a new test needs price to have left the edge by 0.10 of ADR20; a poke not reclaimed in time ends the
   sequence. Pokes until 15:00.
4. **P2**: from the bar the strip is known, the first **standing top** is the highest price so far once a later minute has traded 0.10 of ADR20 below
   it without a new high. It must be below the strip's edge. From the next minute: numbered tests of that top by the same rule, for as long as price
   has not traded back to the strip's edge since the strip was known.
5. **P2x** (described): the same at the range's other side, the first standing bottom, while the strip is untouched.
6. **The trade**: the fade, in at the open of the minute after the reclaim, by 15:30; first passage to 0.15 of ADR20 either way, a bar touching both
   counts against, else the 15:59 open; one contract; house costs. One entry bar and side counts once (P1, then P2, then P2x). Baseline: the same
   entry taken the other way.
7. **Both sessions** (hr-002): Globex and cash entries are in the same rule and are shown apart.

Fixed before any outcome and not chosen from results: 30-minute letters (the TPO convention), 8 letters back (the user's 4-hour chart), 2 letters
after (one hour), 0.05 of ADR20 (the smallest zone worth a stop of 0.15; hr-044), 0.10 of ADR20 and 30 minutes (row 366's own test rule).

## 7. What is counted

Two tests, family `single_print_20261207`, x2 at 0.10, calendar months resampled together:

- **P1** the fade on every numbered test of the zone's edge, after costs: mean above zero, both halves above zero, better than the same entries taken
  the other way (p at or under 0.10), 2 x p at or under 0.10 (LEAN: the raw p).
- **P2** the fade on every numbered test of the range edge beside the zone: the same words.

Described only, no verdict word: P2 minus P2x (does the strip add anything to an arbitrary range edge); Globex against cash entries; the fast letter
in Globex against cash hours; test number; side; era (2016-19, 2020-22, 2023-25); poke depth and strip height (P1); distance of the range edge from
the zone (P2); time since the strip was known; how far price went against first.

## 8. Power and odds, before any outcome

Yardstick as in row 366: a day's results vary by about 0.15 of ADR20; x2; 80 times in 100.

| Test | Smallest effect the look can find | In plain terms |
|---|---|---|
| P1 the zone itself | 0.0123 of ADR20 | a hold rate from about 54.1 in 100 (about 22 dollars a trade at ADR 910.4) |
| P2 the range beside the zone | 0.0144 of ADR20 | a hold rate from about 54.8 in 100 (about 26 dollars a trade) |

Both are powered: a null on either is a powered null (0.015 of ADR20 or better).

Odds said before the look: P1 shown about 1 in 8 (it is a fade of an edge, and every such fade lost today); P2 about 1 in 6 (it trades with the fast
move, where today's read-outs leaned, but leans from the same years are not evidence). Most likely: neither clearly shown.
The rarer the rule, the stronger it must be for history to confirm it, and the longer a forward check takes: about 275 (P1) and 168 (P2) tests a year.

## 9. Next steps, fixed now

- **P1 or P2 shown or leaning**: ONE check on data it was not found on before anything else. Default forward: a log-only line on the Models tab
  (strip, edge, standing top, each test; no outcome), registered as an addendum first, read once at a count fixed there. The 2010-2016 years and the
  held-back year need the user's go.
- **Not shown**: parked. Not to be re-cut on 2016-09..2025-05: another letter size, lookback, confirmation time, strip height, pullback size for the
  standing top, another stop or target. A powered null (P2 can see 0.0144 of ADR20) counts as the first for that question (co-025).
- Pictures either way (the user asked to learn the situation): cases drawn by a fixed seed from the counted list, every case sent, with how far price
  went against first.

## 10. What would make the result misleading (checked in the write-up)

- P2 trades with the fast move; in years when the market fell fast and rose slowly the short side can carry it. Shown by side and by era.
- A strip at the cash open (the 09:30 and 10:00 letters hold a third of all fast letters) is the opening drive, already studied (strong open, break
  and run). Shown by the fast letter's session so that the open cannot hide or carry the rest.
- The house cost is a cash-hours cost; Globex fills are thinner. Any Globex figure is shown with that warning.
- The entry is the open of the minute after a reclaim; after a fast rejection the live fill is worse (Sim1's first live break order filled 19 points
  past the bar's close).

## 11. Checks before the look (no market outcome read)

- Self-test: 13 hand cases (the clock shift for the evening; the strip and its three ways of not existing; the second method on the same case and its
  mirror; the test rule on the strip's edge; the standing level, its mirror, and the bar that makes the low not confirming it). One hand case of mine
  was wrong (a letter whose lows were themselves a poke) and was corrected and noted in the file before any real number was read.
- Real data, outcome-blind: 15,059 rebuilds by second methods on real prices (strip lists by a per-letter clock table; standing levels by a vectorised
  rule; test sequences by row 366's second method), 0 mismatches.
- The user's own example day run through the rules (section 3): the rules take the three touches the user described.
- No-skill check on 120 exact random walks (151,084 tests; 302,168 results rebuilt by the second method, 0 mismatches): P1 +0.0036 of the distance
  (standard error 0.0050), P2 -0.0045 (0.0058), the range's other side +0.0020 (0.0063); cash-hours entries -0.0018 / -0.0074; held 49.4 to 50.1 in
  100. The conditioning alone moves nothing.
- Dry run of the statistics on made-up walks, end to end (nothing saved).
- Outside review J233 (Gemini Hydrogen High) before the look: section 12.

## 12. Outside review J233 (Gemini Hydrogen High, review only, before the look)

Verdict: `ROW 369: SAFE TO SPEND`, no required fix (`scratch/hydrogen_queue_reports/J233.md`). Its findings, each checked against the code by me:

- No lookahead found in the strip, the standing top, the "strip untouched" check or the test sequences; no off-by-one in the letter windows; evening
  minutes, the reclaim window across midnight and the 15:59 exit are handled; counting matches section 7; no crash path after the look is logged.
- Trader notes (its opinion): a 4-hour chart shows gaps only across fixed 4-hour closes, while the rule slides every half-hour and so also catches
  moves hidden inside one 4-hour bar (the user's own example was one) and misses slower breakaways spread over several letters; live traders often fade
  the first touch of the edge, the rule waits for a one-minute close back out; P2 pools first tests with later ones though the user stressed "defended
  three times" (shown apart by test number, described); the standing top is the FIRST pullback extreme, the true range can form lower later.
- Optional 1 (taken in the write-up): read P2 beside its own splits by distance from the zone and by test number, not only against P2x.
- Optional 2 (taken in part, before the look, outcome-blind): an independent check on raw highs and lows that every P2 / P2x entry comes while the
  strip is untouched since it was known, and that no entry is after 15:30: 3,170 entries checked, 0 with the strip touched; 0 of 5,559 entries late.
  The exit bar and the adverse move are rebuilt by the second method in the `audit` stage after the look.
- Optional 3 (kept for a forward design, only if P2 shows or leans): a rolling range top, and touch fills against reclaim entries.

## 13. RESULT (look 1029, run once 2026-12-07 14:32 ET)

Dollars at ADR 910.4 points, one micro, average over all trades, winners and losers together, after 3 dollars of costs. A winner makes about +268, a
loser costs about -275. Today's ADR20 is 655.5 points: multiply the dollars by 0.72.

| Test | Trades | Days | Held | Broke | A trade | 90% range | Verdict |
|---|---|---|---|---|---|---|---|
| P1 fade a return to the zone's own edge | 2,389 | 919 | 48.8 | 50.4 | -7.45 | -19.30 to +4.37 | NOT SHOWN (p 0.85; powered, it could see +22) |
| P2 fade the range edge beside the zone | 1,458 | 668 | 51.0 | 47.3 | +7.68 | -6.15 to +21.75 | NOT SHOWN (p 0.18, x2 0.35; halves +0.0035 / +0.0049; powered, it could see +26) |
| P2x the range's other side (described) | 1,484 | 649 | 44.0 | 53.6 | -28.15 | | described only |

Described (no verdict word):

- **P2 minus P2x**: +35.82 a trade (90% +15.86 to +55.85). The strip does mark a side: the range edge on the strip's side held 51 times in 100, the
  edge on the far side 44 times in 100.
- **P2 by test number**: 1st +13.78 (849, held 52.1), 2nd +1.85 (335), 3rd or later -4.11 (274, held 48.9). "Defended three times" did not add; the
  first test carried what there was. Cash entries +12.39 (1,103), Globex -6.97 (355). Within 2 hours of the strip being known +12.54, later -5.73.
  Shorts +10.79, longs +3.39. Eras +2.80 / +19.07 / -1.96 (2023-25 flat). Range edge within 0.10 of ADR20 of the zone +0.50 (371), farther +10.13:
  a zone close above the range did not help.
- **P2x taken the other way** (with the break of the range's far side, in the direction of the fast move): +21.04 on 1,484; eras +28.41 / +10.76 /
  +26.35; 1st test +7.35, 2nd +27.20, 3rd or later +60.08 (257, the far side held 38 times in 100); cash +25.70, Globex +5.25. This is the mirror
  of a described yardstick on the years it was seen in: an untested lean, the third of its kind today (rows 366 and 83: with the break from the
  4th test on, with the break after both edges held). The three overlap. It needs one check on data it was not found on before it is anything.
- **P1**: flat everywhere. Cash entries -0.67, Globex -22.65; fast half-hour in cash hours +8.96 (734), in Globex -14.73; 1st / 2nd / 3rd-or-later
  test -9.98 / +1.45 / -10.61; eras -9.37 / -6.57 / -5.92; a deep poke (half the strip or more) -17.79 (574), a shallow one -1.40.
- How far against first: the median winner went 0.3 of the stop distance against before it paid, P1 and P2 alike.

Reading: a return to a same-day single print's own edge is a coin. The range edge beside it is a small plus that does not pass. What the single
print does carry is the SIDE: for the rest of the day the range's far side breaks more often than it holds, more with each test.

Audit after the look: 11,118 results rebuilt by the second method, 0 mismatches; the test list rebuilt equal. Pictures: six cases by seed 369 from
the counted list, all sent (P1: three broke; P2: one held, two broke; the population is about half and half).

Status by section 9: P1 and P2 PARKED, each the first powered null for its question. Not to be re-cut on 2016-09..2025-05: another letter size,
lookback, confirmation time, strip height, pullback size for the standing top, another stop or target. The lean ("with the break of the range's far
side after a single print") is forward only, or one look at 2010-2016 on the user's go.

## 14. Addendum (register row 374, describe only): where single prints form, and whether price comes back to them

REGISTERED 2026-12-07 after 15:13 ET (the commit is the record), before the count is run. The user: "do single prints tend to happen overnight and
get the defended during the day, or do they tend to happen right at open and get defended somewhere else?"

Rows P1 / P2 scored trades. This counts the plain fate of each of the 2,376 strips for the rest of its trade date (to 17:00 ET), from the bar it is
known: **never came back** (price never trades back to the strip's edge), **came back, held** (trades back to the edge, never through the whole
strip), **filled** (trades through the whole strip). By when the strip formed: overnight (fast half-hour before 09:30), the open (09:30 to 10:59),
later. For overnight strips also inside the cash session alone, and for those still untouched at 09:30. Yardstick: the same count on 20 random
walks with no memory (a strip is by definition not traded back for an hour, so "never came back" is common even on a walk; only the gap to the walks
means anything). No trade, no counted test, no verdict word; the look is logged with 0 tests. Script `scripts/edge_plan/single_print_fate.py`
(5 hand cases; 200 strips rebuilt by a second method in the run). A strip formed late has fewer hours left to be traded back to: read within the
"when it formed" groups, each against its own walk figure.

### 14.1 RESULT (look 1033, describe only, 2026-12-07 15:16 ET)

What happened to each strip for the rest of its trade date, in 100 (random walks in brackets); 200 strips rebuilt by a second method, 0 mismatches.

| Formed | n | Never came back | Came back, held | Filled |
|---|---|---|---|---|
| Overnight (before 09:30) | 1,019 | 16 (23) | 12 (12) | 72 (66) |
| The open (09:30-10:59) | 760 | 48 (32) | 20 (16) | 32 (52) |
| Later in the day | 597 | 53 (47) | 20 (19) | 26 (35) |
| All | 2,376 | 36 (30) | 17 (14) | 48 (57) |

Overnight strips: 54 in 100 are already traded back to before 09:30 (walks 55). Of the 467 still untouched at 09:30, inside the cash session 36
never came back (walks 53), 14 came back and held (10), 50 were filled (37). When price first came back to an overnight strip it was still Globex
65 times in 100. By side: left by a pop 38 never / 45 filled; left by a drop 33 / 50.

What it says:

- **Overnight single prints are mostly NOT defended during the day.** Seven in ten are traded all the way through by the close, more than on a
  random market. Half of those still standing at 09:30 are filled in the cash session.
- **Single prints made at the open are the ones that stand**: about half are never traded back to that day and only a third are filled (a random
  market: a third and a half).
- **Part of both is the clock, not memory**: the cash session's range is several times the night's, so it runs over what the night left, and
  nothing later in the day is big enough to run over what the open left. The walks move at one pace and cannot show this. It is still what a trader
  sees on the chart.
- Not tested here: whether an untouched overnight strip PULLS price (a magnet) or is simply in the way of a bigger session. That needs a control
  zone at the same distance on the other side of the 09:30 price (one registered test, if the user wants it).

Status: DESCRIBED. The user's own example (2026-12-07, an overnight strip that price did not return to all morning) is the less common case.
