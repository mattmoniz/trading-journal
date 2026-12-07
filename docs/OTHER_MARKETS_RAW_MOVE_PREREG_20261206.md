# Other markets, raw move first: the two Sim1 mechanisms on the Russell and the 10-year note (register row 359)

Frozen 2026-12-06 23:08 ET, before any signal outcome on these markets was read. Family / claim `other_markets_raw_move_20261206`.
Script `scripts/edge_plan/other_markets_raw_move.py` (stages `selftest | power | run | audit`).

## 1. Why, and the mechanism

The user, 2026-12-06 evening, agreed a method reset (pasted from another assistant: "From gemini as ways to proceed and i agree"):
start from a mechanism, not a scan; measure the raw forward move against the same time of day before any stop or target; bring in
other markets. Then: "We have zn too, start with A" (A = the two mechanisms behind the Sim1 trades, on another market).

- **M1, the one-sided first half hour** (the strong open). Who is forced: traders caught against a one-sided open have to get out, and
  large orders that started at the open keep working through the morning.
- **M2, the first break of the overnight range or of the first-hour range** (break and run). Who is forced: stops resting beyond a range
  everyone can see, and traders who must join a break.

Both were found on NQ and held on NQ history; neither is confirmed on NQ since May 2025 (rows 298, 358). This test asks a different
question: does the same mechanism move ANOTHER market, in years that were never read for it.

## 2. What is measured (not a trade)

- **Events from the same functions the NQ trades use** (hr-022): M1 = `opening_half_hour_vault.table` with the frozen rule `IN_BEFORE`
  (the ease-of-movement reading of the first 29 minutes in its top or bottom fifth against the prior 60 sessions; entry at the open of
  the next minute, on the reading's side). M2 = `range_traverse.events`, cells `ON_BO` and `IB_BO` (entry at the open of the bar after
  the break bar, with the break). On NQ the event counts reproduce the two books exactly (926 and 4,063).
- **The raw move:** from the entry to 30, 60 and 120 minutes later (the close of the last bar before the horizon, same contract, same
  session, at most 5 missing minutes), with the event's side, as a share of that session's ADR20. Best and worst excursion inside 120
  minutes beside. No stop, no target. For M2 the move held to the session's last watch bar is described.
- **Counted: the 120-minute move after costs,** for each market and mechanism: 4 tests, Holm at 0.10. p = the larger of the day-block and
  month-block bootstrap (the house `p_one`).
- **The same-clock baseline:** M1 = the sessions outside the fifth, same entry minute, signed by their own reading's side. M2 = what the
  same clock minute does on every other usable session, signed by the event's side.
- **Costs, in ticks, as a share of each event's own ADR20:** Russell 4 ticks (the M2K micro: Lucid's fee plus one tick a side), ladder
  2 / 4 / 6. 10-year note 1.5 ticks (one tick plus fees), ladder 1 / 1.5 / 2.5.
- **Markets and clocks.** RTY 2017-06-08..2025-05-16, cash hours as NQ. ZN 2016-08-26..2025-05-16: its volume steps up at 08:20 ET (read
  from volume by clock minute, no outcome), so its bars are re-clocked by +70 minutes and the unchanged functions read 08:20 as 09:30;
  real bars of 16:45-17:59 ET are dropped first (re-clocked they would read as the next evening inside the same trade date), and the
  loader asserts that no evening bar follows its own main session. ZN trades end at 14:49 ET, before the 15:00 settlement burst.
- **Price unit:** every market's prices are divided so that one unit = 4 ticks (NQ's own point), which keeps the functions' point
  constants (the 1-point minimum range) true to the mechanism. Moves are shares of ADR20, so the unit does not touch the result.
- **Controls, counted 0:** NQ and ES 2016-09-09..2025-05-16 run through the same screen. Those years were read many times for these
  trades, so they prove nothing; they show whether a raw-move screen can see an effect that the stop-and-target trade showed.
- Nothing after 2025-05-16 and nothing before each market's vault date is read (the loader refuses both).

## 3. Power, read before any signal outcome (stage `power`, 2026-12-06 23:06 ET)

