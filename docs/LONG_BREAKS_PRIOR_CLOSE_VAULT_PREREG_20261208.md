# Row 391: break and run's long breaks by the broken high against yesterday's close, ONE look at 2010-2016

Registered 2026-12-08 08:05 ET, before the 2010-2016 trades were read for this question. Family / claim `long_breaks_prior_close_vault_20261208`, ONE counted test. Script `scripts/edge_plan/long_breaks_prior_close_vault.py`.

## 1. Why, and the exception

Row 390 (described, 2016-10..2025-05): long breaks where the broken high sits in the lowest third against yesterday's close earned -6.48 dollars a trade (both halves near or below zero) against +48.64 / +59.11 for the other two thirds. Reason: a break back up from below yesterday's close is a bounce, not a trend.
The user, 2026-12-08: "Do the 2010 look", choosing this lead. **Exception:** row 325's plan (`docs/BREAK_TRADE_OLDER_YEARS_PREREG_20261205.md` line 78) said no variant or gate of break and run is read on 2010-2016 afterwards. I had offered this look without catching that; told the user, who chose "One exception": this look runs as a recorded exception, and **2010-2016 is then closed to every other break and run filter for good** (the retest variants, the overnight-short delta cut, the VX and Expand cuts included).

## 2. Data and the test (fixed now)

- Row 325's saved 2010-03-11..2016-09-08 NQ break and run trades (`older_years_checks/vault_trades_NQ.parquet`), LONG breaks of the overnight range and the first hour's range; the prior close from the vault 1-minute bars (the last bar of the trade date before).
- Reading: (broken high - yesterday's close) / ADR20. Cut-offs FROZEN from 2016-2025's long breaks (the `power` stage computes them; nothing is fitted on 2010-2016).
- Counted: dollars a trade (one MNQ at today's range after 3 dollars) in the upper two thirds minus the lowest third; one-sided (the sign is fixed by row 390), 21-day block bootstrap over days, 2,000 draws.
- **CONFIRMED** = one-sided p <= 0.05, the gap above zero, both halves (split 2013-06-10, row 325's midpoint) above zero. **UNDER THE BAR** = the gap above zero otherwise. **NOT SUPPORTED** = the gap at or below zero.
- Described: the three frozen thirds; the vault's own lowest third; each range; ES 2010-2016 long breaks by ES's own lowest third.

## 3. Said first

- Power: the `power` stage prints it from 2016-2025's standard error scaled to the vault's trade count; my estimate before it: about 0.8 if the full gap holds, about 0.4 at half of it. Odds, my estimate: about 1 in 3 of CONFIRMED.
- CONFIRMED makes it a registered candidate filter: skip long breaks from below or just above yesterday's close. It would go to Sim1 only on the user's word (a flat restart), and the paper tags started today (row 389, `place`) keep collecting it.
- UNDER THE BAR: stays a lead on the paper tags only. NOT SUPPORTED: dropped as a 2016-2025 selection effect. Either way 2010-2016 is closed for break and run filters.

## 4. Result (run once 2026-12-08, look 1058; power look 1057; NQ 2010-03-11..2016-09-08)

Power before the look (2016-2025's standard error scaled to the vault): 0.74 at the full 2016-2025 gap (+60.35), 0.53 at three quarters, 0.31 at half. Frozen cut-offs: lowest third <= 0.168 ADR above yesterday's close, top third >= 0.417 (the vault's own: 0.163 / 0.406). The power stage reproduced row 390's lowest third exactly (-6.48).

**CONFIRMED.** 1,609 long breaks. Upper two thirds +66.49 dollars a trade (1,062 trades, 33.9% winners) against the lowest third -24.05 (547, 22.7%): gap +90.54 (90% +54.83..+126.72, one-sided p 0.0005; halves +95.73 / +84.39). Larger than on 2016-2025.

Described: frozen thirds high +104.60 (515), middle +30.61 (547), lowest -24.05; the vault's own thirds the same (+90.52). Each range: first-hour range +72.85 (p 0.0035, halves +73.84 / +71.39; lowest -19.82), overnight range +108.00 (p 0.0005, halves +116.64 / +97.68; lowest -29.12). ES 2010-2016 by its own lowest third: +52.41 (p 0.024; halves +17.71 / +84.56; lowest -4.16).
Independent recount (own daily-close table straight from the stitched file, plain means): 547 at -24.05, 1,062 at +66.49, gap +90.54, equal. 32% of the lowest third are breaks from BELOW yesterday's close; the rest break less than about 0.17 of a day's range above it.

Reading: a long break whose high is not clearly above yesterday's close loses on both 2010-2016 and 2016-2025, in both ranges, and on ES. Skipping those longs keeps about two thirds of the long trades and lifts them from about +34-36 to +54-66 dollars a trade on both periods. Not checked on the months after 2025-05-16 (spent for break and run, row 358), where the whole trade lost: whether it works NOW is unknown, and the paper tags (row 389, `place`) are the only forward evidence. 2010-2016 is now closed to every other break and run filter.
