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
