# Margin-call selling the morning after a big down close: Idea B of the forced-trader plan (register row 403, family `margin_call_morning_20261208`). FROZEN 2026-12-08 about 18:35 ET before any outcome is read.

The user (2026-12-08): "Yea lets test the..." (Idea B brought forward from the week of 12-14).

## Mechanism (written first)
Traders on margin who lose a lot in one cash session get margin calls overnight and must sell early the next session, whatever the price. Prediction: after a big down close that ends near the low, the next morning 09:30-10:30 keeps falling more than on ordinary days. Alternative: the overnight session absorbs it (described separately).

## Data
NQ 1-minute bars, `V.frame('NQ','calib')`, 2016-10..2025-05-16 only; nothing later, no vault. Cash session = 09:30-15:59 bars (stamped at their start). ADR20 = `break_run_move_position.adr20_table`.

## Design 1 (the trade)
- Trigger day t (known at 16:00): RTH close-to-close return / std of the 20 prior returns in the bottom 5 % of the prior 250 days, AND the RTH close in the bottom 20 % of the RTH range. No return across a contract change. Counted from predictors only: 67 days, 46 episodes (triggers within 5 sessions chained), 4-10 a year.
- Trade: SHORT NQ from the 09:30 open to the 10:29 bar close on the next session; vs the same window on all other days, in ADR20 units; bootstrap by episode (other days by 10-day blocks), two-sided.
- Sensitivity: about 0.06 ADR20 (about 55 NQ points at today's range); a smaller real effect will most likely be missed.

## Design 2 (all days)
X_t = min(z_t, 0) (how big the down day was, 0 on up days); Y = the next session's 09:30-10:29 return / ADR20. Correlation (prediction POSITIVE: bigger down day, weaker next morning), moving-block bootstrap (20 days). Sensitivity about 0.06.

## Decision
Holm over the two at 0.05; SHOWN only with the mechanism's sign and both chronological halves agreeing.

## Also reported (description)
09:30-09:59 and 10:00-10:29 separately after triggers; the overnight move (16:00 close to 09:30 open) after triggers vs other days; dollars on one MNQ at today's range after 3 dollars.

## Next steps
Shown -> paper log, Sim1 only on the user's go. Not shown -> park (co-025) with the difference and its interval; Idea B2 next.
