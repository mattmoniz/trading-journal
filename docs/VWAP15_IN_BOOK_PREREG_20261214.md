# Row 571: does the 15-minute VWAP trend rule add to the seat book's 50K race? (before asking for the 2010-2016 vault)

Frozen 2026-12-14 20:31 ET, before any number below is computed. Described only, in-sample, 0 counted tests; one EXPLORE look on already-opened data.

- **Why:** row 503's VWAP trend rule (Zarattini & Aziz 2023) on 15-minute closes made +10.98 a session on NQ 2016-25 (t 2.22, described only, "a lead for its own test"). Its clean check is the NQ vault 2010-03..2016-09, which needs the user's go. Before asking for it: would the rule even help the challenge if it is real? It is in a position from about 09:45 to the close every session, so on NQ it locks out every other seat under the one-trade-per-market rule (`isBusyAcrossFamilies`).
- **Data:** row 503's saved trades (`scratch/edge_plan/authors_other_rules/trades_NQ_VWAP15.parquet`), summed per session and converted with row 509's one conversion `usd_of(pts, adr, now, n_trades)` on row 509's sessions (`scratch/edge_plan/seat_book_today/sessions.parquet`), row 565's gap trades and busy hold, row 570's haircuts.
- **Books (race pass / fail at row 570's FRESH haircut; VWAP15 at a quarter, it has no unseen-month read):** (A) the five as live; (B) VWAP15 in place of the trend seat; (C) the five plus VWAP15 stacked (as if on a second account: the rule cannot sit beside them on one NQ account); (D) VWAP15 alone; its session correlation with the trend seat.
- **Reading:** if neither B nor C raises the FRESH pass share by 2 points or more over A, the vault look is not worth asking for: park it as a paper-log lead. If one does, ask the user for the vault look with its power stated.
- Script `scripts/edge_plan/vwap15_in_book.py`; family / claim `vwap15_in_book_20261214`.
