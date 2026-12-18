# Overnight order-flow side on 10 years: does the 6-9pm buyer/seller balance call the next day? (register row 638)

Frozen 2026-12-17 10:31 ET, before any outcome is read. Explore (not a vault look). Family / claim `ovn_flow_side_10y_20261217`.

## Why
The user (12-17): "maybe its the wrong metric 6+ and 65pt swings ... maybe volatility metrics and high move expectation".
Row 589 (12-15) found the problem is the side call, not the gate: the side matched the move on 74% of gated nights to July
and 43% since August. Row 637 (today, described) found that big expected-move nights are no better. Before any new gate,
we need to know whether the evening-flow side ever called the next day, over many years, and in which volatility setting.

## Data
- NQ 500-volume bars, scratch/volbars500_10y (columns idx, start_sec, end_sec since 18:00 ET of the prior day, o h l c, vol, bid, ask, ntrades, complete).
- Nights 2016-09-09..2025-05-16 and 2026-06-15..2026-12-11. The sealed window 2025-05-17..2026-06-14 is skipped entirely (never loaded, not even as lookback; ADR20 restarts after it).
- CBOE prior-day closes (scratch/iv): VXN, VIX9D, VIX. VIX1D only from 2023, described.

## Rule (same as the live detector, rebuilt from 500V bars)
- Side: bars starting 18:00-21:00 ET; ask volume share > 0.5 = long, else short.
- Entry: open of the first bar starting at or after 00:00 ET. Exit: close of the last bar starting before 14:30 ET.
- Outcome y = side x (exit - entry) / ADR20 (full-session high-low, 20 prior sessions). No stop (the stop is a separate question); cost described at $2 a trade.

## The one counted read
Mean y over ALL nights, 10-year window, bootstrap over nights (each night its own day). PASS = mean > 0 with 90% CI above 0 AND positive in both halves (2016-09..2020-12, 2021-01..2025-05).
Expected-move splits are described only (thirds of VXN, VIX9D/VIX, ADR20, evening range so far / ADR20, evening relative volume vs its 20-night median); a split is a lead only if it is positive in both halves and in 2026-06..12.

## What follows
- PASS: the side call carries information over 10 years; recent failure is a regime. Next = a frozen gate from the split that holds in both halves, judged forward.
- NOT SHOWN: the evening flow side never called the day on 10 years; the 2025-26 hit rate was luck or a short regime. The setup stays a SHADOW log; no gate work.

## Result (look 1720, 2026-12-17 10:32)
**NOT SHOWN.** 10 years (2,149 nights): mean +0.011 ADR20 a night (90% -0.010..+0.032), side right 49.7%; halves +0.013 / +0.009. 2026-06..12: +0.129 (90% +0.046..+0.214), 56% right, the best year of the ten. No expected-move third (VXN, VIX9D/VIX, ADR20, evening range, evening relative volume, VIX1D) is positive with its range above zero in both halves; VIX1D top third 2023-25 -0.036. Big expected move does not pick its nights.

## Addendum A, frozen 10:32 before computing (register row 639): does the side's OWN recent record switch it on and off?
The user (10:32): "Is there a way to predict when it will be successful or not? Even a little to help gate it or let it?"
- Rule: trade night t only if the mean y of the previous 40 nights (all nights, side known, each closed by 14:30 the day before) is > 0. Era B restarts its window after the sealed gap.
- Counted read: mean y on ON nights over 10 years vs ALWAYS. PASS = ON-night mean 90% CI > 0, ON beats ALWAYS in both halves, and ON beats a placebo (same ON share, circular shift of the ON/OFF pattern, 2,000 shifts, p <= 0.10).
- Described: 20- and 60-night windows; 2026-06..12.
- PASS -> a regime switch for the SHADOW log, judged forward. NOT SHOWN -> no gate; the setup stays a SHADOW log.

## Result A (look 1721, 2026-12-17 10:33)
**NOT SHOWN.** 40-night switch: ON nights +0.006 ADR20 (90% -0.024..+0.035), 48.7% right, vs ALWAYS +0.011; below ALWAYS in both halves; circular-shift placebo p 0.63. 20 nights: +0.014 vs +0.011, placebo p 0.34, half 1 below always. 60 nights: +0.012 vs +0.016, p 0.60. 2026-06..12: the switch kept 114 of 128 nights, ON +0.117 vs ALWAYS +0.129. The side's good stretches do not persist. Setup stays a SHADOW log; no gate work.
