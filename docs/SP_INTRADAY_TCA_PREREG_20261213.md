# The S&P 500 Dynamic Intraday TCA Index: does ES move with its forced trades? (register row 496)

Frozen 2026-12-13 17:21 ET, before any signed outcome was read. Script `scripts/edge_plan/sp_intraday_tca.py` (self-test 8 of 8). Family / claim `sp_intraday_tca_20261213`.
One look, history only (to 2025-05-16).

## 1. Source and mechanism
- The user supplied the S&P Dow Jones Indices methodology PDF on 2026-12-13 (Claude's reader was refused by the site). Read first-hand.
- **Who:** hedgers of annuities linked to the index (launched 2023-08-14; used by several insurers; assets not published) hold E-mini S&P 500 futures.
- **When (New York):** 13 windows a day. The signal is a price average 09:50-09:55, 10:20-10:25 ... 15:20-15:25 and 15:30-15:45; the trade is a 15-minute average starting 10:00, 10:30 ... 15:30, and 15:50-16:05.
- **Which way:** weight = min(250%, 15% / volatility x Trend Factor). The Trend Factor starts each day at 1 and moves up to 33% a window WITH the move since yesterday's last execution, once that move is beyond 0.8% plus a decayed 22-day spread; it lives between 0 and 2 and is set back to 1 at the last window. A trade happens only when units would change by more than 10%, at most 10% of the index per window and 60% at the last.
- So on trend days the hedger trades WITH the day in the half-hour windows and UNWINDS at 15:50-16:05. The size is known 5 minutes before each execution starts.
- No scheduled early-close day trades.

## 2. The rebuild and its approximations
The index is walked window by window from ES 1-minute bars (2016-10 on; 260 windows of warm-up; measured from 2017-06). Approximations: the variance adjustment factor (0.8-1.2) is set to 1; fees ignored; roll days carry no trend signal; the gearing is read as (|move| / threshold - 1) / 1.5%, held to [0, 1]; the decay as 0.5^(3/22).
Outcome-free counts, live years 2023-08-14..2025-05-16: 74 closing trades (70% buys; median size 37% of the index, a quarter at the 60% cap), half-hour trades on 135 days, 53 trend days.

## 3. Two counted tests (one-sided, with the flow; Holm over 2)
For each execution: x = (dose / 10%) x (ES move from the first bar's open to the last bar's close of the 15-minute execution, as a share of ADR20), summed per day.
- **A, the half-hour windows (1-12), live years.**
- **B, the closing window 15:50-16:05, live years.**
- SHOWN: Holm p <= 0.05 and one MES with the flow (executions of at least 5% of the index, 3 dollars a round trip) above zero. LEAN: raw p <= 0.20 and money above zero. Else NOT SHOWN.
- Beside them: the same measures BEFORE the product existed (2017-06..2023-08-11; the rule run on years when nobody traded it) and live minus before; closing unwinds by side; large unwinds (20% or more).

## 4. Power and odds, said before
- Spreads (no means read): day sums sd 0.33 (A, 135 days) and 1.04 (B, 74 days). A finds about 0.07 per day-sum 4 times in 5; B about 0.30, i.e. about 0.08 of ADR20 per 37%-of-index unwind: only a large effect would be seen at the close.
- A real flow must be read as live MINUS before: trend days carry ordinary momentum or reversal of their own.
- **Claude's odds:** A SHOWN 10 in 100, LEAN 20; B SHOWN 8, LEAN 20. Assets are unknown and the live sample is 21 months.

## 5. What each outcome leads to
- SHOWN / LEAN with live above before: the held-back months (2025-05-17 on, where the product is larger) on the user's go, then paper on MES.
- Positive in both eras alike: it is the day's own behaviour, not this product; compare with rows 259 / 361 and park.
- NOT SHOWN: parked; not a powered null at the close.

## 6. Result (post-freeze; nothing above was changed)
Look 1378, 2026-12-13 about 17:21 ET (`scratch/edge_plan/sp_intraday_tca/result.json`). NOT re-derived by a second method (a single script's numbers; the conclusion is a null on the product).

**No trace of this product's trades. A: NOT SHOWN. B: LEAN by the letter of the rule, but the same or stronger before the product existed, so by section 5 it is the day's own behaviour. PARKED.**
- **A, half-hour windows, live (440 executions on 135 days):** +0.004 per day (t 0.15, p 0.44; Holm 0.44). One MES with the flow: -5.04 dollars a trade (430 trades). Before the product: +0.017 (t 1.43), -1.80 dollars. Live minus before -0.012 (p 0.64).
- **B, closing window 15:50-16:05, live (74 unwinds):** +0.116 (t 0.97, p 0.16; Holm 0.32). One MES: +1.91 dollars a trade (72), 51% winners. Before the product (274 unwinds): +0.148 (t 2.42), +4.31 dollars. Live minus before -0.031 (p 0.59).
- Closing by side, live: sells after up days +0.246 (22, t 1.15; money -3.51); buys after down days +0.061 (52, t 0.42; money +4.30). Unwinds of 20% or more: +0.168 (52, p 0.08), +1.45 dollars.
- Reading: ES does lean against a trend day in 15:50-16:05 (the sign row 361 saw on NQ), in the years before this index as much as after. It is 1 to 1.5 points on one MES, a few dollars after cost, on about 45 days a year.
- Against the odds said before: NOT SHOWN / LEAN-without-a-product-effect was the expected outcome.

**Next step:** parked. The held-back months are not requested: there is no live-above-before gap to confirm. The rulebook and the rebuild script stay as a tool (the index's daily trade sizes can be computed for any day).
