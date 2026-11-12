# Strategy review, answer to brief v3.1, with today's measurements (2026-11-11)

Labels: **[MEASURED]** = computed today on our own data (prereg `docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md`, ledger looks 277-286, outputs in `scratch/fable_review_20261111/`). **[BRIEF]** = a figure taken from the brief. **[KNOWN]** = published or mechanical, cited from memory, to be checked before anything rests on it. **[HYPOTHESIS]** = a guess, always with the result that would kill it. Explore results are leads, never proof (house rule).

---

## 0. Did the first answer cover everything in v3.1? No. What changed.

**Not covered, or covered too thinly, in the first answer:**

1. D1 asked for 5 or 6 mechanisms in depth with a six-point breakdown each; I gave a longer, shallower list.
2. D3 asked for three specific frames (an ES-versus-NQ clock, a session-transition and inventory frame, the account race as a control problem); I answered only the third properly.
3. D4 and D5 asked for build-level detail (what the signal looks like before it fires, how the order is routed, how the shadow fills are scored); I gave outlines.
4. A3 and C3 asked for decisions for today and this week; I gave an ordering, not decisions.
5. The six queries had no "this number changes my mind" line.
6. Nothing in it was measured. It was arithmetic on the brief's figures.

**Four things the first answer got wrong, corrected by today's data:**

| First answer said | Today's measurement | What it changes |
|---|---|---|
| The tell loses about $1.6 a trade at model fills; almost all of the live loss is the fill | On the 46 clean live tell trades the model itself lost **$28.7 a trade**; live lost $38.3; the fill gap is about **$8 to $10**, and three fires on 11-05 are most of it | The tell's problem in this window is the detector, not mainly the fill. Fixing execution is necessary but will not make it profitable |
| End-of-day forced-flow momentum is the best new mechanism | In NQ 2023-2025 the last 25 minutes went **against** the day's move on average (-4.6 points, -6.9 on large-move days). Continuation NOT SHOWN | Removed from first place. The opposite (late reversal) becomes a weak lead to log forward |
| A no-edge stream passes the evaluation about 40 percent of the time | With our real day shapes a no-edge stream passes **25 percent** (the floor ratchets up after good days) | The bar is higher than I said: about +$4 a trade net is needed for a 3-in-4 pass |
| Entering late costs us points, so cutting the delay is the first job | On 7,118 past vacuum onsets and 1,750 past tell entries, read second by second, entering 9 to 12 seconds late cost **nothing on average** (-0.13 and -0.06 points, slightly in our favour). It adds scatter and a rare bad case | The delay is real but it is not where the money goes. The first job becomes a guard against the rare bad case, not a faster order |

**What I analysed, plainly:** all 5,076 real setup rows from 2026-06-15 to 2026-10-11; all 74 live Sim1 market entries (49 tell, 25 vacuum) with their broker messages; 513 sessions of 1-minute NQ bars (2023-04 to 2025-05-16); and the second-by-second price record built from the raw tick files (512 sessions, same window) around 7,118 vacuum onsets and 1,750 tell entries. **What I did not do:** I did not re-read the raw tick files themselves or open the order-book depth files today. The remaining tick-level questions (what the tape looks like before a vacuum, ES against NQ) each need their own written test and several hours of streaming; they are specified in section D4 and in the work plan, not run. No sealed window was touched.

---

## 1. Today's findings in one page

**A. Our own plumbing adds 7.5 seconds to every market entry. [MEASURED]**
Tell, 49 live entries: bar close to detection 3.4 s (median), detection to order sent **7.5 s** (90th percentile 12.9, max 16.8), sent to filled 1.1 s. Total median 11.8 s, worst 33 s. Vacuum, 25 entries: 1.8 + 6.8 + 1.1 = 8.7 s. The 7.5 s is not the broker. It is the order service waking every 5 s to write the row, then waiting for the 15-second detection pass, which is the only place the entry sweep runs. An RTH 500-contract bar lasted a median 17 s at these fires, so we enter about half a bar to a full bar late.

**B. The delay mostly adds scatter, plus a bad tail on fast days. [MEASURED]**
Tell fill versus model price: mean 3.3 points against us, but median 0.25, and 25 fills were worse, 23 better. Three fires on 11-05 (85.75, 43 and 19.25 points) are 148 of the 163 total points. The slowest third of entries had an average miss of 17.7 points either way, the faster two thirds 7.5 and 5.3. Vacuum: mean miss -0.06 points (nothing), average size 5.3.

**C. The tell lost at its own model prices in the live window. [MEASURED]**
46 clean trades (excluding one flipped by the override, one hand-managed, one unfilled): model -$1,321, live -$1,762. Only 4 of 49 reached the far edge. The random-entry placebo for the same window was -$8.8 a trade with a 5th-95th range of -$39 to +$28 [BRIEF], so -$28.7 is inside what random entries with the same shape did. Honest reading: nine days cannot tell a broken detector from a hostile fortnight.

**D. The setup library does not pick direction inside the day. NOT SHOWN. [MEASURED]**
3,999 real RTH rows, 67 days. The 30-minute market move after a fire, signed by the setup's side, averaged -0.46 points. Shuffling the sides within each day gives -0.68. The difference, +0.22 points, is nothing (p 0.42). An effect bigger than about 2.3 points would have been seen.

**E. The library's result depends on the kind of day. Lead. [MEASURED, descriptive]**
Day P&L of all real RTH rows by how directional the day was (net change divided by range): rotational third **-$453** a day, middle -$240, directional third **+$114**. By the PREVIOUS day's range against its own 20-day norm (knowable in advance): quiet yesterday **-$368**, middle -$266, wide yesterday **+$51**. Rank correlation +0.14 on 64 days, which is not established. Note the surprise: a library of mostly fades loses most on rotational days.

**F. Where "go with it" and "fade it" live by time of day. [MEASURED, descriptive]**
Variance ratio: above 1 means a move tends to continue at that horizon, below 1 that it tends to come back.

| Window (ET) | 5 min | 15 min | 30 min | 60 min | Reading |
|---|---|---|---|---|---|
| 18:00-02:00 | 0.96 [0.92, 0.99] | 0.93 | 0.89 | 0.89 | mild reversal |
| 02:00-08:00 | 0.95 [0.92, 0.99] | 0.96 [0.91, 1.00] | 0.92 | 0.96 | mild reversal |
| 08:00-09:30 | 0.94 | 1.02 | 1.12 [1.01, 1.23] | 1.24 [1.05, 1.43] | continuation at 30-60 min |
| 09:30-11:00 | 1.05 [1.01, 1.08] | **1.26 [1.07, 1.46]** | 1.17 [1.00, 1.38] | 1.13 | continuation |
| 11:00-14:00 | 0.99 | 1.06 | 1.06 | 0.88 | nothing |
| 14:00-16:00 | 1.00 | 0.94 | 0.90 | 0.94 | slight reversal (not clear of 1) |

This matches your own rule that momentum signals reverse overnight, and it says the only window where a go-with rule has the wind behind it is roughly 08:00 to 11:00.

**G. End of day: continuation NOT SHOWN; the lean is the other way. [MEASURED]**
504 days. Direction of the move from yesterday's close to 15:30, times the move from 15:30 to 15:55: -4.62 points [-7.94, -1.40]. Large-move days (231): -6.91 [-12.66, -1.41]. Negative in 2023, 2024 and 2025, for up days and down days. But this direction was not the one I registered, and it is carried by a few days: the best 5 are 85 percent of the reversed net total, and without them it is +$1.64 a trade.

**H. Displacement from the open, held with a VWAP exit: NOT SHOWN. [MEASURED]**
441 trades. Net +1.30 points a trade [-5.94, +8.58]. Wins 29 percent of the time, average win 108 points, average loss 42. Random-direction placebo +1.48. Worst run of losses 1,189 points, which is $2,378 on one MNQ, more than the whole account floor. The idea is not dead (holding to 15:55 with no exit rule grossed +9.6 points, and finding F says the early session does continue), but this version cannot be run in the race.

**I. News mornings (CPI, payrolls). [MEASURED, descriptive]**
08:25-08:35 range 123 points against 25 on other days (5 times). 08:35-09:30: 85 against 48. First half hour of RTH: 118 against 91. The first 5-minute reaction was on average partly given back by 09:30 (-18.3 points, standard error 7.9, 51 days).

