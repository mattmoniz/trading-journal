# DRAFT pre-registration: does the bigger picture (4-hour / multi-day) tell which way the market leans next? (written 2026-12-01 ~14:35 ET)

Status: DRAFT. Needs the user's OK and an Opus xhigh critique before anything is built or run on outcomes (user, 2026-12-01: "Design all the
tests and have Opus extra critique and review them before running the test"). Register row 238, family `stat_htf_direction_20261201`.

User, 2026-12-01: "Can it also consider multiple days on a bigger time frame? It can be four hour timeframe, but consider like how the market
has moved, where it is today, is it getting ready to move in a different direction? Sometimes it's easy to say from a higher ... time frame".

## Why a separate test

v3 (row 237) had to remove the day-level part of its score to pass its DRY (prereg section 8): with it, a planted +0.03 R intraday edge was
missed 2 times in 5; without it, a planted multi-day edge is found only 1 time in 5. A bigger-picture lean is a slow, day-level signal: its
evidence comes in DAYS, not in the 40-50 overlapping trades a day v3 takes. So it gets its own test, built for slow signals, judged in days.


> **Prior ES reads of this question (Opus v3 result review S4, 2026-12-01):** ES's day-level signal has already been read twice: look 709 (v3 fit with the HTF inputs on ES outcomes, s_raw saved) and look 712 (the UN-demeaned v3 score's hour-cell IC on ES: +0.031, p 0.0015, vs +0.020 demeaned). Any ES result of this test is EXPLORE at best; the judging read must be forward data. To be folded into the rework.

## 1. Decision points (market-driven, no clock cut-off)

Every 240 TRADED minutes (4 hours of trading; halts and weekends skipped), counted from the first bar of the data, i.e. rolling 4-hour blocks
of the market's own time. About 5.75 blocks a session, ~14,600 per root since 2016-10. No session filter.

## 2. What it predicts

The move over the NEXT 4 hours of trading and the next 1,380 traded minutes (one trading day), in ADR20 units, from the block end's close
(roll-adjusted price, features_htf.adjusted). Primary target: next-day move (the lean). Direction = its sign; size reported.

## 3. Inputs (frozen before any outcome)

Only the bigger picture: the 19 htf_* inputs, the 6 roll_* inputs, v2's multi-day inputs (d_week_open, d_month_open, d_pw_high, d_pw_low,
adr_regime), VIX family and COT (slow by nature). No intraday flow inputs (those are v3's job).

## 4. Model and baselines

LightGBM regression (v2 settings, 400 trees) on the next-day move, walk-forward folds as v2 / v3 (first test 2019-12-14), purge = drop
training blocks whose target window reaches the fold start, one-session embargo. Baselines in the same pass (hr-041): (a) 20-day momentum
(sign of htf_ret_20d), (b) 5-day mean reversion (minus sign of htf_ret_5d), (c) zero (no lean).

## 5. The test

- Unit = the trading day: daily mean of (predicted sign x realised next-day move) over that day's blocks; one-sided 20-day-block bootstrap.
- Gate A: rank IC of prediction vs realised next-day move (ET-hour-of-block cells), 20-day blocks, p < 0.05.
- Gate B: the model's daily directional return beats BOTH baselines (a) and (b) (paired, 20-day blocks, p < 0.10 each).
- PASS = A and B on ES (NQ = description, spent). Freshness stated: ES next-day moves overlap paths already read in v1 / v2 / T-tests
  (none read this target directly); a PASS earns a forward test only.
- DRY on NQ first: 10 day-block label shuffles (<= 2 pass) and 5 planted day-level leans of +0.05 ADR20 on sign(htf_ret_5d) and 5 on
  sign(htf_z_vwap20d) (>= 4 of 5 each must pass). At most 2 rounds.
- Reported: by year, both halves, the slice table (VIX tercile, weekday, month), decay check; tradable translation = mean next-day move
  per fire in MNQ dollars after costs if the lean were traded as one position per day.

## 6. Next-step tree

PASS -> NQ + ES forward shadow (no orders), and the lean becomes a candidate INPUT/filter for v3 (tested on forward data only). FAIL ->
park with the DRY's detectable size (co-025 counts it only if the DRY was accepted).
