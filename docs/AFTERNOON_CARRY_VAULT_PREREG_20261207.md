# Row 379: the afternoon carry-on, ONE look at 2010-2016

Registered 2026-12-07 18:05 ET, before any 2010-2016 bar was read for it. Family / claim `afternoon_carry_20261207`, ONE counted test. Script `scripts/edge_plan/afternoon_carry_vault.py`.
The user, after the audit of rows 377 / 378 (look 1039): "Yes test it".

## 1. The question, in plain words

On days when NQ has already moved a long way from the 09:30 open by 13:30 (up or down), does the rest of the cash session keep going the same way?
Mechanism: a one-way day is someone large working an order all day; those who are caught wrong give up into the afternoon, and day traders who faded it must cover before the close.

## 2. Where it comes from (and why this needs unseen years)

Seen on 2016-2025 four times, never tested on other years:
- Row 63 (described): opening-drive entries improve the longer they are held (+5.91 points to 15:55).
- Row 300: the afternoon with a stop and target, every session pooled +0.042 of ADR20 (p 0.027), parked under its own bar.
- Row 320: NQ's own move at 14:00, +0.047 on 697.
- Rows 377 / 378 and their audit (look 1039): a strong day so far carried on at every clock from 10:30 to 13:30 (two hours: +0.009 to +0.048; to 15:55: +0.02 to +0.055); NQ's own first hour carried to the close (+0.050 on 701).
Those are the same years looked at many ways, so they are one sighting, not four confirmations. 2016-2025 can no longer test it. 2010-2016 has never been read for it.

**The clock was chosen on 2016-2025.** The payoff to 15:55 was about the same from every clock (+0.04 to +0.055), so the latest clock (13:30) gets it with the least noise; row 320 saw the same at 14:00. Choosing the best-measured of seven cells flatters the size: the power below is also given at half and a third of it.

## 3. The rule (fixed now)

- Data: NQ 1-minute bars, `screen_lib.load` (thin-front days dropped), cash sessions with at least 300 bars and one contract (half days drop out), cash-session ADR20 known before the day. Bars are stamped at their start (cv-118).
- **M** = close of the 13:29 bar minus the open of the 09:30 bar, per ADR20. **Strong** = |M| in the top third of the prior 250 sessions (at least 100), causal.
- **Trade**: on strong days, the open of the 13:30 bar, in M's direction; out at the open of the 15:55 bar. One trade a day, flat before the close (the prop account's rule).
- **Counted**: the mean after today's cost, 1.5 points on today's cash-session ADR20 (698.2 points for the next session, nightly store through 2026-12-04; it ran 652 to 740 over the last three weeks) = 0.00215 of ADR20 = 3 dollars on one MNQ. Above zero, one-sided; p = the larger of the day-block and month-block bootstrap (`screen_lib.one`).
- Check window 2016-09-09..2025-05-16 (already seen; 0-test look). Vault 2010-03-11..2016-09-08, `load(vault=True)`, halves split at 2013-06-01. The vault look is logged before a vault bar is loaded and the script refuses to spend unless the check ran on the exact same file (hash, cv-111). Nothing after 2025-05-16 is read.
- RTH and Globex (hr-002): a cash-afternoon rule by construction; it does not apply overnight.

## 4. Verdict (frozen, the same as row 375)

- **HELD ON 2010-2016**: mean > 0 AND p <= 0.05 AND both halves > 0.
- **POSITIVE, NOT CLEAR**: mean > 0 otherwise.
- **NOT SHOWN**: mean <= 0.

Described, no verdict: all ranked days; ordinary (not strong) days at the same clock and strong minus ordinary; the 120-minute hold; up against down days; NQ's plain 13:30-15:55 drift; eras 2010-11 / 2012-13 / 2014-16 and each year; before cost; at the cost THEN (1.5 points against that day's own ADR20, a far larger share of the range in those years); without the best 20 trades; a random side on the same days.

## 5. Power and odds (from the check stage, before the spend)

See section 7.

## 6. What follows

