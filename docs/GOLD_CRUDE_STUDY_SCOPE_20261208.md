# Gold and crude oil: a second market for the prop goal (scope and plan)

Written 2026-12-08 08:50 ET, before any gold or crude bar was read for a result. The user (2026-12-07 / 12-08): download GC and CL; "check 30 minute intervals and how bid ask sizing is at pivot points"; "we're also looking at different timeframes, right? Not just one minute bars"; "Use Sonnet to do some work on this too, and Hydrogen". Register row 392.

## 1. Data

- Sierra tick files in `C:\SierraChart-DTC\Data`: GC 127 contracts, CL 254, 69 GB. Ticks start early 2011 (2006-2008 empty, 2009-2010 thin bar records). One-minute bars with at-bid / at-ask volume: `scripts/stat_model/ingest_scid.py` -> `scratch/stat_model/bars_1m/`; front month by prior-session volume, latched: `scripts/stat_model/roll.py` -> `stitched_1m_GC.parquet`, `stitched_1m_CL.parquet` (raw prices, a `roll` flag, no back-adjustment).
- No order-book history exists for these markets. "Bid / ask sizing" here = the size TRADED at the bid against at the ask (aggressor volume), not resting size.
- **Windows (fixed now):** DISCOVERY 2011-03-01..2018-12-31. CONFIRM 2019-01-01..2025-05-16, one look per frozen question. Everything after 2025-05-16 is held back (the standing rule) and is not read.

## 2. Timeframes (the one-minute bars are the raw material only)

Every stage reports on: 5, 15, 30 and 60 minutes; 4 hours; the three sessions (Asia 18:00-03:00 ET, Europe 03:00-08:20, New York pit hours GC 08:20-13:30, CL 09:00-14:30); the day; the week. The pivot stage also goes below one minute, to the ticks around each touch.

## 3. Stages

- **A. Data check (no result).** Gaps, sessions with missing front-month bars, bad prints, roll days, the 2020-04-20 negative crude prices, volume by clock. Output: the usable session list.
- **B. Is the move big enough to trade? (no direction, no result)** Median and quartile range per timeframe in points and in dollars on one micro (MGC 10 dollars a point; MCL 100 dollars a point), against a round trip of one tick of spread plus commission; the same for MNQ beside it. If a typical 30-minute move is not several times the cost, stop here.
- **C. The 30-minute rhythm (DISCOVERY, described).** Per half-hour of the day: range, volume, at-ask minus at-bid share; does a half-hour's direction carry into the next one or reverse (also at 5 / 15 / 60 minutes and 4 hours); the known clocks: crude inventory report Wednesday 10:30 ET, crude settlement 14:30, gold 08:30 data, the London afternoon fix 10:00 ET, gold settlement 13:30.
- **D. Daily floor pivots (DISCOVERY, described).** Pivot, R1, S1, R2, S2 from the prior trade date's high, low and close. At the first touch of each level in a session: traded size at the bid against at the ask in the minutes before and the seconds after; whether price rejects or goes through over 5 / 15 / 30 / 60 minutes; against matched non-pivot prices at the same distance and clock (a level must beat an arbitrary price).
- **E. At most TWO frozen candidates -> ONE look each on CONFIRM**, Holm at 0.10, each with its own prereg, power and odds said first. Then a paper log; Sim1 only on the user's word.

## 4. Said first

