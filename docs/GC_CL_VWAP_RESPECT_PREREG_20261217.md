# Does gold / crude respect its VWAP? (row 680, FROZEN 2026-12-17 evening, before any outcome)

- **The user (12-17):** 'does gold respect any kind of levels? ... or a VWAP. Are those things?'
- **Already known (levels):** row 392 stages D / G (2011-2018): daily floor pivots, the prior day's high / low / settlement, the overnight high / low and the first-hour high / low are NOT respected more than an arbitrary nearby price, in either market, either as a bounce or as a break (all within about +/-3 dollars a micro). Row 607 (12-16): gold sweeps of prior highs / lows = coin flip, real levels = shifted levels. Gold's ONE working level is the fresh MONTHLY level, traded WITH the break to the pit close (row 392 stage E, CONFIRMED small; paper watch row 395; silver the same, row 560). **VWAP has never been tested in either market.**
- **Why VWAP could differ (mechanism):** large orders are benchmarked to VWAP (execution desks work client orders against it), so price near VWAP is where those orders sit; in NQ this is the house's RTH_VWAP level. Commodities have heavy benchmarked hedging flow (producers, consumers, funds rolling), so it is a fair question.
- **Family / claim:** `gc_cl_vwap_respect_20261217`. Script `scripts/edge_plan/gc_cl_vwap_respect.py`.
- **VWAP:** the pit-session VWAP (gold from 08:20, crude from 09:00 ET), each 1-minute bar's volume at its typical price (h + l + c) / 3, cumulative, known at each bar's close. Described beside: the full-session VWAP from 18:00 ET.
- **Touch (the house's touch-log logic):** after the first 15 pit minutes, the VWAP is ARMED on a side when a completed bar is fully on that side by at least 0.05 ADR20 (pit ADR20, the prior 20 sessions). The touch = the first later bar whose range reaches the VWAP as of the previous bar's close. One touch a session per side at most (first from above, first from below). Must come 60+ minutes before the pit close.
- **Outcome:** the move from the touch bar's close to the close 30 minutes later, signed AWAY from VWAP on the approach side (positive = it held / bounced), in ADR20 units. Described: 15 and 60 minutes; the share that held (did not close beyond the VWAP by 0.05 ADR20 within 30 min).
- **Control (is it the VWAP or just any line?):** the same rule on a SHIFTED VWAP, the real VWAP +/- 0.15 ADR20 (one copy above and one below, each with the same arming and first-touch rules), averaged per session. Test statistic = real minus shifted, per session, sessions in date order, centred stationary bootstrap p (`validate.stationary_boot_p`).
- **Window:** discovery 2011-03-01 .. 2018-12-31 (`run`). A confirm look on 2019-01-01 .. 2025-05-16 only for a market reading PASS / LEAN, separately logged.
- **Counted (Holm over 2):** pit VWAP, gold; pit VWAP, crude. PASS = real minus shifted > 0 at 30 min, Holm p <= 0.05, both halves (2011-03..2014-12 / 2015-01..2018-12) > 0. LEAN = > 0 with raw p <= 0.05. Otherwise NOT SHOWN. A 'negative' reading (price goes THROUGH VWAP more than through a random line) is reported the same way, as its own described result.
- **Described:** the trade version (bounce, with cost re-charged on each side: MGC 0.36, MCL 0.03 pt), by approach side, by year, full-session VWAP, first vs second touch.
- **Prior:** pivots and the market's own highs / lows did nothing; VWAP is a different kind of line. Claude's odds of PASS / LEAN: about 1 in 5.
- **Caveat written before the run (after the outcome-free counts: real touches GC 3,392 / CL 3,372; shifted 2,616-2,703 a copy):** a line 0.15 ADR20 away from VWAP is touched on days price travels further from VWAP, which can be more trending days; so real-minus-shifted could lean either way for reasons unrelated to VWAP. Read the raw real number and the trade numbers beside the difference, not the difference alone.

## Result (look 1796, discovery 2011-03..2018-12, run once 2026-12-17 evening)

**The frozen statistic reads LEAN in both markets; withdrawn on audit: NOT SHOWN in substance.**

| | Gold | Crude |
|---|---|---|
| Real minus shifted, per session, 30 min (frozen statistic) | +0.0079 ADR20, p 0.047, Holm 0.084, halves +0.006 / +0.010 | +0.0077, p 0.042, Holm 0.084, halves +0.012 / +0.004 |
| Per TOUCH, real vs shifted, 30 min | +0.0013 vs -0.0014 | -0.0012 vs -0.0011 |
| Share that held (did not close 0.05 ADR20 through within 30 min) | 63.4% real vs 64.0% shifted | 62.2% vs 62.1% |
| Trade at the touch, net R: with VWAP holding / going through | -0.029 / -0.032 | -0.024 / -0.021 |

- **Audit (Claude, same look):** the per-session statistic averages a day's touches, and how many touches a day has depends on what price did AFTER the first touch (days touched from one side only: +0.069 gold / +0.092 crude; days touched from both sides: -0.010 / -0.015). The weighting therefore carries after-the-fact information, and real and shifted lines differ in that mix. Per touch, the real VWAP behaves like a line drawn 0.15 ADR20 away: same holding share, same move. The prereg's own caveat (written before the run) pointed at this kind of problem.
- **Reading:** gold and crude do not respect the pit VWAP (or the full-session VWAP, +0.010 / +0.009 on the same weighted statistic) more than an arbitrary line, and a trade at the touch loses either way after cost. Together with row 392 D / G and row 607: in these two markets the only line that has mattered is gold's fresh monthly level, traded with the break.