Event counts, cost as a share of the range, and the spread of the same-clock 120-minute move over ALL sessions (not split by a signal).
"Found from" = the smallest average move the test finds 80% of the time. NQ's own trades, before costs: M1 0.0276 of ADR20 a trade,
M2 0.0146.

| Market | ADR20 (points) | Cost, share of ADR20 | M1 events | M1 found from | M2 events (days) | M2 found from |
|---|---|---|---|---|---|---|
| RTY | 37.2 | 0.0107 | 815 | 0.0322 | 3,598 (1,928) | 0.0202 |
| ZN | 0.546 | 0.0429 | 898 | 0.0295 | 3,779 (2,082) | 0.0181 |
| NQ (control) | 213 | 0.0047 | 926 | 0.0307 | 4,063 (2,131) | 0.0192 |
| ES (control) | 48.7 | 0.0154 | 919 | 0.0300 | 4,026 (2,133) | 0.0186 |

What this says before the look:
- **The raw 120-minute move is noisier than the trade** (spread about 0.33 of ADR20 against about 0.24 for the stop-and-target trade), so
  the screen cannot reliably see an effect of NQ's size even before costs (found from 0.030 against 0.0276; 0.019 against 0.0146).
- **Costs are a far bigger share of the range off NQ.** On the Russell micro, 4 ticks is 1.07% of the day's range: 39% of NQ's whole M1
  edge and 73% of M2's. On the 10-year note one and a half ticks is 4.3% of the day's range: more than NQ's whole edge on either
  mechanism. To pass after costs, the note would need a move about 2.5 times NQ's on M1 and 5 times on M2.
- ZN is also not on Lucid's approved list (`scripts/quant/contract_specs.json`, the page as read 2026-12-03), and there is no micro ZN.
  A ZN result is evidence about the mechanism, not a prop trade.

**Odds, said now** (I told the user "about 1 in 4" for the Russell before this stage; the cost share lowers it): a counted test passing
after costs: Russell M1 about 1 in 8, Russell M2 about 1 in 15, the note about 1 in 30 each. At least one LEAN or better across the
four: about 1 in 3. Most likely outcome: NOT SHOWN after costs, with the before-cost numbers telling whether the mechanism is there at all.

## 4. Verdict, frozen (each of the 4 counted tests)

- **PASSES THE RAW SCREEN:** the 120-minute move after costs is above zero with Holm p at or under 0.10, AND it beats the same-clock
  baseline (excess above zero, its own one-sided p at or under 0.10), AND both halves are above zero after costs.
- **LEAN:** above zero after costs with unadjusted p at or under 0.10 and both halves above zero, but not all of the above.
- **NOT SHOWN:** anything else. Tagged "could not have seen an NQ-sized effect" where the found-from number is above NQ's own.
- Beside every verdict: the move before costs, the cost ladder, the three horizons, best / worst excursion, years, and the NQ / ES rows.

## 5. Next steps, fixed now

- PASSES: stage 2 on the same years = the full rule (stop and target, tick grid) as NQ trades it, registered on its own; then ONE look at
  that market's months after 2025-05-16 (the user's go); then a paper log; then Sim1.
- LEAN: parked with its number; the user may spend the look at the months after 2025-05-16.
- NOT SHOWN: parked. No other horizon, fifth, range, clock or cost on these years (that would be mining them).
- Retire rule (co-025): a second powered null on the same mechanism and market retires it.
- Failure autopsy to write with the result: whether the before-cost move was there (mechanism present, cost kills it) or absent.

## 6. Limits

- A mean move with no stop is not the trade; a mechanism whose value is in the shape of the path (cut losers fast) can fail this screen.
  The NQ and ES control rows are there to show how much that matters.
- Re-clocking ZN is my mapping of "the open"; the 08:30 releases fall inside its first half hour on many days.
- Costs are assumptions (no measured fills off NQ); fees for non-MNQ markets are provisional.
- Four tests on two markets after hundreds of looks on NQ: a pass is a hypothesis until it holds on months it was not found on.

## 7. Build notes