**J. What the race needs. [MEASURED]**
Real ACTIVE-origin rows, 2026-06-15 to 10-11: 850 rows, -$4.48 a row, standard deviation $91, 13.5 rows a day, worst day -$739. Run as they are through the confirmed account rules: pass 3 percent, typically over in 19 days. With the average shifted (day shapes kept):

| Net average per trade | 0 | +$2 | +$4 | +$6 | +$8 | +$12 |
|---|---|---|---|---|---|---|
| Pass probability | 25% | 50% | 74% | 90% | 97% | 99.9% |

So the target for any candidate is concrete: **about +$4 to +$6 a trade net, at a $90 swing per trade**, measured at real fills.

**K. Entering late costs nothing on average; it costs in a rare bad case. [MEASURED, tick-derived]**
Second-by-second prices after every past signal (2023-04 to 2025-05), signed so that positive means we pay more than the model:

| Seconds after the bar closes | 3 | 9 | 12 | 20 | 33 |
|---|---|---|---|---|---|
| Vacuum, 7,118 onsets: average | -0.12 | -0.13 [-0.24, -0.01] | -0.14 | -0.13 | -0.03 |
| Vacuum: average size either way | 2.0 | 3.1 | 3.6 | 4.5 | 5.6 |
| Tell, 1,750 entries: average | -0.05 | -0.05 | -0.06 [-0.32, +0.20] | -0.22 | -0.07 |
| Tell: average size either way | 2.2 | 3.6 | 4.2 | 5.2 | 6.7 |
| Tell: share slipping more than half the planned stop distance | 1.4% | 3.3% | 3.9% | 5.8% | 8.2% |

Sending the order the moment the signal is seen (about 3 s instead of 9 to 12) would have changed the average fill by -0.01 points [-0.10, +0.08] on the vacuum and -0.01 [-0.31, +0.27] on the tell. That is zero. If anything price comes back a quarter point after the bar closes. What the delay does is widen the spread of fills (4.2 points either way against 2.2 on the tell, a fifth of the planned stop distance) and raise from 1.4 to 3.9 percent the share of entries where the fill is so far from the model that it is a different trade. Those are the 11-05 fills: the stop stayed at the planned price while the entry slipped 43 and 86 points, so a planned 15 and 30 point risk became 58 and 116. On wide-range days the worst 1 percent of slips is 26 points; on quiet days 13. Not measured: what that 4 percent does to P&L (needs the replay re-run with delayed entries, work plan step 3).

**L. Confining the vacuum or the tell to the morning does not rescue them. NOT SHOWN. [MEASURED]**
Table F says moves continue between 08:00 and 11:00, so I tested the obvious follow-up before recommending it (written down first, ledger look 284). Vacuum, 7,118 past RTH onsets at model prices: 09:35-11:00 averaged -1.88 points a trade, the rest of the day -2.35; the gap of +0.47 is inside its noise [-0.66, +1.62], and both halves lose after cost. Tell, 1,750 past entries: morning -$0.40 a trade, later +$3.95; the gap goes the wrong way and is also noise. What this means: the morning continuation is a property of 15 to 60 minute moves. Our two go-with signals are single 500-contract bars, a much shorter event. A time filter on them is not the fix; a trigger built for the longer horizon is a separate, untested idea (blueprint A).

---

## D1. The mechanisms worth your time, ranked after today's data

Each has six points: (a) who is forced to trade and why, (b) what you can see, (c) the rule in plain words, (d) the test and the number that kills it, (e) how it fails, (f) where it runs.

### 1. The opening drive: early-session continuation (08:00 to 11:00)

- (a) [KNOWN] Overnight orders, fund flows benchmarked to the open, and dealers adjusting hedges after the gap all execute in the first 60 to 90 minutes. Large orders are split over time, so the first leg predicts the next. [MEASURED] 15-minute variance ratio 1.26 in 09:30-11:00.
- (b) Price leaves the open by more than it usually has by that minute, on pace that is high for that minute of the day.
- (c) Between 09:35 (after your dead zone) and 10:30, when a 1-minute close is beyond the open by more than the 20-session average distance for that minute, enter with it. Leave at 11:00, or at a stop set at a rolling quantile of the adverse move that winners of the last 60 sessions tolerated. One trade a day.
- (d) Explore bars, same placebo as today (random direction, same times). **Kills it:** net mean under +4 points a trade or interval including zero, or placebo not near zero, or worst losing run above half the account floor ($1,000). **Promotes it to forward shadow:** net at or above +6 points with the 90 percent interval clear of zero, and positive in both halves.
- (e) It becomes today's finding H: a few huge days pay for everything, and the losing runs break the floor. Also fails if the edge is all in the first 5 minutes, which you do not trade.
- (f) Backend detector from the 1-minute feed (no tick speed needed), orders through the DTC path, displayed in Sierra as a band study (display only).

### 2. Day-state switch for the existing library

- (a) [HYPOTHESIS] After a wide day, participants are positioned and levels are defended or broken cleanly; after a quiet day, price drifts through levels with no one forced to act, and tight-stop fades get chopped. [MEASURED] the loss is concentrated on rotational days and after quiet days (finding E).
- (b) Yesterday's range against its trailing 20-session median, known before the open.
- (c) No new entry rule. On "quiet yesterday" days the library trades at reduced activity (shadow only); on the others as normal.
- (d) Forward only, terciles frozen today, read once at 40 sessions. **Kills it:** the quiet-minus-wide difference in day P&L has an interval that includes zero. **Keeps it:** quiet days at least $200 a day worse with the interval clear of zero. Falsifier for the story: if the fixed-family panel shows the same roster on both kinds of day and the gap vanishes, it was a roster effect.
- (e) Classic trap of cutting exposure after bad signs, then missing the recovery; and 64 days is thin.
- (f) Backend flag from daily bars; no Sierra work.

### 3. Scheduled news windows (08:30 releases, 14:00 FOMC)

- (a) [KNOWN] Liquidity providers pull quotes before a release and re-enter after; the first print is thin-book overshoot. [MEASURED] 5 times the normal range at 08:25-08:35; average partial give-back by 09:30.
- (b) The calendar, plus the 1-minute range against its own rolling norm.
- (c) Two uses. First, a guardrail: no entries from 5 minutes before the release until the 1-minute range is back inside its rolling norm for that minute. Second, a candidate: fade the first 5-minute reaction, exit by 09:25.
- (d) Candidate on explore: 51 days is too few for a decision; with a standard error of 7.9 points only an effect above about 17 points is detectable. **Kills the candidate:** forward mean under +10 points after 24 further releases (about a year). So treat it as a guardrail now and a slow study.
- (e) The give-back is an average over days that include trend-from-the-print days, which are the account-breakers.
- (f) Calendar table already exists (`event_calendar`); backend only.

### 4. Late-day reversal on large-move days (15:30 to 15:55)

- (a) [HYPOTHESIS] Intraday traders who rode the move must flatten before the close; your own hard flat is an example. [KNOWN, from memory] the published effect is the opposite (last-half-hour momentum in index funds, 1993-2013 samples). [MEASURED] in NQ 2023-2025 the sign is reversed. I do not know why; a changed mix of hedging flows is one guess.
- (b) At 15:30: the day's move from the prior close, ranked against the last 60 sessions.
- (c) If the move is above its 60-session median size, take the other side at 15:30, flatten 15:55.
- (d) Forward shadow log, no orders, one counted read at 60 sessions. **Kills it:** forward mean under +3 points net, or the interval includes zero. Note the explore number without its 5 best days is +$1.64 a trade, so expect little.
- (e) It is a few big reversal days; on a true trend day into the close it loses a full move.
- (f) Backend, one row a day.

### 5. Overnight is a fade regime; the vacuum's go-with rule is the wrong family there

- (a) [KNOWN] Thin books overnight mean a modest order moves price further than its information warrants, and it drifts back. [MEASURED] variance ratios 0.89 to 0.96 across 18:00-08:00.
- (b) A thrust that is large against the overnight session's own rolling distribution.
- (c) Overnight, a vacuum-type thrust is a candidate to fade toward the session's volume-weighted average price, not to join. This is your reversal rule (hr-039) stated as a mechanism.
- (d) Already answered by yesterday's four Globex tests (register rows 36 to 39): across thrust lengths 1 to 20 and bar sizes 100, 125 and 500 contracts, the move after an overnight thrust was between -0.75 and +0.78 points before costs. Joining it and fading it are mirror images, so both are about zero before a 2-point cost. The one fade tested directly (toward the overnight volume-weighted average price, row 38) had 91 events, averaged -5.8 points and reached its target once. **So no new test of this event.** What it decides: overnight thrusts are not an entry in either direction at market-order cost. What is still open overnight is the session hand-off (frame 2 in D3), which is a different event.
- (e) Reversal of 5 percent of variance may be all bid-ask bounce and cost.
- (f) Nothing to build. The overnight vacuum rows keep logging as shadow, and the Sim1 run keeps to its pre-set read at 30 taken trades.

