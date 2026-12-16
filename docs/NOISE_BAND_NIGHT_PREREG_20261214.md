# The trend rule on the NQ night session, 18:00 to 09:30 New York (register row 511)

FROZEN 2026-12-14 01:42 ET, before the script exists and before any signed outcome is read (drafted 01:39; Gemini Hydrogen medium design critique folded in, section 7; its text: `scratch/antigravity_response_20261214_0142_night_trend_critique.md`).
Family / claim `noise_band_night_20261214`. Script (to be built) `scripts/edge_plan/noise_band_night.py`.

## 1. Where this came from
- The challenge (pass the 50K evaluation inside three months). Row 509's lesson: an added seat lifts the pass odds only if its money comes at different times from the trend seat's.
- A gap in our own work (rule hr-002): the published trend rule (row 500; Zarattini, Aziz and Barbon) was only ever tested in cash hours, 09:30 to 16:00. It has never been run on the night session. A night trade is flat by 09:30, before any day seat starts (strong open 09:59, trend seat 10:00), and sits inside one exchange day, so the evaluation's "flat before 17:00" rule allows it.
- The authors' own futures-session study is behind a paywall and was not read.

## 2. Who would be trading (the mechanism, said honestly)
- The published driver of the cash-hours rule (option dealers hedging, leveraged funds rebalancing into the close) does not operate at night.
- At night two stories compete. With the move: trend funds and resting stop orders act around the clock, and Europe's open (03:00) brings its own hedgers. Against the move: a thin book overshoots and liquidity providers pull it back (house rule hr-039: assume a cash-hours momentum signal reverses at night until shown otherwise).
- So the test is two-sided: the rule as published, and the same entries and exits with the side flipped.

