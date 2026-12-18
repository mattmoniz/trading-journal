# Are cash days more one-way after a down week? The mechanism behind the break-and-run hunch, ONE look at 2010-2016 (register row 647)

Frozen 2026-12-17 11:37 ET before any 2010-2016 outcome is read. Family / claim `down_week_one_way_vault_20261217`. Script `scripts/edge_plan/down_week_one_way_vault.py`.
User 2026-12-17 after row 644: "Lets confirm your hunch". The hunch: after the market has fallen, forced selling makes one-way days, which break and run catches. Row 644 (the trade) came back same direction, not clear (p 0.12). The trade's remaining unread data (2025-26 split) has ~1 in 6 power, so this look tests the MECHANISM instead, with far more days.

## Explore (row 342, 2016-10..2025-05, 2,168 NQ sessions): after a down week cash days are more one-way, 0.514 vs 0.461, Holm 0.007, both periods, 10 of 10 years.

## Measure (row 342's definitions)
- Cash session 09:30-16:00 ET (bar START minutes 570..959; V.frame `clock` = END minute, start = clock - 1). One-way = |close - open| / (high - low): 1 = went one way all day, 0 = came all the way back. Sessions with < 60 cash bars or thin front skipped.
- Week flag: the prior ISO week's same-contract close-to-close net (`break_down_week_vault.week_flag`, parity 96.6% with row 342 / 345's flag): < 0 = after a down week, > 0 = after an up week.
- Markets: NQ and ES (the funds' futures), each from its own 1-minute front month.

## The one counted read
G = mean one-way after a down week minus after an up week, NQ and ES pooled (each session one row), whole ISO weeks resampled (both markets' days in a week together), one-sided. CONFIRMED = G > 0, p < 0.05, and G > 0 in both halves (split 2013-06-10). NOT CONFIRMED (G > 0) / NOT SUPPORTED (G <= 0) otherwise.
Described: NQ alone, ES alone; by year; the DIRECTION of one-way days (share of sessions closing down, and one-way-ness of down-closing vs up-closing days) after down vs up weeks (the forced-selling story predicts the extra one-way days are mostly down days); dose by thirds of the prior week's change.

## Check stage first (years already read): the same code on 2016-09..2025-05 must give a gap within 0.02 of row 342's +0.053 on NQ; then vault session COUNTS and power. Spend only if power >= 0.5 at half the explore gap.

## What follows
CONFIRMED: the reason behind the break-and-run split holds in a third era; with row 644's same-direction result the down-week break-and-run rule becomes the first candidate for the prop plan when break and run is reconsidered (the user's word). Otherwise: the hunch's mechanism is not supported on older years; row 644 stays parked.

## Check (look 1730): PASSED. Explore NQ 0.5125 vs 0.4608 (gap 0.0517, row 342 said 0.053); pooled gap 0.0446; vault 3,235 sessions, power 1.00 at the explore gap, 0.69 at half.

## Result (look 1731, 2026-12-17 11:41)
**CONFIRMED.** 2010-2016 NQ + ES (look 1731, 3,235 cash sessions): one-way 0.485 after a down week vs 0.453 after an up week, gap +0.032 (90% +0.013..+0.053), p 0.003, halves +0.050 / +0.014; NQ alone +0.036 (p 0.005), ES +0.028 (p 0.017); 5 of 7 years (2013, 2016 the other way). Smaller than 2016-25 (+0.045 pooled, +0.052 NQ). Described: down days are NOT more common after a down week (44.5% vs 45.4%); down-closing days get more one-way (0.474 vs 0.430) and up-closing days a little (0.494 vs 0.472); strongest after the biggest down weeks (most-down third 0.485, mid 0.452, most-up 0.461). Reading: after the market has fallen, days run more cleanly one way, mostly the falling days, and they do not fall more often. With row 644 (break and run after a down week, same direction in both eras), down-week break and run is the first candidate when break and run is reconsidered for the prop; the user's word.
