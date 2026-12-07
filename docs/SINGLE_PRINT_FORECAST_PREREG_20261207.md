# Can a single print be seen coming? (register row 371)

STATUS: REGISTERED 2026-12-07 14:46 ET, before any forecast is fitted on real outcomes. Family `single_print_20261207`, now three counted tests
(rows 369 P1, P2 and this F1; F1 is judged at x3; P1 and P2 were not shown at x2 and stay not shown at x3). Script
`scripts/edge_plan/single_print_forecast.py`; claim `single_print_forecast_20261207`. NQ, 2016-09-09..2025-05-16, all hours. No trade. Nothing is live.

## 1. The user's question (2026-12-07)

> "Is there a way to forecast a high to a high probability that a single print is about to happen based on what's happening before it that day, that
> night. I realize this is testing the same data again and again, but these are all market ways that traders traded and they're known, and they
> represent something, and they tend to repeat over and over again in one way or another. So being able to anticipate them happening at a smaller,
> more minute level seems reasonable"

Earlier the same afternoon: "It takes a little bit of memory, but also forecasting with statistics and just sort of following certain attributes of
the trade", and, on the daily charts: "follow the ending point of control. the congestion points ... and the inevitable break one way or the other".

## 2. What is already known (read before this plan; no new outcome)

- **The clock.** Share of days on which a half-hour made a single print (row 369's count): 09:30 20.0, 10:00 10.6, 10:30 6.6, 11:00 5.8, 08:30 5.6,
  03:00 5.3 in 100; an overnight half-hour about 1.8 in 100. All half-hours together: 3.2 in 100 (2,376 of 74,407).
- **The trade level, just before** (row 370, today): the minute before and the first ten seconds of a single-print move look like those of an
  ordinary push. Nothing to forecast with at that scale.
- **Break forecasts** (rows 285, 289): a 15-to-45-minute break forecast from the clock and recent activity exists (AUC 0.62 cash hours, 0.72 Globex);
  trade-level warning signs added nothing to it. The live 2-hour move-size forecast (T5A) is the same kind: persistence and the clock.
- **Which way** has been a coin in every such test.

## 3. Mechanism, written before the data

A single print is a half-hour that leaves the last four hours' range and is not traded back for an hour. Three things could make it more likely:
(a) the clock (the open, the releases, London); (b) geometry: a tight last four hours with price at its edge is simply easier to leave; (c) the
market's state: a session busier than usual for the hour, an earlier single print the same day, a narrow or wide yesterday, and the multi-day build
(the user's read: the last days' ending points of control bunched together, price inside or outside the box of the last three days).
(a) and (b) need no memory of the market. The question worth a counted test is (c): does what happened that day, that night and the days before add
to the clock and the geometry.

## 4. Exact rules

- **Unit**: every half-hour letter of every usable one-contract trade date at which row 369's rule could make a strip (the 8 letters before, the
  letter, the 2 after, each with 20 one-minute bars): 74,407 half-hours on 2,150 days, 34.6 a day.
- **Label**: the half-hour made a strip, either side (row 369's `strips`, imported; the labels equal row 369's 2,376 strips exactly).
- **Readings, all known at the half-hour's first minute**: the clock; the last hour's range and the last four hours' range (share of ADR20); where
  the last price sits in the four-hour range (middle to edge); the last hour's range against the median of the same clock over the prior 20
  sessions; the session's range so far; single prints already known today; yesterday's range against ADR20; the spread of the last three days' ending
  points of control against ADR20; the distance of the last price to the edge of the last three days' high-low box (inside or outside).
- **Forecast**: one gradient-boosting model with settings fixed here (300 trees, learning rate 0.03, 8 leaves, at least 200 rows a leaf, seed 371),
  nothing tuned. Walk-forward: each year 2019 to 2025 is forecast by a model fitted on the calendar years before it (55,864 test half-hours).
- **Yardsticks**: (1) the clock alone (how often that half-hour made a strip in the years before); (2) the same kind of model given only the clock
  and the geometry (the four-hour range and price's place in it).

## 5. What is counted

**F1**: among the top 5% of forecasts of each test year (2,793 half-hours, about 8 a week), single prints per 100 flagged half-hours, full forecast
minus yardstick (2). SHOWN: the gain is above zero overall and in both halves of the test years (2019-21, 2022-25) and 3 x p is at or under 0.10,
calendar months resampled together. LEAN: the same with the raw p. Otherwise NOT SHOWN.

Described, no verdict word: single prints per 100 flagged at the top 1%, 5% and 10% for the forecast and both yardsticks; whether the top 1% reaches
50 in 100 (the bar for "high probability", fixed here); the share of all single prints caught; by test year; cash hours against Globex; a live-style
flag (cut-off = last year's top-5% line); what the model leans on; three reduced models (without the geometry, without the memory readings, clock
and last hour only); a control with each day given another day's labels; plain how-often tables by time of day and thirds of each reading (for
learning the situation by eye); and the direction at flagged half-hours (did the half-hour go with the last hour's move, and what one micro held for
that half-hour would have made after costs).

