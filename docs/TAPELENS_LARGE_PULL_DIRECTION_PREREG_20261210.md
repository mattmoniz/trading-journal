# FROZEN prereg: do LARGE pulls point the way price goes next? (register row 440, 2026-12-10)

Asked by the user on 2026-12-10, after the TapeLens pull triangles were split into three sizes: "I really just wanna know if the large sized pulls have an impact on direction". Frozen 18:45 ET, before any outcome was read.

## Why it could matter (who is forced, and when)
A LARGE pull means most of the resting orders in front of price, and a big number of contracts, were cancelled during a big move. There are two readings, both plausible, and they point opposite ways:
- **Informed withdrawal:** the people quoting there expect price to go through, so they step away. Price keeps going (continuation).
- **Hollow move:** nobody paid up for the move. Once the orders come back it stalls (reversal).

Either direction is useful, so the test is two-sided.

## Events
- **Data:** NQ 500-volume bars from the TapeLens replay, classified with `scripts/tape_state/states.py` (one continuous chain from 2026-07-10).
- **LARGE pull:** `pull_tier == 3`. The bar is a PULLED big move whose pulled contracts rank at or above the 80th percentile of the last 300 pulled bars (only bars before it), AND at least 75% of the book ahead was cancelled. This is the same rule as the large triangle in TapeLens.cpp.
- **Direction:** the pull direction, meaning the direction the bar moved.
- **Sessions, scored separately:**
  - RTH: event bars starting 09:35-15:45 ET.
  - Globex: event bars starting 18:00-09:25 ET.
- **Windows:**
  - TEST = 2026-07-24..2026-11-20 (85 days). Pull follow-through has never been read on these days.
  - EXPLORE = 2026-11-23..2026-12-09 (12 days, reported apart). Untiered PULLED follow-through was already seen on these days, in looks 1184 and 1185.

## The measure (raw move, no stop or target: the first screen of the 12-06 method)
- **Entry:** the next bar's open.
- **Measure:** the move in points, in the pull direction, to the close of the bar H bars after the event, for H = 5, 10 and 20.
- **RTH cutoff:** the window ends at the last bar closing by 16:00.
- **Also reported:** the best and worst excursion inside the window.

## Comparison groups (same computation, same days)
- MEDIUM pulls (tier 2) and SMALL pulls (tier 1).
- TOOK bars (big moves the aggressive side traded through), in the bar's own direction.

## Statistics
- The mean move over events.
- The day-blocked 90% CI of the day means (`scripts/quant/validate.py` `block_ci`), and t = mean of day means / its standard error.

## Verdict (TEST window, H = 10 is the main horizon)
- **Watch-bar lean:** |t| of at least 2 at H = 10, the same sign at H = 5 and H = 20, and the same sign on EXPLORE. A plus sign is called a continuation lean and a minus sign a reversal lean.
  - If RTH or Globex meets it, that session gets a free paper log on new days. It is called a lean, not an edge.
- **Money bar:** a lean whose size is also above about 1.5 points (one MNQ round trip plus slippage), confirmed on new days. Only that goes near a trade.
- **Large vs TOOK:** LARGE minus TOOK at H = 10 is reported. If a LARGE pull moves the same way as any big move, the pull size adds nothing.
- **NOT SHOWN:** neither session meets the watch bar. Large pulls stay a chart-reading aid, and that counts as one null for this idea.

## Power (from the size of the data, no outcomes)
- **RTH:** roughly 5 or more LARGE events a day over 85 days. A 10-bar NQ move has a spread of very roughly 10-15 points, so the day-mean standard error is about 0.6-0.9 points. The test can see a lean of about 1.5-2 points: about the cost of a trade, and no finer.
- **Globex:** more events per day, but smaller moves.
- **My odds:** about 1 in 3 that either session shows a watch-bar lean. A money-bar size is less likely.

## Next-step tree
- **A lean in either session:** nightly paper log of LARGE pulls in that session (forward days only). Recheck after 40 new days.
- **Continuation and reversal both absent:** park it. If anything is tested later, it is "large pull at a known level" (`docs/TAPELENS_AT_LEVELS_PLAN_DRAFT_20261210.md`), not the pull alone.
- **A big gap vs TOOK but no direction:** a size-of-move question (a volatility marker), not direction; reported only.
