# Gold and crude: get in on the day's BIG moment and ride it (row 679, FROZEN 2026-12-17 after 18:37 ET, before any outcome)

- **The user's idea (12-17, after row 678):** 'Maybe it's not a setup, maybe it's a moment where you just need to get into the trade because based on how it moves, you just ride it. Maybe we're not supposed to look at these the way we look at equities.'
- **What is already known:** row 510 (12-13, look 1405) rode gold and crude EVERY day the price left its usual range around the open (the published noise-band rule): the side it picked beat a shuffle in both markets (p 0.008 gold, 0.043 crude), but the money was about the cost (crude +$1.48 a session, every year positive; gold +$0.22). Row 678 (tonight): gold's biggest gaps kept going the first 30 minutes (post-hoc). So the direction of a move persists; the question is whether the RARE BIG moves carry far enough to pay.
- **Mechanism (why commodities, not equities):** a gold or crude burst usually is new information or a forced flow (US data at 08:30, the crude inventory report Wed 10:30, OPEC / geopolitics headlines, a producer or consumer hedge, the dollar), and the market reprices over hours as hedgers and trend funds adjust. Intraday equity bursts mostly run into levels and dealer hedging that pushes back (hr-039).
- **Family / claim:** `gc_cl_big_moment_ride_20261217`. Script `scripts/edge_plan/gc_cl_big_moment_ride.py` (selftest / counts / run / confirm).
- **Session:** New York pit hours as row 510 (gold 08:20-13:30 ET, crude 09:00-14:30 ET), 1-minute bars stamped at their start, prices snapped to the tick (cv-142), one contract a day.
- **The moment (sized by each market's OWN pace, no fixed points):** after each bar closes, the 5-minute move = close of the last finished bar minus the close 5 bars before it, in units of ADR20 (mean pit-hours high-low of the prior 20 sessions). The bar is: today's move is bigger than the 80th percentile of the prior 60 sessions' biggest 5-minute move (so roughly 1 day in 5 has a moment). The FIRST such reading of the day is the moment; at most one trade a day; it must come at least 30 minutes before the pit close.
- **The trade:** enter at the open of the next bar, WITH the move. Stop = the price where the 5-minute move started (if price goes all the way back, the moment failed); a stop that the market opens past fills at that bar's open (cv-030). No target: ride to the close of the pit session's last bar.
- **Cost:** 0.36 gold points (MGC $3.60), 0.03 crude points (MCL $3.00) a round trip.
- **Metric:** net R a trade = (points - cost) / ADR20, trades in date order, centred stationary bootstrap p (`validate.stationary_boot_p`), 90% CI `validate.block_ci`.
- **Discovery 2011-03-01 .. 2018-12-31** (`run`, its own look). Halves 2011-03..2014-12 and 2015-01..2018-12. **Confirm 2019-01-01 .. 2025-05-16** (`confirm`, separate look, only for a market reading PASS or LEAN). 2025-05-17 onward is held back (the user's go).
- **The 2 counted tests (Holm over 2):** gold, crude. PASS (discovery) = mean > 0, Holm p <= 0.05, both halves > 0. LEAN = mean > 0 and raw p <= 0.05 (or Holm passes with one half <= 0). NOT SHOWN otherwise. Confirm PASS = mean > 0 with one-sided p <= 0.05 on 2019-2025.
- **Control, judged beside (does the BIG moment matter?):** the same trade after an ORDINARY move: the first reading of the day whose move sits between the 40th and 60th percentile of the prior 60 sessions' biggest moves, same entry / stop / exit rules, on the days with NO big moment. Expected: near -cost if only the big moments carry.
- **Described only:** hold to the close with no stop; long vs short; by year; dollars a trade on 1 micro; gold moments in 08:30-08:45 (US data) vs later; crude moments on Wednesday 10:30-10:45 (inventory report) vs others; how often the stop is hit.
- **Prior, stated before the look:** row 510 says the side is right but the size is small on ordinary days; concentrating on the big days is the one way that could change. Claude's odds of PASS or LEAN: about 1 in 4 for crude, 1 in 5 for gold.
- **What a PASS means:** the 2019-2025 confirm look; then a forward paper log. No live gold or crude trading until Sierra's COMEX / NYMEX data is real-time (12-15).

## Result (look 1794, discovery 2011-03..2018-12, run once 2026-12-17 evening): NOT SHOWN in both markets

| | Gold (1 MGC) | Crude (1 MCL) |
|---|---|---|
| Big moments | 414 | 388 |
| Net R a trade | -0.027 (p 0.78) | +0.020 (p 0.23, Holm 0.47) |
| 90% CI | [-0.081, +0.029] | [-0.027, +0.069] |
| Halves | -0.001 / -0.055 | -0.016 / +0.053 |
| $ a trade, 1 micro | -1.73 | +3.24 |
| Stopped at the move's start | 43% | 41% |
| Control: ride an ORDINARY move | -0.077 (N 738) | -0.042 (N 712) |
| Hold to close, no stop | -0.069 | -0.000 |

- **Reading:** the big moment is better than an ordinary move in both markets (by +0.05 gold, +0.06 crude R a trade), so the size of the move does carry information, as the user said; but riding it to the close does not pay on gold and pays too little, unevenly (years from -0.08 to +0.19), on crude.
- Described: gold moments at 08:30-08:44 (US data) -0.018 (N 148) vs later -0.032; crude moments on Wednesday 10:30-10:44 (the inventory report) +0.063 (N 110) vs others +0.002 (N 278). Post-hoc, not a lead: the inventory-report ride is an idea for its own test on years this one never read.
