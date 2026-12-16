# Gold's pre-auction slip, split by the four-hour move into it (register row 541)

Frozen 2026-12-14 13:08 ET, before any outcome was read. Scripts `scripts/gold_crude/gold_auction_premove.py` + `scripts/edge_plan/clock_step.py` (combined sha edeebd17bb0883dc, selftest 5/5), family / claim `gold_auction_premove_20261214`, ONE EXPLORE look, 1 counted test. Asked by the user 2026-12-14 ("keep digging").

## Why
Row 536's trade (short 10:25 -> 10:30 London) is real. But at its 2016-25 average it is under the $5.30 cost of a market order; it pays only at its 2025-26 size (look 1455). If the slip is concentrated on one kind of day, those days could pay at any regime. Mechanism: producers and central banks sell at the fix, and more metal may be offered into strength. A rally into the auction could therefore deepen the slip, or a fall could, if dealers pre-hedge buyers. The split is by the move from 06:20 to 10:20 London, known before the 10:25 entry. This is a way to make a proven trade cheaper to run, not a new idea.

## Rule
- x = (P[10:25] - P[10:30]) / ADR20, pre = (P[10:20] - P[06:20]) / ADR20, London clock; P[T] = close of the bar that started at T-1 minute (row 497's `price_at`); London holidays dropped.
- **PICK (described):** 2011-03-01..2018-12-31, the half (pre > 0 UP, or pre <= 0 DOWN) with the larger mean x.
- **CHECK (1 counted test):** 2019-01-01..2025-05-16, mean x on the picked half minus the other half > 0, one-sided Welch p <= 0.05. These years were read for the UNsplit trade only (row 513).

## Beside
- Thirds of pre; the picked half with a big vs small |pre|; all days.
- $ per MGC at today's ADR20 on the picked half vs all days, against the $5.30 cost; by year.
- Context splits on the picked days (stress, VIX level, relative volume).

## Counts (read before freezing)
- Pick 1,976 days (896 up / 1,080 down); check 1,608 (843 / 765). SD of x 0.033.
- The check finds a 0.0041 ADR20 difference at 80% power, about the size of the whole effect (0.0045). So only a split that concentrates most of the slip on one side will show.

## Odds and next
About 20%.
- **PASS:** the seat would gain a filter only on the user's word, after a held-back look at the split (another sealed spend, the user's go).
- **NOT SHOWN:** the seat stays unfiltered; parked (null 1).

## RESULT (2026-12-14 13:08 ET, look 1457, `scratch/gold_crude/auction_premove/result.json`)
- **Pick (2011-18):** UP +0.0045 ADR20 (t 3.9, n 896), DOWN +0.0048 (t 4.6, n 1,080). DOWN picked by a hair.
- **CHECK (2019-25): NOT SHOWN.** DOWN +0.0043 (n 765) vs UP +0.0046 (n 843); difference −0.0003 (t −0.19).
- The slip is the same on every kind of morning: pre-move thirds +0.0053 / +0.0037 / +0.0043, each t above 3. That is robustness, not a filter.
- Money at today's ADR20 (113): +$5.05 gross a micro (2019-25 average) vs the $5.30 measured cost, just under break-even.
- By year (picked half): 2019 +0.0010, 2020 +0.0084, 2021 +0.0071, 2022 +0.0047, 2023 +0.0029, 2024 +0.0028, 2025 (to May) +0.0005. The held-back months that followed were +0.0119.
- Post hoc (described): relative volume in the 15 minutes before, high +0.0057 vs low +0.0030 on the picked half. Not chased.
- **Verdict:** parked (null 1). The seat stays unfiltered.
