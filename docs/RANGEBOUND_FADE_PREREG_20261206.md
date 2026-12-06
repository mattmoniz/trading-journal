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
  reading in the window, **2,142 with a reading** (1,145 sells at the high, 999 buys at the low; on 1,222 days), **2,082 ranked**:
  LOW (most rangebound) 690 (372 to 2022), MID 699, HIGH 693. The range at the touch is about 0.48 of ADR20; the stop is 218
  dollars at the median on one MNQ (quartiles 157 / 218 / 301), the target twice that. As expected the thirds are largely a clock:
  median reading 0.53 / 0.81 / 0.99 and median entry 13:28 / 11:34 / 10:38 for LOW / MID / HIGH, which is why the clock windows are
  described beside the counted tests. Power, rough, before any outcome: with a per-trade spread near 300 dollars T1's standard
  error is about 12 dollars, so it finds about 31 dollars a trade 4 times in 5; T2 finds about 48. Odds of section 6 unchanged.
