# The euro future: New York's break of London's morning range, and the fade after the 4pm London fix. Pre-registration (row 360)

Frozen 2026-12-07 02:02 ET, before any signal outcome was read. The user, 2026-12-07, after the morning report on the withdrawn row 359
and the outside critique J221 (Gemini Neon), which ranked this test first: **"Do 1 and 3"**. Family / claim `euro_london_ny_fix_20261207`.
Script `scripts/edge_plan/euro_london_fix.py` (shared loader `scripts/edge_plan/screen_lib.py`).

## 1. Why, and the two mechanisms (written before the data)

The agreed method (2026-12-06): start from who is forced to trade, measure the raw move first, prefer markets and information outside
NQ's own bars. The euro future (6E) is on Lucid's list (full contract only), its intraday bars have never been read here, and its
moves are not NQ's.

- **T1, New York breaks London's morning range.** London sets the euro's range in its morning. New York arrives from 08:00 with the
  US reports and the equity open. When New York trading takes price out of London's range, the orders resting beyond the edge (stops of
  range traders, hedges that must be done) are forced to trade, and the move should continue. The same idea as NQ's break of the
  overnight range.
- **T2, the fade after the 4pm London fix.** Funds that hedge or rebalance at the WM/Reuters benchmark must trade at 16:00 London
  whatever the price. Dealers who will fill them position in the half hour before. That pressure ends with the fix, so a large move
  into the fix should partly reverse after it. Forced party: the benchmark-bound funds.

## 2. The check list from row 359, done first

| Check | Result |
|---|---|
| Market x mechanism x years searched in the register and in `scripts/` | 6E appears in rows 245, 262 (daily trend), 334 (its overnight move as an INPUT to NQ break trades) and in the data builders. No intraday 6E mechanism was ever read. Hand-offs between sessions were tested on NQ only (row 64). |
| On Lucid's list; cost first | Full 6E approved, fee 2.40 dollars a side; the micro (M6E) is not. One tick a side plus the fee = 17.30 dollars = 2.768 ticks = **1.85% of the euro's daily range** (ADR20 median 149 ticks = 933 dollars). MNQ: 0.47%. The cost hurdle is four times NQ's. |
| Screen matched to the mechanism | Both are claims about DRIFT after an event (continuation; reversal), so the raw move at a fixed horizon is the right first screen. Target-before-stop is shown beside T1. |
| Tick arithmetic | Prices are integer ticks (0.00005). Self-test: 5,000 grid levels map exactly, no one-tick break missed. The file's prices sit within 0.004 tick of the grid (storage noise); half-pip prices are half of all prices in every year. |
| Horizons against the session's end | Latest T1 entry 11:00 New York, T2 entry 16:05 London (11:05 or 12:05 New York); 120 minutes ends by 14:05 New York, before the 15:00 settlement. The script asserts it. |
| The two clocks | London and New York change clocks on different weekends. T2 is read in London time; T1 in New York time as specified. |

## 3. What is measured (not a trade)

- **Data:** `scratch/quant/roll/stitched_1m_6E.parquet`, trade dates 2016-09-16..2025-05-16 (after the euro's vault date; nothing later is
  loadable). Sessions with at least 900 bars and one contract; thin-front days out. ADR20 = mean full-session range of the prior 20
  sessions.
- **T1 event:** range = bars that start 03:00-07:59 New York. The first bar of 08:00-10:59 whose prior close is inside the range and
  which trades at least one tick beyond an edge. A bar that does both: no event that day. One event a session at most. Entry = the open
  of the next bar, with the break.
- **T2 event:** reading = price at 16:00 London minus price at 15:30 London (each from bars that start before it). Event = |reading| /
  ADR20 in the top third of the prior 60 sessions (at least 40; the rank convention of row 259). Entry = the open of the 16:05 London
  bar (past the fix window), AGAINST the reading.
- **Counted: the 120-minute move after costs,** share of ADR20, each test. 2 tests, Holm at 0.10. p = the house `p_one` (the larger of
  the day-block and month-block bootstrap).
- **Baselines.** T1: the same clock minute on every other session, signed with the event's side. T2: the sessions outside the top
  third, same clock, same fade sign (months resampled together for the difference).
- **Beside, counted 0:** 30 and 60 minutes; best and worst excursion; cost ladder (half a tick, one tick, a tick and a half a side,
  plus the fee); years; up and down breaks; breaks before 09:30; for T1 target-before-stop at 0.25 ADR20 each way; for T2 the same rule
  at seven other London hours (09:00 to 15:00), month-end sessions, fades of up and of down moves.

