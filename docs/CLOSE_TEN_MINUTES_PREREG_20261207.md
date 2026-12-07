# The last ten minutes with the day's move, on big-move days (15:50 to 15:59). Pre-registration (row 361)

Frozen 2026-12-07 02:02 ET, before any outcome of this rule was read. The user, 2026-12-07, after the morning report on the withdrawn
row 359 and the outside critique J221 (Gemini Neon), which ranked this test third: **"Do 1 and 3"**. I had told them: "This re-cuts NQ
years we already combed, so it would need a 2010-2016 look." Family / claim `close_ten_minutes_20261207`. Script
`scripts/edge_plan/close_ten_minutes.py` (shared loader `scripts/edge_plan/screen_lib.py`).

## 1. Why, and the mechanism (written before the data)

Funds that must restore a fixed leverage or a hedge by the close (leveraged and inverse funds, volatility-targeting and option hedging
books) trade WITH the day's move, in size roughly proportional to it, and the closing-auction imbalance becomes public in the last ten
minutes. Forced party: those funds. Prediction: on a day that has moved a lot, the last ten minutes continue in the day's direction;
more so the bigger the day; little on ordinary days.

## 2. What was already tested on these years (the check list from row 359)

| Row | What it did | Result |
|---|---|---|
| 55 | 15:30 to 15:55 with the day, every day | not shown; an after-the-fact reversal lean carried by 5 days |
| 259 | 15:30 to 16:00 with the day on BUSY days (realized volatility top third), 2016-09..2022 | +6.60 dollars a trade, p 0.08 (Holm 0.16): no survivor; could only see 0.042 ADR20 |
| 263 | busy DOWN days, short 15:30 to 16:00, 2023-01..2025-05 | zero (+0.00004 ADR20, 113 trades); the user said "lets stop here", 2010-2016 NOT opened |
| 314 | a seconds-long push at round clock times, real bid / ask fills | 15:50:00: +0.584% of ADR20 WITH the last 30 minutes; 16:00:00: +1.117% AGAINST the day |

So the idea has one null on a wider window, and **the window of this test (15:50 to 15:59, out before 16:00) was chosen knowing row
314's result on these same years.** Stage 1 on 2016-2025 is therefore in-sample for the window: a gate, not proof. The clean test is
2010-2016, which no close test has opened.

- On Lucid's list: MNQ, yes. Cost first: 1.5 NQ points a round trip (one tick a side plus the commission, row 259's fills) = 0.165% of
  today's range (ADR20 910.4 points); at each past session's own range the same points were 0.84% at the median.
- Screen matched to the mechanism: a drift over a fixed nine minutes; the raw move is the trade.
- Tick arithmetic in integers (quarter points; self-test). Horizon: out at the open of the 15:59 bar, a minute before the 16:00 snap.

## 3. What is measured

- **Data:** NQ one-minute bars (`scratch/quant/roll/stitched_1m_NQ.parquet`), ES beside. Stage 1: 2016-09-09..2025-05-16.
  Stage 2: 2010-03-11..2016-09-08.
