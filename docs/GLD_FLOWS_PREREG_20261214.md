# Gold the London morning after a big gold-ETF holdings change (register row 552)

Frozen 2026-12-14 14:35 ET, before any outcome is read (selftest and unsigned counts only). Family / claim `gld_flows_reaction_20261214`. Script `scripts/gold_crude/gld_flows_reaction.py`. Status: NOT RUN, no look logged.

## Mechanism
- The biggest gold ETF (SPDR Gold Shares, GLD) publishes the ounces / tonnes held in its trust every business day.
- A big rise means authorized participants created shares and had to deliver bullion. They buy it in the London market, typically around the next morning or the next LBMA auction. A big fall is the reverse.
- Tested: after the change is public (after the US close), is gold moving in the same direction (or giving it back; the side is picked on the early years) the next London morning, 03:00 to 10:30 New York?

## Data
- Source: the sponsor's own file, https://api.spdrgoldshares.com/api/v1/historical-archive?product=gld&exchange=NYSE&lang=en (xlsx, sheet "US GLD Historical Archive"), 2004-11-18 .. 2026-12-11. Column used: "Total Ounces of Gold in the Trust". Saved at `scratch/edge_plan/gld_flows/dl/gld.xlsx`, read with a stdlib reader (`scripts/edge_plan/xlsx_min.py`) under python -I.
- Gold bars: `clock_step.load('GC')`, ADR20 = `gold_clock_times.adr20`, cost `stage_ab.spec('GC')` = MGC micro, $10 a point, $3.60 round trip (2 ticks at $1 + $0.80 x 2 per side fee).

## Publication time (what the source says)
- The file gives no publication time. The sponsor's page says: NAV and ounces per share "based on NAV established between 10:30 a.m. and 12:00 p.m. New York"; total shares outstanding "updated between 10:30-10:45 a.m. and 4:00-4:45 p.m. New York"; website ounces are on a TRADE-date basis (the bar-list ounces are settlement-date).
- So the day-t figure can be known from about 16:45 on t. The study assumes it is known only after 18:00 New York on t, and trades at 03:00 on the next holdings day, 9 hours later. The 18:05 -> 03:00 leg is described beside, never counted.

## Rule (one counted test)
- Day t: chg = ounces_t / ounces_(t-1) - 1 (previous business day with a figure). Zero changes (30-60 percent of days) carry no sign and are never events or controls.
- Event: |chg| above the 90th percentile of |chg| over the 250 holdings days BEFORE t (t excluded; a full 250 days needed).
- Target day u = the next holdings day after t, at most 4 calendar days later.
- Trade 1 MGC in the sign of chg, from P[03:00 NY on u] to P[10:30 NY on u]. P[T] = close of the 1-minute bar that started at T-1 (`gold_clock_times.price_at`, at most 5 minutes old). Clocks are read in New York time on u (DST-correct).
- y = sign(chg) x (P[10:30] - P[03:00]) / ADR20 (earlier days only).
- PICK 2011-03-01..2018-12-31 (by u), described: D = +1 (with) if mean y > 0, else -1 (against).
- CHECK 2019-01-01..2025-05-16, counted: PASS if mean D x y > 0 and the one-sided p <= 0.05 (`clock_step.stat`, HAC / stationary bootstrap).
- Held back, not read: 2025-05-17 onward.

## Beside (described, never counted)
- Control: non-event days with a nonzero change, same clocks and same sign rule, in the check window; event-minus-control with a Welch t.
- 18:05 on t -> 03:00 on u (the evening leg; Monday targets have no Friday evening and drop out of this line only), and 10:30 -> 13:30 on u.
- Change-size thirds with cut-offs from the pick years.
- Dollars per MGC gross and net of $3.60; by year.
- Context splits as in row 545: stress (VIX9D/VIX), iv (VIX), relative volume in the 15 minutes before the entry.

## Counts (2026-12-14, before any look)
- Pick: 202 events, 797 non-event days, hold sd 0.515 ADR20, MDE (80 percent, one-sided .05) 0.090 ADR20 = about $16.8 a micro at the median ADR 18.6 points.
- Check: 163 events, 878 non-event days, hold sd 0.499, MDE 0.097 ADR20 = about $26.7 a micro at ADR 27.4. Cost is 0.013 ADR20.
- Events cluster by year (10 to 38 a year, quantile ties on a series that is unchanged on about half the days); day t+1 events follow multi-day creation runs. Described, not corrected.

## Verdict, next steps
- PASS: register the result, open a paper log, the held-back look on the user's go. A slot in the book: gold London morning.
- NOT SHOWN: park it (flows-to-gold null count: 1).

## RESULT 2026-12-14 14:34 ET (look 1473, run by Claude after auditing the build): NOT SHOWN
- Pick: WITH, +0.034 (t 0.94). Check: -0.020 (n 163, p 0.69; MDE 0.097).
- Non-event days -0.020, so event minus control is +0.0005.
- Beside: the evening before +0.028; 10:30 -> 13:30 +0.038 (t 1.6); the biggest-change third +0.077 (n 40). All described.
- Parked.