- **HELD**: a candidate third trade next to the strong open and break and run. Next: a log-only paper line from the next session (rebuilt nightly from stored bars, no restart), and the question of a Sim1 trial goes to the Saturday roster review (the user's call). The held-back year stays unopened unless the user asks.
- **POSITIVE, NOT CLEAR**: stays a lean; forward counts only.
- **NOT SHOWN**: parked as "2016-2025 only".
- In every case 2010-2016 is spent for the afternoon carry-on: no other clock, cut, hold or side is read there afterwards.

## 7. The check on 2016-2025 and the power of the look (look 1040, 0 tests; written before the spend)

Self-test 7 of 7. Random walks (60, no memory): +0.001 of ADR20 (se 0.006): the rule has no built-in lean. Second build of every 2016-2025 day (pivot tables, own ADR20 loop): 2,143 days, 0 mismatches.

The exact rule on the years it was found on (NOT evidence; the reference size): 677 trades, +0.052 of ADR20 after cost = about +$73 a trade on one MNQ at today's cash range; halves +0.060 / +0.045; eras +0.062 / +0.060 / +0.029; positive in every year but near zero in 2019, 2023 and 2024; 57 in 100 right; a trade swings about +-$570. Ordinary days at the same clock +0.003; strong up days +0.054, strong down days +0.049; NQ's plain drift in the window +0.004. Without the best 20 trades +0.016: big afternoons carry about two thirds of it.

**Power on 2010-2016**: about 1,630 sessions in the calendar, about 500 strong trades, standard error about 0.018. The look finds +0.045 (about $63) 80% of the time. Chance of p <= 0.05: **89% if the effect is as large as on 2016-2025, 42% if half, 25% if a third; 5% if nothing is there.** (HELD also needs both halves positive, so these are a little high.) A size found by choosing the clock usually shrinks, so "about even" is the fair expectation.

## 8. Result (look 1041, run 2026-12-07 18:08 ET; the user's go "Yes test it"; review J238 "safe to spend", its two optional items applied and the check re-run first)

**NOT SHOWN.** NQ 2010-04..2016-09, 1,597 sessions, 487 strong-day trades, second build of every day identical (0 mismatches).

| | 2010-2016 (unseen) | 2016-2025 (found on) |
|---|---|---|
| Trades | 487 | 677 |
| Mean after cost, of ADR20 | -0.004 | +0.052 |
| One MNQ at today's cash range | about -$6 | about +$73 |
| 90% range | -0.034 to +0.024 | +0.026 to +0.077 |
| One-sided p | 0.60 | (in sample) |
| Halves | +0.003 / -0.011 | +0.060 / +0.045 |
| Right way | 52 in 100 | 57 in 100 |

Described: eras 2010-11 -0.031, 2012-13 +0.018, 2014-16 -0.008; positive in 2 of 7 years (2012, 2015). Before any cost -0.002. Ordinary days at the same clock 0.000; strong minus ordinary -0.004 (se 0.021). Held 120 minutes -0.003. Up days +0.001, down days -0.010. NQ's plain drift in the window +0.001. At the cost then -0.047. A random side on the same days -0.002. The data behave alike in unsigned terms (typical day so far 0.345 of ADR20 in both windows; typical 13:30-15:55 move 0.190 against 0.175), so this is not a data or clock fault.

**Reading.** The look could find +0.049 80% of the time and the top of its 90% range (+0.024) is under half of the 2016-2025 size: an effect of that size was not there in 2010-2016. Not a powered null by co-025 (finds 0.049, bar 0.015): parked, not retired.

**Autopsy (co-022).** What failed is the ingredient itself (a strong day so far carrying on after 13:30), not the cost (-0.002 before cost), the hold (120 minutes the same) or one side (both flat). It fits row 299: on unseen years the opening trade's gain came in its first two hours and nothing after. The three leans of rows 377 / 378 were one 2016-2025 pattern; it is also weakest in the newest in-sample years (2023 +0.011, 2024 +0.004).

**Next (section 6, fixed beforehand).** Parked as "2016-2025 only". 2010-2016 is spent for the afternoon carry-on. The one test left is "does it work now": the held-back year (about 90 trades) would give a clear pass about 1 time in 3 if the 2016-2025 size were true and about 1 in 6 at the 2023-25 size: not recommended, and the user's call. Rows 377 / 378 (London close, NQ against ES) parked with it. The roster's two morning trades (both held on 2010-2016 in their own looks) are untouched.

## 9. The user's rotating-edge reading, on this rule (registered 2026-12-07 18:39 ET, before it is computed; register row 380)

The user: "I just feel like the market is like a rotating sort of lake of edge ... it just rotates edges, and that's why it never really passes thirds or any of the other rigor you're trying to enforce."
That is a different claim from the one sections 4 and 8 judged. "Both halves positive" asks for an edge that lasts for years; a rotating edge fails it by design. What a rotating edge needs instead is that its good stretches CONTINUE after they can be seen. That is testable on this rule with data already read (looks 1040 / 1041): 1,164 strong-day trades, 2010-04..2025-05, in order.

- **The switch (fixed now).** The rule's own record is kept on every strong day whether or not it is traded. A trade is ON when the mean of the rule's previous 40 trades (about 7 months) is above zero after cost, OFF otherwise; the first 40 trades are not scored.
- **Counted (one test).** Mean of ON trades minus mean of OFF trades, above zero, one-sided. p = the share of 5,000 random re-orderings of the trades whose ON-minus-OFF gap is at least as large (the null: good and bad trades are scattered through time with no stretches).
- **Described.** The same with 20 and 80 trades; ON share; what the switch made a trade against always-on; each window; the 2025 trades; whether the switch stood ON at the last trade (2025-05).
- **Limits, said first.** One rule with one long quiet stretch (2010-2016) and one long good one (2017-2022) is about one or two changes of state: a pass here is a lead about this rule, not proof that edges rotate. Power is modest (a gap of about 0.07 of ADR20 is found 80% of the time). The real test of the idea is across many rules at once (ranked by their recent record, the best against the worst the next period), which would be a new registered test on the user's go.
- SHOWN = gap > 0 and p <= 0.05. Otherwise NOT SHOWN ON THIS RULE (a weak null: it does not judge the idea).

## 10. Result of section 9 (look 1042, run 2026-12-07 18:39 ET): NOT SHOWN ON THIS RULE

Dollars: one MNQ after cost at today's cash-session range (698 points). 1,164 trades in order, 2010-04..2025-05.

| Switch on the last | ON trades | OFF trades | Gap (ON minus OFF) | p |
|---|---|---|---|---|
| 40 trades (counted) | +$36 (739) | +$56 (385) | -$20 | 0.66 |
| 20 trades | +$21 (710) | +$73 (434) | -$52 | 0.92 |
| 80 trades | +$43 (803) | +$50 (281) | -$7 | 0.49 |

Always trading the same trades: +$43. Inside each window the switch was on the wrong side too: 2010-16 ON -$25 / OFF +$21; 2016-25 ON +$61 / OFF +$111. It flipped 75 times. It did follow the slow tide (ON for 21-75% of each year 2011-2016, 68-96% in 2017-2022) and it stood ON at the last trade (2025-05-15; its last 40 trades +$130 each). In 2025 it took 21 of the 28 trades (+$242 each) and skipped 7 (+$169 each).

**Why (described from the same saved trades).** The profit is a few very large afternoons, not a steady lean. 2025: 28 trades made $6,263 and the best 3 made $5,803 of it; 14 of 28 won. All 15 years: $46,325 in total; the best 20 trades made $36,164; the best 58 (one in twenty) made $76,110, more than the whole; the other 1,106 lost about $27 each. The large results bunch by year (2018 and 2020: about 1 trade in 8; 2019 and 2021-2024: about 1 in 50). So a trade's recent record mostly says whether a large afternoon happened to land lately, and that did not say when the next would.

**Reading.** On this rule, relaxing "both halves" to "trade it while it works" does not make it tradeable. A weak null on one rule (a gap of about 0.07 of ADR20 would be found 80% of the time): it does not judge the idea that edges rotate. Its fair test is many rules ranked by their recent record, the best against the worst the next period (new registration, the user's go). No further cut of this rule on 2010-2025.
