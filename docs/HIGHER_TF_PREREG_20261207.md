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

## 5. Result (look 1037, run 2026-12-07 17:42 ET; review J237 "safe to spend", its two crash guards applied first, no rule changed)

Second method: 600 days rebuilt from raw rows, 0 mismatches. Holm p is 0.29 for all four, so nothing is SHOWN. Dollars: one MNQ at ADR 910.4 after costs, in the direction found (today's ADR is about x0.72).

| Test | Days | Mean (ADR20) | Raw p | Halves | Eras | $ a trade | Verdict |
|---|---|---|---|---|---|---|---|
| LC1 London close, all | 2,100 | +0.009 continue | 0.20 | +0.013 / +0.004 | +0.016 / -0.002 / +0.012 | +12.81 | NOT SHOWN (powered: finds 0.019) |
| LC2 London close, strong mornings | 662 | +0.025 continue | 0.072 | +0.020 / +0.029 | +0.038 / +0.007 / +0.033 | +42.26 | LEAN |
| RS1 NQ minus ES spread | 667 | +0.018 continue | 0.095 | +0.033 / +0.003 | +0.034 / +0.018 / -0.001 | (spread) | LEAN, fading by era |
| RS2 NQ leg alone | 667 | +0.048 continue | 0.087 | +0.008 / +0.086 | +0.021 / +0.025 / +0.100 | +83.85 | LEAN, mostly 2023-25 |

Described (no verdict):
- **The clock control says it is not London.** On the 152 weeks London closed at 12:30 New York: the London-close measure -0.012, the 11:30 clock -0.029 (ordinary weeks +0.010). Too few days to say more, but nothing follows London's own clock. LC2 is the strong morning carrying on: held to 15:55 it is +0.055 (strong mornings), +0.027 on all days; up and down mornings alike (+0.025 / +0.025). That overlaps rows 300 / 320 (a general afternoon continuation already mined), so LC2 is NOT a new London effect.
- **RS2 against NQ's plain drift (same look, the agreed raw-move-against-baseline check).** NQ long 10:30-15:55 on all days: +0.014 (2016-19 +0.017, 2020-22 -0.001, 2023-25 +0.030). Strong days, NQ led, long: +0.067 overall (+0.025 / +0.059 / +0.127). Strong days, NQ lagged, short: +0.028 (+0.018 / -0.016 / +0.077). In 2023-25 both sides beat the drift (a short made +0.077 while the drift was +0.030 up); in 2020-22 the short side lost. The long side carries most of it.
- Per-trade spread about 0.53 ADR20 (about $975): on 20 prop-exam trades a +$84 mean is less than half of one standard error ($218). Any prop-month result from RS2 is mostly luck either way.

What follows (section 4, fixed beforehand): LC1 is a first powered null (co-025), parked. LC2 parked as a re-cut of rows 300 / 320 (clock control negative). RS1 / RS2 stay leads; the next step is the user's call: ONE 2010-2016 look (the vault, unopened for NQ against ES) or the held-back year 2025-05-17..2026-06-14 (tests "does it work now"), each needing the user's go. Not to be re-cut on 2016-2025.

## 6. Audit of the result (look 1039, 2026-12-07 17:54 ET; the user: "review this test you just told me was negative ... double check it all")

Script `scripts/edge_plan/higher_tf_audit.py`, described only, 0 counted tests; no verdict changes and nothing below is a claim. Output `scratch/edge_plan/higher_tf/audit.json`.

**Holds exactly.** Every day rebuilt a second way (pivot tables, an ADR20 loop, the zoneinfo clock, a hand-typed 2016-2020 UK holiday list): 2,100 London-close days and 2,150 NQ / ES days, same days, same clock, differences 0, ranks equal. P-values a second way (own month-block bootstrap / normal): LC1 0.20 / 0.19, LC2 0.072 / 0.062, RS1 0.094 / 0.087, RS2 0.095 / 0.055. Holm 0.29 stands: nothing SHOWN.

**Corrections to section 5 and to what the user was told.**
1. **Dollars were on the wrong range.** The tests divide by the CASH-session ADR20 (09:30-15:59); the house 910.4 is a FULL-session ADR20 (cash is 0.81 of full at the median, 0.73 now). Right figures, one MNQ after 1.5 points: at the cash ADR20 for the next session (698 points, store through 2026-12-04; full-session 941): **LC1 +$9, LC2 +$32, RS2 +$64**, spread of one trade about $420 / $480 / $900. (Measured in full-session units at 910.4: $9 / $33 / $69.) Section 5's $13 / $42 / $84 are withdrawn; so are section 3's power dollars (multiply by about 0.77).
2. **The clock-gap control cannot tell.** 152 DAYS (not weeks): all days -0.012 with a standard error of 0.025; strong mornings +0.034 (se 0.045, n 50) at London's clock against -0.021 (se 0.046) at 11:30. Section 5's "the clock control says it is not London" is withdrawn as evidence.
3. **A better control supports the same conclusion.** The same measure at other New York clocks, ordinary weeks, strong third, 120 minutes: 10:30 +0.015, 11:00 +0.009, 11:30 +0.024, 12:00 +0.015, 12:30 +0.032, 13:00 +0.027, 13:30 +0.048 (se about 0.014 each); held to 15:55: +0.044 / +0.021 / +0.054 / +0.040 / +0.049 / +0.051 / +0.055. A strong day so far carries on at every clock; 11:30 is not special. Not London. (A control: no clock is promoted from it.)
4. **Chance, the four together.** Joint sign flips of each day (day / month blocks): the best of four this small 19% / 25% (so "1 in 4 or 5" for the single best); three or more under 0.10 0.8% / 1.5%; all four combined (Fisher, post hoc) 2.0% / 3.5%. Something is in these years, but it is ONE thing seen three ways: LC2 and RS2 share 283 days and take the same side on 82% of them.
5. **RS2 is not shown to be about ES.** NQ's OWN first-hour move, carried 10:30 to 15:55: all days +0.029 (se 0.012), its own top third +0.050 on 701 (eras +0.009 / +0.060 / +0.090), the same size and era shape as RS2 (+0.048 on 667). Strong RS days: RS agrees with NQ's own move on 513 (+0.051), against it on 154 (+0.038, se 0.064). Regression of the afternoon on both: own move t 1.3, RS t 0.45. Only the SPREAD is specific to relative strength (RS t 1.8, own move -0.4), and it fades to zero in 2023-25. The NQ-leg form is first-hour continuation, which the roster already trades in other shapes (strong open, break and run).
6. **LC1 is not a "powered null" by co-025** (it finds 0.019 of ADR20; the bar is 0.015). Parked either way.
7. **Power of another look at RS2** (spread of a trade 0.64 ADR20): held-back year (about 90 trades) 17% if the effect is as large as seen, 10% if half; 2010-2016 (about 500) 51% / 21%. Lower than the 20% / 60% told to the user.

**What follows now.** LC parked (not London). RS2 as registered is NOT recommended for the 2010-2016 look (half-odds at best, and not distinct from NQ's own first hour). The effect under all of it, a strong day so far carrying into the afternoon, has now been seen on these years in rows 63 (described), 300, 320 and here, and never on unseen years; a single registered 2010-2016 look at that would be a NEW idea with its own plan, on the user's go.
