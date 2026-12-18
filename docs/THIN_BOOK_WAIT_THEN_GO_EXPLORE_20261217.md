# The book goes thin: wait 30 s / 1 min / 2 min, then go WITH the way price moved? (2026-12-17, register row 672; explore, THREE counted tests, Holm)

**Asked:** the user 12-17 'So the book is thin, and you wait one minute. Does that help lean into a direction waiting a minute after the book is thin or two minutes or 30 seconds? It kind of sounds like a vol expansion contraction type of thing.'
**Why it might work (written before any reading):** row 670: a thin book for the time of day means a bigger next hour (expansion). If the move that follows a thinning has a direction, the first 30 s - 2 min of it should show the side, and the rest of the expansion should carry on that way. Why it might not: rows 20 / 52-73 (the liquidity-vacuum series: with a fast move when the book is pulled) found nothing, though with only a handful of real-depth days; rows 255 / 609-612 found the book's side no help.
**Data:** per-second NQ book `scratch/depth_persec_20261021` (RTH only), the same files and contract match as row 670 (`book_thickness_range.pick_files`), sessions 2026-07-23..2026-12-16 with >= 10 prior depth sessions. Prices = the file's own bid / ask (mid).
**Thin moment (causal, hr-003):** D(s) = median of b40 + a40 over the 60 seconds up to s; z(s) = log D(s) minus that minute-of-day's mean log book over the prior 20 sessions (>= 10). The session's THIN line = the 10th percentile of z over all seconds of the prior 20 sessions (no fixed number). A THIN EVENT = the first second z <= the line after at least 300 seconds above it; at most one event per 15 minutes; 09:45:00..15:30:00 only.
**Trade (each wait W = 30, 60, 120 s):** side = the sign of mid(t0 + W) - mid(t0) (none if flat); enter at mid(t0 + W); out at mid 15 minutes later; cost 1 point (spread + commission on 1 MNQ). $ = 2 x points.
**Control, same pass (hr-041):** for every event, 5 random seconds of the same session (09:45-15:30), the same wait-then-go rule.
**Counted tests (3, one per W):** event average after cost minus the random-time average > 0, sessions resampled (2,000), one-sided, Holm over the three at 0.05; a W PASSES only if, in addition, the event average after cost is itself > 0 and the gap is > 0 in both date halves.
**Described:** exits at 5 and 30 minutes; the same rule on THICK events (z >= the 90th percentile line); how far price travels after thin events vs random times (the expansion itself); events after a quiet 15 minutes (contraction -> expansion, the user's framing) vs after a busy one; long vs short.
**Speed note:** a 30-second wait is for Sim1's automation, not hand entry (the user can't trade on seconds).
**Then:** PASS -> a forward paper log of the passing wait (no orders), then the user's word. NOT SHOWN -> the thin book stays a size forecast (row 670), not a direction tool.

## Result 2026-12-17 14:56 (look 1755): ALL THREE NOT SHOWN
- 95 sessions (2026-08-06..12-16), ~3 thin moments a day (307). Going with the move, out 15 min, after a 1-point cost, vs 5 random times each:
  - wait 30 s: +3.43 pts a trade (~$7 a MNQ) vs random -0.20; gap +3.6 (90% -1.2..+8.5), p 0.10, Holm 0.30; halves +1.1 / +6.4.
  - wait 60 s: +0.16 vs -1.69; gap +1.9, p 0.27, Holm 0.54; halves -3.3 / +7.7.
  - wait 120 s: -1.02 vs -2.32; gap +1.3, p 0.34, Holm 0.54; halves -1.6 / +4.6.
- Longs lose and shorts win at every wait (30 s: long -4.6 on 147, short +11.0 on 156): that is the October-December fall in NQ, not the book.
- Exits at 5 or 30 minutes: no better. Thick-book moments: no better. After a quiet 15 minutes vs a busy one (the contraction -> expansion framing): the same (+0.1 vs +0.2).
- The expansion itself shows: price travels 39 pts in the 15 minutes after a thin moment vs 26 after a thick one (36 at random times). The book says HOW FAR, the first two minutes do not say WHICH WAY.
- Then: the thin book stays a size forecast (row 670). Parked, not retired (co-025).