### 6. The sweep is not finished when we say it is

- (a) [MEASURED, descriptive] After our sweep-reversal fires, price went a further 7.3 points the wrong way over 30 minutes (192 rows); after break-type fires, 8.2 points the wrong way (119 rows). [HYPOTHESIS] Stops above a level are cleared in several waves, and we enter on the first.
- (b) The sweep fire itself, used as a marker rather than an entry.
- (c) Two shadow arms on the same fires: enter as now, or enter only after a second push fails (a 1-minute close back inside the level after a further extension).
- (d) Real rows only, both arms from the same fires, entry-price-only control arm included (hr-042). **Kills it:** the delayed arm's net is not better by at least $5 a trade, or it trades less than half as often with no gain.
- (e) Waiting loses the best fills on the clean reversals.
- (f) Existing detectors; shadow rows.

**Dropped from the top group:** end-of-day momentum (finding G), day-long displacement with a VWAP exit (finding H). **Still untested, lower priority:** NQ-only versus ES-confirmed thrusts, turn-of-month, round numbers.

---

## D2. The six queries: four now run, with the number that would change my mind

| # | Question | Status | Result, or the number that changes my mind |
|---|---|---|---|
| Q1 | Does the library pick direction, or just ride the market's drift? | **RUN** (T4) | Selection +0.22 pt, p 0.42. I would change my mind at +2.5 pt or more with p under 0.025 |
| Q2 | Does long-minus-short P&L just follow the market week by week? | **RUN** (descriptive) | Correlation +0.50, same sign in 10 of 14 weeks. Partly beta. 13 of 14 would make it clearly beta; 7 of 14 would clear it |
| Q3 | Do things line up on the event clock (releases, Europe open) better than on the wall clock? | **PART RUN** | Releases: yes, 5 times the range. Europe open not run. Changes my mind if overnight variance ratio in the hour after the Europe open is above 1.1 with the interval clear of 1 |
| Q4 | Is the tell's loss a few days, and is it worse than random entries on the same days, at the same fill model? | **PART RUN** | 11-05 is the bulk of the fill gap. The placebo was not re-run with measured latency. Changes my mind if tell minus placebo, paired by day and at the same fills, is below -$15 a trade with the interval clear of zero (detector is harmful) or above zero (detector fine, window hostile) |
| Q5 | Same families before and after each boundary, plus a fake boundary | **NOT RUN** | Needs the per-week roster. Changes my mind if a fake boundary produces a jump as large as the real ones |
| Q6 | Are setups' best and worst excursions different from random-time entries? | **NOT RUN** | Changes my mind if the favourable-excursion distribution beats random-time entries by 0.1 of a standard deviation or more in the same volatility bucket |

How to run Q4 to Q6 is in the work plan (steps 6 to 8).

---

## D3. Three other ways to frame the problem

### Frame 1. An ES-versus-NQ clock

- **The idea in plain terms.** ES is the broad market; NQ is ES plus a technology-specific part. A move in NQ that ES shares is the whole market repricing. A move in NQ alone is local and [HYPOTHESIS] more likely to come back. So ES is used as a label on NQ's moves, not as a faster signal: at our 9 to 12 second delay any tick-level lead of one over the other is gone.
- **Data we hold.** ES 1-minute bars for the whole explore window; ES ticks only from 2025-06-29, mostly sealed. So the test is at 1 minute.
- **Exact test.** For each explore vacuum onset (already computed by `unified_exit_lock.vacuum_onsets()`), compute the ES move over the same minutes divided by ES's rolling 1-minute standard deviation, and the same for NQ. Label the onset "shared" if ES's standardised move is at least half of NQ's, else "NQ only". Compare the 30-bar forward move of the two groups, and against the direction-flipped placebo.
- **Number that decides.** A gap of 0.05 standard deviations or more between the groups with the interval clear of zero keeps the frame. Yesterday's vacuum tests had a detectable effect of about 0.03 to 0.05, so this test has the power to see it.
- **If it works.** The vacuum trades only shared thrusts in RTH; NQ-only thrusts become fade candidates.

### Frame 2. Session transitions and who is carrying inventory

- **The idea.** The day is a relay: Asia hands to Europe at about 02:00-03:00 ET, Europe to the US pre-open at 08:00, pre-open to cash at 09:30, cash to the close. At each hand-off the previous session's traders are carrying a position the next session did not choose. [MEASURED] the variance ratios change character exactly at those hand-offs (table F).
- **State to record at each hand-off (all rolling, nothing typed):** where price is in the outgoing session's range (0 to 1); the outgoing session's net move ranked against its own 60-session history; the outgoing session's volume ranked the same way.
- **Exact test.** On explore bars, for each hand-off, does the outgoing session's standardised net move predict the next session's first 60 minutes? Four hand-offs, one counted test each, Holm at 0.10, day-block resampling.
- **Number that decides.** A rank correlation of 0.10 or more in size at any hand-off (513 days detects about 0.09).
- **Why it fits you.** It is your Market Profile reading (who is long, who is trapped) written as numbers, and it uses 1-minute bars we already hold.
- **Caution.** The US-Europe daylight-saving mismatch moves the Europe hand-off by an hour for a few weeks each spring and autumn; key the hand-off to the event, not the ET clock.

### Frame 3. The account race as the thing being optimised

- **The idea.** You are not maximising dollars per trade. You are trying to reach +$3,000 before touching a floor that follows your best end-of-day balance. [MEASURED] table J is the scoring function.
- **Three consequences.**
  1. *Edge per unit of swing is the only currency.* +$4 a trade at a $91 swing gives 74 percent. A strategy with +$10 a trade at a $200 swing is worse than one with +$5 at $60.
  2. *The floor ratchets, so giving back a good day is expensive.* A no-edge stream passes 25 percent, not the 40 percent of a fixed floor. After a day that lifts the best end-of-day balance, the next day's risk should be set from the new cushion (balance minus floor), not from the starting $2,000.
  3. *Trade frequency does not change the pass probability, only the waiting time.* The late-reversal lead at one trade on about 110 days a year would take a median 240 signal days to finish even if its explore numbers were real.
- **The policy to test (on the de-meaned stream, so we measure the rule and not luck):** every open position's stop distance, in dollars, may not exceed a fixed fraction of the current cushion; the fraction is chosen by simulation over the real day shapes, not typed. Compare pass probability with and without the rule on (i) the stream as is, (ii) the de-meaned stream. If the rule raises both, it is real variance control. If it raises only (i), it is just trading less of a losing stream.
- **Number that decides.** At least 5 points of pass probability on the de-meaned stream.

---

## D4. Latency, slippage and the Globex clock

### D4.1 The physics of why

Three different things are being called "late". They have different sizes and different cures.

