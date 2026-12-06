# The move-size forecast inside the two proven trades: plan written before any result (register row 356)

Written 2026-12-06, after 17:37 ET. Family `forecast_in_trades_20261206`. Script `scripts/edge_plan/forecast_in_trades.py`.

User, 2026-12-06, after being told that machine learning here is good at one thing, forecasting how big the next move will be:
"Ok do we use the forecasting element? We should!"

## 1. What is already known (so this test asks something new)

- The forecast (register row 233 / 218, "T5A"): a walk-forward model of the range of the next 120 minutes as a share of ADR20,
  made at the stat model's decision points. It beats a strong baseline by about 8% and is best 09:30 to 12:00 (row 267).
- Where it is used today: the phone's move outlook, the Brk chip (row 249), a watch-only tag on every setup fire (row 230).
  Neither proven trade reads it.
- Tested and not shown: as a filter of the older setups' fires (row 231, a powered null), in the regime switch (rows 276 / 277),
  as a drop warning (row 283). On the two proven trades: the Brk reading built from it (row 355) and four volatility readings
  known by 09:30 (row 354) did not sort good days from bad.
- Never tested: the forecast itself on the two proven trades, and in particular as the yardstick for the strong open's stop and
  target. The strong open holds at most two hours (09:59 to 11:59), the same span the forecast covers; today its stop and target
  are a quarter of the 20-day range whatever the morning looks like.

## 2. Questions

1. Strong open: do a stop and target set from the forecast (wider on a morning forecast to move more than usual, tighter on a
   quiet one) earn more per unit of risk than the fixed quarter of ADR20?
2. Break and run: does the trade earn more when the forecast at the entry is high for that time of day than when it is low?

## 3. Data (frozen)

NQ. The forecast file `scratch/stat_model/v3/t5a_preds_NQ.parquet` through `t5a_break_inside.load` (prediction columns only; no
outcome column), cut to trade dates up to 2025-05-16 as the first step. Its first date is 2019-12-16, so the window is about
5.4 years. The two saved books (strong open 09:59 entries; break and run) and the calibration minute bars of
`roster_priority.bars()`, to 2025-05-16. Nothing after 2025-05-16 and nothing of 2010-2016 is read (the forecast does not exist
there, so no older-years check is possible).

## 4. Definitions (frozen)

- **The forecast at an entry:** the last forecast of the same trade date made at or before the start of the entry bar and no more
  than 30 minutes earlier. No such forecast = the trade is left out and counted.
- **Usual for that time:** the median, over the previous 60 sessions (at least 20 found), of each session's forecast at the same
  clock minute by the same rule. **f** = exp(forecast minus usual) = today's expected two-hour range over the usual one for that
  time of day. Only earlier sessions are used.
- **Forecast-scaled strong open:** same entry, same 11:59 exit; stop and target both at 0.25 x ADR20 x f from the entry, with f
  held between 0.5 and 2.0. Walked by the house walker on the same bars (stop first when both are inside one bar; a bar that
  opens beyond a barrier fills at its open).
- **Per unit of risk:** a trade's result after the 1-point cost, divided by its own stop distance. Dollars are then quoted at the
  standard stake (a quarter of ADR20 910.4 on one MNQ, about 455 dollars), so a version that only bets bigger cannot win.
- **High / low forecast (break and run):** thirds of (forecast minus usual) by its rank among the previous 250 break trades that
  have one (at least 60); only earlier trades are used.
- Halves: to 2022, and 2023-25.

## 5. Counted tests (one EXPLORE look, ledger tests = 2, Holm)

- **T1, strong open:** the forecast-scaled version minus the trade as it is, per unit of risk, a trade, is above zero (paired,
  one-sided house p, whole days then months resampled).
  SHOWN = Holm p under 0.05 and both halves above zero. LEAN = raw p under 0.05 and both halves above zero. Else NOT SHOWN.
- **T2, break and run:** dollars a trade, HIGH third minus LOW third, differs from zero (two-sided, `overnight_busy_quiet.diff_test`).
  SHOWN = Holm p under 0.05 and the same sign in both halves. LEAN = raw p under 0.05 and the same sign in both halves. Else NOT SHOWN.

Described beside them, not counted: the strong open sorted by the same thirds; how often each strong-open version ends at its
target, its stop or the clock; the spread of f; the break trade per unit of its own stop by third; by year.

## 6. Power and odds, said before the run

Counts and power go in section 8 from a counts-only step. My odds, shaded because several leads found on these years failed
today: T1 SHOWN about 1 in 8, a lean or better about 1 in 4; T2 SHOWN about 1 in 10, a lean or better about 1 in 5.
Reason: the forecast is mostly "how volatile is it right now", and both trades already tie their stops to volatility (the break
trade to the range it broke, the strong open to ADR20). What the forecast can add is today against the last 20 days, and four
readings of that kind did not sort these trades' days (row 354).

## 7. What each outcome means (next-step tree)

- **T1 SHOWN:** a lead on 5.4 years with no older-years check possible. Next = a paper arm beside the real strong open (the
  forecast-scaled version logged nightly, never traded) until the strong open's own read; that touches a script the nightly job
  runs, so it needs the user's word. Sim1 does not change.
- **T2 SHOWN:** the same, as a tag on the break trade's paper log, on the user's word.
- **LEAN / NOT SHOWN:** parked (co-025) with the autopsy (exit mix, f spread, by year). The forecast stays where it is: the phone
  and the watch-only tag. No other scaling constant, clip, window or sort of the forecast on these two trades on these years.

## 8. Amendment log

- 2026-12-06 17:41, before the run. Self-test 10 of 10 on made-up numbers (the forecast picked at an entry, its age limit, the
  instant, the usual level from earlier sessions only, a hand walk of both strong-open versions, the per-unit-of-risk arithmetic, a
  plain walker against the house walker, a planted 120-dollar gap found and none planted not found, the verdict wording). One hand
  case of mine was wrong and corrected before any real number (a forecast stamped after the entry leaves an older one that is past
  the 30-minute limit, so the answer is "none", not the older value). Counts-only step (`probe`, no outcome): 57,208 forecasts on
  1,364 sessions, 2019-12-16 to 2025-05-16. Strong open: 594 trades in the window, 1 without a forecast, 15 without a usual level,
  **578 used** (320 to 2022, 258 in 2023-25); f = 0.74 / 0.84 / 1.00 / 1.21 / 1.41 at the 10th / 25th / 50th / 75th / 90th
  percentile, mean 1.05, 0.3% at the 0.5-2.0 limits. Break and run: 2,561 trades, 110 without a forecast (late entries), 33
  without a usual level, **2,358 ranked**: HIGH 760, LOW 766 (to 2022: 407 / 385). Power, rough figures before any outcome: T1,
  if the paired difference has a spread near half a stop (about 230 dollars), the standard error is about 10 dollars and the test
  finds about 27 dollars a trade 4 times in 5; T2, with a per-trade spread near 480 dollars the standard error of HIGH minus LOW
  is about 25 dollars and the test finds only a gap near 70 dollars a trade, more than the trade's whole average: T2 is weak. Odds
  of section 6 unchanged.
