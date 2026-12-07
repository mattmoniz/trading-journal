# Fading the day's high or low when the Brk reading says "rangebound": plan written before any result (register row 357)

Written 2026-12-06, after 17:43 ET. Family `rangebound_fade_20261206`. Script `scripts/edge_plan/rangebound_fade.py`.

User, 2026-12-06, after the size forecast did not help inside the two trades (row 356): "What about if its breaking out or not?
Does it help knowing if its rangebound".

## 1. What is already known (so this test asks something new)

- The reading (row 249 / 239, the phone's Brk chip): the chance that the next 120 minutes trade beyond the high or low made so
  far in the session part. It is honest (row 355: under 40% -> the range broke 31% of the time; 100% -> 100%), and it is mostly a
  clock: high at the open, about 55% by 12:30.
- With the two proven trades it did not help (row 355): both act when a break is already under way, so the reading is already
  high at their entries; getting out of a break trade on a falling reading would have cost money.
- Not tested: the other side of the reading. If "rangebound" is real, the trade it points to is a FADE of the range's edge, not a
  filter on a breakout trade. No test of a fade conditioned on this reading exists (register search 2026-12-06).

## 2. Question

When the reading taken well before the touch says the range should hold, does selling a fresh test of the session's high (buying
a fresh test of its low) make money, and does it do better than the same fade after a reading that says a break is likely?

## 3. Data (frozen)