- A new market does not carry NQ's results with it; every rule starts from zero here. C and D show many cuts: one that looks good by chance is expected, which is why only E counts.
- Odds, my estimate before any look: about 1 in 4 that stage E confirms a usable trade in either market.
- The prop account allows the gold and crude micros (the user, 2026-12-08: 'Yes they're allowed').

## 5. Who does what

- Claude: this plan, every test definition, the audit of every number, the verdicts.
- Hydrogen High (J241, review only): critique of this plan before stage C: what would fake a result in these two markets, what is missing.
- Sonnet (worker): builds and runs stages A and B across the timeframes (no result is read in them); later the repetitive stage C / D tables from definitions Claude writes.

## 6. After Hydrogen's critique (J241, 2026-12-08 08:55; each point checked by Claude before it was taken)

Taken (true by how the bars are built, or a fact I could confirm):
- **Roll days:** the stitched series switches contract at 18:00 with raw prices, so on a roll session the prior day's high / low / close belong to the OLD contract. Pivots on a roll session use the NEW contract's own bars of the day before (from `bars_1m`); nothing is measured across the 17:00-18:00 roll boundary; weeks containing a roll are not used for weekly ranges.
- **Which close:** pivots are frozen on the last trade at the settlement minute (GC 13:30 ET, CL 14:30 ET) with the full prior trade date's high and low; the 16:59 close is reported beside it in stage A so the size of the difference is known.
- **London fix and daylight saving:** the afternoon gold fix is 15:00 London, which is 10:00 ET most of the year and 11:00 ET in the weeks the two countries' clocks differ. London clocks are bucketed in London time.
- **Empty minutes:** a minute with no trade has no bar. Any look-forward walks a full one-minute grid; Asia hours are reported separately and never pooled with New York.
- **Order-flow quality:** at-bid / at-ask tests use only contracts whose bid + ask volume matches total volume and that hold no bar-type records (stage A lists them).
- **Crude 2020-04:** medians and point moves only, never percentage returns; results are also shown without 2020-03..2020-05.
- **Sessions:** an "after settlement" block (GC 13:30-17:00, CL 14:30-17:00) and CL 08:20-09:00 are added so the whole day is covered. Extra clocks added to stage C: the cash equity open 09:30, 10:00 data, the 14:00 Fed days, the Tuesday 16:30 private inventory report, the morning London fix (10:30 London). The Wednesday inventory report moves to Thursday 11:00 in holiday weeks: those weeks are tagged, not assumed.
- **Stage D control:** replaced. Each real pivot is compared with PSEUDO-pivots: the same formula from the prior day's range shifted by a random offset, under the identical first-touch rule, same clock, same approach direction and same volatility third; real pivots, the prior high / low and round numbers are excluded from the pseudo set.
- **Size across years:** gold and crude trade at very different prices across 2011-2025, so every range and distance is also reported as a share of the trailing 20-day average daily range.
- **Cost:** the micros have their own, thinner books (and the crude micro has existed only since July 2021), so full-size spreads understate the micro's. Stage B shows three cost levels a round trip: the base line (two ticks + Lucid's fee: MGC 3.60, MCL 3.00), then 6 and 9 dollars.
- **Contract sizes (checked 2026-12-08 on the AMP contract-specifications table the user gave as the reference, stored in `scripts/quant/contract_specs.json` `outside_panel_specs`):** MGC 10 oz, tick 0.10 = 1 dollar (10 dollars a point); MCL 100 barrels, tick 0.01 = 1 dollar (100 dollars a point). Lucid fees a side: MGC 0.80, MCL 0.50.

Not taken as stated:
- "Gold ranged 1,050-1,375 in 2011-2018": wrong for 2011-2013 (gold traded above 1,500 then). The point it supports (normalize by the daily range) stands and is taken above.
- "Drop the 4-hour, day and week timeframes": the user asked for every timeframe, and they cost nothing in stage B. They stay in A and B; stages C and D lead with New York hours and 5 to 60 minutes, and report the longer ones as context.
- Its spread figures for the micros (1-2 ticks New York, 2-5+ Asia) are its estimate, not measured here: used only to pick the three cost levels.

## 7. Stages A and B: result (2026-12-08; Sonnet built `scripts/gold_crude/stage_ab.py`, Hydrogen Medium J242 built `scripts/gold_crude/stage_spread.py`; both audited by Claude)

Audit: Claude's own separate count of the 5 / 30 / 60-minute and daily median ranges (77 cells, three markets) matched Sonnet's in 57 cells exactly; the other 20 differ by one tick or about 1% (Sonnet drops the 17:00-18:00 bars and the first 20 sessions, which have no trailing range). Usable sessions equal (GC 4,069, CL 3,945 from 2008; 3,578 and 3,424 from 2011-03). Hydrogen's spread numbers were recounted for two contracts (CLH18, GCM18, pit hours): equal to the record. Reports: `reports/gold_crude_stage_ab_2026-12-08.md` / `.json`, `reports/gold_crude_spread_2026-12-08.md` / `.json`.