## 6. Why the yardstick is not the clock alone (a correction made before the look)

The first design counted "forecast minus the clock alone". The dry run on random walks, which have no clock and no memory, showed that test passes
by construction: flagged half-hours made a strip 12 to 13 times in 100 against a base of 4.5 (p 0.000), entirely from the geometry. The counted test
was changed to yardstick (2) before any real forecast was fitted. On four disjoint sets of ten walks the corrected test gave gains of -0.8, -0.3,
-0.8 and 0.0 in 100 (p 0.97, 0.77, 0.99, 0.54): no false pass, and a small handicap against the full model (extra readings dilute it), which makes
the test slightly conservative. A wider yardstick (adding the last hour and the session range) gave -0.5, -0.1, +0.2, +0.7 (one p of 0.025) and was
not chosen. The clock-alone comparison is kept as a description, read against the walks' own 12 to 13 in 100.

## 7. Power and odds, before the look

F1 can see a gain of about 3.4 single prints per 100 flagged half-hours or more, 80 times in 100 (x3; an upper figure, the two flagged sets overlap).

Odds said before the look: F1 shown about 1 in 2 (activity clusters, so a busy night should count; but the four-hour range already carries much of
it). The top 1% reaching 50 in 100: about 1 in 10. Most likely picture: the best flags reach 25 to 35 in 100, most of it the clock and the geometry.
The direction read-out: most likely a coin.

## 8. Next steps, fixed now

