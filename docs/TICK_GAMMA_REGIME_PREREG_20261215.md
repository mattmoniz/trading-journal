# Does the dealer-gamma regime decide what a TICK extreme means? (pre-registration)

Frozen 2026-12-15 10:39 ET, before any outcome of this rule was read. Asked by the user at about 10:35: "Can we cross reference it with tick and trin data, the sort of fine patterns there in underlying gamma walls at the cash index level".

## Why
- Rows 405-407 found that NYSE TICK / TRIN forecast how BIG the next minutes are, but not which WAY. In row 407 the TICK-direction idea leaned but did not pass.
- One mechanism predicts exactly that pooled null:
  - When dealers are net LONG gamma (positive GEX), their hedging sells rallies and buys dips. A burst of buying across the stock market (a TICK extreme) should then fade.
  - When dealers are net SHORT gamma (negative GEX), they hedge in the direction of the move. The same burst should carry on.
  - Pooled together, the two cancel.
- The forced trader: the option dealer re-hedging delta.

## Data
- **NYSE TICK by the minute:** `scratch/breadth/minutes_TICK-NYSE.parquet` (Sierra, 2016-04..2025-05-16; row 405 checks).
- **Daily S&P dealer gamma (GEX):** SqueezeMetrics `DIX.csv`, 2011-05..2026-12-14, downloaded 2026-12-15 to `scratch/downloads/squeeze_dix_20261215/`.
  - A session uses the GEX of the last date BEFORE it (the prior close), so the read is causal.
  - GEX is an estimate: it assumes which side dealers hold. That limit is stated, not tested.
- **NQ:** `stitched_1m_NQ.parquet` with `gold_clock_times.price_at` (causal), ADR20 from `gold_clock_times.adr20`.

## Rule
- **Regime of the session:** AMPLIFY if the prior GEX < 0, DAMP if the prior GEX > 0.
- **TICK extreme** (thresholds from a rolling distribution, hr-003):
  - U = the 97.5th percentile of RTH minute TICK highs over the prior 20 sessions.
  - L = the 2.5th percentile of RTH minute TICK lows over the prior 20 sessions.
  - Event: the FIRST minute between 10:00 and 14:59 ET whose high >= U (side +1) or whose low <= L (side -1).
  - At most one event per side per session.
- **Outcome:** continuation = side x (P(t+31 min) - P(t+1 min)) / ADR20.
  - t = the event minute's start.
  - P(t+1) is the first price known after the minute closes.
- **Day score:** the mean continuation of that session's events.

## Counted test (ONE, one-sided, alpha 0.10)
- Window C = 2021-01-01..2025-05-16.
- mean day score (AMPLIFY) - mean day score (DAMP) > 0, by Welch t on day scores.
- Verdicts:
  - PASS = p < 0.10 with the difference > 0.
  - LEAN = difference > 0, not significant.
  - NOT SHOWN = otherwise.

## Described beside (not counted)
- **Each regime's own mean:**
  - Does DAMP reverse (< 0)?
  - Does AMPLIFY continue (> 0)?
  - Dollar versions on 1 MNQ: with the TICK on AMPLIFY days, against it on DAMP days, 30-minute hold, no stop, $2 cost.
- **Window D (2016-04..2020-12)** first; halves of C.
- **The obvious confound, volatility:**
  - Negative-GEX days are mostly high-VIX days.
  - So the same difference is also shown inside the high-VIX half only (prior-close VIX above its trailing 250-day median).
  - And split by GEX tercile.
- **Range check:** NQ RTH range / ADR20 on AMPLIFY vs DAMP sessions.
- **Context splits (house rule):**
  - VIX9D / VIX stress;
  - VXN level;
  - relative NQ volume of the 30 minutes before the event vs the same clock over the prior 20 sessions.
- **Power (MDE at 80%)** from D, printed before C.

## Not read
- 2025-05-17 onward (TICK ends 2025-05-16 anyway). The held-back GEX months stay for a forward check.

## Session (hr-002)
- NYSE TICK exists only in cash hours.
- Recorded as 'does not apply overnight' by construction.

## After
- **PASS:** the gamma regime becomes a context read on the phone and a candidate gate for the TICK-direction idea, then a forward paper log. No orders without the user's word.
- **LEAN:** watch list.
- **NOT SHOWN:** parked (one null).