**A. Data.** Usable from 2011: about 1,370 bars a session, GC 5 rolls a year, CL 12, no bad price bars, no 2020-04-20 negative print in the front series. 2009-2010 are thin bar records (not used). The 2011-2014 files ARE tick files in Sierra's older layout (checked on the raw records: one trade a record, one-second stamps, the at-bid / at-ask tag present, NO bid and ask quote): the at-bid / at-ask volume covers 67% of gold and 42% of crude volume in 2011 and all of it from 2012 (gold) and 2013 (crude). So order-flow readings start 2012 (GC) / 2013 (CL); quoted spreads exist only from about mid 2014. The label "non-tick records" in the meta files means this older layout, not bars. Roll jumps hidden by the stitched series: gold a median 0.5 to 6 points before 2020, 19 to 27 points in 2023-2025; pivots on roll days use the new contract (section 6). The 16:59 close differs from the settlement-minute price by a median 12 to 29 gold ticks: the choice of close matters for pivots.

**Spread (full-size contracts, at trade times, 2014-2018 sample):** one tick at 94% of gold trades and 91% of crude trades in pit hours (median 1, 95th percentile 2 ticks); crude overnight 86%. The micros' own spreads are NOT measured (no micro tick files here).

**B. Size of the move against the cost (median absolute open-to-close move on ONE micro, divided by the round-trip cost; base cost MGC 3.60, MCL 3.00, MNQ 2.00; 2015-2018 -> 2023-2025-05):**

| Window | MGC | MCL | MNQ |
|---|---|---|---|
| 5 min, all hours | 0.8 -> 1.4 | 0.7 -> 1.3 | 1.3 -> 4.3 |
| 30 min, all hours | 1.7 -> 3.6 | 2.0 -> 3.0 | 2.8 -> 10.5 |
| 30 min, pit hours | 2.5 -> 5.8 | 4.0 -> 6.0 | 5.5 -> 23 |
| 60 min, pit hours | 3.6 -> 8.9 | 5.7 -> 8.7 | 7.5 -> 31 |
| Pit session | 10 -> 22 | 17 -> 22 | 22 -> 102 |
| Day | 15 -> 33 | 22 -> 31 | 27 -> 116 |

