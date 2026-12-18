# ODTE_ORB's breakout after a down week (2026-12-17, register row 661; explore, ONE counted test)

**Asked:** the user 12-17 'Any hunch with 0dte trade to get that in better position for sim1?'
**Lead:** rows 647 (CONFIRMED: cash days after a down week are more one-way) and 652 (PASS, explore: with-the-move seats earn more after down weeks; OOB ORB +$112 a trade). ODTE_ORB is a with-the-move opening-range breakout; its 0DTE flag predicts a BIG day but never a direction (row 174: the flag adds nothing to the breakout, placebo p 0.95). The hunch: the down week supplies the condition the breakout needs.
**Not used:** ODTE_ORB's forward rows are blind-masked (read by accident 12-17, look logged; nothing here uses them).

**Data:** NQ cash days 2016-09..2025-05 (`opening_half_hour_vault.frame('NQ','calib')`; sealed years and 2010-16 never loaded); the week flag `break_down_week_vault.week_flag`. The trade = ODTE_ORB's own `_trade_multi` (scripts/vx_flow/odte_orb.py, one attempt): range 09:30-09:59, first 1-min close beyond it from 10:00 to 15:30, entry at the next bar's open, stop at the other side of the range, out at the 15:55 bar close, 2.0 points cost. The 0DTE flag is NOT applied (it needs VIX1D from 2022 and changed nothing in row 174).
**Frozen reading (ONE counted test):** net points a trade after DOWN weeks minus after UP weeks, whole ISO weeks resampled 3,000. **PASS** = > 0, one-sided p <= 0.05, both halves (before / from 2021) > 0.
**Described:** long / short legs; win rate; ES the same; the 0DTE-flagged days 2022-12..2025-05 by week (thin).
**If PASS:** propose ODTE_ORB on Sim1 in down weeks only (like break and run), on the user's go after a 2010-16 one-look. **If NOT SHOWN:** the down week does not rescue this breakout; it stays SHADOW.
