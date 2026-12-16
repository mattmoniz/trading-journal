# Prereg: a whole-book daily loss stop in the 50K race (register row 580)

Frozen 2026-12-15 11:46 ET, before any run. Described, in-sample, 0 counted tests. Family / claim `book_daily_loss_stop_20261215`. Script `scripts/edge_plan/book_daily_loss_stop.py`.

## Why
Row 579: the live one-MNQ-position rule lowered the FAIL share (69.7% -> 66.7%) by cutting the swing, not by adding money. So the race is decided by the left tail of bad days. A live $1,000 realized daily loss limit already exists on the MNQ+MES bucket (`dllGate.js`, TRADE_PREVENTION_REGISTER row 'Daily loss limit'), but the race model (session sums) has never applied it. Question: does the live $1,000 stop change the race, and would a tighter stop lower the fail share without costing the pass share?

## Machinery (reused)
- Row 579's sessions and walk (`one_position_rule_book.build()`, `walk(..., cap=)`), with the LIVE one-position rule (book B).
- Cap: once the kept trades that have EXITED before an entry bar sum to <= -cap, that entry and every later one that day is skipped. An open trade is never cut, as live.
- FRESH haircuts and `CB.run_race`, NQ 2016-10-10..2025-05-05.

## Grid (frozen; scaled to the book's own spread, hr-003)
- cap = k x sd, where sd = the no-cap book-B session sd (row 579: $500), for k in {0.5, 1.0, 1.5}.
- Plus the live $1,000 cap and no cap.
- Five rows in all; no other cap is run.

## Gate
- No cap must reproduce row 579's book B exactly (30.6% / 66.7%).

## Reading (frozen)
- A cap "helps" only if its FRESH pass share is >= the no-cap share AND its fail share is lower by >= 2.0 points.
- Report the best such cap, and also its two neighbours (hr-045: a lone best cell is suspect).
- The live $1,000 row is reported as "what the live rule already does".
- Nothing is switched on the result. A change to the live DLL is a trade-prevention change (hr-073): it needs the register read, the combined B0 replay, and the user's word.

## Beside (not counted)
- How many sessions the cap bites.
- The dollars skipped after a bite, split into the trades that would have won and those that would have lost.
- The bite share by prior VXN tercile.
