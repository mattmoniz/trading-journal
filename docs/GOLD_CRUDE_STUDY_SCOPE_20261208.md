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