- **F1 shown or leaning**: the flag goes on the Models tab as a log-only line (no order), registered as an addendum first, with one forward read at a
  count fixed there. A trade form (both-way break of the last hour's range at flagged half-hours) would be its own registered test, power first.
- **F1 not shown**: the day-and-night memory does not add to the clock and the geometry for this object; parked; not to be re-cut on
  2016-09..2025-05 (another model, another top share, other reading windows, other thirds). The described how-often tables stay as a teaching aid.
- **Either way** the direction read-out is a description; a direction rule would need its own registered test.

## 9. What would make the result misleading

- The geometry: a strip is defined against the last four hours, so a tight range raises the count without any foresight. Handled by the yardstick.
- A flag that fires mostly at 09:30 is the opening drive, which the strong open and break and run already trade. Shown by time of day.
- Small strips: a forecast could be "right" mostly on the smallest strips. The median height of the hits is shown against all strips.
- The walk-forward ranks each year's forecasts inside that year; a live flag cannot. The live-style line is shown beside it.
- These years have been read many times today for single prints (rows 369, 370 and this). A result here is a description of 2019-2025 until a
  forward log agrees.

## 10. Checks before the look (no forecast fitted on real outcomes)

- Self-test: 9 hand cases (the tie rule at the cut; the label and its height; readings before the fast half-hour see nothing of it; when a strip
  counts as known; the place in the range; the second method; the mirror; a missing half-hour removes the 11 that need it). All passed first time.
- Real data, outcome-blind: the labels equal row 369's strip list exactly (2,376); 600 half-hours' readings rebuilt by a second method on raw
  minute windows, 0 mismatches.
- Random walks: section 6.
- Outside review J234 (Gemini Hydrogen High) before the look: section 11.

## 11. Outside review J234 (Gemini Hydrogen High, review only, before the look)

Verdict: `ROW 371: SAFE TO SPEND`, no required fix (`scratch/hydrogen_queue_reports/J234.md`). Its findings, each checked against the code by me:

- No lookahead in the nine readings (earlier strips count from the third half-hour after; activity against usual uses prior sessions only; yesterday
  and the three-day readings use days strictly before the trade date). The eligibility filter (the two half-hours after must have data) cannot bias
  F1: the label is undefined without them and both models are scored on the same rows. No leak across the train cut. The clock-and-geometry
  yardstick is the right correction; the tie rule and the month-block bootstrap of the difference of two rates are done correctly; the verdict words
  match section 5. No crash path after the look is logged.
- Its opinion as trade thinker: a veteran would also read price against the prior day's value area and point of control, the overnight inventory,
  the drift of the last hour, volume against usual, and the nearness of the prior day's and the night's highs and lows. Not added: the plan was
  frozen before the review; they would be a separate registered follow-up, and only if F1 warrants one. A fixed half-hour grid can split one break
  across two half-hours (a 60-minute horizon would not).
- Optional 1 (taken): the look's label said "against the clock alone"; corrected to the clock-and-geometry yardstick before the look was logged.
- Optional 2 and 3 (not taken): the yardstick's own live-style rate and extra empty-group guards (the groups are populated by its own check); an
  out-of-fold clock rate (the in-sample rate has a weight of about 1 in 500 and is the same in both models).

## 12. RESULT (look 1030, run once 2026-12-07 14:49 ET)

Test years 2019 to 2025-05-16: 55,864 half-hours, 1,759 made a single print (3.2 in 100). Single prints per 100 flagged half-hours:

| Flagged share | Full forecast | Clock and geometry | Clock alone | Share of all single prints caught |
|---|---|---|---|---|
| Top 1% (about 1.6 a week) | 21.7 | 21.2 | 18.4 | 6.9 |
| Top 5% (about 8 a week) | 15.7 | 16.2 | 14.9 | 25.0 |
| Top 10% | 12.2 | 12.0 | 10.6 | 38.9 |

- **F1 NOT SHOWN**: full forecast minus clock and geometry at the top 5% = -0.5 in 100 (90% -1.2 to +0.1; p 0.90; halves -0.9 / -0.2). The look
  could have seen +3.4. What happened that day, that night and the days before adds nothing to the clock and the geometry.
- **"High probability" (50 in 100 at the top 1%): no.** The best flags reach about 22 in 100, one in five.
- Described: AUC 0.773 full, 0.768 clock and geometry, 0.717 clock alone. Against the clock alone the full forecast gains +0.8 in 100 at the top 5%
  (p 0.021); on memoryless walks the same comparison gains 8, so on the real market the geometry is worth far less than on a walk: a tight four
  hours is also a quiet market. The flagged half-hours are mostly the open: 1,409 of 2,793 at 09:30, 499 at 10:00, 181 in Globex. Hits are not the
  small strips (median height 0.149 of ADR20 against 0.107 for all). Live-style flag (last year's cut-off): 16.0 in 100 on 2,346. By year the top 5%
  made 14.0 / 15.3 / 19.1 / 15.8 / 14.3 / 15.4 / 16.7 in 100. Globex half-hours alone, their own top 5%: 6.7 in 100 against a base of 2.1.
- Reduced models: without the memory readings (earlier single prints, yesterday, the 3-day build) 16.1 in 100 at the top 5%, no worse than the full
  model; without the geometry 14.7; clock and last hour only 14.7. The model leans on the clock (52% of its gain with the half-hour index) and price's
  place in the four-hour range (23%); every other reading 5% or less.
- Control (each day given another day's labels): forecast 14.4, clock 14.7: the pipeline finds nothing when there is nothing.
- **Direction (described)**: at the 2,786 flagged half-hours the half-hour went with the last hour's move 50.6 times in 100 (one micro held for the
  half-hour: +1.21 dollars after costs, nothing). When a single print did come (439), it was on the side of the last hour's move 81 times in 100;
  when none came, the half-hour went against the last hour's move 55 times in 100. At the edge of a range it either leaves on that side or turns
  back; before the fact the two cancel.
- **How often, by eye** (2019 on; thirds for that time of day; a teaching aid, not a rule):

| The 09:30 half-hour made a single print | In 100 | Half-hours |
|---|---|---|
| after a TIGHT last four hours | 23.1 | 528 |
| after a middling last four hours | 18.6 | 528 |
| after a WIDE last four hours | 13.4 | 528 |
| after a last hour QUIETER than usual | 22.3 | 528 |
| after a last hour BUSIER than usual | 14.0 | 528 |
| after a narrow / middling / wide yesterday | 19.1 / 17.0 / 18.9 | 528 each |
| points of control of the last 3 days bunched (a build) / middling / moving | 19.5 / 18.0 / 17.6 | 528 each |
| price outside / inside the last three days' range | 20.3 / 17.7 | 409 / 1,175 |
| a single print already made that trade date: yes / no | 18.0 / 18.6 | 512 / 1,072 |

  Rest of cash hours: 3.4 to 4.8 in 100 whatever the reading (busier last hour 4.8, quieter 3.4). Globex: 1.6 to 2.6 (busier last hour 2.5,
  quieter 1.6; after a wide day 2.6, a narrow one 1.8). The multi-day build does not make a single print more likely the next morning (19.5
  against 17.6 in 100 is inside the noise of 528 mornings each).

Audit after the look: the table rebuilt from the bars equal; 300 readings rebuilt by the second method, 0 mismatches; the forecasts refitted equal;
the top-5% rates recomputed by a second method 15.72 / 16.22 / 14.92 against the saved 15.72 / 16.23.

Status by section 8: PARKED. Not to be re-cut on 2016-09..2025-05: another model, another top share, other reading windows, other thirds. The
reviewer's missing readings (prior value area, the night's highs and lows, last-hour drift, volume against usual) are a possible separate
registered follow-up, not a re-cut. The how-often table goes into the field guide.
