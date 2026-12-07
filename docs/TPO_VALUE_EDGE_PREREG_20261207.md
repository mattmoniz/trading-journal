# A multi-day TPO value edge that keeps refusing price: the user's 5 / 10 day idea (register row 364)

Pre-registration, written 2026-12-07 10:34 ET, BEFORE any outcome of these rules has been read. Family and claim `tpo_value_edge_20261207`.
Script `scripts/edge_plan/tpo_value_edge.py` (stages `selftest | power | precheck | run | audit | dryrun`). NQ cash sessions, 2016-09-09 to
2025-05-16 only (nothing held back, no 2010-2016 vault).

**The idea, in the user's words (2026-12-07):** "keep an eye on the 5 single day and 10 single day TPO rotations to see if the market keeps
having a hard time moving value past a certain level, it might be a good spot to go long or short from a larger market perspective", and
"Use documentation as to how to use TPO appropriately". Told the size and the odds first; the user: "Im fine with 1".

## 1. Mechanism (written before the data)

When price has gone past a price and value did not follow, someone was willing to trade against the move there in size. If they are still
there, the next test of that price should fail more often than a test of a value edge nobody has tested yet, and fading a failed test there
should pay. Our own record to hold against it: levels have not acted as walls or magnets on the two Sim1 trades (2016-2025), and yesterday's
value edge alone did not hold this morning (row 363, situation 2). A level made by value REPEATEDLY failing across days is a new claim.

## 2. TPO by the documentation

