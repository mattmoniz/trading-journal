# Overnight order-flow trade: a leg gate sized to the range instead of a fixed 65 points (row 589, FROZEN 2026-12-15 17:52 ET)

**The user (2026-12-15):** "it seems to keep losing and I'm wondering if its shape needs to change with regards to how and when it fires and when it decides not to fire".

**What the look 1587 description showed:** the trade fires at midnight when the evening made 6 legs of 65 points. With the 20-day range near 350 that picked unusually busy nights (20-40% of nights, 70-79% right). With the range at 540-670 (Nov, Dec) 65-point legs are ordinary noise: it fires on 64-84% of nights and is right about 40% of the time. The gate stopped selecting.

**The change tested (no fitted number):** leg size = 65 x ADR20 / ADR_REF. ADR20 = mean cash-hours range of the 20 sessions before the night. ADR_REF = the median ADR20 over the nights from 2025-12 through 2026-07 (so in that period the gate is on average the live one). Still 6 legs by midnight. Direction (6-9pm ask share), entry (midnight open), stop (400 points) and exit (14:30) are the live ones, taken from `fetchTrades()` in `scripts/calibrate_overnight_orderflow_entry.mjs` (the live gate is replaced only through its new optional `legGate` argument; a parity check requires the default call and the 65-point gate through the new argument to give the same nights).

**Why no range-scaled stop:** the stop is capped by the $1,000 daily loss limit (500 points on one micro). A stop scaled up with a 650-point range would be about 740 points. It cannot be placed, so the gate is the lever.

**Counted: 1 test, on nights from 2026-08-01 to 2026-12-15 only** (nothing about the change was chosen on them): D = (points of the scaled-gate arm minus points of the live arm) summed per night, mean over all nights in the window where either fires; nights resampled 4,000 times; one-sided p.
- **PASS needs all of:** D > 0 with p < 0.10; the nights the live gate takes and the scaled gate skips lose on average; the scaled-gate arm's own mean is above the live arm's.

**Power, said before the read:** about 40 live fires in the window, a trade's spread is about 250-300 points, so only a gap of roughly 100+ points a trade between the skipped and kept nights can show. A small real gain will read NOT SHOWN.

**Described beside it:** the whole sample by month (fire rate, right-side rate, points); nights the scaled gate ADDS in quiet months; longs vs shorts; the night's own drift; and an independent check on the 28 real live rows since 2026-10-25: which the scaled gate would have skipped, and their real P&L.

**Caveat:** stop 400 / exit 14:30 were calibrated on data that includes the judged window, so absolute points are flattering for both arms; the comparison between gates shares it.

**What a result would do:** PASS -> the detector's gate constant becomes range-scaled (SHADOW rows only; this setup places no Sim1 orders), with its weekly calibration fed the same gate; NOT SHOWN -> the gate stays, and the setup stays a SHADOW log.

Script `scripts/edge_plan/ovn_orderflow_scaled_gate.mjs`. Output printed + `scratch/edge_plan/ovn_orderflow_scaled_gate/result.json`.

## Result (2026-12-15 17:57 ET, look 1594): NOT SHOWN

- Parity: the default call and the 65-point gate through the new argument give the same 83 nights. Reference ADR20 378.6.
- **Judged nights (2026-08-01..12-15):** live gate 35 trades, 40% right, +14 pts a trade; scaled gate 23 trades, 43% right, +71 pts. D = +31.4 pts a night (p 0.15, 90% -18..+82). The 14 nights the scaled gate skips lost 60 pts a trade.
- **Real live rows since 10-13** (23 of 28 matched to a study night, all 23 on the study's side; the rest are roll-week dates the study excludes): the scaled gate keeps 12 rows, +$2,058 (two winners of +$2,687 and +$2,056 carry it), and skips 11 rows, -$3,236.
- **Earlier nights (to July):** the 14 nights the scaled gate would have skipped were the best ones: +272 pts a trade, 86% right. June and July, the setup's best months, had a wide range. Across the year the scaled gate is not better (earlier total 5,024 against 8,807 pts).
- **What actually changed:** the trade's side matched the midnight-to-14:30 direction on 74% of gated nights to July (35 of 47) and on 43% since August (15 of 35). Before August the gate picked nights where the evening flow called the direction; since August it does not, at either gate.
- A first run keyed the live rows by calendar date (they fire at 23:59 for the next trading day) and matched the previous night; fixed before this write-up.
- Gate unchanged. `fetchTrades()` gained an optional `legGate` argument (default = the live gate, existing callers unchanged).
