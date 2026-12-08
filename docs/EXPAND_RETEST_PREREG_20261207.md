# Row 386: the Expand gauge as a switch, and a break-and-retest entry for break and run

Registered 2026-12-07 21:37 ET, before any trade result was read for this question. Family / claim `expand_retest_20261207`, three counted tests. Scripts `scripts/edge_plan/expand_gauge_hist.py` + `expand_gauge_worker.mjs` (the gauge on history, built first, no result read) and `scripts/edge_plan/expand_retest.py`.

## 1. The idea (the user's, 2026-12-07)

"The expand gauge is interesting. I'm intrigued." Then: "Is there a way to combine it with vwap mean reversion or some sma? Maybe wait for a break and retest before getting in." Go: "You can do it now."
Mechanism: Expand (volume building against the time of day and against the session so far; "on active base" = the 30 minutes before were already busy) says a bigger move is coming, not which way. So it could say WHICH KIND of trade fits: fades while it is quiet, breaks while it is high. And a break entered on the retest of the broken edge has a smaller stop and a better price, at the cost of missing breaks that never come back.

## 2. Data

- NQ 2016-09-09..2025-05-16 only (no 2010-2016 bar, nothing after the held-back line). Results counted from 2017-01-01 (the gauge needs 90 days of volume baseline and 60 sessions of cutoffs).
- The gauge: the live function `touchQuality.computeVolumeBuildingMeasures` at every minute (4,471 sessions, 2,941,296 readings), sessions and the 90-day time-of-day baseline as the live endpoint builds them. Buckets by CAUSAL cutoffs: the 20/40/60/80th percentiles over the 60 sessions of the same kind before; "active base" = the prior-30-bar mean at or above its 60-session median. Deviation from the phone, on purpose: the phone's cutoffs come from recent fade-touch moments and cannot be rebuilt on history; the phone's 2026-12-07 cutoffs are stored beside and described only. HIGH on an active base = 17.1% of minutes.
- Trades: the saved break and run book (BRK:IB_BO + BRK:ON_BO, the two cells Sim1 trades; row 325's events) and row 381's saved fade books (the 26 cash fades and levels). A reading "at entry" = the gauge at the last minute bar closed before the entry.

## 3. Tests (fixed now; three counted, two-sided, Holm 0.10, 21-day block bootstrap over days, 2,000 draws)

- **T1, the retest entry.** Same break events. Instead of the market entry at the next bar's open: a limit at the broken edge (the range high for a long, the low for a short), resting from the bar after the break bar for 30 minutes; filled only if price trades THROUGH the edge by a tick (or opens beyond it: filled at that open). Then the trade's own rule at the new entry: target = the distance from the entry to the far edge, beyond the entry; stop = a quarter of it; tick grid; out at the trade's own end. On the fill bar a stop counts, a target does not. No retest in 30 minutes = no trade (0 dollars). Counted: dollars a DAY, retest arm minus the trade as it is, one MNQ at today's range after 3 dollars a trade. Before anything is compared, my walker with the market entry must reproduce the saved book trade for trade.
- **T2, breaks by Expand.** The trade as it is: dollars a trade at HIGH on an active base against every other labelled reading.
- **T3, fades by Expand.** The 26 cash fade books: result (in the rule's own spread) at QUIET / NORMAL readings (the three lower buckets) minus ELEVATED / HIGH, pooled as row 381.
- Verdict: SHOWN = Holm p <= 0.10 and both halves (split 2021-01-01) the same sign; LEAN = raw p <= 0.10, both halves the same sign; NOT SHOWN otherwise.
- Described: the share of breaks, and of WINNING breaks, that retest; the retest arm per trade and at equal dollar risk (more contracts for the smaller stop); T2 by all five buckets and with the phone's cutoffs; T3 for the seven VWAP-named books alone, the with-the-move family, and overnight fades; the gauge's average level 60 / 45 / 30 / 15 / 5 minutes before a break against the same clock minute on all sessions (the last 30 minutes are biased by price already running at the edge and are shown as such).

## 4. Limits and odds, said first

- 2016-2025 is where break and run and the fades were found. Anything SHOWN is a lead: one registered look on 2010-2016 (the user's go) would be the check.
- The fade books are what we have saved, not a purpose-built "VWAP mean reversion" rule; the VWAP-named books are shown alone. No moving-average filter in this round (one more knob).
- Power, my estimates: T1 finds a difference of roughly 15 to 25 dollars a day; T2 is weak (about 500 to 700 trades at HIGH on an active base: finds only about 60 to 90 dollars a trade); T3 finds about 10 to 15 dollars a trade.
- Odds, my estimates: T1 about 1 in 4, T2 about 1 in 8, T3 about 1 in 6.

## 5. Next step tree

- T1 SHOWN better: offer the 2010-2016 look for the retest entry; nothing on Sim1 before it. SHOWN worse or NOT SHOWN: break and run keeps its market entry; parked.
- T2 / T3 SHOWN: offer the 2010-2016 look for that switch (the gauge would be rebuilt there with the same code). NOT SHOWN: the gauge stays a display; parked, not re-cut on 2016-2025 (other cutoffs, windows, retest waits).

## 6. Result (run once 2026-12-07, look 1052; the market-entry walk reproduced all 4,063 saved trades first)

NQ 2017-01-01..2025-05-16, 3,953 break trades on 2,073 days; one MNQ at today's range after 3 dollars a trade.

- **T1, the retest entry: SHOWN WORSE.** Retest arm +25.90 dollars a day against the trade as it is +47.33: -21.44 a day (90% -32.49..-10.56, p 0.003, Holm 0.009; halves -23.06 / -19.96). Why: 91.9% of breaks trade back through the broken edge within 30 minutes (median wait: the first bar), 95.9% of losers and 81.4% of winners. At the market entry the breaks that come back earn -6.07 a trade; the 8.1% that never come back earn +373.17. The retest arm improves the first group (+14.79 a filled trade) and gives up the second, which is the whole profit. The stop is no smaller (median risk 24.0 against 24.5 points: the edge is where the market entry already is); at equal dollar risk -21.80 a day. Both cells alike (IB +22.68 market against +13.51 per event; ON +26.97 against +13.65).
- **T2, breaks by Expand: NOT SHOWN.** HIGH on an active base +37.93 a trade (761) against +11.29 (1,647): +26.64 (90% -9.66..+66.38, p 0.23, Holm 0.45; halves +24.60 / +28.57). Same side in both halves, not reliable; by bucket not in order (very quiet -76.84 on 48, quiet -0.57, normal +25.51, elevated +38.57, high +13.63). Phone cutoffs: +47.27 (290) against +15.94. Breaks in the first half hour have no "base" reading and are not in this test (2,408 of 3,953 labelled).
- **T3, cash fades by Expand: NOT SHOWN.** Quiet / normal minus elevated / high +0.006 of a rule's spread (90% -0.009..+0.020, p 0.50; halves +0.007 / +0.006); dollars -1.24 against -6.00 a trade. Described: the seven VWAP-named books +5.44 at quiet / normal against -6.54 at elevated / high (gap +0.025, p 0.18, halves +0.015 / +0.040); overnight fades +0.033 (p 0.07; -0.89 against -9.68: both lose); with the move +0.007.
- **Does the gauge rise ahead of a break? No.** Against the same clock minute on all sessions: -0.08 at 60 minutes before, -0.04 at 45 and 30, -0.06 at 15, +0.05 at 5, +1.06 on the break bar itself. It jumps WITH the break.

Verdict for 2017-01..2025-05: break and run keeps its market entry (the retest entry costs about 21 dollars a day); the Expand gauge is not shown to pick breaks or fades and does not lead the break. Parked; not re-cut on these years (other waits, cutoffs, a "move away first" retest). Note for later, described only: the break trade's profit is entirely in the breaks that never trade back through the edge.

## 7. Addendum, registered before it is read: the retest entry by side (the user, after the result: "I think retests may work better for longs")

Mechanism (the user's market read of 2026-11-30): up moves grind with defended pullbacks, down moves are fast; so a long break should come back to its edge and hold more often than a short break. Same events, same retest arm, same window as T1, nothing re-tuned: T1 repeated for LONG breaks alone and SHORT breaks alone (dollars a day on days with such a break, retest minus market; two-sided, 21-day blocks, Holm over two at 0.10; halves at 2021-01-01). Described: share that retest, dollars a trade for the breaks that do and do not come back, by side. Said first: a split chosen after seeing the pooled result, on the years the trade was found on: a lead at most; T1's pooled verdict stands. Odds, my estimate: about 1 in 6 that the long side shows the retest BETTER than the market entry (the pooled gap is -21 a day and the long side carries most of the trade's profit).

Result of the addendum (look 1053, registered 21:46): **the retest entry is worse on both sides; the user is right that the long side is where a retest trade works at all.** LONG (2,162 trades, 1,477 days): retest +33.07 a day against market +51.11, -18.04 (90% -27.73..-7.58, p 0.003, Holm 0.006; halves -24.99 / -11.47). SHORT (1,791 trades, 1,287 days): +3.76 against +17.58, -13.82 (90% -28.06..+0.32, p 0.11; halves -7.97 / -18.96). Described: a retest-entered long earns +24.82 a filled trade (29% winners), a retest-entered short +2.91; long breaks that come back still earn +5.46 at the market entry, short breaks that come back lose -19.72; the breaks that never come back earn +333.73 (194 longs) and +432.95 (128 shorts). 91% of long and 93% of short breaks trade back through the edge. T1's verdict stands: the market entry is better on each side.
