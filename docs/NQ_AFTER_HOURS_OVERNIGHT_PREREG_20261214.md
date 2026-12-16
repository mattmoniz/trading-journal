# NQ after an after-hours news reaction, held overnight from the 18:05 reopen to 09:25 (register row 546)

Frozen 2026-12-14 14:10 ET, before any outcome is read. Family / claim `nq_after_hours_overnight_20261214`. Script `scripts/edge_plan/nq_after_hours_overnight.py`.

## Mechanism
- Row 542 passed on crude: news that lands in a thin market (the 16:30 industry report) is finished by the full market overnight.
- NQ's thin-market news is the after-close earnings of the big index stocks (and other news after 16:00).
- Row 534 only looked at 16:30-16:58 (NOT SHOWN). Nothing has looked at the overnight hold after such a day.
- Tested: Asia, then Europe, then the US pre-open (index desks, the stocks' own pre-market) carry the after-hours reaction on (or give it back) by the morning.
- 18:05 to 09:25 is one CME session, so it is legal for the prop account (flat before 16:59 each session).

## Rule (one counted test)
- Event day D: row 534's event, imported unchanged (`after_hours_reaction.events`). The range of the bars starting 16:00-16:14 is above the 90th percentile of the previous 250 usable sessions.
- Reaction r = close of the 16:58 bar minus close of the 15:59 bar, on D.
- Trade 1 MNQ, sign(D_side x r), at the OPEN of the 18:05 bar on D. Exit at the CLOSE of the 09:24 bar on the next session's calendar day.
- Entry and exit bars must be in the same session (`trade_date`) and the same contract. A missing bar (a Friday event, a holiday) drops the day. Zero reaction is dropped.
- Dollars: $2 a point, cost $2 round trip (`noise_band_momentum.spec('NQ')`).
- PICK 2016-09..2021-12, described: the side (with / against) with the higher mean net dollars.
- CHECK 2022-01-01..2025-05-16, counted: PASS if the mean net is > 0 and the one-sided HAC p <= 0.10. This is row 534's alpha; same population, same family of NQ after-hours tests.
- Held back, not read: after 2025-05-16.

## Beside (described, never counted)
- Non-event days at the same clocks, same side.
- Exit at 03:00 (Europe open) and at 09:59.
- Reaction-size halves.
- By year.
- Reporting weeks vs other weeks (row 534's season flag).
- Context splits: stress (VIX9D/VIX), iv (VXN), relative volume.
- A random-side placebo share.

## Verdict, next steps
- PASS: Leads card + paper log; held-back look and any Sim1 seat on the user's word. A seat needs a 16:00-18:00 dead-zone note only for reading r; entry is 18:05, after the dead zone.
- NOT SHOWN: park it. The NQ after-hours family null count becomes 2 (rows 534, 546). Under co-025 a retirement needs 2 nulls each with MDE <= 0.015 ADR20; the counts will show whether this qualifies.

## Counts (unsigned, before the look)
- 282 events, 244 tradeable: 36 dropped with no 18:05 bar (Friday events and holidays), 2 for a contract / session change.
- Pick 132, check 112. Unsigned sd $307 a trade. The check finds about $62 a trade (31 points) 80% of the time.

## RESULT 2026-12-14 14:10 ET (look 1467): NOT SHOWN
- Pick (2016-09..2021-12, n 132) chose AGAINST the after-hours move: +$26.84 net a trade (t 1.22).
- Counted check (2022-01..2025-05-16, n 112): +$28.31 net (t 0.96, one-sided p 0.17). That is under the $62 the check could see.
- Same sign in both periods, but not told apart.
- Beside:
  - Random-side placebo share 0.14.
  - Exit 03:00 -$8; exit 09:59 +$42.
  - Non-event nights -$9.
  - Big-reaction half +$65 (n 56) vs small -$8.
  - High VXN +$64 vs low -$48.
  - All described, post hoc.
- A run crash in a tiny beside cell (bootstrap on under 10 trades) was guarded and the run repeated under the SAME look 1467. The counted test is unchanged by that guard.
- Parked: NQ after-hours null 2 (rows 534, 546). Neither has MDE <= 0.015 ADR20, so it is not retired. Crude goes on overnight after its thin-market news (row 542); NQ, if anything, gives its back.
