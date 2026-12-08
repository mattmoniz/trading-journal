# Row 381: do edges rotate? A rule's recent record against its next trades, at six time scales

Registered 2026-12-07 18:47 ET, before the saved books were read for this question. Family / claim `edge_rotation_20261207`, six counted tests. Script `scripts/edge_plan/edge_rotation.py`.

## 1. The idea (the user's, 2026-12-07)

"I just feel like the market is like a rotating sort of lake of edge, and it goes from one edge to the other ... and it just comes around again ... that's why it never really passes thirds or any of the other rigor you're trying to enforce." Then: "I don't know what time frames you should be testing for rotations. It could be daily, weekly, monthly, annually, hourly at a certain time of day. Who knows."

"Both halves positive" tests an edge that lasts for years; a rotating edge fails it by design. What rotation needs instead: **a rule's recent record must say something about its next trades.** If good stretches carry on, ride them. If they come back after a bad stretch, buy the bad stretch. Either is tradeable; neither needs the edge to last for years. If the recent record says nothing at any scale, hot and cold stretches are what luck looks like.
The time scale does not have to be guessed: all are measured in one pass.

## 2. Data

Every saved per-trade book on NQ 2016-10-07..2025-05-16 with at least 300 trades (about 55 rules, about 150,000 trades): the setup library tested on the long history (rows 310 / 317 / 318: level fades cash and overnight, VWAPs, opens, flushes, sweeps, brackets, opening drives ...), the break family (rows 325 / 346), the overnight breaks (row 323), the strong open (row 296), the afternoon carry-on (row 379). Winners and losers alike. No bar is loaded and no rule is re-run. The 2010-2016 books are NOT read. Row 380 (this question on one rule) is not re-counted.
These years were searched hard for which rules pay; the ORDER of each rule's results in time was not (except row 351 on the break trade), so the question is fresh on them, but a pass is still a lead until it holds on other years.

## 3. Rules (fixed now)

