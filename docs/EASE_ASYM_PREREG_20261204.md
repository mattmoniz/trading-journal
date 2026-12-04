# Ease of movement by side: does price go the way it is cheaper to push?

Family / claim `ease_asym_20261204`, register row 290. Runner `scripts/edge_plan/ease_asym.py`. Drafted 2026-12-04 17:57 ET; FROZEN at
the commit that adds this file, before any outcome of this family is read (row 289's run had not started).

The user (2026-12-04): "if you were to compare the volume to the price movement, like how much the price move over how much volume or
how much bidding bid size versus ask size like sometimes it might take a lot of bid or ask size to move the market in one way or the
other. Other times it might not. It could take just a subtle amount difference to move it and it moves a lot. Is there something with
regards to how easily the price moves for the the size that is moving it on one side".

## 1. What is new here

- Rows 286 (30 minutes) and 288 (30 seconds) asked about the OVERALL ease of movement: a big push that got little price for its volume,
  faded. Not shown at either scale; the aggressor side continued slightly.
- Row 289 (queued) uses overall impact and one-sidedness as inputs to a break forecast and rides the flow's side.
- None compares the two SIDES: how far price moves per contract when buyers are the aggressors against how far it moves per contract
  when sellers are. That asymmetry is the user's idea: the path of least resistance.
- "Bid size versus ask size" as volume traded at the bid and at the ask is in the tick store (aggressor side on every trade). Resting
  size in the book is not (about 100 `.depth` sessions; best-level imbalance was a powered miss at seconds, row 130).

## 2. Data

- Row 288's outcome-free 10-second buckets of every NQ / ES trade (last price, volume, net aggressor volume), summed per minute by side
  (`agg` stage); joined to row 284's minute frame exactly as row 286 joins its aggregates (a minute whose tick file is another contract
  has no reading; windows across a contract change have none).
- **Explore only: 2016-09-09..2025-05-16.** Sealed year not read. No tick vault: a pass is confirmed forward (or, on the user's go, by
  one sealed-year look; ticks exist for it).

## 3. Readings (bars <= t only; selftest S2), trailing 30 minutes, same part and contract

In each 10-second bucket: sv = contracts bought at the ask minus contracts sold at the bid; dp = change of the last price from the
previous traded bucket (0 if that was more than a minute earlier).
- **EA, by-side impact asymmetry (primary new reading).** lam_up = sum(sv x dp) / sum(sv^2) over the buckets where buyers were the
  aggressors (sv > 0); lam_dn = the same over the buckets where sellers were (sv < 0): points per net contract, each side on its own.
  `ea` = (lam_up - lam_dn) / (|lam_up| + |lam_dn|), between -1 and +1. Positive = buying moves price further per contract than selling
  does: up is the cheap side.
- **ER, the literal ratio.** `er` = log((total upward movement / contracts bought at the ask) / (total downward movement / contracts sold
  at the bid)). Positive = price rose more per contract bought than it fell per contract sold. (Algebraically this is "price went
  further one way than the flow justified", a cousin of the absorption readings; it is tested because it is the idea as stated.)
- **MOM (comparison, no test).** `z30` = the 30-minute price move in units of row 284's noise: plain momentum.

## 4. Events and trade (no fixed numbers, hr-003)

- Event for a reading at the close of bar t: at or above the 99th percentile (s = +1, up is cheap) or at or below the 1st percentile
  (s = -1, down is cheap) of the prior 20 sessions' 1-minute readings in the same part; one event per 60 minutes per (trade date, part,
  reading).
- Trade: **go WITH the cheap side** at the next bar's open; row 284's ride (+-0.25 ADR20 first passage within 120 minutes, 1 tick each
  side + Lucid fee; `quiet_wakeup.ride`). Effect = mean ride (+1 target first, -1 stop first). Dollars are computed for both the trade
  with the cheap side and the opposite trade, each with its own costs.

## 5. Tests (ONE explore look, tests = 4, two-sided, Holm 0.10)

- EA_RTH, EA_GLX, ER_RTH, ER_GLX: mean ride differs from 0. Day-block bootstrap (10,000), two-sided p; month-block p reported.
- Two-sided because both absorption tests today came out on the side opposite to their hypothesis: if the HARD side wins, that is a
  result too.
- **LEAD** = Holm p < 0.10 AND |effect| >= 0.05 AND the same sign in each era (2016-19, 2020-22, 2023-25) AND ES same sign AND
  $/trade > 0 after costs for the trade in the effect's direction.
- Reported (no p): the momentum events' ride and reading-minus-momentum with a 90 percent interval (a result momentum shares belongs to
  "price was already going that way"); by side (up cheap / down cheap); by whether price had already gone the cheap way; MDE.
- Globex is tested from scratch (hr-039).

## 6. Next-step tree (co-022)

- **LEAD**: live SHADOW logger from the tick feed the server already tails (events table, SHADOW rows, tournament slot), forward only;
  on the user's go, one sealed-year confirmation. Live, Sierra's time and sales adds the resting bid / ask size at each trade (session
  only, via a small study): the "watch it in real time" step the user described.
- **NOT SHOWN**: parked with its MDE. Next = the same asymmetry as an input to row 289's break forecast (direction of the break), and the
  resting-size version on the `.depth` sessions.
- Retire rule (co-025): a second pre-registered null with MDE <= 0.015 ADR20-equivalent retires the by-side ease ride.

## 7. Selftests (synthetic only, before any real read)

S1 by-side sums exact on a hand-built tape; a price change across a gap of over a minute is not counted. S2 no reading at t moves when
later bars change. S3 symmetric random flow: rides ~ 0 (EA +0.010 N 206, ER +0.025 N 200, MOM +0.029 N 204). S4 planted (selling made
twice as cheap as buying for 30 minutes, then a fall): found, 42 down-cheap events, ride +0.952, p 0.0001. 4/4.

