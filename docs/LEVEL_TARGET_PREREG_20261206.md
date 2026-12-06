# The target pushed out to the nearest recognized level, on the two proven trades: plan written before any result (register row 353)

Written 2026-12-06, after 14:30 ET. Family `level_target_20261206`. Script `scripts/edge_plan/level_target.py`.

User, 2026-12-06, after the day-after-a-win rule failed its look at 2010-2016: "I also wondering if we push targets out to the
nearest most prevalent level that is recognizable to the market".

## 1. What is already known (so this test asks something new)

- Row 349 (2016-2025, the window both trades were chosen on): on break and run every target wider than today's earned more
  (+9.95 dollars a trade at 1.5 x D). Row 350: the same wider target on 2010-2016 earned nothing (-0.98). So "a wider target"
  alone is a lead that failed on older years, and seeing it pay again on 2016-2025 would be no news.
- The user's idea is different in one respect: the target is not a fixed multiple but a PLACE the market watches. That is new only
  if the place matters. So the counted question is the level against a target the same distance away that is not at a level.
- No level-as-target test exists for these two trades (the "landmark" study of 2026-11-26 was about time in the trade).

## 2. Question

When the target of the strong open or of break and run is moved out to the nearest recognized level beyond it, does the trade earn
more than with a target moved out by the same distances but not placed at a level?

## 3. The recognized levels (frozen; all known by 09:30 of the session)

My reading of "most prevalent ... recognizable to the market": the levels most traders watch. From the library's own level list
on the long history (`good_list.levels_for`, value areas by the app's `computeProfile`), same contract only:

- prior cash session: high, low, close, value-area high, value-area low, POC (the most-traded price);
- prior week: high, low, value-area high, value-area low, POC;
- this session's overnight high and low (18:00-09:29).

Left out on purpose: floor pivots and Camarilla levels (15 formula levels a session; with them a "level" sits a few points past
almost any price and the test would test nothing), round numbers (their spacing against the day's range changed four-fold over the
window), and the running VWAP (it moves).

## 4. The rule (frozen)

For every trade of the two saved NQ books (2016-11-18..2025-05-16; strong open 926 trades, break and run 4,007):

- **Level target.** Among the recognized levels that lie BEYOND the trade's current target in the trade's direction and no further
  than 3 times the current target's distance from the entry (3 is the widest ratio row 349 looked at), take the nearest. The
  target becomes that level's price (on the tick grid). Stop, entry and time exit are unchanged. A trade with no such level keeps
  its current target ("not affected").
- **Control: same distance, no level.** For each affected trade, the level's distance as a multiple of the trade's own target
  distance is replaced by the multiple of each of the previous 10 affected trades of the same book (wrapping at the start); the
  trade is walked at each of those 10 targets and the 10 results are averaged. Same trade, same stop, same spread of distances;
  only the link between the day and where its level sits is broken.
- Fills as in the books: the barrier, or the bar's open when it opened beyond it; stop first when both are inside one bar.

## 5. Counted tests (one EXPLORE look, ledger tests = 2, Holm)

For each book: **the level target minus the control, a trade, over the affected trades, is above zero** (one-sided house p,
`target_extender.stat`).

- **SHOWN:** Holm p < 0.05, both halves and 2023-25 above zero, AND the level target minus the trade as it is (all trades) is above
  zero in both halves.
- **LEAN:** raw p < 0.05 and both halves above zero, not a pass.
- **WIDER, NOT THE LEVEL:** the level target beats the trade as it is (raw p < 0.05, both halves) but does not beat the control.
- **NOT SHOWN:** anything else.

Described beside them: how many trades are affected and how far the level is; which levels are chosen; the level target against
the trade as it is over all trades (dollars a trade, the book's dollars a year, reward per unit of swing, deepest drawdown); the
control against the trade as it is; how often the level is reached against the control distances; of those reached, the share that
went on a further 0.1 of the target distance (do levels stop price more than other prices do); by level group (prior day / prior
week / overnight); harsher fills (the target must trade one tick through); by year.

## 6. Power and odds, said before the run

Counts and power go in section 8 from the counts-only step. Expected: about half to two thirds of trades have a level in reach.

My odds: the level beats the same-distance control (SHOWN) on break and run about 1 in 8; on the strong open about 1 in 10; a lean
on either about 1 in 5. Reason: a target's place changes what a trade earns only if price behaves differently after reaching that
place, and the library's level fades on the same long history did not show that levels turn price reliably. Separately, the level
target will probably beat today's target on break and run on these years (about 3 in 5), because any wider target did; that alone
is the row 349 lead again and counts for nothing here.

Stated for the record: two leads found on this window for the break trade failed their looks at 2010-2016 today (rows 350, 352).

## 7. What each outcome means (next-step tree)

- **SHOWN on a book:** the user is asked for ONE look at 2010-2016 for that book with this exact rule (power first; odds shaded
  for the two failures above). Nothing changes on Sim1 or the paper log before that holds.
- **WIDER, NOT THE LEVEL:** the gain is the extra distance, which is row 349's lead and failed on 2010-2016 (row 350). Parked
  with it; no look asked.
- **LEAN / NOT SHOWN:** parked (co-025) with the autopsy: how often levels are reached, and whether price stops at them more than
  at other prices. No other level list, cap, or control on these years.

## 8. Amendment log

- 2026-12-06 14:37, before the run. Self-test 9 of 9 on made-up bars: the pick by hand (nearest beyond the target, the 3 x cap, a
  level at the target itself is not used, the short mirror), a hand walk of the three arms, harsher fills, a driftless tick walk on
  which the level target is no better than the control (-2.2, standard error 2.2), and a built-in wall at the level, which is found
  (+55.6, p 0.0001; price went on past the level 6% of the time against 80% at control distances). Counts-only step (`probe`, no
  outcome walked): strong open 530 of 926 trades have a recognized level in reach (57%; halves 60% / 55%), the level at a median
  1.39 x the target's distance (quartiles 1.15 / 1.89); break and run 2,016 of 4,007 (50%; 51% / 50%), median 1.33 (1.14 / 1.68).
  Every level type is chosen (prior-week levels most often on break and run). Power, a rough figure before any outcome: with a
  per-trade spread of the difference near 250 dollars, the standard error is about 6 dollars an affected trade on break and run
  and about 11 on the strong open, so the test finds about 15 and 27 dollars an affected trade 4 times in 5. Odds of section 6
  unchanged.
