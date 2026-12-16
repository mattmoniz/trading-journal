# Row 569: the one look at silver's monthly-level lead (row 560) on the held-back months

Frozen 2026-12-14 19:26 ET, before any sealed bar is read. The user's go, 2026-12-14 ~19:21 ET: "Yes spend silvers back months".

- **Rule (row 560 = gold's frozen rule, unchanged):** the first pit-hours touch (08:25-13:25 ET) of a monthly level the month has not traded yet, traded WITH the move to the 13:25 settlement, 1 SIL, net of $11.60. It is computed by stage M's own functions, with silver registered by `stage_m_si` (hr-022).
- **Window:** trades dated 2025-05-17..2026-07-31. Bars are read from 2025-03-01, for the levels and ADR20. Each month is scanned from its first day, so a level already traded on May 1-16 is not "fresh". Trades before 2025-05-17 belong to row 560's window and are dropped. The sealed year 2025-05-17..2026-06-14 is spent through `spendSealedLook()`. 2026-06-15..2026-07-31 gets an EXPLORE look (row 560's recent window starts 2026-08). It is read as one result.
- **Counted (1 test):** `stage_e.test` on the fresh trades (row 560's own statistic): mean per day > 0 and p <= 0.05. HELD UP = both; NOT TOLD APART = same sign, p > 0.05; REVERSED = mean <= 0.
- **Power before the look (stated to the user):** about 15-20 trades. sd $237 a trade gives a standard error of about $55-60, so the chance of HELD UP if the true edge is row 560's +$31 is about 15%. The likely outcome is NOT TOLD APART; the look adds a sign, not proof.
- **Check first (cv-111):** this exact code on row 560's window must reproduce its saved fresh count and net (219 trades, +$31.16) as a separate passing command.
- **Described beside, no verdict:** the gold-same-day split (row 560's post-hoc "metals break together" version: silver trades on days gold's own rule fires the same way); both sub-windows; by month.
- **Next:** HELD UP -> a seat design for the user (SIL on the Lucid list and the fee to confirm, plus a stop design: sd $237). NOT TOLD APART -> the forward paper log (row 560) decides. REVERSED -> the paper log keeps running, with a note.
- Script `scripts/gold_crude/silver_month_held_back.py`; family / claim `gold_rule_silver_held_back_20261214`.