NQ, cash hours, 2019-12-16 (the reading's first day) to 2025-05-16. The saved readings of row 355
(`scratch/edge_plan/brk_behaviour/readings.parquet`, the phone's frozen formula, cut to 2025-05-16 when built; no outcome inside)
and the calibration minute bars of `roster_priority.bars()`. Nothing after 2025-05-16 and nothing of 2010-2016 is read (the
reading does not exist there).

## 4. The trade (frozen; no parameter is searched)

- **Session range:** the high and low of the cash session so far, from 09:30.
- **Fresh test:** a bar starting 10:00 to 15:30 that trades at least one tick through the session's high (or low) as it stood
  before that bar, when no new session high (low) was made in the 30 minutes before. A bar that does both is skipped.
- **Entry:** a resting order at the old extreme: sell at the old high, buy at the old low, filled on that bar at that price.
- **Stop and target:** with R = the session range before the touch, the stop is a quarter of R beyond the extreme and the target
  is the middle of the range (half of R back): 2 to 1. Out after 120 minutes or at 15:59, whichever is first.
- **Fills (conservative):** on the entry bar only the stop can be hit (a target on that bar is not credited); afterwards the
  house walker (stop first when both are inside one bar; a bar that opens beyond a barrier fills at its open). Cost 1 point.
- **The reading used:** the last cash-hours reading made at least 30 and at most 90 minutes before the entry bar (never the
  readings just before the touch: price walking to the edge raises them by construction). No such reading = left out, counted.
- **Rangebound / break-likely:** thirds of that reading by its rank among the previous 250 fades that have one (at least 60);
  LOW third = most rangebound. Only earlier trades are used.

## 5. Counted tests (one EXPLORE look, ledger tests = 2, Holm)

- **T1:** fades in the LOW (most rangebound) third: dollars a trade above zero (one-sided house p).
  SHOWN = Holm p under 0.05 and both halves (to 2022; 2023-25) above zero. LEAN = raw p under 0.05 and both halves above zero.
- **T2:** dollars a trade, LOW third minus HIGH third, differs from zero (two-sided, whole days then months resampled).
  SHOWN / LEAN the same way with the same sign in both halves.

Described beside them: all fades together; each third's count, average, exit mix (target / stop / clock) and winners' and
losers' size; highs against lows; three clock windows (10:00-11:29, 11:30-12:59, 13:00-15:30) and LOW minus HIGH with the thirds
ranked inside each window (is it the reading or just the time of day); by year.

## 6. Power and odds, said before the run

Counts and power go in section 8 from a counts-only step. My odds, shaded because every lead found on these years today failed
its check: T1 SHOWN about 1 in 10, a lean or better about 1 in 5; T2 SHOWN about 1 in 8. Reason for the low odds: the reading is
low when price sits in the middle of the range at midday; by the time price has walked to the edge that information is largely
used up, and plain fades of levels on the long history did not pay.

## 7. What each outcome means (next-step tree)

- **T1 SHOWN:** a lead on 5.4 years with no older-years check of the reading possible. If the clock windows show it is the time of
  day and not the reading, the clock version CAN be checked on years it was not found on, with the user's go. Otherwise next = a
  paper log only, on the user's word. Nothing changes on Sim1.
- **T2 SHOWN without T1:** the reading sorts fades but none of them pays: recorded, parked.
- **LEAN / NOT SHOWN:** parked (co-025) with the autopsy (how often a fresh test turns into a real break, by third). No other
  stop, target, freshness rule, reading lag or band on these years.

## 8. Amendment log

- 2026-12-06 17:54, before the run. Details fixed while writing the script, before any outcome: (a) one position at a time: a fresh
  test while a fade is still open is skipped and counted, and a new fade needs a bar after the exit bar (the user trades one
  contract); (b) the stop distance is snapped outward to the tick and the target distance inward; (c) an entry bar that opens
  beyond the stop exits at its open; (d) "all fades together" means all fades with a reading (ADR20 comes from the reading
  table); (e) the readings exist 09:31 to 14:00, so most entries after 15:00 have no reading in the 30-90 minute window and are
  left out. Self-test 16 of 16 on made-up bars (fresh and not-fresh tests, the mirror, the tick snap, the entry-bar stop, a target
  touched on the entry bar not credited, the clock exits, the open-trade skip, the both-sides skip, the script against a plain
  bar-by-bar loop on 300 made-up sessions, the reading's 30-90 minute window, the dollars, ranks from earlier fades only, a planted
  60 dollars found and none not found, the verdict wording). One check of mine was wrong and corrected before any real number (it
  compared blank ranks to blank ranks, which never match). Counts-only step (`probe`, no outcome printed): 1,397 cash sessions,
  2,726 fresh tests, 1 through both sides, 379 while a fade was open, **2,347 fades**; 45 on days with no reading, 160 with no
  reading in the window, **2,142 with a reading** (1,145 sells at the high, 997 buys at the low; on 1,222 days), **2,082 ranked**:
  LOW (most rangebound) 690 (372 to 2022), MID 699, HIGH 693. The range at the touch is about 0.48 of ADR20; the stop is 218
  dollars at the median on one MNQ (quartiles 157 / 218 / 301), the target twice that. As expected the thirds are largely a clock:
  median reading 0.53 / 0.81 / 0.99 and median entry 13:28 / 11:34 / 10:38 for LOW / MID / HIGH, which is why the clock windows are
  described beside the counted tests. Power, rough, before any outcome: with a per-trade spread near 300 dollars T1's standard
  error is about 12 dollars, so it finds about 31 dollars a trade 4 times in 5; T2 finds about 48. Odds of section 6 unchanged.

## 9. Result (look 1010, 2026-12-06 17:56 ET; `scratch/edge_plan/rangebound_fade/result.json`, `run.log`, `fades.parquet`)

By the frozen rule: **T1 NOT SHOWN** (p 0.996, Holm 0.996); **T2 NOT SHOWN** (p 0.38, Holm 0.77). Fading a fresh test of the
day's high or low lost money at every level of the reading on NQ cash hours 2019-12-16..2025-05-16, and lost a little more, not
less, when the reading said "rangebound".

Dollars on one MNQ at ADR20 910.4, averages over all trades in the group, winners and losers together, after costs.

| | Trades | A trade | Ends at target / stop / clock | A winner / a loser | Median stop |
|---|---|---|---|---|---|
| All fades with a reading (described) | 2,142 | -26.65 (90% -37.0 to -16.3) | | wins 35% | 218 |
| **LOW third = most rangebound (T1)** | 690 | **-34.28** (90% -56.8 to -12.0) | 14% / 50% / 37% | +333 / -261 | 285 |
| MID third | 699 | -22.92 | 23% / 60% / 17% | +334 / -201 | 197 |
| HIGH third = break likely | 693 | -19.60 | 23% / 58% / 19% | +277 / -171 | 172 |
| **LOW minus HIGH (T2)** | | **-14.69** (90% -41.5 to +12.2) | | | |

- **Halves.** T1: to 2022 -55.0, 2023-25 -10.0. T2: -35.1 / +9.2. All fades: -30.3 / -22.1. The tests find 38 (T1) and 46 (T2)
  dollars a trade 4 times in 5.
- **By year, LOW third:** 2020 -53.0 (114), 2021 -34.4 (126), 2022 -76.4 (132), 2023 -45.0 (137), 2024 +30.6 (137), 2025 -27.9
  (44). Five of six years below zero. HIGH third: -20.9, -7.4, -29.5, +13.4, -46.9, -47.6.
- **Sides.** Sell the high -30.3 (1,145), buy the low -22.5 (997); in the LOW third -26.9 (339) and -41.4 (351).
- **Is it the reading or the clock?** Thirds ranked inside each clock window, LOW minus HIGH: 10:00-11:29 -28.3 (p 0.22),
  11:30-12:59 -36.9 (p 0.28), 13:00-15:30 -19.2 (p 0.56). The same sign in all three: at a given time of day a more rangebound
  reading did not make the fade better. Every window loses: -22.2 (872), -28.3 (565), -30.9 (705).
- **Autopsy: what a "rangebound" reading does at the edge.** The reading is honest: the test went on to break a quarter of the
  range beyond the edge 50% of the time after a rangebound reading against 58% after a break-likely one. But price also came
  back to the middle less often (14% against 23%) and far more trades ran out the clock (37% against 19%): price sat near the
  edge. The fade needs better than 2 breaks for each return to the middle; it got 3.6 to 1 (LOW) and 2.5 to 1 (HIGH). And the
  stop is larger then (285 against 172 dollars) because the day's range is wider by the afternoon.
- **Why, in one line.** A test of the day's high or low goes on more often than it fails. That is the fact break and run is
  already paid for: the same 2,142 trades reversed (buy the test, same exits, cost paid again) come to about +22.65 a trade,
  in line with the break trade's own average on these years (about +21.5). The same fact seen from the other side on the same
  years and overlapping breaks: not new evidence and not a new trade (a second break rule on these years is on the
  do-not-retest list).
- **Audit (a flat negative gets the same audit as a too-good result).** A plain bar-by-bar loop written from this document
  gives the identical 2,347 fades on every session (entry, side, extreme, range, exit, price). The reading at 600 of 600 sampled
  fades equals a plain time filter of the readings table, all 30 to 90 minutes old. Ranks at 600 of 600 sampled fades come from
  earlier fades only. On 3,000 made-up sessions with no drift the same machinery averages -0.03 of a stop (within noise of zero)
  against -0.11 of a stop on the real data, so the loss is not built into the fills. A second run reproduced the log exactly.
  Self-test 16 of 16.
- **Against section 6.** I gave T1 about 1 in 10 and T2 about 1 in 8: neither. The result is harsher than a null: the fade is a
  loser on these years (the band for all fades is wholly below zero; described, not a counted test).

Limits. 5.4 years; one stop, target and freshness rule; fills assumed at the old extreme; readings exist 09:31 to 14:00, so most
fades after 15:00 are left out; the reading's weights were fitted on years that include these (that flatters the reading, it
does not hurt it). T1 is not a powered null by co-025's bar (it finds 38 dollars = 0.021 ADR20), so the idea is parked, not
retired.

Next (section 7): parked (co-025). No other stop, target, freshness rule, reading lag or band on these years. The Brk reading
stays what it is: a display on the phone with its one forward read at 1,000 live points. Sim1 and the paper logs are unchanged.

## 10. Correction after the outside review (J218, Gemini Neon, 2026-12-06 21:20 ET)

- **My no-drift check was misread.** Section 9 called the made-up-sessions figure (-0.03 of a stop on 7,036 fades) "within noise
  of zero". Re-run on 12,000 sessions (28,204 fades) it is -0.061 of a stop (standard error 0.008): a real give-away of the
  made-up paths, whose coarse steps jump past the fill price by about 1.2 points on a 20-point stop. On real ticks a resting
  order fills at its price and the comparable give-away is about one tick (0.25 point on a stop of 100 points or more), so
  the size of the made-up bias does not carry over; but the check as I ran and read it did not prove that.
- **Verdicts unchanged.** The reviewer agrees: the fade loses (-26.65 a trade is several times any fill bias), T1 and T2 NOT SHOWN.
- **WITHDRAWN: "the same trades reversed come to about +22.65 a trade, in line with the break trade".** A breakout buyer cannot
  buy at the old extreme after seeing the trade-through; a stop order fills a tick or more beyond it, and part of the fade's
  loss is the fill convention. The statement that a test of the day's high or low goes on more often than it fails stands as
  a description; the dollar equivalence with break and run does not.