## 4. Power, read before any signal outcome (stage `power`, 2026-12-07)

| | T1 range break | T2 fix fade |
|---|---|---|
| Sessions usable | 2,185 of 2,200 | 2,102 ranked |
| Events | 1,876 (895 up; 299 days no break, 10 both at once) | 745 |
| Spread of the 120-minute move, all sessions | 0.297 of ADR20 | 0.204 |
| The test finds (80% of the time) a move from | 0.0192 | 0.0209 |
| Cost | 0.0185 | 0.0185 |
| So to pass after costs the move before costs must be about | 0.038 | 0.039 |

- For scale: NQ's strong open makes 0.0276 of its range before costs. To pass here the euro needs a move about 1.4 times that, in a
  market that is traded far harder than NQ. At half a tick a side (cost 1.18%) the bar is about 0.031.
- The range break happens on 86% of sessions, so T1 is close to "trade with the first New York push every day".

**Odds, said now:** T1 passes after costs about 1 in 12; T2 about 1 in 10; at least one LEAN or better about 1 in 5. Seeing the
mechanism before costs (and losing it to costs): T1 about 1 in 5, T2 about 1 in 3. Neon's own figure for the pair was 20 to 25%; mine
is lower because the cost is four times NQ's and several in-sample leads here have failed on fresh data.

## 5. Verdict, frozen (each test)

- **PASSES THE RAW SCREEN:** the 120-minute move after costs above zero with Holm p at or under 0.10, AND above its baseline (excess
  above zero, its own one-sided p at or under 0.10), AND both halves (to 2020, from 2021) above zero after costs.
- **LEAN:** above zero after costs with unadjusted p at or under 0.10, a positive excess over the baseline, both halves above zero.
- **NOT SHOWN:** anything else, with the autopsy: was the move there before costs (mechanism present, cost kills it) or absent.

## 6. Next steps, fixed now

- PASSES: the trade form (a stop and a target, tick grid), registered on its own on the same years; then ONE look at the euro's
  2010-03..2016-09 (the user's go), then the months after 2025-05-16 (the user's go), then a paper log. Nothing reaches Sim1 before that.
- LEAN: parked with its number; the user may spend the 2010-2016 look on it.
- NOT SHOWN: parked. No other range window, break window, horizon, third, clock or cost on these years (that would be mining them).
- Retire rule (co-025): a second powered null on the same mechanism retires it.

## 7. Limits

- Costs are assumed (one tick a side; no measured euro fills). The fee is Lucid's page of 2026-08-26, not confirmed by the user.
- The fix window, the "top third" and the 16:05 entry are my reading of the mechanism, fixed before the data; they are not tuned.
- On Lucid the full contract is the only choice: one contract's daily range is about 930 dollars, half of one MNQ's today.
- Two tests on a market read for the first time, after about 1,000 looks elsewhere: a pass is a hypothesis until it holds on years it
  was not found on.

## 8. Build notes

- Self-test 14 of 14 (tick grid, hand-worked break and fix cases, the London clock on a week when the clocks are an hour closer,
  first break only, both-at-once, causal rank, cost, verdict order, difference bootstrap, settlement guard). One test CASE of mine was
  wrong and was replaced before any real number: I compared two random samples and expected "no difference" where the draw happened to
  differ by 1.4 standard errors; the case now uses the same numbers on alternate days (a true difference of exactly zero). One check was
  written with a loose "or" and was tightened.
- The power stage's first grid check read 0.2% "on the grid"; the cause was my tolerance (a millionth of a tick) against storage noise of
  about a thousandth of a tick. Measured: every price within 0.004 tick of the grid. Tolerance set to a fiftieth of a tick.
- **Before the look, 2026-12-07 02:10:** the whole run path was executed on made-up random-walk bars (stage `dryrun`: no market data, no look); it caught one crash in the
  printing (an empty half-period), fixed. Random-walk null check: T1 z +0.00 / -0.06 / -0.35 on three made-up series; T2 pooled over twelve z -0.15: no built-in bias.
- **Outside code review J222 (Gemini Hydrogen High, review only; `scratch/hydrogen_queue_reports/J222.md`): SAFE TO SPEND.** No data-guard, lookahead, clock, tick or session-end fault
  found. Taken from it before the look: the audit now asserts both ends of its date window; three self-test cases added (a bar that reaches target and stop counts as the stop;
  ADR20 excludes the session's own range; the loader refuses the euro's older years and anything past 2025-05-16). Self-test 18 of 18.