## 8. RESULT (look 853, 2026-12-04 18:12 ET; written 18:15): no LEAD; the literal ratio is real but small in RTH, the by-side impact is not shown

Events NQ: EA 1,573 RTH / 4,280 Globex; ER 2,420 / 5,890; momentum comparison 2,012 / 4,714 (99.6 percent of minutes had tick sums).
Effect = mean ride of the trade WITH the cheap side (+1 target first, -1 stop first).

| test | N / days | ride | 90% interval | two-sided p | Holm | eras 2016-19 / 2020-22 / 2023-25 | ES | $/trade with / against | minus momentum [90%] | MDE |
|---|---|---|---|---|---|---|---|---|---|---|
| EA RTH (by-side impact) | 1,567 / 1,077 | -0.024 | -0.051, +0.003 | 0.154 | 0.31 | -0.035 / -0.016 / -0.019 | -0.028 | -$5.52 / +$1.52 | -0.061 [-0.098, -0.023] | 0.046 |
| EA Globex | 4,175 / 1,872 | -0.004 | -0.013, +0.005 | 0.502 | 0.50 | -0.010 / +0.006 / -0.009 | -0.001 | -$2.15 / -$1.85 | -0.034 [-0.051, -0.018] | 0.016 |
| **ER RTH (the literal ratio)** | 2,409 / 1,502 | **+0.043** | +0.018, +0.068 | 0.0044 | **0.018** | +0.062 / +0.037 / +0.027 | +0.045 | +$3.40 / -$7.40 | +0.006 [-0.021, +0.034] | 0.043 |
| ER Globex | 5,754 / 2,030 | +0.011 | +0.001, +0.021 | 0.080 | 0.24 | +0.007 / -0.004 / +0.033 | +0.010 | -$1.56 / -$2.44 | -0.020 [-0.032, -0.007] | 0.017 |

Momentum comparison (30-minute price move in its top / bottom 1 percent, ridden): RTH +0.037, +$2.59 (eras -0.001 / +0.099 / +0.006);
Globex +0.030, -$0.40.

**By the frozen rule there is no LEAD.** ER RTH passes Holm (0.018), has the same sign in every era and on ES, and makes money after
costs, but its size (+0.043) is under the 0.05 floor, and it is no better than the plain momentum events (+0.006, interval spans 0).
EA, the by-side impact reading, is NOT SHOWN in both parts; in RTH it leans the other way (the hard side, -0.024, every era, ES too) but
not significantly. EA is a powered null (MDE 0.046 / 0.016 ride = 0.012 / 0.004 ADR20-equivalent): null #1 under section 6.

**Audit of ER RTH (descriptive, same look; hr-045):**
- Targets 717, stops 613, neither 1,079. Median $/trade +$3.50. Without the 5 best days: ride +0.040, +$2.18 (those 5 days are 36
  percent of the dollars; the ride score does not lean on them).
- By year (ride): 2016 +0.03, 2017 +0.03, 2018 +0.06, 2019 +0.09, 2020 -0.01, 2021 +0.04, 2022 +0.09, 2023 +0.04, 2024 -0.02, 2025 +0.11:
  8 of 10 positive.
- By side: up cheap -> long +0.047, +$9.50 (N 1,225); down cheap -> short +0.039, -$2.90 (N 1,184). Similar ride scores; the dollar gap is
  the trades that reach neither barrier, which favour longs in a rising market. In 2023-25 the shorts are -0.019.
- Not just "a momentum event came first": with a same-direction momentum event in the PRIOR 30 minutes +0.048 (N 786), without +0.041
  (N 1,623). (A first cut of this split matched momentum events up to 30 minutes AFTER the ER event and showed +0.142 / -0.053: that
  was look-ahead in the audit, discarded.)
- The size of the 30-minute move at the event: |z30| 1-2 +0.052 (N 1,055); 2-3 +0.035 (N 854); 3+ -0.024 (N 126).
- **Opening cluster.** 96 of the 2,409 events fire at the first minute a reading exists (09:59, entry 10:00, the reading covers the
  opening half hour): ride +0.208, +$30.82; eras +0.08 (48) / +0.31 (26) / +0.36 (22); ES +0.242 (N 91). The other 2,313: +0.036,
  +$2.27, eras +0.061 / +0.029 / +0.015 (ES +0.038). A post-hoc cut on few events: a hypothesis, not a finding.
- Correction to the run's own `by_price` split: its "price flat or the other way" group (N 313, +0.070) is mostly the 299 events in the
  first 15 minutes after 09:59 where the momentum yardstick does not exist yet; it is NOT evidence about absorbed flow.
- Globex: nothing in any cut except after very large 30-minute moves (|z30| >= 3: +0.083, N 684; ES +0.089, N 348), which is the
  wake-up continuation of row 284 again.

**Reading.** The user's ratio, as stated, does find something in the US session: when price has moved much further per contract on one
side than on the other, the next two hours lean that way a little, in every period tested and on ES. It is about the size of plain
momentum, pays roughly $3 a trade on one MNQ (about 275 trades a year), and the short side has been flat since 2023. The version that
isolates impact by side (EA) shows nothing. So the ratio's content is "price is running efficiently one way", not "one side is
cheaper to push".

Status: EA PARKED (powered null #1). ER RTH PARKED as SEEN BELOW THE FLOOR: not a lead by the frozen rule; the only honest judge left is
forward (a SHADOW log of the frozen rule, the user's go) or, for the opening cluster, its own pre-registered test.

