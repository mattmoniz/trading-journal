# Turning-point anatomy: the stock-market statistics against NQ's own bid / ask volume where NQ turns (register row 412; family / claim `inflection_anatomy_20261209`)

The user, 2026-12-09: "There is something we're missing in this data. Something is missing to give us context. Maybe if we look at the
histories inflection points and compare the the market statistics data to again our bid ask size volume ...something... I feel like
you're missing the forest through the trees a little bit". Written BEFORE any outcome of this study is read. Script
`scripts/edge_plan/inflection_anatomy.py`. Reviewed first by Neon High (J273, `scratch/hydrogen_queue_reports/J273.md`); what was taken
from that review and what was not is at the end.

## What is asked
When NQ pushes to a fresh extreme, sometimes it turns and sometimes it keeps going. At that moment, do the stock-market statistics
(TICK, advance-decline, TRIN) and NQ's own traded volume at the bid and at the ask (net buying, volume, trade size) look DIFFERENT
before a turn than before a continuation, and does comparing the two (the stocks against NQ's own flow) say more than either alone?

"Bid ask size" is read here as the volume TRADED at the bid and at the ask and the average trade size, which exist for all ten years.
The resting order book (the sizes waiting at the bid and ask) exists only for recent months and is not part of this study.

## Why not the picture of the real turning points
A turning point picked afterwards is picked BY its outcome. At the true high the TICK is at its high too, and any reading that snaps
back quickly looks like a warning on pure noise. So the comparison is made at moments a trader can see in real time, and the turns
are shown next to the continuations that looked the same on price.

## Events (causal, from NQ's price only)
- **Candidate**: a one-minute bar m between 10:00 and 90 minutes before the cash close whose close is the highest (lowest) close of
  the last 60 cash-session minutes (at least 30 bars), with an advance from that window's low (decline from its high) of at least
  0.25 x ADR20. ADR20 = the prior 20 sessions' cash range.
- **One position at a time**: entry at the open of bar m+1; the next candidate is looked for only after this one has resolved.
- **The trader's picture (secondary)**: TURN if price moves 0.25 x ADR20 against the run before 0.25 x ADR20 beyond it, CONTINUE if
  the reverse; a bar touching both is a TIE and a candidate still open at the close is OPEN (both counted, neither in the turn rate;
  in dollars a tie is a loss either way and an open one exits at the close).
- **The test's outcome (primary)**: the move AGAINST the run from the entry to the close 60 minutes later, in ADR20. It needs no
  bracket, is never cut off by the close, and has about twice the power of the yes / no label.
- Barriers of 0.15 and 0.40 x ADR20 are reported as a sensitivity, description only.

## Readings (all known at the close of bar m; each signed so that + means "supports the run")
- Position readings need no reference period: where a series sits in its OWN last-60-minute range when price is at its extreme
  (1 = also at its extreme, 0 = at the opposite end). NQ's cumulative net buying (ask minus bid volume), the TICK (five-minute mean,
  Nasdaq-100), the advance-decline line (Nasdaq-100).
- The rest (description only): net buying as a share of volume over 5 / 15 / 60 minutes, volume and trade size against the same
  minute of the prior 20 sessions, price outrunning the flow, the 15-minute TICK and advance-decline slopes, TRIN, extreme TICK
  prints with and against the run, the NYSE TICK, price outrunning advance-decline, the top 100 against all Nasdaq issues, and three
  comparisons of the flow with the stocks.
- NQ's own state is in every regression: the size of the run, the clock, realised volatility, the day's move so far, whether it is
  also the session's extreme, how straight the last 30 minutes were, the last 15 minutes' move, and the side.

## The three tests (two-sided; Holm at 0.05 over the three; t clustered by session)
- **P1, the stocks confirm.** The average of the TICK position and the advance-decline position. Reason: a new extreme the stocks
  do not share is carried by a few large names or by futures alone.
- **P2, NQ's own net buying confirms.** The cumulative net buying position. Reason: a new high on net buying that has stopped making
  highs is the textbook divergence (effort has left, price has not yet).
- **P3, the comparison the user asked for.** The product of P1 and P2 with both in the regression: is a new extreme that NEITHER the
  stocks NOR NQ's own flow confirms different from one that only one of them fails to confirm?
- Search half 2016-10-03..2020-12-31. A test is frozen only if it passes Holm there, has the same sign in both parts (split
  2019-01-01), AND clears the money hurdle below. Everything else in the output (about 20 readings, the model groups, the average
  paths) is description: a lead from it would need its own registration.

## The money hurdle, stated before the look
The hurdle is set in turn rate, because the dollars depend on the period's own range. At the recent range (about 300 points a day,
so 0.25 x ADR20 is about 75 points = 150 dollars on one MNQ) and 4 dollars a round trip (2 commission + 2 ticks each way), break-even
is a turn rate of about 51 (fade) or 49 percent (follow), and 55 percent is about 11 dollars a trade. In 2017-2019 the range was about
80 points, the barrier 40 dollars, and 55 percent only breaks even. A reading is worth a paper log only if a third of the events (its
top or bottom third) turns at 55 percent or more, or 45 percent or less. A statistically clear difference smaller than that is
reported as "real but too small to trade" and nothing is frozen. Dollars in the output are at each period's own range.

