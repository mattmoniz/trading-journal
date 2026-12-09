# Ten years of breadth (TICK / TRIN / advance-decline): research plan, DRAFT for Hydrogen High critique

Written 2026-12-08 about 20:55 ET. The user, after asking whether TICK / TRIN data could help ("I feel like that data is sneaky important ... but I have no idea why or how"), downloaded the history and then said "I'm not sure if you're being overly simplistic in your initial strategy". Nothing has been read yet beyond first / last timestamps and record counts.

## The data (Sierra market statistics, 1-second history, docs: sierrachart.com SCMarketStatistics)
In `/mnt/c/SierraChart-DTC/Data`, each 2016-04-05 .. today (3-4 GB each, ~50-95 M records):
TICK-NQ, TRIN-NQ, NISS-NQ (Nasdaq-100 advancers minus decliners), TICK-NYSE, TRIN-NYSE, NISS-NASDAQ (the whole Nasdaq exchange, ~3,000 stocks). Since 2026-05-18 only: ABVDIFF-NQ, UDVR-NQ. Sierra changed the calculation in April 2019 (bid/ask updates) and again on 2026-09-03 (bid/ask updates and odd lots no longer used), so levels may shift at those dates. Calculation starts 04:00 ET; daily charts use 09:30-16:00 only.
Rules: research window 2016-10..2025-05-16 only; after that held back (needs a go); chunked reads (hr-028, 1 GB in memory once froze WSL); minute bars stamped at their START, use only bars before the decision minute (cv-118); every threshold rolling (hr-003); hr-022 one implementation shared by research and live.

## Step 0: build once, check once (outcome-blind)
- Compress each file to one row per minute (open / high / low / last; for TICK also the count of seconds beyond its rolling 99th / 1st percentile), streamed in chunks, written to parquet with a manifest and hashes.
- Data checks: missing minutes per session, frozen values, half days, the two calculation-change dates (distribution of each series in the 60 sessions before vs after each date), alignment to NQ bars (timestamps in ET, same session calendar).
- Derived series, all relative to their own rolling same-time-of-day history: cumulative TICK through the session; NISS level and 15 / 30-minute slope; NISS position within its own day range; log TRIN 10-minute mean; TICK extreme bursts; concentration = NISS-NQ standardized minus NISS-NASDAQ standardized; the futures-vs-stocks gap = NQ's move over the last N minutes vs the move cumulative TICK / NISS-NQ would predict (rolling regression, causal).

## The questions (each a separate prereg before any outcome is read; power stated first)
1. **Broad vs narrow breaks (live trade first):** at each break-and-run fire, NISS-NQ slope and concentration in the 30 minutes before; do narrow breaks fail more? Context only; break and run's held-back months stay closed.
2. **Futures-vs-stocks gap (the forced-trader angle):** when NQ has moved and the stocks have not followed (index-arbitrage pressure not confirmed), does NQ give back over the next 15-60 minutes? And the reverse (stocks pulling NQ).
3. **Early day type:** breadth by 10:00 / 10:30 (cumulative TICK, NISS range share, TRIN) vs the day's eventual shape (range vs ADR, close location, the user's Market Profile day types); links to the loud / quiet first hour (rows 401-402) and B2 (IB-high short on loud days).
4. **TICK bursts at levels:** an extreme TICK burst at a structural level, the minutes after (exhaustion vs continuation), conditioned on the day type.
5. **TRIN / breadth at the close for the personal account:** very high TRIN or a washed-out advance-decline into the close, the next 1-5 sessions.
6. **Model route:** the breadth features as candidate inputs to the market-state model (`docs/MARKET_STATE_MODEL_PLAN_20261116.md`), judged by out-of-sample improvement against the same model without them, walk-forward, no peeking.

## What already happened (so nothing is re-run blindly)
Row 252: on 2026-05..11 (short history), plain TICK / up-down-volume ON/OFF filters hurt (feeds stopped 11-20); two context leads (calm aggressive volume = fade days, extreme NISS = run days) and fast aggressive volume -> bigger 2h moves are in a FROZEN forward test read 2027-06-03. That forward test must not be contaminated: its window (2026-12-02 onward) is not used here.

## Questions for the reviewer
How would a professional desk actually use these series for NQ intraday? Which of questions 1-6 are naive, which are missing (e.g. lead-lag at the second level, dispersion, the premium / basis), and what would fool us (calculation changes, survivorship in the Nasdaq-100 list, time-of-day seasonality in TICK, multiple testing across many derived features)? Which two questions should go first, and what is the honest chance each finds something tradeable after costs?
