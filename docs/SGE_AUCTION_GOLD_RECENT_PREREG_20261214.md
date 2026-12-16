# Row 564: Shanghai gold benchmark auction rule (row 527), re-read on gold's recent regime with real quote fills

Frozen 2026-12-14 19:00 ET, before any outcome of this run is read.

- **Why:** the gold auction seat (row 536) pays only in gold's big-move regime since mid-2025 (quote-filled +$6.67 a MGC after 2025-05-16, negative before). Row 527 (look 1438) judged the Shanghai auction rule on 2016-04..2025-05-16 only: AM was about +$2.3 a trade gross, so cost sank it. The question is whether the same rule pays in the recent regime. That would fill the overnight NQ/gold slot (21:15 / 01:15 ET).
- **Rule:** unchanged from row 527 and computed by its own functions (`sge_auction_gold.events / causal_fire / trades`, hr-022). Pre-move = price(t) - price(t-15 min). Trade AGAINST it. Fire only if |pre-move| is above the 75th percentile of the previous 250 events (at least 120). Hold 30 minutes; 1 MGC; no stop.
- **Window:** fires dated 2025-05-17..2026-12-08 (the last bar on disk). Earlier events (from 2024-01) serve only as threshold history. This window was ALREADY OPENED once by row 536 (a different rule), so this is an EXPLORE re-look, not a confirmation.
- **Pricing (counted):** real quotes from the GC .scid ticks. Sell at the bid and buy at the ask of the first tick at or after t (entry) and t+30 min (exit), with a lag of at most 60 s. $10 a point (MGC); fee $1.60 a round trip. The contract is the one the stitched bar uses at t. Bar-priced net (the row 527 method) is also printed.
- **Counted test:** per auction (AM, PM), the one-sided HAC mean of quote-filled net > 0, Holm over 2 at 0.10, and a positive sign in both halves (split at 2026-01-01).
- **Verdict:** at most LEAD, because the data was already opened. LEAD -> a forward paper log (overnight slot) plus a leads card; no seat without the user's word. NOT SHOWN -> parked (this is not a co-025 null: the window was opened before).
- **Described:** 15 / 60 min exits, the same trade WITH the pre-move, a random-direction placebo, context splits (VIX9D/VIX stress, VIX level, 15-minute relative volume before the event; row 529's functions), and by quarter.
- Script: `scripts/gold_crude/sge_auction_recent.py`; family / claim `sge_auction_gold_recent_20261214`.
