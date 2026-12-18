# Break and run after a down week vs after an up week: the ONE look at 2010-2016 (register row 644)

Frozen 2026-12-17 11:12 ET before any 2010-2016 outcome is read. Family / claim `break_down_week_vault_20261217`. Script `scripts/edge_plan/break_down_week_vault.py`.
User's go 2026-12-17 (after I asked "Do you want me to run the one-time check of break and run after down weeks on the held-back 2010-2016 years...?"): "go out and run with your hunches".

## Why
Row 345 (2026-12-06): the break trade earned +$27.66 a trade after a down week vs +$4.55 after an up week (NQ +$40.12 vs +$14.26), p 0.027 against a 0.01 bar: a lean. Its own next step: only more history can settle it (2010-2016, never read for this flag, the user's go). Row 642 today: the market's biggest nights come when it is already off its highs with volatility rising. Mechanism guess: forced selling in falling markets makes one-way days, which break and run catches.

## Book and flag
- Book: the house break book (`older_years_checks.book`: first breaks of the overnight range and the IB, ON_BO + IB_BO), the same 2,987 saved 2010-2016 NQ trades rows 350 / 352 used. One MNQ, today's ADR20 872.1, house cost.
- Flag (row 342 / 345): the prior ISO week (4+ sessions) net move, same-contract close to close (roll-day gaps left out): < 0 = after a down week, > 0 = after an up week.
- `check` stage first (years already read): the flag must agree with row 345's `day_week()` on >= 95% of 2016-2025 sessions; prints the explore difference on this book and the vault trade COUNTS by flag (no outcome) with the power.

## The one counted read
D = after-down minus after-up, $ a trade, side taken out (each trade minus its side's mean), whole ISO weeks resampled, one-sided p.
CONFIRMED = D > 0, p < 0.05, and D > 0 in both halves (split 2013-06-10). Otherwise NOT CONFIRMED (D > 0) or NOT SUPPORTED (D <= 0).

## What follows
- CONFIRMED: break and run's money is concentrated after down weeks across two eras. Next = a frozen state rule (break and run only after a down week) for the prop plan, judged on forward paper trades; Sim1 / prop only on the user's word.
- NOT CONFIRMED / NOT SUPPORTED: PARKED, not retired (co-025: this look's smallest clear gap is about $40 a trade = 0.023 ADR20, above the 0.015 retire floor); no more cuts of it on 2010-2016.

## Check stage (look 1726, 2026-12-17 11:16, no vault outcome read)
- Flag parity vs row 345's day_week(): 96.6% of 2,173 sessions (>= 95%): PASSED.
- Explore years on this house book (already read): after a down week +$37.40 a trade (1,725), after an up week +$14.07 (2,338); gap +$23.39 (90% +0.6..+46.4, p 0.05), halves +19.7 / +27.7.
- Vault COUNTS: 2,987 trades, 1,256 after a down week, 1,725 after an up week, 6 unflagged. Expected se of the gap $16.2: chance of a clear answer 0.42 if the gap is the explore size, 0.18 at half.
- The odds are lower than the 3 in 5 I told the user when asking; the spend is HELD for the user's word at the corrected odds (hr-023 addendum: count events before a vault look). 'What follows' corrected 11:16 before any read (co-025: a null here parks, it does not retire).

## Amendment A (2026-12-17 11:22, before any 2010-2016 outcome is read): NQ + ES pooled
The user ('Do it if you think we should') left the choice to me; at power 0.42 NQ alone would most likely come back unclear. Row 345 itself pooled markets (NQ +$40 vs +$14, ES +$30.5 vs +$0.7).
- Counted read is now POOLED: NQ + ES house break books (ES built by the same `older_years_checks.book` on `V.frame('ES', ...)`), each trade in its own ADR20 units, shown as one MNQ at today's NQ ADR20; side x market means taken out; whole ISO weeks resampled (the two markets' trades in one week move together). Same bar: CONFIRMED = gap > 0, one-sided p < 0.05, both halves > 0. NQ alone and ES alone described.
- The check stage is re-run on this exact code (explore NQ, ES, pooled + vault counts for both, pooled power) before the spend.

## Check re-run with ES (look 1726 file, 11:27)
Explore ES +$27.76 vs +$1.85 (gap +$26.08, p 0.04); POOLED +$32.58 vs +$8.02 (gap +$24.73, 90% +5.1..+43.8, p 0.02, halves +20.9 / +29.0). Vault counts NQ 1,256 / 1,725, ES 1,222 / 1,761; pooled power 0.56 at the explore gap (my spend rule: >= 0.5): SPENT.

## Result (look 1729, 2026-12-17 11:32)
**NOT CONFIRMED (same direction, under the bar).** Pooled NQ + ES 2010-2016 (look 1729, 5,964 trades): after a down week +$24.16 a trade, after an up week +$5.70; gap +$17.88 (90% -7.4..+43.9), p 0.12; halves +33.3 / +2.4; after-down ahead in 5 of 7 years (2015-16 the other way). NQ alone +$31.92 vs +$9.72 (gap +$22.46, p 0.11, explore said +$23.39); ES +$16.19 vs +$1.77 (p 0.24). Both eras now point the same way at about $18-25 a trade, neither alone clear. PARKED per the frozen plan (co-025: not a retiring null); no Sim1 / prop change without the user's word.
