# The gap reversal, unchanged, on the Russell (register row 523)

**Frozen 2026-12-14 09:21 ET, before any signed outcome.** Family / claim `russell_gap_reversal_20261214`. Script `scripts/edge_plan/russell_gap_reversal.py` (self-test 4/4; a wrapper with no rule logic, as row 517's). The challenge; the user 2026-12-14: a portfolio of reliable trades, each with its own place.

## 1. Why

Row 519's gap reversal passed on NQ and ES. Its mechanism (the stock market's opening auction clears all overnight orders at once; after a big gap the opening print is stretched and partly gives back in the first half hour) applies to every stock index. The Russell micro (M2K) is on the prop list. A pass here is a second, independent market for the same 09:30 slot and backs up row 519 without spending its held-back months.

## 2. Rule

Row 519's, unchanged (its own functions): gap = 09:30 open / prior 16:00 close (same contract) - 1; trade against it from the 09:30 open to the 10:00 price, no stop. T1: |gap| > 2%. T3: |gap points| / ADR20 above its trailing 250-session 95th percentile (at least 120). 1 M2K ($5 a point, 2.00 a round trip from the spec). Sessions 2017-06-08 (the Russell's first explore day, as row 517) .. 2025-05-16.

## 3. Counted

Two one-sided tests, mean net dollars a trade, Newey-West, Holm 0.10: T1 and T3. PASS = Holm <= 0.10, mean > 0, both halves (split 2021-01-01) > 0; LEAN = raw p <= 0.10 with the same two; else NOT SHOWN. Beside: the 09:35 entry, the live-realistic version (gap read on the 09:29 close, entry at the 09:30 open; row 521), random-side placebo, by year.

## 4. Unsigned counts (`scratch/edge_plan/russell_gap_reversal/counts.json`)

T1: 71 trades (2020: 39; none 2017-2019), spread 71 dollars, finds 21 a trade. T3: 115 trades (8-24 a year), spread 60, finds 14 a trade. Claude's odds before the look: T3 shows about 45 in 100, T1 about 35.

## 5. Next

PASS / LEAN: Leads card note + the paper log extended to the Russell; a Sim1 M2K seat on the user's word (the NQ seat's code with a root switch). NOT SHOWN: parked with an autopsy (null 1); the NQ seat stays.

## 6. RESULT (look 1433, run 2026-12-14 09:21 ET, exit 0): NOT SHOWN on both, same direction as NQ but too small to tell

| | n | Net a trade (1 M2K) | t | Holm | Halves | 09:35 entry | Live-realistic | Random sides at or above |
|---|---|---|---|---|---|---|---|---|
| T1 2% | 71 | +10.99 | 1.12 | 0.26 | +8.63 / +13.86 | +0.23 | +9.27 (n 68) | 6.8% |
| T3 range-sized | 115 | +7.49 | 1.03 | 0.26 | +11.75 / +3.85 | +3.10 | +6.38 (n 114) | 4.2% |

**Reading:** the Russell leans the same way as NQ and ES (both halves positive, beats most random-side draws) but the gain is a third of what the test could tell apart. Null 1 (co-025); no M2K seat. Mild support for row 519's mechanism, not a replication. **Autopsy:** the Russell's gaps give back less in the first half hour; its 2% days are mostly 2020.
