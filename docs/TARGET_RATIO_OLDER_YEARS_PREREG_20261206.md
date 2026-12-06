# Break and run with the target at 1.5 x D on every trade: the ONE look at 2010-2016 (register row 350)

Written 2026-12-06, after 13:32 ET, before any number from the older years. Family `target_ratio_older_years_20261206`.
Script `scripts/edge_plan/target_ratio_vault.py`.

The user's go, 2026-12-06 about 13:30 ET: "Do it", in reply to "do you want me to spend the one look at 2010-2016 on break and run
with the target at 1.5x on every trade?" (asked with the power and my odds stated). The go covers this one look and nothing else.

## 1. Question

Row 349 (2016-11..2025-05, the years the trade was chosen on): moving break and run's target from 1 x D to 1.5 x D added +9.95 dollars
a trade over ALL trades (90% +5.1 to +14.9; both halves; 2023-25 +11.7; harsher fills +10.19). The ratio 1.5 was fixed by row 348
before any result and kept by row 349's guard against picking the best cell (2x looked better by eye and is NOT read here).
Does the wider target also pay on years the trade has never been tuned on?

Cautions on file before this look: ES on 2016-2025 showed no gain from wider targets (+0.15, p 0.48); the break trade itself held on
2010-2016 (row 325) at its current target.

## 2. The rule (frozen; nothing here is chosen after the read)

- The break book exactly as row 325 read it on 2010-2016: NQ, first cash-hours break of the overnight range or the first-hour
  range, entry at the next bar's open, stop a quarter of D, out at the 15:59 close. Rebuilt with the house function
  (`older_years_checks.book`); it must equal the saved 2010-2016 trade file trade for trade (2,987 trades) before anything else is
  computed.
- Each trade is walked twice with row 349's own walker (`target_ratio_sweep.walk`): target 1 x D (the trade as it is) and target
  1.5 x D (tick grid, away from the entry). Same stop, same time exit. Fills: the barrier, or the bar's open when it opened beyond
  it; stop and target inside one bar = the stop. At 1 x D the walker must reproduce the book on 100% of trades; if not, the run
  stops before the 1.5 result exists.
- Measured: the paired difference (result at 1.5 x D minus result at 1 x D) on every trade, as a share of that day's ADR20, in
  dollars on one MNQ at today's ADR20 910.4. Costs cancel (it is the same trade).

## 3. Data

`opening_half_hour_vault.frame('NQ', 'vault')`: NQ 1-minute bars 2010-03-11..2016-09-08. One market, one ratio. NOT read: ES, the
strong open, any other ratio, the fast-only extender, pace or pressure splits, anything after 2016-09-08 beyond what row 349 read.

## 4. The one counted test (ledger tests = 1)

The mean paired difference is above zero, one-sided, house p (`p_one`: the larger of the day-block and the month-block bootstrap).

- **CONFIRMED:** p < 0.05, the mean above zero, and both halves of the window above zero (split at 2013-06-10, the same split row 325
  used on these years).
- **SAME DIRECTION, UNDER THE BAR:** the mean above zero but not confirmed.
- **NOT SUPPORTED:** the mean at or below zero.

## 5. Described beside it (same ratio only, not gating)

Dollars a trade over all trades at 1 x D and at 1.5 x D (the average over all trades, winners and losers together, after a 1-point
round trip); how trades end (target / stop / time); the number of trades the wider target changes; by year; without the 20 largest
differences; the worst single difference; reward per unit of swing a year and the deepest drawdown of each book (calendar = every
session in the bars); harsher fills (a target counts only when traded one tick through, on both targets).

## 6. Power and odds, said before the read

2,987 trades against 4,007 on the later years, so the standard error is about 3.4 to 3.5 dollars a trade (2.98 there). If the true
gain is the +9.95 seen: confirmed between 8 and 9 times in 10. If it is half of that: about 4 in 10. If there is no gain: confirmed
by luck at most 1 time in 20. The check stage prints the exact expected standard error from the later years' own numbers.

My odds, unchanged from what the user was told: about even. For: the gain was steady across both halves and 7 of 10 years, survived
harsher fills, and every ratio above 1 showed it. Against: the window is the one the trade was chosen on, 26 cells were counted
there, and ES showed nothing on the same days.

## 7. What each outcome means (next-step tree)

- **CONFIRMED:** put to the user: break and run's target on Sim1 moves to 1.5 x D. That is a live change: their own go, a design
  check and a review-only pass first (hr-031), a restart only when truly flat. The break trade's frozen paper read (60 paper trades
  or 2027-01-18) stays on the 1 x D rule as registered; a 1.5 x D column would be logged beside it, hidden until that read. Said
  with it: about half as many target hits, deeper dips, and row 347's answer on size is unchanged.
- **SAME DIRECTION, UNDER THE BAR:** it stays a lead. Sim1 unchanged. A hidden 1.5 x D paper column only on the user's word.
- **NOT SUPPORTED:** parked (co-025) with the size of the miss; the current target stays. This counts as one powered null for the
  wider target on break and run (the look can find about 0.005 of ADR20).
- In every case: no second look at 2010-2016 for this family, no other ratio on either window, no re-read after the result.

## 8. Guards

- The script's `check` stage runs the same code on 2016-2025 as a separate command and must reproduce row 349's saved figures
  (4,007 trades, +9.95 with its band, p, halves, the end mix) before the older years are opened (cv-111). The `vault` stage refuses
  unless that check passed on this exact file, refuses without the user's words, logs its ledger look first, and refuses to run a
  second time.
- After the read: a plain recount of every trade at both targets, written from section 2.

## 9. Amendment log

- 2026-12-06 13:36, before the look. The `check` stage passed 10 of 10 on 2016-2025: 4,007 trades, the walker at 1 x D equals the book
  on 100%, and the difference (+9.95, 90% +5.1 to +14.9, p 0.0004, halves +8.2 / +11.6), both books (+24.66, +34.60), the end mix and
  the deepest drawdown equal row 349's saved figures. Expected standard error on the 2,987 older trades: 3.48 dollars a trade; the
  one-sided test alone finds the gain as seen 89% of the time and half of it 41% (section 6 unchanged). Reward per unit of swing on
  this script's calendar (every session in the bars) reads 1.02 / 1.26 against row 349's 1.04 / 1.28 (that run's calendar was the
  sessions with a trade in either book): a description, not a counted figure.