Null check before the look (fake prices: a random walk per session, the real readings kept, so nothing can matter): turn rate 50.1
percent on 3,334 resolved events, the three tests t -0.83 / -0.22 / +0.11, the largest of 21 description readings abs t 2.14 (what
chance gives), the all-readings model WORSE than the NQ-only one out of sample. The machinery does not manufacture a result.

## What a pass would earn, and what the second half is
2021-01-01..2025-05-16 has NOT been read for these events, but it has been read by five other breadth studies (rows 405, 406, 407,
409, 410), so it is not called untouched. A frozen test is checked on it ONCE (Holm over the frozen tests, a different-session
placebo, both parts): a pass earns a counts-only paper log (the WATCH bar) and nothing else. No order, no Sim1 seat and no filter on
any trade comes from history alone. The months after 2025-05-16 are not read.

## Odds, before the look
Rows 144-146 (delta absorption), 222 (pause anatomy), 288, 291 (stalled pushes, push scorecard) and 406 (broad against hollow
breaks) each asked a piece of this and none was shown. The same-minute link between the stocks and NQ is +0.5, and NQ moves first by
about a minute. Chance that any of the three freezes on the search half: 10 to 15 percent (Neon: under 10 to 15). Chance it then
holds on the second half: about half of that. The likely result is a clear picture of WHY these readings do not separate turns from
continuations, which is worth having once and closes the question at the minute level.

## Tree
- FROZEN and holds on the second half: a counts-only paper log of the candidates with the reading; read at 40 / 80 / 160 events.
- FROZEN, fails the second half: NOT SHOWN, with both halves' numbers.
- Nothing frozen: NOT SHOWN on the search half; the second half is not read. The minute-level question is closed for these readings
  (not re-tested in other shapes on 2016-2025); the next breadth work is the day-type test Neon ranks first (breadth as a label for
  the kind of day, not as a trigger).
- Autopsy either way goes in register row 412.

## Neon's review (J273): taken and not taken
Taken: no hindsight picture (turns and continuations from the same real-time rule, side by side); a causal one-at-a-time rule in
place of "one candidate per run"; the uncensored 60-minute move as the primary outcome; three tests, not ten; NQ's own state in the
same regression; the second half not called untouched and a pass worth a paper log only; a money hurdle before the look.
Not taken: "do not run it" (the user asked for it, and a decisive answer on the search half costs one logged look); the opposite-colour
stall-bar trigger with one event a side a session (it replaces the user's question with a specific pattern); a 252-day rank (the
position readings use no reference period at all). Neon's dollar figure for the 0.25 x ADR20 barrier (320 to 470 dollars on one MNQ)
is wrong: 0.25 x ADR20 is about 60 to 90 points, 120 to 180 dollars.

## Wiring
Ledger look before any outcome (`log_look.mjs`, family `inflection_anatomy_20261209`, group `breadth_2016_2025`); claim via
`scripts/edge_plan/record_claim_inflection_anatomy_20261209.mjs`; outputs `scratch/breadth/inflection/`. The minute table (`build`)
reads no outcome and passed a truncation test (rebuilt on data cut mid-session at 2018-06-29 12:00 and 2022-03-16 14:07: every column
identical before the cut).

## Result (2026-12-09; search half 2016-10-03..2020-12-31 only; look 1133; the second half was NOT read for this row)
**NOT SHOWN on all three; nothing frozen.**
- Events: 4,045 real-time candidates on 1,048 sessions (3.9 a session); 1,780 turned, 1,946 continued, 319 still open at the close,
  no ties. Turn rate 47.8 percent (a slight lean to continuing; every year 46.5 to 48.3). Following every candidate lost 2.49 dollars
  a trade after costs, fading every one lost 5.51 (that period's range: about 105 points a day).
- P1, the stocks confirm: t +1.24 (p 0.21). Turn rate 45.5 percent when the stocks did NOT confirm against 49.0 when they did:
  the textbook divergence leans the wrong way, and not reliably.
- P2, NQ's own net buying confirms: t +0.03. Turn rate 47.5 against 48.5.
- P3, the two together: t -0.10.
- The picture (`scratch/breadth/inflection/turning_points_anatomy.png`): over the 30 minutes into the extreme the average run, TICK,
  NQ net buying (3.9 percent of volume in both groups) and NQ volume (1.2 standard deviations above usual in both) are the same
  line for turns and continuations. The advance-decline line rose slightly MORE before turns (+20 stocks against +18).
- All readings together, out of sample: no better than NQ's own state (gain +0.17 per thousand, p 0.44; the stock readings alone
  -0.54; the flow readings alone +0.37, p 0.32). The top fifth of the combined model turned 49.2 percent, the bottom fifth 45.9.
- Barriers of 0.15 / 0.40 x ADR20: turn rate 48.7 / 48.8 percent, the same picture.
- Of the 21 description readings one stood out (NQ's net buying ahead of the advance-decline line: t -3.09). By this prereg that is a
  lead needing its own registration: row 413 (`docs/FLOW_AHEAD_OF_STOCKS_PREREG_20261209.md`), where it did not hold.

Autopsy. At a one-minute bar the stocks and NQ's own tape carry the same information as NQ's price: a fresh extreme comes with TICK,
advance-decline, net buying and volume all at their own extremes whether or not it then turns. What separates a turn from a
continuation is not in these readings at this resolution. Closed for these readings at the minute level (not re-tested in other
shapes on 2016-2025).
