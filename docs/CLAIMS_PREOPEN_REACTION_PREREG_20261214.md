# The S&P after the Thursday 08:30 jobless-claims release, held through the cash open (register row 553)

Frozen 2026-12-14 14:59 ET, before any outcome is read. Family / claim `claims_preopen_reaction_20261214`. Script `scripts/edge_plan/claims_preopen_reaction.py`.

## Mechanism (row 542's, which passed on crude)
- News that lands while a market trades thinly is finished when the full market arrives.
- The Labor Department's weekly jobless-claims report comes out every Thursday at 08:30, an hour before the stock market opens. ES trades then, but the cash-equity crowd (index funds, stock desks, market-on-open orders) only arrives at 09:30.
- Tested: the 08:30-09:00 reaction carries on (or is given back) through the cash open to 10:00.
- Row 115 covered only the first minutes after CPI / payrolls / Fed days. This is a weekly release, held through the open.
- Slot: the S&P alone in the morning (empty).

## Dates
- Event: every XNYS Thursday. If the Thursday is not a session (Thanksgiving, a Thursday holiday), the release moves to the Wednesday before, and that Wednesday is the event.
- Control: XNYS Tuesdays (no claims release), same clocks and the same sign rule.

## Measure (one counted test)
- r = P[09:00] - P[08:30]. x = sign(r) x (P[10:00] - P[09:01]) / ADR20 on ES. P = close of the bar that started a minute earlier (`clock_step.table`, New York clock). ADR20 = `gold_clock_times.adr20`. Zero-reaction days dropped.
- PICK 2016-09-12..2020-12-31, described: D = sign(mean x on events minus mean x on controls).
- CHECK 2021-01-01..2025-05-16, counted: D x (mean events - mean controls) > 0, one-sided Welch p <= 0.05.
- The difference is counted, so the plain pre-open-to-open pattern seen every day is taken out.

## Beside (described, never counted)
- The raw event mean (the trade) and dollars per MES net.
- Exit at 09:29 (before the open) and 11:00.
- Reaction-size halves.
- NQ the same way.
- By year. Context splits: stress, iv (VIX), relative volume.

## Verdict, next steps
- PASS: Leads card + paper log; a seat only on the user's word. The entry at 09:01 is outside the app's 09:30-09:35 dead zone.
- NOT SHOWN: parked.

## Counts (unsigned, before the look)
- Pick: 220 events / 218 Tuesdays. Check: 228 / 227.
- sd about 0.23 ADR20. Counted MDE 0.052, moderate.

## RESULT 2026-12-14 14:59 ET (look 1474): NOT SHOWN
- Pick: WITH, diff +0.022. Check: diff +0.028 (p 0.094; MDE 0.052).
- The gap comes mostly from Tuesdays (-0.023). The trade itself is +0.005 (-$0.93 net a MES).
- NQ diff +0.035 (t 1.5). By year mixed.
- Parked.