## 3. The test
- **Bars:** NQ 1-minute, `scratch/stat_model/stitched_1m_NQ.parquet`. The night of trade date D runs from 18:00 the evening before to 09:30 on D (930 minutes). Evening bars already carry D as their trade date (checked on file, no outcome read). Bars are re-clocked to minutes since 18:00.
- **Rule:** row 500's own functions (`grid`, `features`, `walk`, `trades`, `daily`, `stats`) from a private copy of `noise_band_momentum.py` with only the clock changed: session start 18:00, length 930 minutes, a check at every clock half hour from 18:30 to 09:00 (30 checks), 14-night look-back, multiplier 1.0, VWAP from 18:00, anything still open leaves at the close of the 09:29 bar. Price at a check = close of the bar that starts one minute earlier; fill = open of the check's bar.
- **One stated change (the band's gap term):** the published band sits around the higher / lower of (session open, prior close), where the prior close is the last price before the market stopped trading. At night that stop is the 17:00 to 18:00 break, so prior close = the last daytime close (09:30 or later) of the trade date immediately before, same contract; none if that date was dropped by the roll file, has no daytime bar, or is a different contract (the band then sits on the open alone). Left alone, the module would use the previous NIGHT's last price (09:29), which puts the whole cash day inside the gap: that variant is run beside it, described only.
- **Usable night:** at least a set share of the 930 minutes present. The share is the largest of 0.97 / 0.95 / 0.90 at which 95% of discovery nights qualify, else 0.90; picked at the counts stage, before any outcome. No two bars of one night may share a session minute (a clock-change guard; the script stops if any do).
- **Money:** 1 MNQ, 2 dollars a point. Cost 3.00 a round trip (1.5 points: row 506's night cost, assumed, not measured). Cost ladder 3 / 4 / 6.
- **Years:** discovery = trade dates 2016-09-09 to 2021-12-31 (halves split at 2019-05-01). Confirm = 2022-01-01 to 2025-05-16 (bars from 2021-10-01 only to warm up the band), run only for a side that reads PASS or LEAN in discovery, with that side fixed. Nothing after 2025-05-16 is read (held-back months). Nothing before 2016-09-09 (the older-years vault).
- **Counted tests: 2.** (a) the published side, mean dollars a night after costs; (b) the flipped side, the same trades with the sign turned, after costs. Each one-sided, Holm at 0.10. The flipped side has no stop of its own (the trend rule's exit is its take-profit and a runaway night is held to 09:30): it is a clean test of 'against the move', not yet a tradable seat.
- **Verdict = row 510's `verdict()` unchanged:** PASS needs Holm p at or under 0.10, mean above zero, both halves above zero, still above zero at a 6-dollar cost, the side-shuffle control at or under 0.10, and the rule above both "always long" and "always short". LEAN = one-sided p at or under 0.10 with the mean and both halves above zero. Otherwise NOT SHOWN.
- **Confirm reading (fixed now):** CONFIRMED = mean above zero, Holm p at or under 0.10 and above zero at 6 dollars, on the confirm years. Anything else NOT CONFIRMED.

## 4. Controls and described items, same pass (counted 0)
- Side shuffle: the first entry of each traded night held to 09:30, sides shuffled across nights.
- Always long and always short with the rule's own exits, after costs (the gate) and before costs (shown). NQ rose over these years; a rule that is only "long at night" must not pass. Known tilt: these two pay the cost every night, the rule only when it trades.
- Thin minutes: the share of check fills that fall back to the last traded price (counts stage), and the result with those trades left out.
- Flat band: the same band width at every check (does the clock shape of the band matter?).
- The module's own gap term (previous night's last price) as a variant.
- By year; by entry check (evening, Asia, Europe, US pre-market); longs and shorts apart; share of the total from the best 1% of nights.
- ES nights on 1 MES (cost 6.00), same code.
- The mean in units of the night's own 20-night range, before costs.

## 5. Power and the odds, said before the look
- Counts stage, 2026-12-14 01:48 ET, no signed outcome read (`scratch/edge_plan/noise_band_night/counts.json`; script sha256 807d895367fd410f after Claude's audit fix to the ledger reference):
  - Minute floor picked: 0.90 (0.97 keeps 85.9% of nights, 0.95 keeps 92.2%, 0.90 keeps 98.4%). 1,338 NQ nights on file, 1,301 tested (2016-09-30 to 2021-12-31); 33 dropped by the roll file. The calendar guard and the same-minute guard did not fire. A prior daytime close exists for 96% of nights. 0.36% of check fills fall back to the last traded price.
  - The rule is busy at night: 3,016 trades = 2.32 a night, a trade on 87% of nights, typical hold one hour, typical trade 6 points either way. So the cost is about 7 dollars a night on one MNQ: the published side needs more than 3.5 points a night before costs to show anything; the flipped side needs the published side to LOSE that much before costs.
  - Spread of a night's dollars 87.6; the test finds 6.05 dollars a night 4 times in 5.
  - ES beside: 3,165 trades (2.41 a night), spread 69.0, finds 4.73.
- Claude's odds before any count: the published side PASS or LEAN about 12 in 100; the flipped side about 10 in 100; neither about 78 in 100. A real direction read whose money is the size of the cost (as on gold and crude, row 510) about 30 in 100 inside that 78.

## 6. What each outcome leads to
- **PASS or LEAN on a side:** the confirm look with that side fixed. If CONFIRMED: Leads card and a nightly paper log the same session; its night-by-night link to the day trend seat and the two-seat evaluation race (planning arithmetic); then a Sim1 night-seat design on the user's word. The held-back months stay closed without the user's go.
- **Direction real, money under the cost:** parked as "cost too high on a market order"; the next step would be a resting-order entry.
- **NOT SHOWN on both sides:** parked with the size the test could find; the hr-002 gap of row 500 closes with a recorded "does not carry to the night".
- Not retired on one read (co-025).

## 7. Design critique (Gemini Hydrogen medium, 2026-12-14 01:42 ET) and what was done with it
- **Clock change (its top point):** it warned that the November clock change repeats 01:00-01:59 and would overwrite an hour of bars. Checked by Claude: the US clock changes at 02:00 on a Sunday, when the futures are shut (they reopen Sunday 18:00), so no night session spans it. Taken as a guard anyway: the script stops if two bars of one night share a minute.
- **Prior close across a dropped day:** taken (section 3: none if the day before was dropped).
- **Flipped side:** it advised keeping it as the counted test and not calling it a strategy without its own stop study. Taken (section 3).
- **Controls:** the side shuffle must use the turned sides for test (b): taken in the build brief. The always-long cost tilt: noted, before-cost numbers shown. Its point that the side shuffle does not copy the rule's exit structure stands as a known limit (same as row 510).
- **Loose minute floor:** 0.80 removed.
- **Thin-minute fills:** taken as a counted share plus a result without them.
- Its verdict: FREEZE AFTER EDITS. All edits above were made before the freeze stamp.

## 8. Result (post-freeze; nothing above was changed)
Look 1409, 2026-12-14 01:49 ET (`scratch/edge_plan/noise_band_night/result.json`, `run_stdout.txt`; script sha256 807d895367fd410f). Discovery only: NQ nights 2016-09-30 to 2021-12-31, 1,301 nights, 3,016 trades. The confirm years were not opened.

**NOT SHOWN on both sides. The trend rule does not carry to the night, and turning it around earns less than its cost.**
- **Published side (with the move):** -8.59 dollars a night after costs (t -4.11), halves -8.22 / -8.93, negative every year. Before costs -0.82 points a night (t -1.03 in units of the night's range): nothing there even before the cost.
- **Flipped side (against the move):** -5.32 dollars a night after costs (t -2.61), halves -5.79 / -4.89, negative every year. Before costs +0.82 points a night, against a cost of about 3.5 points a night at 2.32 trades.
- Controls: always long -2.50 and always short -2.96 a night after costs (+0.50 / +0.04 before); flat band -7.57 (published) / -4.39 (flipped); without fallback fills -8.56 / -5.31 (9 trades dropped). The module's own gap term: -4.65 a night (t -2.75) on 2,108 trades.
- By entry block, published side, points a trade before costs: evening +0.02 (1,234 trades), Asia +0.05 (749), Europe -0.60 (647), US pre-market -1.91 (386). Trades that reach 09:30 average +30.8 points (482); trades stopped at a check average -6.0 (2,518).
- ES on 1 MES beside (counted 0): published -18.39 a night, flipped -10.47; before costs -0.79 / +0.79 points a night (t 3.12 in range units): the same sign as NQ, the same answer after costs.
- Against the odds said before: "neither side" was given about 78 in 100.
- The hr-002 gap of row 500 is closed: the trend seat stays a cash-hours seat.

**A lead from a control (after the fact, not a result):** the side-shuffle control holds each night's FIRST entry to 09:30 with no exit rule. On the published side that loses 5.65 points a trade (1,127 nights); turned around it earns 5.65 points a trade before costs, and the shuffle puts that at p 0.001 (ES: 0.89 points, p 0.028). So the first break of the evening tends to be undone by the morning. One trade a night is cheap enough that this could clear the cost, which the 2.3-trades-a-night rule cannot. It was found in a control, so it counts for nothing until it is described properly (split by direction, by year, without the largest nights), written down as its own rule and run once on the untouched years 2022 to 2025-05.

**Next step:** row 511 parked (one pre-registered null, not retired). The lead is followed in section 9.

## 9. The lead from the control, described (plan written 2026-12-14 01:51 ET, BEFORE this second read; after the fact, 0 counted tests)
Script `scripts/edge_plan/noise_band_night_first_break.py`. Discovery years only (the same nights as look 1409); the years 2022 onward stay unopened.
- **What is read:** the first entry of each traded night from the saved trade table of look 1409, traded AGAINST its side at the same fill, held to the close of the 09:29 bar. The 09:29 price is read from the bar file by a second route and must agree with the script's.
- **Shown:** mean, median, share of winners, t; both halves; by year; after a down break (the trade is a long) and after an up break (a short) apart; by the half hour of the first entry; without the largest 1% of nights each way; the plain move from the same entry to 09:30 on all those nights (the night's own drift); the deepest run against the trade before 09:30 as a share of the night's 20-night range; money on one MNQ at 3 / 4 / 6 dollars a round trip.
- **Stops, simulated on the minute bars** (a stop that is jumped fills at that bar's open): 0.50 / 0.75 / 1.00 of the night's 20-night range from the fill, and none.
- **Reading rule, fixed now.** The lead becomes its own registered rule, run once on 2022-01-01 to 2025-05-16, only if on the discovery years ALL hold:
  1. after 3 dollars, both halves above zero and at least 4 of the 6 calendar years above zero;
  2. still above zero after 3 dollars without the largest 1% of nights each way;
  3. it is a reversal and not the night's drift: nights after a down break rise more than nights after an up break, in both halves.
  - A direction (long after a down break, short after an up break) enters the registered rule only if its own mean after 3 dollars is above zero in both halves.
  - The registered stop is the tightest of 0.50 / 0.75 / 1.00 of the night's range that keeps at least 80% of the no-stop mean after costs; if none does, the rule is registered with the widest (1.00) and that is said.
  - Otherwise: parked as described, no rule.
- Said before the read: found in a control with p 0.001 on 1,127 nights, so it is probably real on these years; whether it is a reversal or mostly the night's drift on the long side, and whether it survives 2022 to 2025, is open. Claude's odds: passes this reading rule about 55 in 100; then holds on the untouched years about 40 in 100 of those.

### 9a. What the described read found (look 1410, 2026-12-14 01:53 ET; `scratch/edge_plan/noise_band_night/first_break.json`; after the fact, discovery nights only)
- Checks first: the first entries equal look 1409's table (1,127 nights, same fills, sides turned); the fills and the 09:29 prices re-read straight from the bar file agree on 1,125 of 1,125 and 1,127 of 1,127.
- **All first breaks, traded against, held to 09:30:** +5.65 points a trade (middle trade +1.75, 52% winners, t 2.75). On one MNQ after 3 dollars: +7.19 dollars a night over all 1,301 nights (t 2.05; 90% range 1.41 to 12.91), halves +3.77 / +10.38, positive in 6 of 6 years (2017 barely: +78 in all; 2021 is 5,134 of the 9,351 total). Without the largest 1% of nights each way: +5.06. At 4 dollars +6.32, at 6 dollars +4.59. Spread of a night 126 dollars; worst night -619; deepest fall 3,164.
- **It is the long side.** After a DOWN break (buy): 497 nights, +10.77 points a trade (middle +7.5, 59% winners), +18.53 dollars a trade after costs (halves +8.98 / +28.93). After an UP break (sell): 630 nights, +1.61 points (middle -2.5, 46% winners), +0.22 dollars a trade after costs (halves +0.16 / +0.28): nothing.
- **Reversal or drift?** The plain move from the same entry to 09:30 on all those nights is +3.85 points (the night's own drift over these years). After a down break the night rises 10.77; after an up break it FALLS 1.61. So there is a real reversal on both sides (gap 7.6 points in the first half, 17.6 in the second), and on the long side the drift is added to it while on the short side the drift cancels it.
- **Stops from the fill** (share of the night's 20-night range, typically 73 points then): 0.50 keeps 61% of the mean (stopped 35% of the time), 0.75 keeps 62% (19%), 1.00 keeps 83% (9%): +6.00 dollars a night, halves +3.19 / +8.63, worst night -544. Half of the trades run 0.34 of the range against first; one in ten runs a full range against.
- ES on 1 MES: the same shape (after a down break +2.53 points, after an up break the night still rises 0.5), but the cost eats it: -1.35 dollars a night. Not a rule there.
- **Reading rule (fixed before the read): all three conditions hold on NQ -> it becomes its own registered rule.** Both directions pass the "above zero in both halves" bar, the short one only just (16 and 28 cents a trade). Stop by the rule: 1.00 of the night's range.
- What this is not yet: it was found in a control and described on the same years. It counts as a lead until the registered rule is run once on 2022-01 to 2025-05-16 (register row 512, `docs/NIGHT_FIRST_BREAK_PREREG_20261214.md`).