At 6 and 9 dollars a round trip (thinner micro books) the MGC 30-minute pit figure for 2023-2025 falls to 3.5 and 2.3, MCL to 3.0 and 2.0. In shares of the 20-day average daily range the three markets are alike (a 30-minute bin is about 10% of the day's range, a pit-hours one 16-19%): the difference is dollars a micro against cost. Today's median day range on one micro: MGC 292 dollars, MCL 208, MNQ 528.

**Stop rule, read by Claude:** passed only in a narrowed form. Trades held under 30 minutes, and short holds outside pit hours, do not clear the cost in gold or crude (the typical move is 1 to 2 costs at 5 minutes, 2 to 4 at 15 minutes in pit hours). Pit hours at 30 minutes and longer, the sessions and the day do (2.5 to 6 costs at 30 minutes, 10+ a session). Measured in costs, the typical move on these micros is about a quarter of MNQ's at today's ranges, so an edge of the same size (as a share of the move) gives up far more of itself to costs here. Stages C and D go on, restricted to that part; odds revised from about 1 in 4 to about 1 in 5 (my estimate).

## 8. Stage C, frozen 2026-12-08 before any direction was read (DISCOVERY 2011-03-01..2018-12-31 only; described, zero counted tests; Hydrogen Medium builds `scripts/gold_crude/stage_c.py`, Claude audits)

- Sessions: stage A's usable list. Prices: per trade date a full one-minute grid 18:00-17:00 ET, last trade carried forward inside the trade date (section 6). A window's move = grid price at its end minus at its start, so a decision at a window's end uses only bars that have closed. Moves in shares of the trailing 20-session average daily range and in dollars on one micro; costs at the three levels.
- **C1, by half-hour of the day:** median range, volume share, at-ask minus at-bid share of volume (GC from 2012, CL from 2013), mean signed move with a 90% range from resampling days.
- **C2, carry or reverse:** bins of 5 / 15 / 30 / 60 / 240 minutes; the next bin's move signed by the previous bin's direction ("follow the last bin"), consecutive bins inside one trade date and one block (Asia, Europe, pit, after settlement) and pooled; dollars a trade gross and after each cost level, share of same-sign pairs, 90% range by days (`validate.block_ci` on the per-day mean), halves 2011-2014 / 2015-2018. Also the same only after a BIG previous bin (top third of that slot's own trailing 60 sessions, at least 40).
- **C3, the clocks:** gold 08:30, 09:30, 10:00, the London fixes (10:30 and 15:00 London time), 13:30 settlement, 14:00; crude 09:00, 09:30, 10:00, Wednesday 10:30 (holiday weeks tagged, Thursday 11:00 shown beside), 14:30 settlement, Tuesday 16:30. For each: range of the first 5 and 30 minutes against the ordinary 30-minute bin; the first 5 minutes' direction carried over the next 25 and 55 minutes; the 30 minutes before carried through the next 30. Same statistics as C2.
- About 150 cuts: with 90% ranges about 15 will exclude zero by chance alone. Nothing here is a finding; at most two candidates go to stage E after stage D is also in.

## 9. Stage C: result (2026-12-08, look 1059, DISCOVERY 2011-03-01..2018-12-31; described, zero counted tests; Hydrogen Medium J243 built `scripts/gold_crude/stage_c.py`, audited by Claude)

Audit: code read (date filter <= 2018-12-31 asserted, windows end at a closed bar, ranks use prior dates only); nine cells recounted with Claude's own separate code (5-minute all, 30-minute pit, 60-minute all in both markets; gold 08:30 and London 15:00; crude 10:00 and the Wednesday report): pairs and dollars equal to the third decimal. GC 1,945 trade dates, CL 1,867. Report `reports/gold_crude_stage_c_2026-12-08.md` / `.json`.

**NOT SHOWN, 2011-03..2018-12: that the last bin's direction tells the next bin's by anything near the cost.** Of 84 carry-or-reverse cells none has a gross mean above the base cost; the largest are a tenth to a fifth of it.

- Short bins REVERSE a little, everywhere: 5 minutes, all hours, following the last bin loses 0.13 dollars a trade in gold (90% -0.16..-0.11) and 0.14 in crude (-0.15..-0.12), both halves; after a big bin 0.24 / 0.23. That is under half a tick (the bounce between bid and ask), against a cost of 3.00 to 3.60.
- Pit hours CARRY a little: crude 30 minutes +0.53 a trade (90% +0.20..+0.90; halves +0.83 / +0.25), gold 15 minutes +0.21 (+0.03..+0.36), gold 60 minutes +0.61 (-0.10..+1.42). A sixth of the cost at best.
- The clocks (45 cells): the first 5 minutes after gold's 08:30, 09:30, 10:00, the London fixes, the settlements, and crude's 09:00, 09:30, 10:00, 14:30, do not carry or reverse by more than about a dollar a trade. The one cell above cost: the crude inventory report, where fading the first 5 minutes over the next 55 earned 3.91 gross a trade over all 384 Wednesdays (2.45 on 314 ordinary weeks, 90% -2.15..+6.95; 10.43 on 70 weeks tagged as holiday weeks, a tag that also catches roll weeks). Net of the base cost under a dollar; one cell of 129, about what chance gives.
- The ranges confirm the known clocks are where the movement is: the 30 minutes from gold's 08:30, 09:30, 10:00 and the 15:00 London fix are twice an ordinary half-hour (0.20-0.21 of the day's range against 0.10); the crude report's 30 minutes are four times (0.41).
- Notes: a bin's mean is per trade, its 90% range is on the per-day mean (they can differ where days hold unequal numbers of pairs); the first bin of a date is dropped when no bar starts at 18:00; the "holiday week" tag is contaminated by roll and thin sessions.

Reading (Claude): gold and crude show no simple follow-or-fade rhythm that pays a one-micro trade, at any bin from 5 minutes to 4 hours. Nothing from stage C goes forward to stage E. The movement is concentrated at the clocks, so stage D's pivot touches are also split by whether they fall in those windows.

## 10. Stage D, frozen 2026-12-08 before any pivot outcome was read (DISCOVERY 2011-03-01..2018-12-31; described, zero counted tests; Hydrogen Medium builds `scripts/gold_crude/stage_d.py`, Claude audits)

The user's idea: "how bid ask sizing is at pivot points". Minute bars first (the traded size at the bid and at the ask, per minute); the tick-by-tick seconds around a touch are a second step, taken only if the minute-level split shows a gap worth it (said here so it is not a silent change to section 3).

- **Levels:** for trade date d, from the prior usable trade date of the SAME contract (on a roll session: the new contract's own bars of the day before, `bars_1m`): H and L of the whole prior trade date, C = the close of the last bar that starts before the settlement time (GC 13:30 ET, CL 14:30 ET). P = (H + L + C) / 3, R1 = 2P - L, S1 = 2P - H, R2 = P + (H - L), S2 = P - (H - L), rounded to the tick. Known at the 18:00 open.
- **Touch:** the first minute bar of the trade date whose low-to-high range contains the level, in pit hours (GC 08:20-13:30, CL 09:00-14:30; other blocks reported as context only), one touch per level per date. Approach side = the side of the previous minute's price (from below or from above); a date that opens on the level has no touch for it. Decision time = the close of the touch minute; every reading uses bars closed by then.
- **Outcome:** the move from the touch minute's close over the next 5 / 15 / 30 / 60 minutes (full minute grid, inside the trade date), signed so PLUS = back away from the level (a rejection), in shares of the 20-day average range and in dollars on one micro beside the three cost levels.
- **Control (pseudo-pivots):** ten shifted copies of the day's five levels, each shifted by one random offset of 0.12 to 0.45 of the 20-day average range, up or down (seeded by date); a shifted level is dropped if it lies within 0.06 of that range of a real pivot, the prior high, low or settlement, or within 3 ticks of a round number (gold multiples of 5.00, crude of 0.50). Same touch rule. A real touch is compared with the mean of pseudo touches in the same clock hour with the same approach side; the excess, averaged per day, gets a 90% range by resampling days.
- **D1, does a pivot reject more than an arbitrary price:** excess rejection at the four horizons, pooled and for each of the five levels, and split by touch inside / outside the busy clocks of section 9.
- **D2, traded size at bid and ask:** the at-ask minus at-bid share of volume, signed WITH the approach, in the 5 minutes before the touch minute and in the touch minute (GC from 2012, CL from 2013); thirds against the previous 60 touches of the same market; rejection by third at 15 / 30 / 60 minutes, top minus bottom, for real pivots and for pseudo-pivots.
- **D3, absorption:** touch-minute flow in the top third WITH the approach and the minute closing back on the approach side, against all other touches; 15 / 30 / 60 minutes; real and pseudo.
- About 60 cuts; about 6 will have a 90% range excluding zero by chance. A cut goes to stage E only if its gross dollars a trade clear the middle cost level (6 dollars) in both halves; at most two.

## 11. Two more stages from the user's ideas, frozen 2026-12-08 before stage D's result was read (DISCOVERY 2011-03-01..2018-12-31; described; Hydrogen builds, Claude audits)

The user (2026-12-08, after stage C): "I don't know if there's gonna be too many patterns outside of trading off of resistance or support, maybe, which would have to be figured out dynamically by you. The other thing I can think of is ... trading off of volatility and announcements and news."

**Stage F, announcement windows (where stages B and C found the movement).**
- Events at minute T: crude Wednesday 10:30 ET (every Wednesday); gold 08:30 and 10:00 and crude 08:30, only on days the market itself shows a release: the range of minute T in the top third of that same minute over the previous 60 usable sessions (at least 40), known at T+1; the other days reported beside as the comparison; gold on scheduled Fed days at the calendar file's own release time (`scripts/quant/data/fomc_scheduled_2010_2025.csv`: 12:30 or 14:15 before 2013, 14:00 after; about 64 events, reported only).
- F1, break of the pre-announcement range: R = the high and low of minutes T-30..T-1. After waiting w = 0, 2 or 5 minutes from T, the first minute up to T+45 that CLOSES beyond R: enter at that close with the break; out at the close of T+60, or earlier at the first minute that closes back past the middle of R. Dollars a trade on one micro, gross and after each cost level plus a release level of 12 dollars (wide spreads and slipped stops at the release itself; my assumption, shown so the w = 0 row is not read at the ordinary cost). Halves; 90% range by days.
- F2, a volatility reading as a filter, not a trade: "active" = the average full-date range of the last 5 usable sessions above the median of the last 60. F1 and stage C's pit-hours 30-minute carry, split active / quiet.

**Stage G, levels the market made itself (stage D's touch rule, outcomes and pseudo-level control, pit hours).**
- Levels: the prior trade date's high, low and settlement price; the overnight high and low (18:00 to the pit open of the same trade date); the high and low of the first pit hour (touches after it has formed).
- G1 fade: rejection at 5 / 15 / 30 / 60 minutes, excess over pseudo-levels, per level kind and approach side.
- G2 break: the first minute that closes beyond the level by at least one tick after an approach: the move WITH the break over 15 / 30 / 60 minutes from that close, excess over pseudo-levels, per level kind.
- G3 (a separate job, specified from break and run's own code before it is run): NQ's break and run rule unchanged (first break of the overnight range and of the first hour's range, its target and stop) on gold and crude pit hours.
- Not included yet: the prior day's highest-volume price (needs the volume-profile function, hr-021).
- About 90 more cuts (F about 40, G about 50). The bar for stage E stays: gross dollars a trade above 6 in both halves, at most two candidates over C, D, F and G together.

## 12. Stage D: result (2026-12-08, look 1060, DISCOVERY 2011-03-01..2018-12-31; described, zero counted tests; Hydrogen Medium J244 built `scripts/gold_crude/stage_d.py`, audited by Claude)

Audit: code read (levels from the prior trade date only, settlement-time close, decision at the touch minute's close, thirds from earlier touches only); Claude's own separate code reproduced the touch counts per level (GC 2,561 touches on 1,941 dates with levels; CL 2,813 on 1,863) and 40 raw outcome means to the cent. Report `reports/gold_crude_stage_d_2026-12-08.md` / `.json`.

**NOT SHOWN, 2011-03..2018-12: that a daily floor pivot rejects price more than an arbitrary price nearby, or that the traded size at bid and ask at the touch separates rejection from break-through by the 6 dollars a trade the plan requires in both halves.**

- D1, pivot against pseudo-pivot (first touch in pit hours, dollars on one micro, plus = back away from the level): pooled excess gold -0.5 to -1.4 at 5 to 60 minutes (the 90% ranges include zero), crude -0.9 to +0.1. Price goes THROUGH slightly more often than it rejects. By level: gold S1 -2.8 at 15 and -4.2 at 30 minutes (halves -4.8 / -0.9 and -5.6 / -2.9), gold R2 -4.3 at 30 (-0.7 / -7.8), crude central pivot +2.3 at 30 (+1.3 / +3.3), crude S1 -3.6 at 60 (-6.8 / -0.6). None reaches 6 in both halves.
- D2, flow in the 5 minutes before the touch: gold, real pivots, 15 minutes: flow WITH the approach (top third) -0.1, flow AGAINST the approach (bottom third) -2.9 (90% -3.7..-0.0; halves -1.8 / -3.7); top minus bottom +6.3 on 184 dates having both (90% +0.7..+11.8; halves +3.8 / +8.1); nothing like it at pseudo-pivots (+0.1). First half under the bar; one of 24 flow rows. Crude: no split (+0.8, -0.4, -1.6). Flow in the touch minute: no split in either market.
- D3, absorption (heavy flow into the level and the minute closing back): crude +2.3 at 15 minutes against -0.6 for other touches (difference +4.3, halves +5.1 / +4.0; +4.8 at 30, halves +1.9 / +5.9), but pseudo-levels show the same sign (+1.0, +2.0): it is not about the pivot, and it is under the bar. Gold: nothing.
- A weighting caution found in the audit: the per-trade mean and the per-day mean can differ in sign, because days with two or more touches from the same side are trend days where price runs through (gold, from below, 15 minutes: single-touch days +4.6, days with 2+ touches -10.4). Whether a second level will be touched is not known at the first touch, so this is not a rule.

Reading (Claude): daily floor pivots carry no tradable rejection in gold or crude on one micro, and the bid / ask volume at the touch does not rescue it at minute resolution. Nothing from stage D goes to stage E. The tick-by-tick seconds at the touch are NOT run: the minute-level split gave no gap worth it (section 10's condition). Parked lead, not a finding: gold pivots approached AGAINST the flow tend to break (about 3 dollars); it would be re-read inside stage G on market-made levels, where it gets a second, independent set of touches.

## 13. Two more stages from the user, frozen 2026-12-08 before the results of stages F and G were read (DISCOVERY 2011-03-01..2018-12-31; described; Hydrogen builds, Claude audits)

The user (2026-12-08): "looking at the tick level in the cumulative delta for any particular rotation, and I don't know what rotation sizes should be for this either ... if it's heavy, it's gonna be noticeable at that tick level. Also ... patterns at higher timeframes now? Pivots at higher timeframes".

**Stage H, higher-timeframe levels touched intraday.**
- Levels, all from the bars of the contract that is the front month on the touch date (its own prices, so no roll jump sits inside a level): weekly pivot P, R1, S1, R2, S2 from the prior calendar week's high, low and last settlement-time close; the prior week's high and low; the same seven from the prior calendar month. A week needs at least 3 trade dates of 300+ bars in that contract, a month at least 12; else no levels.
- Touch: the FIRST touch of a level in its week (month), in pit hours, stage D's rule, approach side and decision time. Re-touches on later days of the week are reported as context only.
- Outcome: the move back away from the level over 30 and 60 minutes and to the end of pit hours (all tradable flat-by-the-close); to the next trade date's pit close as context for the hold-overnight account only.
- Control: pseudo-levels shifted by 0.25 to 0.9 of the 20-day average range, dropped within 0.1 of it of any real weekly or monthly level or within 3 ticks of a round number; same first-touch rule; excess by (clock hour, approach side).
- Power, said first: weekly levels give an expected 600 to 900 first touches a market: a 90% range of about plus or minus 2 dollars at 60 minutes and 5 to the close on one micro, so a 6-dollar effect is readable at 60 minutes and borderline to the close. Monthly levels give about 150 to 250: only an effect of 8 dollars or more at 60 minutes would show.

**Stage I, the rotation into a level and its cumulative delta.**
- Rotation (the definition row 388 used on NQ, so the market sets the size and no size is chosen by hand): in the 240 minutes before the touch minute, inside the trade date, the extreme AGAINST the approach (the low before an approach from below, the high before one from above); the rotation = the bars after that extreme through the touch minute, at least 5 bars.
- I0, the sizes (answers "what should a rotation be here"): quartiles of rotation size in points, dollars on one micro and shares of the 20-day average range, and of its length in minutes, per market and period.
- I1, cumulative delta of the rotation: (at-ask minus at-bid volume) / their sum over the rotation, signed WITH the approach; thirds against the previous 60 touches; rejection at 15 / 30 / 60 minutes and stage G's break outcome by third, top minus bottom; real market-made levels (stage G's seven) and their pseudo-levels; GC from 2012, CL from 2013. Minute bars: each bar already sums every tick's at-bid and at-ask size, so the rotation's cumulative delta from bars equals the tick-by-tick one.
- I2, rotations without a level: swings found by a reversal of 0.15, 0.25 and 0.40 of the 20-day average range (the smallest is 3 to 4 typical five-minute bars, so every size is resolvable in the data); at the minute a reversal is confirmed: the delta share of the finished leg, signed with that leg, in thirds; the move WITH the new leg over 15 / 30 / 60 minutes by third. Pit hours.
- I3, what only the ticks can show (run after I1, whatever I1 shows, because the user asked for the tick level): HEAVY seconds. Ticks summed to one-second net delta for the front-month sessions; a heavy second = |net delta| in the top 1% of the seconds of the previous 20 sessions; reading = net delta of the heavy seconds of the rotation over the rotation's total volume, signed with the approach, plus the same for the last 60 seconds before the touch minute closes; thirds and outcomes as I1. One-second sums need no assumption about how Sierra splits one order into records (hr-027).
- About 120 more rows. The bar for stage E is unchanged: 6 dollars a trade gross in both halves; at most two candidates over all stages.

## 14. Stages F and G: result (2026-12-08, looks 1061 / 1062, DISCOVERY 2011-03-01..2018-12-31; described, zero counted tests; Hydrogen Medium J245 / J246 built `scripts/gold_crude/stage_f.py`, `stage_g.py`; audited by Claude)

Audit: both codes read (ranges and flags from earlier bars / dates only, entries and exits at closed bars). F: the Fed-day row recounted with Claude's own code at all three waits: trades, means and halves equal to the cent. G: the overnight-low row recounted: the RAW outcome equal (-1.36 at 30 minutes, 1,090 touches). **A flaw found in the control, and what it changes:** stage G's "excess over pseudo-levels" is not a fair baseline. Ten shifted copies a level mean that trend days throw up many pseudo touches in a row, each followed by more of the same move, so the pseudo average is pulled toward "price keeps going" (Claude's own pseudo set: days with one pseudo touch +15 dollars, days with four or more -4.7; the pooled figure moves from -0.9 to -6.2 with how the copies are drawn). Stage G is therefore read on the RAW dollars of the real touches; its "excess" rows are not used. Stage D's reading does not change (its raw dollars were as small as its excess). J246 worked in its own worktree (COMMON.md's rule); its three files were copied into the main tree and the worktree removed (branch `hydrogen/j246` kept).

**G, levels the market made (prior high / low / settlement, overnight high / low, first-hour high / low; first touch in pit hours): NOT SHOWN.** Fading the touch: raw mean between -2.5 and +2.2 dollars a trade on one micro at 5 to 60 minutes, both markets, every level (crude overnight low -1.4 at 30 minutes, winners 50%; gold overnight low -0.1). Trading the break (first close beyond the level): -1.7 to +3.2 (best: the prior day's low, crude +3.2 at 15 minutes, gold +3.2 at 30). Flow in the 5 minutes before the touch: no split (gold, all levels, flow with the approach -0.0, against it -1.1 at 15 minutes; crude -0.3 / -0.2). Stage D's parked lead (gold pivots approached against the flow break by about 3 dollars) shows at about 1 dollar on these independent touches: not carried further. The row Hydrogen's report ranked first (crude overnight low, "excess" +6.2 in both halves) is the control flaw above: the real touches lose 1.4 before costs.

**F, announcement windows: NOT SHOWN, with one row above the bar.**
- Break of the 30-minute range before the announcement, held up to 60 minutes: gold 08:30 on release days -1.1 to -2.0 dollars a trade gross at the three waits (other days -0.9 to -1.2); gold 10:00 +0.1 to +1.8; crude 08:30 on release days -2.6 to -3.0 (halves about -6 / 0); the crude Wednesday report -1.2 to -1.9. All under every cost level.
- Volatility as a filter: after an ACTIVE week the same breaks do worse, not better (gold 08:30 release days -4.7 active against +3.1 quiet; crude 08:30 -5.0 against +1.8); crude's pit-hours 30-minute carry is +0.67 a trade when active (90% +0.21..+1.13) against about zero when quiet: still a fifth of the cost.
- **The one row above the bar: gold on scheduled Fed days.** Break of the pre-decision range, entered at the first close beyond it: +15.0 dollars a trade at no wait (58 trades, 90% -0.1..+29.5, halves +13.0 / +16.8), +15.9 after 2 minutes (halves +13.8 / +17.7), +21.0 after 5 minutes (57 trades, 90% +4.8..+37.8, halves +20.4 / +21.6). Its character (5-minute wait): median +6, winners 54%, standard deviation 77, +9.1 without the three best trades, positive in 5 of 8 years, longs +33 (26) and shorts +11 (31). One of 44 rows in stage F and of about 500 in the study, on 57 trades: a LEAD, not a finding. It meets the plan's bar (6 dollars gross in both halves), so it is a candidate for stage E, held until stages H and I are in (at most two candidates in all).
- Power of its one look, said before it is offered: 50 scheduled Fed days in 2019-01..2025-05-16. If the true effect equals the discovery one, about 6 in 10 to pass at one-sided 0.05; if it is half (the usual fate of the best row of many), about 1 in 4. My overall odds that it confirms: about 1 in 6. What it would be worth if it did: about 8 trades a year.
