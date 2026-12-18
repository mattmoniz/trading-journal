# Is it the down week, or the volatility build behind it? (2026-12-17, register row 657; explore, ONE counted test)

**Asked:** the user 12-17 'Any other hunches you have?'. Claude's hunch (mechanism): row 647 CONFIRMED that cash days are more one-way after a down week. The forced trader behind that is probably the options dealer left short volatility after a selloff, hedging with the move (buying rises, selling drops). If so, last week's RISE IN IMPLIED VOLATILITY should mark one-way days beyond what the price drop alone does.

**Data:** row 647's own day table (`down_week_one_way_vault.days`, stage 'calib' = 2016-09..2025-05, NQ and ES pooled; one_way = |close - open| / (high - low), 09:30-15:59), its week flag (`down`), plus `vix_up` = the prior ISO week's last VIX close above the last close of the week before (VXN for NQ, VIX for ES; DB `iv_daily_history`, known before the week starts). The sealed window and 2010-2016 are never loaded.

**Frozen reading (ONE counted test):** within-stratum gap = mean one_way after a vol-UP week minus after a vol-DOWN week, computed separately inside price-down weeks and inside price-up weeks, then averaged weighted by days; whole ISO weeks resampled 3,000 times. **PASS** = one-sided p <= 0.05 AND both halves (before / from 2021-01-01) > 0. Described beside: the raw gaps by each flag alone, the 2x2 table, NQ and ES separately, the vol-up / price-down agreement rate.

**If PASS:** the volatility week is the sharper flag; next = break and run's book by vol week (explore), then a one-look check on 2010-2016 only on the user's go. **If NOT SHOWN:** the plain down week stays the flag.
