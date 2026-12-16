# Does the closing-auction push give back after 16:00? (register row 525)

**Frozen 2026-12-14 09:25 ET, before any signed outcome.** Family / claim `close_auction_giveback_20261214`. Script `scripts/edge_plan/close_auction_giveback.py` (sha256 prefix 39082b37773ab709, self-test 5/5). The challenge; the user 2026-12-14: a portfolio of reliable trades, each in its own part of the day. The 16:00-17:00 slot is empty and ends before the prop account's 16:59 flat time.

## 1. Why

Row 519's gap reversal works at the stock OPEN auction: queued orders cleared in one print overshoot and give back. The stock CLOSE auction does the same with market-on-close orders, and index futures keep trading after it. If the 15:50-16:00 push into the close is stretched, it should give back over the next minutes. Rows 361 / 400 traded the push itself (with the day, 15:50-15:59); row 495 read 16:45-16:59; nothing here read 16:00-16:15.

## 2. Rule (fixed now)

Signal at 16:00: push = close of the 15:59 bar - close of the 15:49 bar (known at 16:00; cv-118). Range = mean cash-hours high-low of the prior 20 sessions. Fire when |push| / range is above its own 75th percentile over the previous 250 sessions (at least 120): about the biggest quarter of pushes, about 60 a year. Side against the push. Entry: the open of the 16:00 bar. Exit: the close of the 16:14 bar (the 16:15 price). No stop. 1 MNQ / 1 MES (cost from the spec). Single-contract days only. 2016-09-09..2025-05-16.

## 3. Counted

Two one-sided tests, mean net dollars a trade, Newey-West, Holm 0.10: NQ, ES. PASS = Holm <= 0.10, mean > 0, both halves (split 2021-01-01) > 0; LEAN = raw p <= 0.10 with the same two; else NOT SHOWN. Beside: exits 16:05 / 16:30 / 16:55; long vs short; by year; small pushes (non-firing days) as a control; random-side placebo.

## 4. Unsigned counts

NQ 519 fires (45-74 a year), spread 47 dollars a trade, finds 5.14 a trade. ES 520 fires, spread 31, finds 3.38. Well powered; the hurdle is cost (2.00 / 3.50 a trade). Claude's odds before the look: about 3 in 10.

## 5. Next

PASS / LEAN: Leads card + paper log the same session; pass-odds check; Sim1 seat on the user's word (it sits right after the close rule's 15:50-16:00 seat). NOT SHOWN: parked with an autopsy (null 1).

## 6. RESULT (look 1436, run 2026-12-14 09:25 ET, exit 0): NOT SHOWN on both

NQ -0.57 net a trade on 1 MNQ (n 519, t -0.27; halves -2.09 / +0.78; before cost about +1.43); ES -1.66 on 1 MES (n 520, t -1.09; before cost about +1.84). Other exits worse (16:05 / 16:30 / 16:55: NQ -4.0 / -6.2 / -6.3). Small pushes -2.9 / -3.3. **Autopsy:** the closing push gives back a little in 15 minutes, less than one tick a side; no trade at retail cost. Null 1 (co-025).