- Self-test 9 of 9 (hand-worked moves, contract change, stale bar, re-clock, cost, verdict order, rule identity). Two things it caught,
  fixed before any real number: I had taken the code base's `NS` for one second when it is one minute (every horizon was 60 times too
  long); and my stale-bar case expected a drop at exactly 5 missing minutes where the rule keeps it (the case now has 6).
- **The look is held** for the outside critique of this design (Gemini Neon, job J221, asked for by the user: "tell neon what the plan
  is ... Ask it for feedback to critique to improve our process") and for the user to see the odds above.

## 8. WITHDRAWN before any outcome was read (2026-12-06 23:44 ET)

**Not run. No look was logged, no signal outcome was read (`look.txt` and `result.json` do not exist; only the outcome-blind `power.json`).
The `run` stage now refuses.** The outside critique (Gemini Neon, `scratch/hydrogen_queue_reports/J221.md`) ended "DO NOT RUN". I checked
its claims before acting on them (hr-034):

| Neon's claim | My check | Result |
|---|---|---|
| The Russell was already read on 2017-2025 for both mechanisms | Row 296's calibration ran the strong-open rule on NQ, ES and RTY (`opening_half_hour_vault.py` `calib`); rows 329 and 346 ran the break trade on RTY | **TRUE. Section 1's "never read" was my error.** |
| Dividing Russell prices by 0.4 makes an exact one-tick break fail the functions' test | 15,000 made-up levels on the 0.1 grid: missed on 28.2%; 0% on ZN, NQ, ES; 0% with rounding to the quarter unit | **TRUE. My self-test did not cover it.** |
| The 120-minute horizon runs past the session's end | `moves` only requires the same trade date: a 14:30 break is measured to 16:30; a re-clocked ZN break near the end of its watch crosses the 15:00 settlement | **TRUE** (section 2's "ZN trades end at 14:49" holds for entries, not for the horizon) |
| A raw 120-minute move is the wrong screen for a trade that lives on a tight stop and a far target | Section 3 already showed the screen cannot see an NQ-sized effect (found from 0.030 against 0.0276; 0.019 against 0.0146) | **Agreed** |
| LEAN ignores the baseline, so a drift-only result could unlock the held-back months | `verdict` | **TRUE** |
| ZN: not Lucid-approved, no micro, cost 4.3% of the day's range, 08:30 releases inside the reading window | sections 3 and 6 said the same | Agreed; whether to look at ZN at all is the user's choice |

**What is already on record for the Russell, same years, the tradeable form (no new look):**
- Strong open (row 296, look 864, 2017-06..2025-05, described): targets minus stops +0.050 against NQ +0.089 and ES +0.051; from 2021
  on +0.017. About half NQ's size, and a fifth of it from 2021.
- Break and run (row 346's table, NQ-scale dollars a trade): NQ +25.03, ES +13.1, RTY +3.0; 2023-25: NQ +16.7, ES -4.6, RTY -9.8.
  Row 329: "the break trade itself barely exists on RTY".
- At the Russell micro's own cost (1.07% of the day's range against 0.47% on NQ) both are weaker still.
So direction A ("the two Sim1 mechanisms on another market") was answered on the Russell and on ES before tonight: smaller than on NQ,
fading on the same recent years. They are the same days as NQ's trades, not a second, independent edge.

**The 10-year note:** unread for these mechanisms and left unread. A look can be spent once; this design's clock and horizon are in
doubt and a pass could not be traded at Lucid. It waits on the user's word (a re-design first: the open clock, a horizon that ends
before 15:00, the screen matched to the trade).

**Autopsy of the plan (co-022):** it failed at registration, on three things a check list would have caught: (1) I did not search the
register for the market and the mechanism together before writing "never read" (the same miss as row 89's gap lead, 2026-12-06);
(2) the self-test proved the tick arithmetic on one market only; (3) the horizon was not checked against the session's end.
**Carried forward as pre-registration checks:** market x mechanism x years searched in the register and the scripts; the product on
Lucid's list and its round-trip cost as a share of the day's range stated first; the screen matched to the mechanism (a drift gets the
raw move at its own horizon; a tight-stop, far-target trade gets "target before stop" against its no-skill rate beside the raw move);
tick arithmetic tested on every market; every horizon checked against the session's end.