Sources and the full reading: `docs/FAILED_BREAKS_PREREG_20261207.md` section 6 (Sierra Chart's "TPO Profile Chart" page; the CBOT "Six-Part
Study Guide to Market Profile"). What is used here:

- **The profile (Sierra's rule).** A letter each half hour of the cash session (13 letters, 09:30-15:59) at every price row traded. Point of
  control = the row with the most letters (tie: nearest the middle of the profile, then the lower). Value area = 70% of the letters, grown
  from the point of control one row above against one row below; the larger joins, the other is kept for the next comparison; equal rows
  both join; stop when the total reaches or exceeds 70%. This is Sierra's standard calculation.
- **The reading (CBOT).** Value that stays in place from day to day is balance; its top and bottom are where the market "can trade through
  or reverse"; the test is judged by follow-through (value moves) or the lack of it.
- **What is not known:** the user's own chart settings. A price row here is 0.4% of ADR20 (about 3.75 points today), so the profile has the
  same grain in 2016 as in 2025; the session is the cash session; Sierra's optional two-rows-at-a-time count is not used.

## 3. Exact definitions (each known before it is used)

- **The 5-session (10-session) value range.** From the 5 (10) usable cash sessions before today: CEILING = the highest value-area high,
  FLOOR = the lowest value-area low.
- **CONTESTED edge:** a later session of that window traded past the edge. Its own value, by construction, stayed inside: price went there,
  value did not follow. **FRESH edge:** set at least two sessions ago and not traded past since. **YESTERDAY's edge:** set by yesterday's
  value (shown beside only).
- **Reached today:** the first one-minute bar, 09:30-15:00, that trades past the edge when the bar before closed inside the value range.
- **The trade (row 363's shape):** price trades past the edge from inside, a one-minute bar closes back inside within 30 minutes, in at the
  next open against the poke (no entry after 15:30), wrong one tick past the poke's extreme, target twice the risk, else out at the 15:59
  open; risk at least 3% of ADR20; the first qualifying failed test of each edge a session. Cost 1.5 points.
- **Value did not follow (the premise's outcome):** today's own value area ends at or inside the edge (the ceiling: today's value-area high
  at or under it; the floor: today's value-area low at or above it). The same notion that defines "contested".

## 4. What is counted (2 tests on the 5-session view, Holm at 0.10)

1. **The premise.** Among days when an old edge is reached, value fails to follow MORE often at a CONTESTED edge than at a FRESH one.
   Compared like for like: inside the same time of day of the first trade past the edge (first hour / to 13:00 / later) and the same
   distance of the open from the edge (nearer or farther than the median), averaged with Cochran-Mantel-Haenszel weights; p from resampling
   calendar months. PASS: gap above zero, Holm p at most 0.10, both halves above zero. LEAN: raw p at most 0.10 and both halves.
2. **The trade.** Fading a failed test of a CONTESTED edge makes money after costs. PASS: Holm p at most 0.10, an excess over the FRESH
   arm above zero with p at most 0.10, both halves above zero (`L.verdict`). LEAN: raw p at most 0.10, excess above zero, both halves.

Described, counted 0: the 10-session view (both tests); floor and ceiling apart; edges tested twice or more (36 and 24 trades: counts only
under 30); the fresh and yesterday arms; every old edge; stop only (held to the close, the nearest thing to "a larger perspective" a
day trade allows); periods; cost ladder; the same trade on the volume value area (223 contested trades). No runner, no other target.

## 5. Power and odds, read before any outcome

2,150 sessions with a value area.

| 5-session view | Contested | Fresh | Finds from |
|---|---|---|---|
| Days the edge was reached (premise) | 245 | 269 | a gap of about 8 to 9 points in how often value fails to follow |
| Failed-test trades | 219 (102 floor, 117 ceiling) | 236 | about 53 dollars a trade (0.0289 of ADR) |

10-session view: 173 / 208 reached, 147 / 192 trades (finds from about 76 dollars). About 25 contested trades a year on the 5-session view,
every full year between 21 and 32.

- **The trade test is weak.** It sees an edge only from about 53 dollars a trade; the break trade made about 25 on these years. Told to
  the user before the look.
- **Odds, said before the look.** Premise: PASS about 1 in 8. Trade: PASS about 1 in 15. Both NOT SHOWN: about 3 in 4, and for the trade
  a miss means "cannot tell", not "no".

## 6. Next steps, fixed now

- **Premise PASS or LEAN, trade not:** the level matters but this entry does not capture it. A live flag (Models tab, log only) marking
  contested edges, and one differently-shaped entry tested on fresh days only.
- **Trade PASS:** one check on data it was not found on (the held-back year, with the user's go), then paper, then Sim1.
- **Both NOT SHOWN:** parked (the trade test is not a powered null). No other window, row size, lookback, target or edge definition on
  2016-09 to 2025-05.

## 7. Limits

- The user's chart settings are unknown; a different row size or session moves the value area a little (letter count against volume value
  area: a median of 2.7% of ADR apart).
- "Value did not follow" is read from the value-area high or low, the same line that defines the edge. On random walks it happens on about
  one reached day in four.
- Usable sessions only: a window skips half days and thin roll days.
- On 10 sessions in 8.6 years both edges give a trade the same day; each is scored on its own.

## 8. Build notes and checks before the look

- Self-test 26 of 26 (Sierra's rule on hand-made profiles, the edge and its count of refusals, a toy session through the finder, the scoring
  and the second method). Dry run on made-up bars: passes end to end.
- **No-skill check on exact random walks (24 seeds, no market data):** a walk has no memory, so both tests must read zero. Premise gap
  -0.009 (noise 0.032) on the 5-session view and -0.001 (0.028) on the 10-session view; the trade at a contested edge +0.016 R (noise 0.081),
  target reached 33.3%. No bias built into either statistic. (Finer distance groups: -0.03, inside the noise.)
- **Every day's value area (2,150), every edge (8,570), every reached event (895) and every trade (1,794) rebuilt by a second method on the
  raw float files** (letters as a set of pairs, the value area grown over a dictionary, real long / short logic, clock strings): 0
  mismatches. Outcome-blind.
- Outside review: section 9.

## 9. Outside review (before the look; no outcome of these rules has been read)

**Gemini Hydrogen High, job J226, review only, no data: `ROW 364: SAFE TO SPEND`, no required fixes**
(`scratch/hydrogen_queue_reports/J226.md`). Data guards, lookahead (a session's own value area is used only as the premise's outcome), the
TPO construction against Sierra's rule, the statistics and the crash paths: none found. Its notes, kept as limits and not acted on:

- The premise comparison: the remaining built-in lean, from the coarse distance split, pushes the gap DOWN (conservative). That agrees with
  the random-walk check (-0.009 with two distance groups, -0.03 with four or eight).
- The definition is a fair reading, and each thing a veteran would miss makes the tests HARDER, not easier: no requirement that the days'
  value areas overlap or cluster at one shelf; one poke of one tick counts as a refusal; the trade is an intraday scalp with a tight stop,
  not a swing "from a larger market perspective".
