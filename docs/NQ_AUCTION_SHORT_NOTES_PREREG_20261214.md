# Row 544's post-hoc lead on auctions it never saw: NQ with the 13:00-13:15 reaction on 2/3/5/7-year note auction days (register row 547)

Frozen 2026-12-14 14:13 ET, before any outcome on these days is read. Family / claim `nq_auction_short_notes_20261214`. Script `scripts/edge_plan/nq_auction_short_notes.py`.

## Why
- Row 544 failed by its rule: the side picked on 2016-19 was AGAINST.
- Afterwards it showed a lead. WITH the reaction has made +0.056 ADR20 since 2020, positive every year, on 10/20/30-year auction days. That lead is post hoc.
- The same mechanism (an auction result closing at 13:00 resets yields, and since 2020 stocks trade with rates) applies to the 2-, 3-, 5- and 7-year note auctions. They close at 13:00 too, and row 544 never read them.
- This is a fresh-events check of the lead's exact rule. The held-back months stay unread.

## Rule (fixed by the lead; one counted test)
- Event days: Treasury note auctions with original term 2, 3, 5 or 7 years and close time 01:00 PM.
- Source: `scratch/edge_plan/forced_trader_five/dl/auctions.json` (fiscaldata auctions_query, downloaded earlier).
- This file has no inflation flag, so 5-year TIPS days that close at 13:00 are included. 11:30 floating-rate and early-close notes are out by close time.
- Days that also carry a 10/20/30-year auction are dropped (already row 544's).
- Trade: row 544's own `table` and `outcome`, imported unchanged. r = P[13:15] - P[13:00]. 1 MNQ WITH sign(r), P[13:16] -> P[15:49]. x = sign(r) x (P[15:49] - P[13:16]) / ADR20.
- COUNTED: 2020-01-01..2025-05-16. PASS if mean x > 0 and one-sided p <= 0.05 (`clock_step.stat`).
- Not read: after 2025-05-16 (held back).

## Beside (described, never counted)
- 2016-09..2019 on these days: does the early-years flip show here too?
- Each term separately.
- ES the same way.
- Exits at 14:00 and 15:00.
- Dollars per MNQ net of $2.00.
- By year.
- Context splits: stress, iv (VXN), relative volume, via `clock_step.context`.

## Verdict, next steps
- PASS: the lead stands on fresh events. Widen row 544's paper log to these auctions (same nightly script, a term list) and put the held-back look to the user as one look over both sets. A Sim1 seat only on the user's word.
- NOT SHOWN: row 544's lead is weakened. The paper log keeps running at its frozen size, and the held-back look is not recommended.

## Counts (unsigned, before the look)
- 408 event days.
- Counted 2020..2025-05-16: 254 days. Hold sd 0.312 ADR20, MDE 0.049. Odds of seeing the lead's +0.056 if it is real: about 89 in 100.
- Early 2016-19: 148 days.

## RESULT 2026-12-14 14:13 ET (look 1468): NOT SHOWN
- Counted, 2020 to 2025-05-16: +0.010 ADR20 (n 254, t 0.45, p 0.30). The check had about 89% power at the lead's +0.056.
- Early 2016-19: -0.007.
- By term: 2-year +0.046, 3-year +0.026, 5-year -0.014, 7-year +0.007.
- ES +0.012. Net +$8 a micro (t 0.68).
- The lead does not carry to fresh auctions of the same kind.
- Row 544's held-back look is not recommended. Decision resolved to the default: paper only. The paper log runs on unchanged.