- **Reading at 15:50** (bars that start before 15:50): r = log(price now / yesterday's 16:00 price). No reading on a day whose contract
  changed since yesterday's close, with fewer than 300 cash-hours bars, or missing its 15:50 or 15:59 bar.
- **Big-move day:** |r| in the top third of the prior 60 sessions with a reading (at least 40; row 259's rank convention, applied to
  the move itself because the forced flow is proportional to the move, not to how choppy the day was).
- **Trade:** in at the open of the 15:50 bar with the sign of r, out at the open of the 15:59 bar. Move as a share of ADR20 (cash-hours
  range, prior 20 sessions).
- **Counted:** the mean move minus the cost at TODAY'S range (0.165%), the convention every recent row uses for "today's dollars".
  Beside: the cost at each session's own range; cost ladder 1 / 1.5 / 2.5 points; the eras 2016-19, 2020-22, 2023-25; up and down
  days; the top tenth; thirds of the rank; the other days; the same rule at 13:50 and 14:50; ES.

## 4. Stages and verdicts, frozen

- **Stage 1 (gate, 1 test, NQ 2016-09..2025-05):** GATE OPEN when the after-cost mean is above zero with one-sided p at or under 0.10
  AND it is above the other days' mean. Otherwise **NOT SHOWN**, and 2010-2016 stays closed.
- **Stage 2 (the ONE counted look, NQ 2010-03..2016-09, only with the gate open; the user's go: "Do 1 and 3"):** HELD ON 2010-2016 when
  the after-cost mean is above zero with one-sided p at or under 0.10; otherwise NOT CONFIRMED ON 2010-2016. Funds of this kind were
  smaller then, so a miss there is weaker evidence against than a hit is for.
- A trade is claimed only with HELD. Even then it is a lead until the months after 2025-05-16 are checked (the user's go) and a paper
  log runs.

## 5. Power, read before any outcome of the rule (stage `power`, 2026-12-07)

| | NQ | ES |
|---|---|---|
| Sessions with a reading (ranked) | 2,095 (2,052) | 2,099 (2,047) |
| Big-move days | 716 (390 up) | 714 (402 up) |
| Spread of the nine-minute move, all sessions | 0.1215 of ADR20 | 0.1416 |
| The test finds (80% of the time) a move from | 0.0127 | 0.0148 |
| Cost at today's range | 0.00165 | (described) |

- The last nine minutes are noisy: the test finds an average move from about 1.3% of the day's range (about 11.6 NQ points, 23 dollars
  on one MNQ today). Row 314's push at 15:50 was 0.58% over seconds. An effect of that size would be seen about half the time.
- Found-from is under 0.015 ADR20, so a miss here is a powered null for this idea (co-025). With rows 259 / 263 not powered, it would
  be the first.

**Odds, said now:** the gate opens about 1 in 4; held on 2010-2016 given an open gate about 1 in 3; both, about 1 in 10 to 12. Neon's
figure was 12 to 18%. Shaded down because the wider window already showed nothing and several in-sample leads failed on fresh data.

## 6. Next steps, fixed now

- HELD: one look at the months after 2025-05-16 (the user's go), then a paper log; the fill at 15:50:00 matters (row 314: the worst fill
  inside the first second removed the profit), so real bid / ask fills are checked before anything reaches Sim1.
- GATE OPEN but NOT CONFIRMED: parked as "present on 2016-2025, not on 2010-2016"; the forward months decide, on the user's word.
- NOT SHOWN: parked; a powered null. No other window, clock, third, hold or cost on these years. A second powered null retires the
  idea (co-025); only the user revives it.

## 7. Limits

- Stage 1 cannot prove anything (window chosen on these years). ES trades the same days and is not a second test.
- Today's-range costing assumes the effect scales with the day's range; the own-range figure is printed beside for the stricter view.
- The entry is a market order at 15:50:00, when the imbalance is published and spreads can jump; minute bars cannot price that.

## 8. Build notes

- Self-test 10 of 10 (tick grid, a hand-worked day with the 16:00 snap inside the 15:59 bar left out of the trade, the rank rule,
  contract change, missing bar, no lookahead past the 15:49 bar, cost, gate, loader refusals of 2010-2016 and of anything after
  2025-05-16).
- **Before the look, 2026-12-07 02:10:** the whole stage 1 and stage 2 path was executed on made-up random-walk bars (stage `dryrun`); the gate was forced open there only to
  exercise the stage 2 code. Random-walk null check, pooled over twelve made-up series: z -0.46 (three earlier series had leaned negative, z -1.95 pooled; chance).
- **Outside code review J222 (Gemini Hydrogen High, review only; `scratch/hydrogen_queue_reports/J222.md`): SAFE TO SPEND.** Taken from it before the look: the ES row no longer
  prints NQ's today's-dollar figures; the older years get their own eras (2010-12, 2013-14, 2015-16); the audit asserts its date window. Noted, not changed: a session counts as
  usable on its cash-hours bars through 15:59, ten bars past the reading (it needs its 15:59 bar to exit anyway; no direction is in that count).

## 9. RESULT, stage 1 (look 1017, logged 2026-12-07 06:56; NQ 2016-09-09..2025-05-16): NOT SHOWN. The gate stays closed; 2010-2016 was NOT opened

| | NQ | ES (the same days, beside) |
|---|---|---|
| Big-move days | 716 | 714 |
| Nine minutes WITH the day, before costs, share of ADR20 | -0.0096 (p 0.96) | -0.0131 (p 0.98) |
| After the cost at today's range (0.00165) | **-0.0112** (90% -0.0198 to -0.0023), p 0.978 | not costed at today's range |
| After the cost at each session's own range | -0.0221 | -0.0416 |
| Today's dollars a trade, one MNQ, average over all trades, winners and losers together, after costs | -20.44 | |
| Winners; what a winner makes; what a loser costs | 43.0%; +194; -182 | 37.3% |
| Against the other days | -0.0175 (p 0.99); the other days make +0.0079 on 1,336 | -0.0190; other days +0.0059 |
| Halves after costs (to 2020 / from 2021) | -0.0022 / -0.0197 | -0.0422 / -0.0410 |
| Cost ladder 1 / 1.5 / 2.5 points | -0.0107 / -0.0112 / -0.0123 | |
| The test could find a move from | 0.0150 (0.014999) | 0.0183 |

Beside (counted 0), NQ before costs: up days 390 at -0.0109, down days 326 at -0.0081; thirds of the rank +0.0037 / +0.0123 / -0.0096;
the same rule at 13:50 +0.0053, at 14:50 -0.0086; eras 2016-19 -0.0104 (256), 2020-22 -0.0057 (263), 2023-25 -0.0137 (197); years 2016
-0.0300 (7), 2017 -0.0361, 2018 +0.0125, 2019 -0.0097, 2020 +0.0275, 2021 -0.0445, 2022 -0.0018, 2023 -0.0141, 2024 -0.0089, 2025 -0.0235
(38). Median day -0.0119; without the five worst days -0.0058, without the five best -0.0140 (the five worst carry 40% of the sum).

**Autopsy (what failed, with its number).**

- **The mechanism is ABSENT in price, and the sign is the other way.** On big-move days the last ten minutes leaned AGAINST the day
  (-0.0096 before costs; 8 of 10 calendar years below zero), while ordinary days leaned slightly WITH it (+0.0079). The forced
  buying or selling into the close, if it is there, is already in the price by 15:50.
- **The backwards reading is NOT a find.** (a) It was seen after the fact; the direction registered was the other one. (b) Faded, it
  clears the cost only at today's range (+0.0079, about 14 dollars a trade on one MNQ); at each session's own range it loses (-0.0029).
  (c) The same rule an hour earlier, at 14:50, shows the same lean (-0.0086), so it is not special to the close. (d) Its size is under
  what this test can find (0.015). It does agree in sign with row 314's snap at 16:00:00 against the day and row 55's after-the-fact
  reversal lean, but those are the same years, so they are not independent evidence.
- **A powered null (co-025):** the test finds from 0.014999 of ADR20, at the 0.015 line. It is the first powered pre-registered null for
  "the close continues the day's move" (rows 259 and 263 were not powered). A second retires the idea; only the user revives it.
- The odds said before (the gate opens about 1 in 4) were not beaten.

**Audit (stage `audit`, 2026-12-07 06:58).** A second method on the raw file (float prices, clock strings): 200 sampled ranked sessions
of each market rebuilt from scratch (reading, side, move): 0 mismatches; the whole event set rebuilt by a second ranking: identical
(716 NQ, 714 ES). Before the run the audit's tolerance was set to storage noise (a fiftieth of a tick), after the euro audit showed a
billionth was wrong; self-test 10 of 10 and the made-up-bars dry run were re-run as their own passing commands first.

**Next (section 6, as frozen):** parked. 2010-2016 stays closed for this family (the user's go was conditional on the gate). No other
window, clock, third, hold or cost on these years. The fade of a big day's last ten minutes is NOT offered as a test on 2016-2025. Its
only clean form would be a fade registered in advance on 2010-2016 (the user's go, one look); my odds of it holding there are about 1 in
7 (seen after the fact, also at 14:50, and under the cost at the range of the time).
