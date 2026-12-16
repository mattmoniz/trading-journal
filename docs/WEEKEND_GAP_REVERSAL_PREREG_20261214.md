# The weekend reopen gap, traded against, 18:01 to 20:00 (register row 524)

**Frozen 2026-12-14 09:23 ET, before any signed outcome.** Family / claim `weekend_gap_reversal_20261214`. Script `scripts/edge_plan/weekend_gap_reversal.py` (sha256 prefix 53eb14f77cb1055a, self-test 5/5). The challenge; the user 2026-12-14: a portfolio of reliable trades, each owning its own part of the day; the overnight slot is empty (rows 506, 511, 512 not shown).

## 1. Why

Row 519's gap reversal works at the stock open because a pile of queued orders is cleared at once and the opening print overshoots. The Sunday 18:00 reopen (and the reopen after a holiday) clears a whole weekend of orders on a thin evening book: the same mechanism, bigger queue, thinner book.

## 2. Rule (fixed now)

- Reopen = the first bar of a session whose previous bar is more than 24 hours earlier, same contract (weekends and holidays). Prior close = that previous bar's close (normally Friday's 16:59 bar).
- Signal at 18:01: gap = the 18:00 bar's close minus the prior close (known at 18:01; cv-118). Range = mean full-session high-low of the 20 sessions before.
- Fire when |gap| / range is above its own 75th percentile over the previous 52 reopens (at least 26): about the biggest quarter of reopen gaps, about 12 a year.
- Side: against the gap. Entry: the open of the 18:01 bar. Exit: the close of the 19:59 bar (the 20:00 price). No stop. 1 MNQ / 1 MES, cost from the spec.
- Sessions: 2016-09-09..2025-05-16 (nothing later).

## 3. Counted

Two one-sided tests, mean net dollars a trade, Newey-West, Holm 0.10: NQ, ES. PASS = Holm <= 0.10, mean > 0, both halves (split 2021-01-01) > 0; LEAN = raw p <= 0.10 with the same two; else NOT SHOWN.
Beside: exits 19:00 / 21:00 / 23:59; long vs short; by year; the same trade on the non-firing reopens (small gaps) as a control; random-side placebo.

## 4. Unsigned counts (`scratch/edge_plan/weekend_gap_reversal/counts.json`)

NQ: 457 reopens, 111 fires (4-20 a year), spread 97 dollars a trade, finds 23 a trade. ES: 455 reopens, 110 fires, spread 62, finds 15. Claude's odds before the look: about 3 in 10 that either shows.

## 5. Limits

- The house rule cv-055 keeps the level-touch detector out of Sunday 18:00..Monday 09:30; a seat here would need the user's word for its own exception (as the gap seat got for 09:30).
- The evening book is thin; one tick a side may understate cost at 18:01 (each extra tick a side costs 1.00 more a trade on MNQ, 2.50 on MES).

## 6. Next

PASS / LEAN: Leads card + paper log the same session; pass-odds check; Sim1 seat on the user's word. NOT SHOWN: parked with an autopsy (null 1).

## 7. RESULT (look 1434, run 2026-12-14 09:24 ET, exit 0): NOT SHOWN on both

NQ +2.45 net a trade on 1 MNQ (n 111, t 0.32, Holm 0.75; halves -5.43 / +8.45; random sides at or above 32%); ES -4.80 on 1 MES (n 110, t -0.79; halves -11.95 / +1.17). Other exits 19:00 / 21:00 / 23:59 the same (NQ +0.5..+5.6, ES -2.8..-5.5); small gaps -3.54 / -2.10. **Autopsy:** the futures never stop for a weekend-sized queue to pile into one print the way the stock open does; the Sunday reopen does not overshoot in a way that pays back within hours. Null 1 (co-025). The overnight slot stays empty.