| Kind of late | Size | Where it comes from | Measured cost |
|---|---|---|---|
| Late by definition | about 2.6 minutes in RTH | The vacuum asks "has an unusual 10-bar move happened?". It can only say yes after the move. An RTH 500-contract bar lasted a median 15.8 s at the onsets, so ten bars is about 2.6 minutes | All of it. Price had moved 13.3 points (longs) and 10.9 (shorts) in the ten bars before the signal (yesterday's location test, register row 50). After the signal: about zero. Today, 7,118 onsets: -2.17 points a trade after a 2-point cost, so -0.17 before cost |
| Late by plumbing | 9 to 12 seconds | Our order service's 5 s poll plus the 15 s detection pass | Nothing on average (finding K): -0.13 points at 9 s, and sending at 3 s instead changes the fill by -0.01 [-0.10, +0.08] |
| Late by clock, overnight | 29 to 94 minutes | 500 contracts take 173 to 565 s overnight, by hour (register row 36), so "ten bars" is a different event | See D4.5 |

**Why a market order at the bar close is not being picked off.** "Adverse selection" would look like this: price keeps running our way after the close, so each extra second costs more. The second-by-second record shows the opposite, slightly: after the onset bar closes, price drifts back about a tenth of a point and stays there to 25 s. Three reasons this is what one should expect:

1. A volume bar closes on a count of contracts, not on a price event. The close is an arbitrary cut through the flow, so nothing special happens at it.
2. After the trigger the thrust is as likely to pause as to extend (the "about zero" above). There is no one-way move to chase.
3. The cost that is paid is the fixed one: the spread and the commission, 2 points in the model. That fixed cost is the whole of the vacuum's loss.

**What the delay does do.** It widens the miss, in proportion to how fast the tape is (fast third of onsets: average miss 4.3 points at 9 s; slow third 2.1). And because the stop stays at the planned price, the miss lands on the risk. That is the 11-05 fire: planned risk 30 points, fill 86 points further from the stop, real risk 116.

**So:** the brief is right that the entry is late by construction and wrong about the cure. A faster order cannot fix a signal that summarises 2.6 minutes. Only an earlier signal could (D4.2), or a different horizon (blueprint A).

### D4.2 Pre-vacuum genesis signatures. NOT RUN. The test, exactly.

**What is already closed, so we do not repeat it.** Every one of these looked at the vacuum at or after its onset: pace of the thrust (candidate Q4-7), location against the prior value area (row 50), the bar-6 check (Q4-8), a learned stop and exit (row 49), and per-second and depth signatures around sweeps (2026-10-21). All NOT SHOWN.

**A correction to the brief on the duration lead.** It was a lead about exits at very fast climaxes, not entries. Its one sealed look returned +7.9 points with an interval that includes zero (p 0.077): NOT CONFIRMED, and a second sealed look is blocked by the database. It cannot be built on as an established effect. It can enter below as one precursor feature, on explore data only.

**What is new in "genesis".** It asks about bars -10 to -1, before the onset. Two traps:

- *Predicting that a big bar is coming is easy and useless.* Volatility clusters. The question is direction, after cost.
- *False positives.* At bar -5 you do not know an onset will follow. The test population must be every bar where the precursor is present, including the many that lead nowhere. Looking backwards from known onsets is lookahead.

**The test.**

1. **Data.** The per-second price and volume records, 512 explore sessions, RTH first. Depth cannot be used here: no depth file exists inside the explore window.
2. **Precursors** (each expressed as a percentile of its own rolling history; nothing typed):
   - pace: contracts per second over the last 3 bars against the same 5-minute slot over the last 20 sessions;
   - duration collapse: median duration of the last 3 bars divided by the median of the 20 before;
   - one-sidedness: the last 3 bars close the same way with widening range (and the buyer-versus-seller share of volume if the per-second extract carries it; check the extract before assuming);
   - travel per contract: points moved per 500 contracts against its rolling norm (a thin-book proxy without depth).
3. **Step one, outcome-blind, can run at once.** For each precursor in its rolling top tenth: how often does an onset follow within 10 bars, against the base rate? If the lift is under 2 times, stop: there is nothing to act on.
4. **Step two, counted** (one test per precursor, at most four, Holm at 0.10, ledger entry first). At every bar where the precursor is in its top tenth and the last 3 bars agree in direction: enter that way, at the per-second price after a delay drawn from our measured live delays; hold 30 bars as the vacuum does; cost 2 points. Same bars with the direction flipped are the placebo.
5. **Numbers that decide.** Keep as a lead: net at or above +2 points a trade, interval clear of zero, positive in both halves of the window, placebo near minus the cost. Park: net under +0.5, or the sign differs between halves. With thousands of events and a 28-point swing per trade an effect of about 1 point is detectable, so a null here would be informative.
6. **Status.** An explore lead. A formal candidate takes a Q1 2027 slot (C1).

**[HYPOTHESIS] What I expect:** step one shows lift, step two comes out near minus the cost. Reason: nothing measured so far shows direction persisting at this horizon; the only persistence in our data is at 15 to 60 minutes in the morning.

### D4.3 Re-engineering the tell's execution

Two measured facts frame this. First, the delay has no average cost (finding K), so no order type will improve the average fill. They differ only in the tail and in which trades they select. Second, on the 1,760 past tells the tell reached the range edge before its stop 20.66 percent of the time and a direction-blind placebo 20.57 percent (candidate Q4-6, yesterday). So execution is where the tell can lose more, not where it can start to win.

| Option | What it changes | What we know | Main risk | Exists today? |
|---|---|---|---|---|
| 1. Market order plus a drift guard | Skips the entry when price has run so far from the model price that the stop distance is badly inflated | 3.9 percent of past entries slipped more than half their planned risk at 12 s; the two worst 11-05 fills (86 points on a 30-point risk, 43 on 15.5) would have been skipped at any reasonable level | Skips some winners that ran immediately | Market order yes; guard no |
| 2. Limit at the model price plus an allowance, cancelled if not filled within a few seconds | Same protection, enforced by the exchange instead of by our timing | Past 90th-percentile miss at 12 s was 5.75 points; 99th was 19.5 | Same as 1, plus an unfilled order to manage | Limit orders yes; the cancel timer needs building and a harness scenario |
| 3. Resting limit at a pullback to the last volume node | Enters closer to the stop, so less risk per trade | Not measured | **Selection:** the tells that break out at once never come back, and those are the 18 to 22 percent that pay. A resting limit can collect every loser and miss the winners | Limit orders yes; node anchor logic no |
| 4. Trigger inside the bar (stop or stop-limit at a level) | Fires before the bar completes | Not measured. Stop-limit entry is **not built** in our order path | It changes the signal, not just the fill: the tell is read on a completed bar. Acting on an incomplete one is a new rule, to be tested as its own arm | No |
| 5. Order-book thinning as the trigger | Uses depth instead of traded volume | Cannot be tested on the past: the 1,760 past tells are 2023-2025 and the depth files start 2026-06-15. Zero overlap | Untestable until the tell is replayed over the 86 depth sessions | No |

**Recommendation.** Option 1, then 2 if the guard proves itself. Options 3 and 4 as shadow arms only. Option 5 waits for the replay in D4.4.

**The test that decides 1 to 3 (work plan step 3).** Re-run the tell replay on the 1,750 past entries with the entry moved to the per-second price after a delay drawn from our live delays, the stop left at its planned price (as live does), and four arms on the same signals: (i) take everything; (ii) drift guard at several rolling-quantile levels; (iii) limit with allowance; (iv) pullback to node, valid for a fixed number of bars. Report dollars **per signal**, not per fill, so a skipped winner counts against the arm. Numbers that decide:

- Guard: kept if it lowers the worst 1 percent of trade losses by a quarter or more and does not lower the mean by more than $1 a signal. The quantile level is the one with the best such trade-off, then frozen.
- Pullback limit: kept as a shadow arm only if the fill rate among eventual range-breakers is at least four fifths of the fill rate among the rest, and dollars per signal improve by $5 or more with the interval clear of zero. Otherwise it is adverse selection and is parked.

### D4.4 Using the depth sessions

**What we hold.** 99 sessions from 2026-06-15; 86 fall before 2026-10-12 and are usable now; the rest accumulate nightly but sit in the window sealed for new edge tests. We hold no depth files from inside the explore window (2023 to May 2025), so depth cannot be studied on the past the way price can.

**What 86 days can and cannot do.** They overlap exactly with the real setup rows (2026-06-15 to 2026-10-11, about 4,000 RTH rows). Splitting those rows into thirds by a depth reading, the smallest outcome gap detectable is roughly $13 a row. The account race needs about $4 to $6. So depth on this sample can confirm a large effect and cannot find a small one. Searching many depth features over 86 days would find something by construction.

**Three uses, in order:**

1. **A cost model (outcome-blind, can run at once).** At the second of each real fire: the spread, and the size resting on the first three levels on the side we would hit, each against its rolling norm for that time of day. Output: expected fill miss by book state. It feeds the drift guard's allowance and tells us in which states a market order is expensive. No P&L is read.
2. **One conditioning test (counted, one test).** Do rows fired into a thin book (bottom third of resting size on our side) do worse than rows fired into a thick one? Day-blocked. Decide: a gap of $13 a row or more with the interval clear of zero makes book state a filter candidate for Q1 2027; anything less is "not detectable on this sample", which is not the same as absent.
3. **Your original vacuum (candidate Q4-5).** Its defining input is the ratio of range to resting depth. It has only been run with a stand-in for depth and was NOT SHOWN in that form; the real-depth arm is still untested and already registered, so it costs no new slot. This is the right home for depth as a signal. It needs the number of book levels you intended.

**Not worth repeating:** depth signatures around sweeps (looked at on 2026-10-21, nothing shown).

**The tell and depth.** To study option 5 of D4.3 the tell detector has to be replayed over the 86 sessions first (roughly 300 tells). That is a build, and at that count only a very large effect would show.

### D4.5 The Globex clock

**The premise is right.** Overnight, a 500-contract bar takes 3 to 9 minutes against 12 to 31 seconds in RTH. The same rule is measuring a different thing.

**The clock fix has already been tried, yesterday, and it was not the problem.** Bars sized to overnight turnover (100 and 125 contracts): NOT SHOWN, before-cost result between -0.75 and +0.38 points (row 39). Thrust lengths 1 to 20: NOT SHOWN at every length, best before-cost +0.78 (row 37). A 3-bar version: NOT SHOWN (row 36). By window (Asia fade, London and pre-market breakout): NOT SHOWN (row 40). Bars of 1,000 and 2,000 contracts: NOT SHOWN (row 41). The first three were tight nulls; the last two had less power. So normalising the clock is necessary for the rule to mean the same thing, and it does not produce an edge.

**Should Globex trade only fades and RTH only expansion?** The direction of that idea agrees with the data: variance ratios are below 1 all night (finding F). The size does not. Joining a thrust and fading it are mirror images, so if joining earns between -0.75 and +0.78 before cost, fading earns between -0.78 and +0.75, and both pay 2 points. The one fade run directly (toward the overnight average price, row 38) had 91 events, averaged -5.8 points and reached its target once. And RTH expansion is not shown either (-2.17). So the honest rule is narrower than the brief's:

- Overnight thrusts are not an entry in either direction at market-order cost. Rows keep logging as shadow. The Sim1 vacuum run keeps to its pre-set read at 30 taken trades; I am not asking you to stop it on an estimate.
- The brief's -37.4 overnight against +5.4 RTH rests on 3 and 2 sessions. It is not evidence of a structural reversal.
- What is still open overnight is not the thrust but the hand-off between sessions (frame 2 in D3) and the news windows (mechanism 3). Row 40 does not answer these: it tested thrust events inside the Asia, London and pre-market windows, whereas frame 2 asks whether one session's whole net move says anything about the next session's first hour. Those are events on the calendar, so the bar clock does not distort them.
- If the research clock is to be normalised anyway (it should be, so RTH and Globex numbers can be compared): size the bar as a fixed fraction of that session segment's rolling 20-session volume, recomputed nightly, and report every result in units of the day's range as we already do. The 100 and 125-contract bars are already extracted; reuse them.

---

## D5. Three blueprints

Common to all three, because of your hard rule: the backend computes the signal and sends every order through the DTC path (kill switch, broker-truth sweep, one working stop). A Sierra study shows and alerts only. Which Sierra mechanism can draw levels computed outside it (a custom study reading a file, a spreadsheet study, or re-computing the same arithmetic natively) has to be read in Sierra's documentation before building; I am not asserting which one works.

### Blueprint A. Opening-drive continuation (new mechanism; D1 number 1)

**Why this one.** It is the only place in our data where moves persist (15-minute variance ratio 1.26 between 09:30 and 11:00). Honest prior: the day-long version with a VWAP exit was NOT SHOWN today (+1.3 points, interval -5.9 to +8.6), and putting the vacuum or the tell in this window did not help (finding L). This blueprint differs in horizon (one entry, held up to about an hour, flat by 11:00). It is untested.

1. **Architecture.** Backend detector on the 1-minute feed, with the freshness check on the last bar (a stale price must block, not fire). Its own setup name, wired in all five places a new type needs (resolver, expiry, timeouts and the rest; convention cv-076). On the chart: a band around the 09:30 open that widens through the morning, and a mark on the trigger bar. Display only.
2. **Inputs and normalisation.**
   - The 09:30 open.
   - For each minute of the morning: the average distance of price from the open at that same minute over the last 20 sessions. That is the band. It recomputes itself daily.
   - Pace: volume of the last 5 minutes ranked against the same 5 minutes over the last 20 sessions.
   - Excluded days: release days until the 1-minute range is back inside its norm; roll weeks; early closes.
3. **Trigger and routing.**
   - Trigger: the first 1-minute close outside the band between 09:35 and 10:30, pace in its upper half. One trade a day.
   - Entry: market order through DTC with the drift guard of blueprint B. If the guard skips, the row is still written as shadow.
   - Stop: a broker stop placed with the entry. First version: at the 09:30 open itself. It needs no tuning: if price is back at the open, the drive has failed. A tighter stop, at a rolling quantile of the adverse move that the last 60 sessions' winning drives survived, is a later arm registered on its own, so the first test is not a search over stop sizes.
   - Exit: flatten at 11:00 by the clock, or the stop. No VWAP exit (today's test showed it cut the winners). No target at first; a target is a later, separate test.
   - Time in force: the signal is good for the one bar after it. No re-entry that day after a stop.
4. **Shadow-first validation.**
   - Step 1 (explore, work plan step 4): the rule above against the same entries with random direction. Promote to forward shadow only at net +6 points a trade or more, interval clear of zero, positive in both halves, worst losing run under $1,000. Kill below +4 or if the placebo is not near zero.
   - Step 2 (forward shadow, no orders): every trigger written as a shadow row and scored at the per-second price after a delay drawn from our measured live delays, stop anchored at the planned price. Read once at 40 trades.
   - Step 3: Sim1 orders only after step 2, and only with your go. A formal verdict needs a Q1 2027 slot.

### Blueprint B. The tell with a guarded entry (execution fix; D4.3)

**Why.** It does not create an edge. It removes the case that did the most damage in the live window: an entry far from the model price with the stop left behind.

1. **Architecture.** No new detector. The guard sits in the shared order service that the tell, the vacuum and the turn signal already use, at the moment the entry is about to be submitted. Alongside it, an execution ledger: for every market entry the times of fire, detection, submit and fill, the model price, the fill price, and the miss as a fraction of planned risk. On the chart: the tell's nodes and planned stop as now, plus a mark when an entry was skipped. On the Monitor and Learning page: the ledger as a section.
2. **Inputs and normalisation.**
   - Reference price: the last traded price at the moment of submit, with a freshness check. If the price is stale or unreadable, no order (fail closed).
   - Risk inflation: (distance from that price to the planned stop) divided by (planned risk).
   - The cut: a rolling quantile of risk inflation over that product's recent market entries. Until 200 live entries exist, the history is seeded from the 1,750 past entries at our measured delay. The quantile level comes from the replay in D4.3 and is then frozen.
3. **Trigger and routing.**
   - Inside the cut: market order exactly as today, stop as today.
   - Beyond the cut: no order. The slot is freed, no stop is placed, and the row is closed with its own short reason code and still scored as a shadow trade.
   - The existing rule for a fill beyond the planned stop is unchanged.
   - The guard never touches exits, stops or flattening.
   - Later, optional: replace the market order by a limit at the model price plus the allowance, cancelled after a few seconds (option 2 of D4.3).
4. **Shadow-first validation.**
   - Before any live code path: scenarios in the order-path test harness. Inside the cut, order placed as today. Beyond the cut, no order, slot freed, no working stop left. Stale price, no order. An exit while the guard is active is not blocked. Each scenario ends with the one-working-stop check.
   - Then log-only for 30 market entries: the guard writes "would have skipped" and the order still goes. Compare the skipped set with what those trades did.
   - Enforce on your go. Building this needs a server restart, which disarms the switch: nothing happens without you.

### Blueprint C. Sweep, second push (the one family worth advancing; D1 number 6, A2)

**Why.** Of the four positive families the brief names, the stop sweep is the only one today's breakdown could not explain by the day's direction or by a few days (A2). Against it: the 2026-10-21 research found its sign flips between eras, and across all sweep-type rows price went a further 7.3 points the wrong way after the fire. Both can be true if the first push is often not the last. That is what this tests.

1. **Architecture.** Two detectors already exist and both write shadow rows only. The original stop-sweep rule is the one whose 92 rows are positive in A2. The merged sweep detector, built on 2026-10-21, is a different rule: overnight, prior-day and initial-balance levels, fired only after a hard drive into the level (the drive ranked against its own rolling 80th percentile), at most one fire per direction per day. Add the two shadow arms below to the fires of both, and report the two streams separately. A standing decision says to retire the original rule once the merged one has its own rows; today's breakdown is a reason to keep both logging until this comparison is read. On the chart: your levels as now, a mark at the first reclaim and a mark at the second.
2. **Inputs and normalisation.** The level; the extreme of the first push beyond it; the size of a "further extension", defined as a rolling quantile of how far past the first extreme second pushes have gone on past fires; a waiting window, defined as a rolling quantile of the time from first reclaim to second push.
3. **Trigger and routing.**
   - Arm 1 (as now): enter at the first 1-minute close back inside the level.
   - Arm 2 (new): after arm 1's signal, wait. If price extends beyond the first extreme and then closes back inside the level within the window, enter there. If the window passes with no second push, no trade.
   - Control arm: arm 1's timing with arm 2's entry price where both exist, so a better result is not just a better price (house rule hr-042).
   - Order type when it reaches Sim1: market with the drift guard (a reclaim is a price event; a resting limit would not fill on the clean ones). Stop: broker stop beyond the furthest extreme plus a rolling quantile of overshoot. Exit: the setup's existing calibrated stop and target pair. Frequency as each detector already enforces (the merged one: one per direction per day).
4. **Shadow-first validation.** Shadow rows only, real fires only, no backfill. Scored at delayed per-second fills as in A. Read once at 60 fires per stream (the merged detector was sized for about 1.4 a day, so about two months). Arm 2 is kept only if it beats arm 1 by $5 a trade or more with the interval clear of zero and still trades at least half as often. A formal verdict needs a Q1 2027 slot.

---

## A. Audit

### A1. Tell, vacuum, turn signal

| | The number one reason it performs as it does | The one change to test next | The kill condition |
|---|---|---|---|
| **Tell** | Not microstructure. It only pays when the range breaks, and in the live window that happened on 4 of 49 fires (8 percent) against the 18 to 22 percent it is built on. If the true rate were 20 percent and fires were independent, 4 or fewer would come up about 2 times in 100; they are not independent (9 days, an 11 percent fall in NQ, longs fired into it). The fill added $8 to $10 a trade on top. And on the 1,760 past tells its direction did no better than a coin with the same geometry (20.66 against 20.57 percent, candidate Q4-6) | The guarded entry (blueprint B), read together with the paired placebo (work plan step 6) | Already registered under Q4-6: forward reads at 150 and 300 live fires. Add one line to it: at 150 fires, tell minus placebo, paired by day, at the same delayed fills. If that is below -$15 a trade with the interval clear of zero, orders go off and the shadow rows continue |
| **Vacuum** | After the onset there is nothing left on average: -0.17 points before cost on 7,118 past onsets, so it pays the 2-point cost each time. A time filter (finding L), pace, location, the bar-6 check and a learned exit have all been tried on it: NOT SHOWN | The version you first described, with real book depth in the ratio (candidate Q4-5, real-depth arm). It is the only form of the idea never run as designed | The Sim1 run keeps its pre-set read at 30 taken trades. Be aware of what 30 trades can show: only an effect of about $25 to $30 a trade either way. The overnight thrust entry has five registered nulls (rows 36 to 41), three of them tighter than the house limit. It is parked, and retiring it under the two-null rule is your decision |
| **Turn signal** | It has not fired. About one per three sessions was expected, so none in the first three sessions means nothing yet | Nothing to modify. A liveness check instead: if still silent at 12 sessions (about a 2 percent chance if the expected rate is right), replay the detector over stored sessions to confirm it fires where the rule says it should | No statistical kill is possible before about 30 trades, which at this rate is roughly four months. Honest prior: it joins two events neither of which has shown an edge alone |

### A2. Library consolidation and triage

**Five canonical mechanisms** (real RTH rows, 2026-06-15 to 2026-10-11; the families are groupings by name, not by code):

| Mechanism | What it bets on | Rows | Dollars per row |
|---|---|---|---|
| Fade at a level | A reference level (prior value area, VWAP bands, prior high or low) holds on first touch | 2,784 | -2.07 |
| Break and continuation | A level gives way and price keeps going | 119 | -22.51 |
| Sweep and reclaim | A level is run, then price comes back inside | 192 | -11.10 |
| Initial balance and day type | The first hour's range sets the day's direction | 224 | -1.93 |
| State and flush (the rest) | A market state (liquidation, stretch) rather than a level | 680 | +0.22 |

None is positive beyond noise. Across all of them the direction chosen matched the direction of the next 30 minutes no better than chance (+0.22 points, finding D).

**The four positive outliers** (measured today, descriptive, real rows only):

| Family | Rows / days | Dollars per row (day-blocked interval) | What explains it | Verdict |
|---|---|---|---|---|
| `C_PAIRED` | 84 / 35 | +8.81 (-47 to +70) | One day, 2026-08-03, made $2,145; the whole total is $740. Without the best three days: -$34 a row. Longs +75, shorts -49. 78 percent of rows were on the side the day went. Leaving out rows closed at a mark instead of a real exit: -$23 | Sample luck plus the market's direction |
| `IB_BULLISH` | 76 / 10 | +9.97 (-5 to +30) | Long only, on 10 days that all closed up. Without the best three days: -$8.5 | Direction of the period, not a setup edge. Ten days cannot say more |
| `RTH_FLUSH` | 19 | -22.41 (-104 to +53) | The brief's +$7.9 on 38 rows includes rows after 2026-10-11. In the usable window it is negative and far too few | Unknown. Keep logging |
| `STOP_SWEEP` | 92 / 30 | +7.97 (-0.6 to +16.4) | Not the day's direction: only 26 percent of rows were on the day's side, and the rows against the day did better (+9.3 against +4.1). Both sides positive (short +9.1, long +7.4). Without the best three days still +2.8. Three of four months positive. Win rate 62 percent | The only one not explained by direction or a few days |

**The one family to advance: `STOP_SWEEP`,** through blueprint C. Three cautions so this is not oversold. The interval touches zero. All 92 rows are shadow rows at model fills. And the other sweep-type rows are clearly negative (about -$29 a row over 100 rows), with a sign flip between eras found on 2026-10-21. What will decide is forward rows, not these 92: the original rule keeps logging, and so does the merged sweep detector built on 2026-10-21, which is a different rule (a hard drive into the level is required). Blueprint C reads both, separately.

### A3. Surviving the evaluation today

**Which setups are mathematically safe on one MNQ right now: none.** Every live or shadow stream measured is negative or indistinguishable from zero at model fills. Fed into the evaluation rules, the active library as it stands passes about 3 times in 100. A stream with no edge at all passes 25 in 100. A 3-in-4 pass needs about +$4 a trade after costs, and 9-in-10 needs about +$6, at real fills (finding J). Nothing we run has shown that. So my answer to "what do I run on an evaluation account today" is: do not open one yet. The condition to open one: the guard below is built, and one stream has shown +$4 a trade or better on forward rows at real fills.

**Least unsafe for a Sim1 trial meanwhile:** the stop sweep, in shadow first (blueprint C). Nothing else.

**Guardrails to build now, on Sim1, so they exist before any account does.** Each is a rolling statistic; I am not giving you typed point values, by your own rule.

1. **Entry drift guard** (blueprint B). The single item that would have changed the live record: it removes the 86-point case.
2. **Risk cap per trade, relative to the cushion.** Skip a trade whose planned risk exceeds a set share of the distance to the floor. Until the race simulator (work plan step 9) sets that share: skip any trade whose planned risk is above the rolling 90th percentile of that setup's own planned risk. For the tell that is about 80 points today.
3. **Day stop, relative to the cushion.** No new entries once the day's loss reaches a set share of the remaining cushion. The share comes from the simulator. The fact behind it: the worst active-library day in the sample was -$739, which is 37 percent of the whole floor in one session.
4. **Release-window blackout from the calendar.** No new entries from five minutes before a scheduled 08:30 release or the 14:00 FOMC statement until the 1-minute range is back inside its rolling norm for that time of day. On CPI and payroll mornings the 08:25 to 08:35 range was about five times normal (123 points against 25).
5. **No overnight thrust entries on an evaluation account.** The Sim1 run is separate and continues.
6. **Existing blackouts stay as they are:** 16:00 to 18:00, the first 30 minutes of Globex, and 09:30 to 09:35. (The brief says 16:00 to 18:30; the code says the above.)
7. **A cap on repeated same-side entries: only if the simulator earns it.** As an edge filter it was NOT SHOWN today (first tell of a day-side no better than the third or later, gap -$2.4, interval -15 to +10). But late repeats carry more swing for no more mean (4th and later: standard deviation $159 against $127, win rate 21 percent against 32), and swing with no mean is exactly what the floor punishes. Adopt it only if it adds 5 points of pass probability in step 9.
8. **A virtual evaluation account** on the Monitor and Learning page: the confirmed rules applied to the Sim1 fills, started fresh at each restart of the race. It answers "would I have passed" with real fills before any fee is paid.

---

## C. Decisions

### C1. Allocating the eight Q1 2027 slots

A slot is spent only on an idea that has first passed its own explore gate. An unspent slot stays unspent; filling all eight for its own sake raises the bar on every one of them.

| Slot | Candidate | Kind | Gate before it may take the slot |
|---|---|---|---|
| 1 | Opening-drive continuation (blueprint A) | New mechanism | Work plan step 4: +6 points a trade or more on explore, placebo near zero |
| 2 | Library on or off by the previous day's state (D1 number 2) | Portfolio policy | Step 5: the split holds on the first 40 forward sessions with frozen cut points |
| 3 | Session hand-off (frame 2) | New mechanism | Step 10 |
| 4 | ES-versus-NQ clock (frame 1) | New mechanism | Step 11 |
| 5 | Sweep, second push (blueprint C) | New mechanism | Step 13: 60 shadow fires, second arm ahead by $5 or more |
| 6 | Tell with guarded or limit entry (blueprint B, D4.3) | Execution fix | Step 3: the replay shows the tail cut with the mean intact |
| 7 | Race policy: risk cap plus day stop | Portfolio policy | Step 9: 5 points of pass probability or more on a stream with the mean removed |
| 8 | Reserve | | Whichever shows a lead by the end of December: an early-onset precursor (D4.2), the late-day reversal log, or the book-state filter (D4.4) |

That is four new mechanisms, one execution fix, two policies, one reserve. More than one execution slot is not justified, because execution does not move the average (finding K).

### C2. The number one blind spot

**We grade tools that mark where and when as if they told us which way.** Across 3,963 real RTH rows the side we took matched the day's direction 48 percent of the time. Matched rows made +$7.81; unmatched rows lost $12.52. That one fact decides the library's result, and nothing we run predicts it: within the day the library's direction choice is worth +0.22 points, which is nothing. The week's long-minus-short result moves with the week's NQ change (correlation +0.50). The families that look good are mostly the ones that happened to be long on up days (`C_PAIRED`, `IB_BULLISH`). The tell lost in a fortnight when its longs met a falling market.

What follows from it: (a) every family result should be reported next to its day-direction match rate, so direction luck is visible at a glance; (b) research effort should go to the few places where direction has shown any persistence (the morning) or where a setup works against the day (`STOP_SWEEP`), not to more variations of level and exit; (c) a pocket found by slicing the past is a question, never a finding. All seven counted tests today came back NOT SHOWN, and most were pockets that looked promising in a table.

### C3. Prune and build first

**Freeze, meaning no new research hours. Shadow logging and every registered forward read continue untouched.**

1. Further variations of the vacuum at or after its onset: pace, time of day, location, thrust length, bar size. Each has been run. The one open form is your original depth version.
2. Exit engineering on streams with no entry edge: profit locks, trails, the bar-6 check, learned exits.
3. Time-of-day filters and repeat caps as edge ideas (today's nulls). They survive only as risk policy inside the race simulator.
4. New level-fade variants and new sizing factors.
5. Relabelling the same events for another model.
6. Overnight thrust entries in either direction.

I have not counted hours. By register rows it is most of the last two days: 14 of the 19 rows from 36 to 54 are of these kinds (overnight thrust variants 36 to 41; exits 42, 44, 45 and 54; vacuum variants 49, 50, 52 and 53).

**The single highest-return build this week: the entry drift guard with its execution ledger** (work plan steps 1 and 2). It is small, it sits in one shared place, it is testable in the harness before it touches anything live, it protects all three order-sending signals at once, and every later test in this document needs the ledger's delays to score fills honestly. I withdrew my earlier recommendation to make order submission event-driven: it would save 7.5 seconds that cost nothing on average.

---

## Where the brief and our records disagree

Listed so the next reviewer does not build on them.

| The brief (v3.1) says | Our records show |
|---|---|
| Rithmic fills slipped up to 85.8 points; three catastrophic slips | Those were Sim1 simulator fills, 9 to 33 seconds after the signal, on our own delay. Average gap 3.3 points, median 0.25, 25 worse and 23 better. The 85.75-point case is one fire on 11-05 |
| Entries cost $16 (8 points) a trade | On 8,868 past entries the average cost of our delay is about zero. Live, three fires are 148 of the 163 points |
| Market entry on the bar close | The order goes about 12 seconds after the bar closes |
| A bar is 100 to 150 contracts (or 5,000) | 500 contracts |
| No intraday trailing trap | The floor trails on end-of-day balance, but any intraday dip below it is a breach |
| Blackout 16:00 to 18:30 | 16:00 to 18:00, plus the first 30 minutes of Globex |
| Path A can use limit, stop-limit and stop-market orders | Stop-limit is not built. Market, limit, broker stop and flatten exist |
| Path B: a Sierra study triggers orders directly | Not allowed. Every order goes through our DTC path; a study may show and alert |
| From 2026-10-12, outcome-blind diagnostics are permitted | House rule: that window is sealed for new edge tests. Only measurements that read no outcome, and reads registered in advance, touch it |
| Collapsing bar duration predicted +6.4 to +7.9 points | One sealed look: +7.9 with the interval through zero (p 0.077). NOT CONFIRMED. It was about exits, and a second look is blocked |
| Globex -37.4 against RTH +5.4 is a structural reversal | 3 sessions and 2 sessions |
| Globex triggers cluster at 03:00 and 08:00 | A reviewer's assertion; not checked against our rows |
| Guardrails as typed values (a maximum stop in points) | Our rule is no typed thresholds; A3 gives each as a rolling statistic |
| Freeze or drop half the library | Research hours can be frozen. Shadow logging is never stopped; it is the evidence stream |
| 100 percent of the move is over at the signal | Agrees with our data: 13.3 and 10.9 points before, about zero after |

---

## Work plan: sixteen steps, in order

**The same routine for every step that reads an outcome** (stated once, applies to all): write the question, the data window, the exact rule, the number that decides and the number of tests in a short pre-registration note before any result is read. Log the look in the ledger. Run. Record the claim, positive or negative. Add the register row with its next test and its retire rule. Rebuild the research index and run the organisation check. A result on past data is a lead; a formal verdict needs a Q1 2027 slot and forward data only. Nothing here touches 2025-05-17 to 2026-06-14.

**Windows used below.** "Explore" = 2023-04 to 2025-05-16 (1-minute bars and the second-by-second record). "Real rows" = 2026-06-15 to 2026-10-11. "Forward" = from today, registered in advance, read once at the stated count.

### This week

**Step 1. Execution ledger on the Monitor and Learning page.**
- *Aim.* A standing record of how late and how far off every market entry is, so the 11-05 case is seen the day it happens.
- *Data.* The broker message log and the setup rows we already store. No outcome is read, so this may cover the live window.
- *Do.* For each market entry: the times of fire, detection, submit and fill; model price; fill price; the miss in points and as a share of planned risk. Show rolling medians and the rolling 90th percentile for each signal, and flag a day whose misses fall outside that signal's own history. Every new field must tolerate being absent, since the page updates at once and the server only after a restart.
- *Done when.* The section reproduces today's hand-computed figures: tell median 11.8 s over 49 entries, vacuum 8.7 s over 25.
- *Needs your go.* The restart that makes the server side live.

**Step 2. Entry drift guard** (blueprint B).
- *Do.* (a) Write the harness scenarios listed in blueprint B and make them pass. (b) Ship the guard in log-only mode: it records "would have skipped" and the order still goes. (c) After 30 market entries, compare the would-skip set with what those trades did.
- *Decides.* Enforce only if the would-skip set contains the large misses and its trades did not do better than the kept set by more than $1 a signal.
- *Needs your go.* The restart for (b), and separately the switch to enforcing.

**Step 3. Tell replay with delayed entries** (D4.3; closes finding K's open question).
- *Data.* The 1,750 explore tell entries and the second-by-second record.
- *Do.* Move each entry to the per-second price after a delay drawn from our 49 measured live delays. Keep the stop at its planned price. Carry each trade's exit time in the output (today's file lacks it). Run four arms on the same signals: take all; drift guard at several rolling-quantile levels; limit with allowance and a short cancel time; pullback to the node. Re-run yesterday's tell-against-placebo comparison at these same delayed fills.
- *Tests counted.* Three (guard, limit, pullback), Holm at 0.10.
- *Decides.* The two rules in D4.3. Also read, as description only: does a same-side tell fired after an earlier same-side loss that day do worse than one fired after no loss? (Today's repeat test could not separate these; it needs the exit times.)

**Step 4. Opening-drive test on explore** (blueprint A, step 1).
- *Data.* 513 sessions of 1-minute bars. Drop release days, roll weeks and early closes before looking.
- *Do.* Each day, the band is the open plus or minus the average distance from the open at that minute over the previous 20 sessions. First 1-minute close outside it between 09:35 and 10:30, with 5-minute volume in the upper half of its 20-session rank for that slot: enter with it at the next minute's open. Stop at the 09:30 open. Out at 11:00. Cost 2 points. One trade a day. Placebo: same entry minutes, direction by coin flip, 1,000 repeats.
- *Tests counted.* One.
- *Decides.* Promote to forward shadow at net +6 points a trade or more, interval clear of zero, positive in both halves of the window, worst losing run under $1,000. Park below +4, or if the placebo is not near minus the cost. Between +4 and +6: log forward without promotion.
- *Know before running.* With about one trade a day this test can see roughly 6 to 7 points. A true +4 would probably be missed. So a miss here parks the idea with a forward log; it does not retire it.
- *Also record, as description:* how far each winning drive went against the entry first (to size the later stop arm), and whether the result survives dropping the five best days.

### Next

**Step 5. Day-state forward split** (D1 number 2).
- *Do.* Today, freeze the cut points for "quiet", "middle" and "wide" yesterday from the real rows (yesterday's range against its trailing 20-session median). Each morning before the open, store the day's label. Change nothing in the library.
- *Decides, once, at 40 forward sessions.* Keep if quiet-yesterday days are at least $200 a day worse than wide-yesterday days with the interval clear of zero. Otherwise parked.
- *Check alongside.* The roster on each kind of day (step 7's panel), so a roster change is not read as a day-state effect.

**Step 6. Tell against placebo, paired by day, same fills** (query Q4).
- *Do.* Amend the registered Q4-6 forward read, before fire number 150, to add one line: for every live tell fire, the geometry-matched placebo entries on the same day, both scored at the per-second price after the measured delay. No look before 150.
- *Decides, at 150 and again at 300.* Tell minus placebo below -$15 a trade with the interval clear of zero: the detector is harmful in live conditions, orders off, shadow continues. Above zero with the interval clear: the detector is fine and the window was hostile. In between: continue to 300.

**Step 7. Fixed-family panel and a fake boundary** (query Q5).
- *Do.* First, with no outcome read: list which families fired in each week. Keep only families present in every week of the comparison. For that fixed panel compare dollars per row before and after each real boundary (2026-10-11/12 and 2026-10-23). Then place a fake boundary at every other week-end inside the real-rows window and compute the same jump.
- *Decides.* A real boundary counts as a real change only if its jump is larger than 9 in 10 of the fake ones.
- *Needs your go.* The real boundaries sit in the window sealed for new edge tests. This is an audit of the system's own change, not a setup search, and would be logged as a look on that window. If you would rather it stay untouched, the fake-boundary half runs entirely inside the real-rows window and still tells us how large a jump arises by chance.

**Step 8. Excursions against random-time entries** (query Q6).
- *Data.* Real RTH rows and 1-minute bars.
- *Do.* For each row: the best and worst price move in the 30 minutes after the fire, in units of that day's rolling 1-minute variability. Comparison set: entries at random minutes on the same day, same side, same third of the day's volatility. One test per mechanism family (the five in A2), Holm at 0.10.
- *Decides.* A family is doing something if its favourable move beats the random set by 0.1 of a standard deviation or more. If none does, the library's entries are not better located than random minutes, and the level definitions, not the exits, are what to revisit.

**Step 9. Race simulator and the virtual evaluation account** (frame 3, A3).
- *Data.* The day-by-day shapes of the active library (850 rows) and of the explore tell stream.
- *Do.* Resample whole days. Apply the confirmed rules: +$3,000 target; floor $2,000 under the best end-of-day balance; an intraday touch is a breach; the floor stops rising at +$3,000. Policies to compare, one at a time: a risk cap as a share of the cushion; a day stop as a share of the cushion; a cap on same-side repeats. Run each on the stream as it is and on the stream with its mean removed. Choose each policy's level on the first half of the days and confirm on the second half.
- *Decides.* A policy is adopted if it adds 5 points of pass probability or more on the mean-removed stream in the confirming half. If it helps only the as-is stream, it is merely trading less of a loser.
- *Then.* Build the virtual account section: the same rules applied to Sim1 fills, live.

### After that

**Step 10. Session hand-offs** (frame 2; rest of query Q3).
- *Do.* On explore bars, at each of four hand-offs (Asia to Europe, Europe to US pre-open, pre-open to cash, cash to close): does the outgoing session's net move, ranked against its own 60-session history, predict the first 60 minutes of the next? Key the Europe hand-off to the event, not to New York time, because of the weeks when daylight saving differs. Four tests, Holm at 0.10. Separately, as description: the variance ratio in the hour after the Europe open.
- *Decides.* A rank correlation of 0.10 or more in size at any hand-off.

**Step 11. ES-shared against NQ-only thrusts** (frame 1).
- *Do.* As written in D3: label each explore vacuum onset by whether ES moved with it (1-minute bars), compare the next 30 bars, with the direction-flipped placebo. One test.
- *Decides.* A gap of 0.05 standard deviations or more with the interval clear of zero.

**Step 12. Depth** (D4.4).
- *Do, in this order.* (a) The cost model: spread and resting size at the second of each real fire, no outcome read. (b) One conditioning test: thin book against thick book, real rows, day-blocked. (c) The real-depth arm of your original vacuum under its existing registration.
- *Decides.* (b) A gap of $13 a row or more with the interval clear of zero. (c) By its registered rule.
- *Needs from you.* The number of book levels you meant in the original ratio.
- *Machine note.* Depth files are large. They must be read one session at a time, never loaded together.

**Step 13. Sweep, second push** (blueprint C).
- *Do.* Add the two shadow arms and the control arm to both sweep detectors. Shadow rows only.
- *Decides, once, at 60 fires per stream.* Second arm ahead by $5 a trade or more with the interval clear of zero, and trading at least half as often.
- *Needs your go.* The restart; and your decision to keep the original stop-sweep rule logging instead of retiring it when the merged one has rows.

**Step 14. Two forward logs, no orders.**
- *Late-day reversal:* at 15:30 on days whose move from the prior close is above its 60-session median, log the opposite side, out at 15:55. Read once at 60 sessions. Parked under +3 points net.
- *Release mornings:* log the fade of the first 5-minute reaction, out by 09:25. Read after 24 further releases. Parked under +10 points. The blackout in A3 does not wait for this.

**Step 15. Early-onset precursors** (D4.2). Step one of that section first (no outcome read). Step two only if the lift is 2 times or more.

**Step 16. Standing recomputes.** The variance-ratio map monthly, wired into the scheduled job so it does not go stale. The day-direction match rate printed beside every family's result in the weekly report (C2). The measured delays from step 1 feeding every shadow fill score.

---

## What needs your go

1. **A server restart** for steps 1, 2 and 13. It disarms the switch, and the F26 and F32 work already waiting on disk would go live with it, so it should wait for that work's replay check. Nothing has been restarted today.
2. **Enforcing the drift guard** after its log-only period.
3. **The number of book levels** in your original vacuum ratio (step 12).
4. **Whether the overnight thrust entry is retired** under the two-null rule. It is parked either way.
5. **Whether step 7 may read the rows after 2026-10-12** to audit the two boundaries.
6. **Keeping the original stop-sweep rule logging** past the point where the earlier plan would retire it.
7. **An evaluation account.** My recommendation is not yet (A3).
8. **A commit** of today's work. Nothing has been committed.

**What today's work does not cover.** The raw tick files were not re-read; I used the second-by-second record already built from them. The depth files were not opened. D4.2, and steps 3 to 16, are specified and not run. All seven counted tests run today came back NOT SHOWN; each is recorded with what would reopen it.
