# Gap reversal seat: the one held-back look (register row 535)

Frozen 2026-12-14 10:56 ET, before any bar after 2025-05-16 was read for this rule's result. The user's go, 2026-12-14: "Go ahead on the heldback looks". Script `scripts/edge_plan/gap_reversal_held_back.py` (sha 172572b9196fc3c1), family / claim `gap_reversal_held_back_20261214`.

## Rule (the live Sim1 seat's, unchanged)
- Fire when row 519's T3 fires (|gap points| / ADR20 above its trailing 95th percentile) OR T1 fires (|gap| > 2%).
- Trade against the gap: in at the 09:30 open, out at the 10:00 price (close of the 09:59 bar), 1 MNQ, $2 a point, $2.00 a round trip, no stop.
- The seat's 0.75 x ADR20 safety stop (300+ points) is not simulated. It is far outside a 30-minute hold's usual range.
- Every piece is row 519's own function. The held-back bars come from row 502's audited loader, with the end pinned.
- The live seat uses a frozen cut (1.1429) only because its live bar store is short. Here the trailing cut is computed causally from the bars, which is row 519's definition.

## Window
- Sessions 2025-05-17..2026-12-11, end pinned. Bars from 2024-03-01 serve ADR20 and the trailing cut only.
- The sealed year (2025-05-17..2026-06-14) is spent ONCE (`spendSealedLook`). The months after it are logged as a second look, read together with it as one result.
- Already seen, stated: the seat's live reader reads bars from 2026-10-01 for history (no outcome); no trade outcome in the window has been read.

## Counted (1 test)
NQ, mean net $ a trade, one-sided Newey-West p (row 519's `one`).
- **HELD UP ON ITS OWN:** p <= 0.05 and mean > 0.
- Otherwise, in this order:
  - **CLEARLY NEGATIVE:** the 90% block-bootstrap interval of the mean $ is wholly below 0.
  - **WEAKER THAN ITS HISTORY:** the 90% interval of the gross result in ADR20 units is wholly below the history figure, 0.0780 ADR20 (the union rule, 2016-09..2025-05, printed by `check`).
  - Else **NOT TOLD APART**.

## Beside (no verdict)
- ES on 1 MES, same statistic.
- T1 only and T3 only.
- The 09:35 entry.
- The sealed year and the months after, separately.
- Random-side placebo.
- Every trade listed.
- Context (described): stress (VIX9D/VIX), VXN (VIX for ES), pre-open 09:00-09:29 relative volume (row 529's functions).

## Check stage (cv-111), run before the spend
Look 1446, old data 2023-10-25..2025-05-16:
- **Equality:** T1 13 / T3 32 NQ trades, and T1 10 / T3 31 ES trades, all equal to row 519's functions on its own full-history load. NQ T1 is also equal to row 519's saved trade file.
- **History of the union:** 148 NQ trades, +$33.02 net a trade, SD $154.
- **Power on the held-back window:** about 27 NQ trades, standard error about $29. Chance of HELD UP if the edge is as measured / half / none: **30% / 14% / 5%**. ES: 9% / 7% / 5%.
- So this look is mainly a guard against a clearly negative or much weaker result. It will rarely confirm.

## What each outcome leads to
The seat runs on Sim1 regardless: no money at risk, and the user decided 09:30 firing.
- **HELD UP:** labelled confirmed; size questions may be raised with the user.
- **NOT TOLD APART:** labelled 'not confirmed on its own'. The forward paper log (row 520) decides at 30 range-sized trades or 2027-12-31.
- **WEAKER or CLEARLY NEGATIVE:** the user is told the same day, with a recommendation to switch the seat OFF on Sim1 (their word), and the paper log goes on.
- No second look and no variant on these months.

## Amendment before the spend (2026-12-14 11:03 ET; nothing held-back read)
An independent review-only pass found a crash that would have struck after the look was logged: the context volume loader got date strings, which pyarrow refuses. Three fixes, with the rule, the test and the verdicts unchanged:
- The whole spend computation now sits in one `evaluate()` that the `check` stage also runs on old data.
- The volume loader gets guarded Timestamps.
- The look file is written right after the sealed look.

The check was rerun and passed: the same equalities, and the full path ran on 2023-10..2025-05. New script sha 1bfb3f7e3f872a1e.

## RESULT (2026-12-14 11:06 ET; sealed look 1448, post-sealed 1449; `scratch/edge_plan/gap_reversal_held_back/result.json`)
**NQ: NOT TOLD APART.**
- **Counted:** +$91.67 net a trade on 1 MNQ (n 27, HAC t 1.19, p 0.118, CI −22 to +227), 63% winners.
- **Against history:** gross 0.089 ADR20 (CI 0.015 to 0.164) vs history 0.078, so it is consistent with its history and not weaker.
- **One big trade:** 2026-06-25, a 2.2% gap up reversed by 837 points by 10:00. It was checked on both bar stores. Without it the mean is about +$31, near the history's +$33.
- **Split:**
  - T1 alone: 7 of 7 winners (+$411);
  - T3 alone: +$31 (n 26);
  - sealed year: +$21.50 (n 13); months after: +$157 (n 14);
  - 09:35 entry: +$81;
  - placebo: 14% of random-side draws at or above.
- **ES:** −$19.75 (n 21); the sealed year was −$87 (n 8).
- **Context (described):** stress high +$186 (n 18) vs low −$97 (n 9); VXN high +$134 vs low +$7; pre-open volume high +$17 (n 22) vs low +$420 (n 5).
- **What follows (as frozen):** the seat stays on Sim1, labelled 'not confirmed on its own'. The forward paper log (row 520) decides. No second look.
