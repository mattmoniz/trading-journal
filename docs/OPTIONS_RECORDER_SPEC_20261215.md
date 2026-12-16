# Option-chain recorder: what to record, and how it will be tested (PROPOSAL, not built)

Written 2026-12-15 after the user asked: "I'm concerned you're probably missing elements of options data that we would inevitably need once testing proceeded."

Status: PILOT RUNNING since 2026-12-15 11:04 ET (user ~11:00: "Do what you think is most prudent and effective"). Recorder `scripts/options/chain_recorder.py`, cron full chains 09:00, hourly 10:00-15:00 (user 12-15: "recorded hourly to see how it moves") and 16:15; near expiries every 30 min; check 16:35. First full snapshot: 45,602 rows in about 3 minutes, open interest filled SPY 99%, QQQ 99%, SPX 90%, NDX 83%. The outside design critique runs during the pilot week, before any test is pre-registered.
- Free option data has NO history (Yahoo: expired contracts vanish, open interest is today's only; Cboe free files stop 2019).
- So whatever is not recorded from day one is lost for good. That makes this spec the important part.

## Rule 1: store the RAW chain, derive later
Every snapshot is stored as received, append-only (hr-068). Walls, gamma and flip levels are computed FROM the stored raw rows, so a new measure invented in month 3 can be recomputed for months 1-2.

## What one snapshot stores (every contract of every listed expiry)
- Snapshot clock time.
- Per contract:
  - The quote's own last-trade time (Yahoo is about 15 minutes delayed, and illiquid strikes can be hours stale).
  - Underlying root, plus the option root from the contract symbol (SPX monthly AM-settled vs SPXW PM-settled).
  - Expiry, strike, call / put.
  - Bid, ask, last, volume, open interest, Yahoo's implied volatility.
- Market context at the same moment, from our own database (not Yahoo):
  - NQ and ES front-month prices;
  - which contract was front;
  - VIX / VIX9D / VIX1D / VXN.
- A fetch log: requests made, failures, rows per expiry. A thin snapshot is flagged, never silently used.

## What is computed from it (re-computable at any time)
- **Implied forward per expiry** from put-call parity on near-the-money strikes.
  - This gives the exact index-to-futures basis, with no interest-rate or dividend guess.
  - It is also how SPX / NDX strikes map onto ES / NQ prices.
- **Our OWN implied volatility** from the bid-ask midpoint (Yahoo's IV is unreliable on thin strikes).
  - Filters: no-bid strikes, crossed or very wide markets, stale quotes.
- **Greeks per contract:** delta, gamma, vanna (delta change as volatility moves), charm (delta change as time passes).
- **Dealer gamma by strike** under the standard assumption (customers own the puts and sell the calls).
  - Also under at least one alternative assumption, so a result can be checked for depending on the guess.
- **Calibration check:** our daily total gamma vs SqueezeMetrics' free daily GEX. Same sign most days = our assumption matches theirs.
- **Derived levels, all mapped to NQ / ES points:**
  - the largest gamma strikes (call wall, put wall);
  - the zero-gamma "flip" level;
  - the max open-interest strike of the nearest expiry (pin candidate);
  - the expected move from the at-the-money straddle.

## Products and timing
- **Products:**
  - SPX (with the SPXW weeklies and 0DTE) and SPY: map to ES.
  - QQQ and NDX: map to NQ. NDX open interest is patchy on Yahoo, so QQQ carries NQ.
- **Expiries:** all listed. The quarterly and monthly expiries hold the biggest open interest; the 0DTE / weekly ones drive intraday hedging.
- **Snapshots:**
  - 09:00 ET: the new open interest, published overnight; walls known before the open.
  - Every 30 minutes 09:45-15:45: intraday volume, mainly 0DTE, and implied-volatility changes.
  - 16:15: closing state.
  - A pace of about 1 request every few seconds keeps it polite. If Yahoo throttles it, the 09:00 and 16:15 snapshots have priority.
- **Optional second source:** Sierra Get Options for CME NQ / ES futures options, if the user's check shows open interest there. It can also cross-check a few SPX/QQQ strikes.

## What NO free feed gives (stated so nobody assumes it later)
- **Who is long or short each option** (the dealer-side guess above is the workaround).
- **Buy vs sell side of each option trade.**
- **Open-interest changes during the day** (open interest is daily).
- **The past.**

These limits bound what any wall test can claim.

## The tests it feeds (each pre-registered before its first look)
1. **Range:** does a short-gamma open (our gamma at 09:00 below zero, or below the flip) give bigger NQ / ES ranges?
   - Row 577 already shows this on the daily SqueezeMetrics series (0.96 vs 0.82 ADR20, partly VIX).
   - The recorder adds whether OUR intraday version adds anything beyond VIX1D.
   - About 60 sessions for a first read.
2. **Walls as levels:** when NQ / ES first reaches the mapped largest-gamma strike, does it stall or turn more often than at matched control levels?
   - Controls: same distance from the open, same side, random strikes; level-research rules cv-094 / cv-137.
   - Graded with a far-side-stop trade and a placebo, not a hit rate.
   - A few hundred touches: months.
3. **Expiry pin:** on 0DTE days, does price drift toward the max-open-interest strike into 16:00 more than toward a placebo strike?
   - Daily 0DTE gives about 20 a month, so roughly 3 months for a read.
   - Monthly opex is separated out.
4. **Flip level:** is realized volatility higher below the flip than above it, intraday?
5. **Vanna / charm flows** (later; needs the stored volatility surface): after a large implied-volatility drop, or into opex week, do dealer re-hedging flows show up as drift?
- **House rules on all five:**
  - context splits (VIX9D / VIX, VXN, relative volume) beside every result;
  - RTH and Globex judged separately (hr-002; walls set at 09:00 can be tested in the overnight session that follows);
  - judged only on recorded days (forward data).

## Before the first counted look
- **One pilot week:**
  - Check fill rates (missing open interest, stale quotes).
  - Check that the parity-implied forward matches ES / NQ within a few points.
  - Check that our gamma sign tracks SqueezeMetrics.
  - Spot-check strikes against Sierra.
- **Wiring:**
  - Health check plus alarm if a snapshot is missed (no dead ends, hr-001).
  - Context-only display of the levels on the phone (no gate, no orders).
- **Review:** the design gets an outside critique (hr-031) before the build.
