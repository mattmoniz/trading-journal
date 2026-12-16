# Row 568: the one look at silver's auction lead (row 557) on the held-back months

Frozen 2026-12-14 19:23 ET, before any bar after 2025-05-16 is read. The user's go, 2026-12-14 ~19:21 ET: "Yes spend silvers back months".

- **Rule (row 557, unchanged):** short 1 SIL 11:55 -> 12:00 London (the last five minutes before the 12:00 London silver auction), London business weekdays. x = (P[11:55] - P[12:00]) / ADR20 on SI, from the same functions (`silver_auction_last5.table / xof`, `gold_clock_times.adr20`, `clock_step.table`; hr-022).
- **Window:** 2025-05-17..2026-12-14 (the forward paper log starts 2026-12-15). The sealed year 2025-05-17..2026-06-14 is spent through `spendSealedLook()`. 2026-06-15..2026-12-14 gets an EXPLORE look. Both are read together as ONE result, as gold's row 536 did.
- **Counted (1 test):** mean x > 0 and one-sided stationary-bootstrap p <= 0.05 (`clock_step.stat`, row 557's own statistic). HELD UP = both; NOT TOLD APART = same sign, p > 0.05; REVERSED = mean <= 0.
- **Power before the look:** sd 0.0393 ADR20 (row 557 counts) over about 390 days gives an 80% MDE of 0.0050. That is about 93% power at row 557's 2019-25 size (0.0062) and above 99% at its full-period size (0.0074).
- **Check first (cv-111):** run this exact code on 2019-01-01..2025-05-16 as a separate passing command. n and mean must equal row 557's saved "2019-2025" half (1,604 days, 0.0061880). The code hash is recorded, and the spend refuses a changed hash.
- **Described beside, no verdict:** both sub-windows; by quarter; net of the assumed $11.60 cost with market orders on bar prices; the REAL quote-filled dollars from the SI .scid ticks (sell the bid at 11:55:00, buy the ask at 11:59:55 London; `scripts/quant/quote_fills.py`, fee $1.60); context splits (`clock_step.context`).
- **Next:** HELD UP -> the leads card stays + a Sim1 seat design (like gold's), orders only on the user's word, after the SIL fee and spread are confirmed. NOT TOLD APART -> the paper log decides. REVERSED -> the paper log stops; parked.
- Script `scripts/gold_crude/silver_auction_held_back.py`; family / claim `silver_auction_last5_held_back_20261214`.
