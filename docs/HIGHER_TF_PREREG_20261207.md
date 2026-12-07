# Rows 377 / 378: the London close, and NQ against ES in the first hour (NQ at 15 / 30 / 60-minute decisions)

Registered 2026-12-07 17:39 ET, before any signed outcome was read. Family / claim `higher_tf_20261207`, four counted tests. Script `scripts/edge_plan/higher_tf.py`.
Origin: the map `docs/HIGHER_TIMEFRAME_MAP_20261207.md` (sections A-D) and Gemini's critique J236 (first two = these). The user: "Yep lets test it". These are this month's two new ideas (pace agreed 2026-12-06).

## 1. Questions and mechanisms

- **Row 377, the London close (LC).** London's cash market closes at 16:30 London: 11:30 New York, or 12:30 in the weeks the US and UK clocks differ (about 3 a year; never 10:30). European desks square up at their close. Does NQ's morning move (09:30 open to the bar before the close) continue or reverse over the next 120 minutes?
- **Row 378, NQ against ES in the first hour (RS).** When NQ clearly out- or under-performs ES from 09:30 to 10:29 (each market's move per its own ADR20), does that carry from 10:30 to 15:55? Funds moving money into or out of tech do it over hours.

## 2. Rules (fixed now)

- Data: NQ and ES 1-minute bars 2016-09-09..2025-05-16, `screen_lib.load` (thin-front days dropped), cash sessions with at least 300 bars, ADR20 known before the day. Bars are stamped at their start: a decision at minute t uses bars before t; entry = the open of bar t (cv-118).
- **LC:** t = 16:30 London that date in New York minutes. M = close of bar t-1 minus the 09:30 open, per ADR20. Trade = the open of bar t to the open of bar t+120, signed by M. Days with London shut are dropped (England and Wales bank holidays: gov.uk's list for 2021-2025, the standing rules for 2016-2020 checked against it in the self-test; 24 and 31 December half days). **LC1** all days; **LC2** days whose |M| is in the top third of the prior 250 sessions (at least 100).
- **RS:** RS = (NQ 09:30 open to 10:29 close) / NQ ADR20 minus the same for ES. Entry the open of the 10:30 bars, exit the open of the 15:55 bars, signed by RS, on days whose |RS| is in the top third of the prior 250 sessions (at least 100). **RS1** the spread (NQ leg minus ES leg, each per its own ADR20; a personal-account form); **RS2** the NQ leg alone (the prop form).
- Each series is one value a day, in ADR20 units. Two-sided (continue OR reverse): p = twice the smaller one-sided p, each the larger of the day-block and month-block bootstrap (`screen_lib.one`). Holm over the four.
- **Verdict:** SHOWN = Holm p <= 0.10, both halves (split 2021-01-01) the same sign as the mean, and at least 2 of the 3 eras (2016-19, 2020-22, 2023-25) the same sign. LEAN = raw p <= 0.10 and both halves the same sign. NOT SHOWN otherwise. Dollars: one MNQ at ADR 910.4 after a 1.5-point cost, traded in the direction found.
- **Described, no verdict:** LC held 60 minutes and to 15:55; the clock-gap weeks against ordinary weeks; **the clock control** (the same measure at 11:30 New York on the weeks London closes at 12:30: if the London close drives it, the effect should follow London, not the clock); strong up against down mornings; RS on all days; RS when NQ led (long) against lagged (short).

## 3. Checks before the look

- Self-test 8 of 8, including the UK holiday rules equal to gov.uk's 2021-2025 list date for date, and the clock gaps (2024-03-12 and 2024-10-30 at 12:30).
- Random walks (no memory, NQ and ES legs from different seeds): the first 12 walks gave RS2 -0.042 (se 0.017), 40 walks -0.024 (se 0.011). The generator was read (exact coin-flip steps, each bar opening at the last close), and 120 fresh walks gave RS2 +0.002 (se 0.007), RS1 +0.003, LC1 -0.002, NQ's own first hour into its afternoon -0.002: the first reading was chance; nothing in the code leans.
- **Power** (look 1036, 0 tests; only the unsigned size of the holding moves was read, so neither question was answered): LC 2,100 days (152 in the clock-gap weeks); LC2 662; RS 2,150 days, 667 strong. Smallest effect found 80% of the time at the Holm-adjusted two-sided level: LC1 0.0204 of ADR20 (about $37 a trade), LC2 0.041 (about $75), RS1 0.032 (spread), RS2 0.077 (about $140). **RS2 can only see a large effect; a NOT SHOWN there is not a powered null for a small one.**

## 4. What follows

- SHOWN: the 2010-2016 history (unopened for both) gets ONE look on the user's go, then a forward paper line.
- LEAN: stays a lead; the 2010-2016 look is the user's call.
- NOT SHOWN: parked. LC1 and RS1 are powered for about 0.02 / 0.03 of ADR20 (a null there is a first powered null, co-025); LC2 and RS2 are not.
- Not to be re-cut on 2016-2025 after the look: another hold, decision clock, ranking window, third, or the ES leg's weighting.