- A trade's result = its gross move per ADR20, divided by its rule's own standard deviation.
- **Scales:** SAME DAY (the rule's earlier trades today that had already finished: a 120-minute cap, or the stored exit time) and the last 1 / 5 / 21 / 63 / 252 trading days through yesterday. A scale is read for a rule-day only with enough trades in it (1 / 3 / 8 / 15 / 30), at least 60 earlier trades, and at least 126 trading days (or twice the scale) of history.
- **The switch (counted):** ON when the rule's mean over the scale is above ITS OWN mean over everything before; OFF when below. Comparing a rule with itself keeps "good rules stay good" out of it.
- **Gap:** per rule, mean of ON trades minus OFF trades (rules with at least 30 of each), pooled with weight n_on x n_off / (n_on + n_off).
- **Counted:** the six gaps, TWO-SIDED (carries on, or comes back). p from a block bootstrap over time, all rules resampled together (blocks of 21 trading days; 63 for the quarter and year scales), 2,000 draws. Holm over the six at 0.10.
- **Verdict:** SHOWN = Holm p <= 0.10 and both halves (split 2021-01-01) the same sign as the gap. LEAN = raw p <= 0.10 and both halves the same sign. NOT SHOWN otherwise.
- **Described:** the plain switch (ON when the recent mean is above zero) in dollars against taking every trade; the best third of rules by recent record against the worst third; the gap when the order of the days is shuffled (what no stretches at all gives).
- Second method: a trade-by-trade recount with explicit windows must equal every day-scale gap.

## 4. Limits, said first

- The year scale rests on about seven independent years: it can only see a very large effect.
- Volatility comes in stretches; results are per ADR20 and per rule's own spread, which removes most of it (row 256's lesson), not all.
- A pass says rotation is in these years. It would then need the same switch on years it was not found on (2010-2016 books, a new look on the user's go) or forward.

## 5. What follows

- SHOWN or LEAN at a scale: that one switch is frozen, offered for one 2010-2016 look (the user's go), and tagged forward on the live setups beside the running on/off journal (row 177, log-only).
- NOT SHOWN everywhere: parked. The live test of the idea remains the forward on/off journal (reads at 30 sessions, about 2027-01-08). The year scale stays unjudged (too few years).

## 6. Result (look 1043, run 2026-12-07 18:48 ET; written 18:51)

56 rules, 127,953 saved trades, 2,166 trading days. A first run stopped on a date-type error before any result was printed or saved; the fix changed no rule. Second method (trade by trade, explicit windows): equal on all five day scales.

| Scale | Gap, ON minus OFF (own-spread units) | p | Holm | Halves | Verdict |
|---|---|---|---|---|---|
| Same day | -0.011 | 0.31 | 0.72 | -0.012 / -0.011 | NOT SHOWN |
| 1 day | **-0.049** | 0.0005 | 0.003 | -0.038 / -0.058 | **SHOWN: comes back** |
| 1 week | **-0.023** | 0.002 | 0.010 | -0.023 / -0.024 | **SHOWN: comes back** |
| 1 month | -0.006 | 0.24 | 0.72 | -0.005 / -0.011 | NOT SHOWN |
| 1 quarter | -0.010 | 0.051 | 0.20 | -0.002 / -0.024 | LEAN: comes back |
| 1 year | -0.001 | 0.62 | 0.72 | -0.011 / -0.015 | NOT SHOWN (about seven years: unjudged) |

**Reading.** At the day and week scales a rule does WORSE right after it has done better than its own usual, and better right after it has done worse. Nothing "carries on" at any scale. Shuffling the order of the days gives 0.000 (sd 0.009 / 0.008), so -0.049 is more than five of those away.

Described (same look):
- Not one family: cash fades and levels -0.050 (18 of 26 rules below zero), overnight fades and levels -0.030 (7 of 13), with-the-move rules -0.076 (11 of 15); 36 of 54 rules below zero; -0.054 without the five largest books.
- Every year 2017-2024 (1 day: -0.013 to -0.083; 1 week: -0.013 to -0.050) and every weekday; unchanged with each rule's weekday average removed (-0.050).
- The library-wide daily average result does not alternate (day-to-day correlation -0.005): it is each rule against itself, with fades and with-the-move rules offsetting.
- Dollars, one MNQ at today's range after 3 dollars, the plain switch on yesterday's result: with-the-move rules +$23 a trade after a bad day (9,122 trades), -$7 after a good day (5,148), +$12 on every trade; fade and level rules +$2 / -$14 / -$6. One week: whole library +$1 after a bad week, -$6 after a good one.
- Best third of rules against the worst third by recent record: one week -0.021 (p 0.036, comes back); one month 0.00; one quarter +0.011; one year +0.030 (p 0.005: rules that were better over the last year stayed better, which on the years they were chosen on is mostly "good rules are good", not rotation).

**Cautions.**
1. All of it is 2016-2025, the years the library was searched on.
2. The same thing was seen once before on the break trade alone (row 351: after a winning day -$48 a session, after a losing day +$106) and on 2010-2016 it shrank to about a seventh and was not clear (row 352: +$22 gap, p 0.27; skipping the day after a win COST about $2,300 a year there).
3. Mechanism candidates, not separated here: the auction alternating between balance and trend days; a level tested again soon after it held is weaker; levels built from a wide day sit further away.
4. Outside review J239 (Hydrogen High, code; `scratch/hydrogen_queue_reports/J239.md`, landed 18:54): "ROW 381: THE RESULT STANDS ON 2016-2025", no required fix. Checked: the labels use only earlier days; no mechanical negative gap (feedback of order 1/T; the shuffled control is valid); the pooling weight is the inverse-variance weight and the block bootstrap keeps the rules' dependence; Holm exact. Its optional points: related rules can share a move (kept in by the joint resampling, not removed); the bootstrap's p floor should be 0.001, not 0.0005 (so the one-day p reads 0.001, Holm 0.006: no verdict changes); and three market causes to separate later (balance / trend alternation controlled for yesterday's range, level exhaustion, fast volatility decay against ADR20). Its condition for any use: the same switch on 2010-2016 and forward on the live rules (row 383).

**Next (section 5).** The two switches (1 day, 1 week) are frozen as defined in section 3. Offered to the user: ONE look at 2010-2016 across the library (it needs the library re-run on those years, which opens them for about 45 rules never run there; decisive if the effect is at least half this size, blind to a seventh). A forward tag beside the on/off journal is free. No Sim1 change.
