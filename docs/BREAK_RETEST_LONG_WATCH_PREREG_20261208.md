# Row 387: a paper WATCH log of the long-only retest trade, next to break and run

Registered 2026-12-08 07:00 ET, before the first session it counts (the cash session of 2026-12-08). Family / claim `break_retest_long_watch_20261208`. Script `scripts/edge_plan/break_retest_long_forward.py`. No order, no server change, no restart; Sim1 unchanged.

## 1. Why (the user, 2026-12-07 night)

After row 386 (the retest entry is worse than break and run's market entry on history; a retest-entered LONG still earned about +25 dollars a filled trade against +3 for a short): "I think retests may work better for longs", and to my offer of a paper log beside the real trade with no orders: "Yea wire it in".

## 2. The rule (frozen; row 386's retest arm, long breaks only)

- Events: break and run's own (row 325's book: the first break of the overnight range and of the first hour's range in cash hours), UP breaks only.
- Entry: a buy limit at the broken range high, resting from the bar after the break bar for 30 minutes; filled only if price trades through the high by a tick (or opens below it: filled at that open). No fill = no trade.
- Exit: target = the distance from the entry down to the range low, above the entry; stop = a quarter of it below; tick grid; out at the cash close. On an intrabar fill the stop counts on the fill bar, the target does not. `expand_retest.retest` unchanged (imported).
- Logged beside each event: break and run's own market-entry paper result for the same break (the twin).
- Dollars: one MNQ, 2 dollars a point, 1 point of costs a filled trade (the break and run paper log's convention).

## 3. What it is, and what it is not

- A WATCH log: the user can see it whenever they ask (`show`). It is not blind, and for that reason it is NOT evidence and decides nothing: it cannot put a trade on Sim1, change break and run's entry, or be read as "working".
- Power, said first: on history the retest arm against the market entry differs by about 18 dollars a day with a day-to-day spread near 235; resolving that takes years of forward days, and the retest trade's own +25 a trade cannot be told from zero in under roughly 400 filled trades. Six weeks give about 25 to 30 long breaks.
- It stays out of break and run's own blind paper log and read (row 328): the twin column here is shown only in this watch log's `show`, which the user asked for; break and run's registered read at 60 paper trades or 2027-01-18 is not run or replaced by it. Until that read, `show` prints the twin's result ONLY as the paired difference is hidden: see section 4.

## 4. Keeping break and run's read clean

Break and run's results stay hidden until its one read. So until 2027-01-18 (or that read, whichever is first) `show` prints the retest trade's own rows and totals and the COUNT of twins, not the twin's dollars. After that read the twin's dollars are shown too.

## 5. Next steps

- Six-week check 2027-01-19 (the forward-test cap): counts, fills, anything broken; the user decides keep / stop. Stop rule: the user's word.
- Any use beyond watching needs its own registered test on years the trade was not found on (2010-2016, one look, the user's go).
