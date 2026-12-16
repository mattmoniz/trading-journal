# Row 570: the trimmed seat book: which of the five MNQ/MES index seats to keep for the 50K race

Frozen 2026-12-14 19:51 ET, before any number below is computed. Described only, in-sample, 0 counted tests; one EXPLORE look on already-opened data (row 509's saved sessions + row 565's gap trades).

- **Why:** the user asked (12-14 ~19:45) "What about the other setups we have wired live??" after the ~30% per-attempt pass estimate. That estimate is row 565's quarter-edge race of five index seats (trend seat nb, strong open so, close rule vcc, opening-range break oob, gap reversal gap). Promised: a trimmed book (only seats whose edge survives on months they were not chosen on; less swing per dollar of edge) and its odds.
- **Data / conversion:** unchanged from row 565 (`scratch/edge_plan/seat_book_today/sessions.parquet`, with-drops columns, today's dollars at cash-hours ADR20 651.2; gap trades from `seat_book_gap.gap_points()`; the busy hold zeroes so and oob on gap days only when the gap seat is in the book).
- **Two haircut scenarios, fixed here per seat before running:**
  - QUARTER (row 509's): every seat's mean cut to a quarter.
  - FRESH (each seat at what its own unseen-month evidence supports): nb at 0.19 x its mean (row 502: +8.50 a session on the held-back months vs about +45 in-sample); so at NO edge (row 358 / leads map: held to 2025-05 only, flat-to-small-loss after); vcc, oob, gap at a quarter (no fresh-month read of their own on NQ; row 400's MES read was flat in its sealed year).
- **Run:** all 31 non-empty subsets of the five seats, race pass / fail / undecided under both scenarios. Printed: the full five, the subset with the highest FRESH pass-minus-fail, and every single seat alone. Choosing the best of 31 subsets is itself a selection on in-sample sessions: the best line is labelled as an upper bound, not a forecast.
- **Not modelled:** the non-index roster seats (break and run, grind-up, expiry week, gold, crude): no saved per-session series in this book; gold / crude are not confirmed as Lucid-tradeable.
- Script `scripts/edge_plan/trimmed_book.py`; family / claim `trimmed_book_20261214`.
