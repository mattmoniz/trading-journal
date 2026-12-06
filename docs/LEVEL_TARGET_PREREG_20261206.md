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

## 9. Result (look 1000, 2026-12-06 14:37 ET; `scratch/edge_plan/level_target/result.json`, `run.log`, `trades_*.parquet`)

By the frozen rule: **break and run NOT SHOWN** (Holm p 0.82); **strong open WIDER, NOT THE LEVEL** (the counted test raw p 0.086,
Holm 0.17). On neither trade does a target placed at a recognized level beat a target the same distance away that ignores levels.

Dollars a trade on one MNQ at ADR20 910.4 (averages over all trades in the group, winners and losers together):

| | Strong open | Break and run |
|---|---|---|
| Trades with a recognized level in reach | 530 of 926 (57%) | 2,016 of 4,007 (50%) |
| Typical target now -> at the level | 455 -> 632 dollars (1.39 x) | 798 -> 1,136 dollars (1.33 x) |
| **Level target minus same-distance control, affected trades (counted)** | **+7.80** (90% -1.6 to +17.5), p 0.086; halves -3.7 / +19.3 | **-2.00** (-5.7 to +1.7), p 0.82; halves -1.3 / -2.6 |
| Same, harsher fills | +7.93 (p 0.079) | -1.76 (p 0.79) |
| Level target minus the trade as it is, all trades (described) | +9.27 (+0.6 to +17.7), p 0.039; halves +0.5 / +17.4; 2023-25 +12.0 | +1.67 (-1.6 to +4.9), p 0.20; halves +0.0 / +3.2 |
| Control minus the trade as it is, affected trades (described) | +8.39 (p 0.12) | +5.31 (p 0.052) |
| Target reached: at the level / at control distances | 27% / 26% | 9% / 10% |
| Of those reached, went on a further 0.1 of the target distance | 89% / 91% | 91% / 89% |
| Book as it is -> with the level target: a trade | +48.30 -> +57.57 | +24.66 -> +26.32 |
| Reward per unit of swing / deepest drawdown | 1.27 -> 1.37 / 4,476 -> 4,156 | 1.04 -> 1.05 / 9,784 -> 11,194 |

- **Autopsy: levels do not stop these moves.** Once price reaches a recognized level it goes on at least a further tenth of the
  target distance about 9 times in 10, the same as at a price that is not a level (89% against 91%; 91% against 89%). A level is
  reached no more often than a non-level price the same distance away (27% against 26%; 9% against 10%). So where the target
  sits changes nothing; only how far it sits.
- **Break and run.** The level target is, if anything, slightly worse than the same distances without levels (-2.00; 4 of the 8
  full years below zero). Against the trade as it is it adds +1.67 a trade, which cannot be told from zero, and it deepens the
  drawdown (9,784 to 11,194). By level group against the control: prior day -2.1 (734), prior week -0.7 (1,213), overnight -23.0 (69).
- **Strong open.** Moving the target out to the level added +9.27 a trade on these years, but the same distances without levels
  added +8.39 on the affected trades; the level's own part (+7.80) is negative in the first half and under the bar. This is the
  wider-target picture of row 349 again (there 1.5 x was a lean, not a pass), on the window the trade was chosen on. By group:
  prior day -3.5 (247), prior week +13.3 (227), overnight +35.6 (56): splits of a result that did not pass, not offered as leads.
- **Audit.** 11,080 of 11,080 prior-day and overnight levels equal a recount from the bars; every pick (926 and 4,007) equals a
  recount by a sort; 530 of 530 and 2,016 of 2,016 level-target results equal the plain walker written from this document; each
  trade as it is reproduces its saved book on 100%. Self-test 9 of 9.
- **Against section 6.** I gave SHOWN about 1 in 8 and 1 in 10: neither. I expected the level target to beat today's target on
  break and run on these years (3 in 5): it did not clearly (+1.67), because only half the trades have a level in reach and a
  target 1.33 x away is reached 9% of the time.

Limits. One level list, one cap, one control; the value areas come from the app's own profile function. The window is the one both
trades were chosen on. Round numbers and formula pivots were left out (section 3).

Next (section 7): parked (co-025). No look at 2010-2016 is asked for either book. Sim1 and the paper logs are unchanged. No other
level list, cap or control on these years. The strong open's wider target stays where row 349 left it: a lean on the in-sample
window, not offered again unless the user raises it.