## 9. RESULT (look 1016, logged 2026-12-07 02:10; explore years 2016-09-16..2025-05-16): both NOT SHOWN

| | T1, New York breaks London's range | T2, fade after the London fix |
|---|---|---|
| Events | 1,876 | 745 |
| 120 minutes BEFORE costs, share of ADR20 | -0.0089 (p 0.91) | +0.0047 (p 0.29) |
| Cost | 0.0192 | 0.0195 |
| AFTER costs (the counted number) | **-0.0281** (90% -0.0405 to -0.0156) | **-0.0148** (90% -0.0280 to -0.0014) |
| p; Holm p | 1.0; 1.0 | 0.978; 1.0 |
| Against its baseline | -0.0088 (p 0.91) | -0.0047 (p 0.70); the other days make +0.0094 on 1,357 |
| Halves after costs (to 2020 / from 2021) | -0.0269 / -0.0292 | -0.0202 / -0.0096 |
| Dollars a trade, one contract, average over all trades, winners and losers together, after costs | -26.04 | -16.17 |
| Winners; what a winner makes; what a loser costs | 45.8%; +217; -232 | 47.8%; +144; -162 |
| Cost ladder (half / one / one and a half ticks a side, plus the fee) | -0.0212 / -0.0281 / -0.0350 | -0.0078 / -0.0148 / -0.0219 |
| The test could find a move from | 0.0211 | 0.0226 |

Beside (counted 0):

- **T1.** 30 / 60 / 120 minutes before costs -0.0012 / -0.0049 / -0.0089 (it gets worse with time, not better). Up breaks 895 at -0.0076, down
  breaks 981 at -0.0101. Target first 34.1%, stop first 32.0%, capped trade after costs -0.0188. Breaks before 09:30: 1,464 at -0.0080.
  Best / worst excursion +0.237 / +0.241. By year before costs: 2016 +0.0070 (54), 2017 -0.0088, 2018 -0.0017, 2019 -0.0177, 2020 -0.0055,
  2021 -0.0016, 2022 +0.0030, 2023 -0.0115, 2024 -0.0203, 2025 -0.0367 (75).
- **T2.** 30 / 60 / 120 minutes before costs +0.0043 / +0.0002 / +0.0047. Fade of an up move 338 at +0.0069, of a down move 407 at +0.0027.
  Month-end sessions 67 at -0.0152. The same rule at other London hours, before costs: 09:00 -0.0078, 10:00 +0.0051, 11:00 -0.0074,
  12:00 +0.0060, 13:00 +0.0255, 14:00 +0.0064, 15:00 -0.0135; the fix minus the other hours +0.0026. By year: 2017 -0.0063, 2018 -0.0123,
  2019 -0.0023, 2020 +0.0186, 2021 +0.0095, 2022 +0.0417, 2023 -0.0144, 2024 +0.0105, 2025 -0.0151.

**Autopsy (what failed, with its number).**

- **T1: the mechanism is ABSENT before costs.** After New York takes the euro out of London's morning range the next two hours drift
  slightly the wrong way (-0.0089), no differently from the same clock on other days (-0.0088 against the baseline). The break is close to
  a coin flip between target and stop (34.1% against 32.0%). No cost assumption rescues it: at zero cost it still loses.
- **T2: a small plus before costs (+0.0047), not above ordinary days (+0.0094) or other hours (fix minus other hours +0.0026),** and a
  quarter of the cost (0.0195). The pressure into the fix does not leave a reversal big enough to see, let alone trade, with one full contract.
- The odds said before (T1 about 1 in 12, T2 about 1 in 10) were not beaten. Neither is a powered null under co-025 (the test finds from
  0.021 and 0.023, above 0.015), so both are PARKED, not retired.

**Audit (stage `audit`, 2026-12-07 02:18).** A second method on the raw file (float prices, clock strings instead of integer minutes)
rebuilt EVERY T1 event (1,876) and every T2 event (745): same events, same sides, same entry bars; every move and every ADR20 within
0.0024 tick of the saved value. The first audit run flagged 149 of 150 and 745 of 745: the fault was the audit's own tolerance (a
billionth) against the file's storage noise of about two thousandths of a tick, the same noise found at the power stage. Measured, then
the tolerance was set to a fiftieth of a tick. No number of the result changed.

**Next (section 6, as frozen):** parked. No other range window, break window, horizon, third, clock or cost on these years. The euro's
2010-03..2016-09 years stay unopened. What would bring it back: a new mechanism for the euro written first, or the user's word.
