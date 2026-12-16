# Row 572: does the index that money is rotating into trend better that day?

Frozen 2026-12-14 21:21 ET, before any number below is computed. Described, in-sample (2016-09..2025-05-16, already opened), 1 counted test; one EXPLORE look.

- **Why:** the user (2026-12-14 ~21:20): as money moves from one sector to another, can the system pick that up and be ready? Inside our prop markets the rotation shows as which index (Nasdaq 100 / S&P 500 / Russell 2000) has led over recent weeks. Mechanism: flows that rotate into a group arrive over weeks (fund allocation, momentum funds), so the leading index's sessions should carry more one-way flow, which is what the trend rule (row 500) earns on.
- **Leader:** at each session, the index with the highest trailing 20-session return among NQ / ES / RTY, from daily RTH closes of the stitched front contract (`scratch/quant/roll/stitched_1m_*.parquet`), using sessions BEFORE the day only; a roll day's return is dropped (contracts differ), not bridged.
- **Trade results:** the trend rule's saved per-session nets, NQ and ES (`scratch/edge_plan/noise_band_momentum/daily_*.parquet`, 1 micro, after cost) and RTY (`scratch/edge_plan/russell_trend_rules/daily_NOISE_BAND.parquet`, 1 M2K). Each index's nets are divided by that index's own sd so the three are comparable.
- **Counted test (one-sided, day-blocked):** within each index, mean z on leader days minus non-leader days, pooled over the three (each session-index pair once), > 0. PASS at p <= 0.10 with every index's own difference > 0.
- **Beside (described):** dollars on 1 MNQ if the seat traded NQ only on NQ-leader days vs every day; each index alone; halves 2016-20 / 2021-25; the count of leader days per index. Context splits per the standing rule are not available on these saved series (no VIX columns): stated, not computed.
- **Reading:** PASS -> a rotation filter for the trend seat goes to its own held-back check (vault, user's go) before any wiring. NOT SHOWN -> parked (null 1), and the answer to the user is that rotation does not show in which index trends that day.
- Script `scripts/edge_plan/rotation_trend.py`; family / claim `rotation_trend_20261214`.
