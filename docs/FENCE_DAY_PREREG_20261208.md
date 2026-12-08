# Fence day or base-hit day: can the morning tell? (register row 399, family `fence_day_20261208`). FROZEN 2026-12-08 15:14 ET before any outcome is read.

The user (2026-12-08): "we can't tell whether today's gonna be a day to swing for the fences or just a day for base hits ... Even if the market opens and quickly goes above or below the overnight, you already know it's gonna extend in one direction or another on the big days cause it makes the move quickly in the morning usually, unless there's a news event ... Usually by 10-10:30 or even 9:30, you know."

## Data
NQ (and ES for one reading) 1-minute bars, `V.frame(root, 'calib')`, 2016-10-01..2025-05-16 only. Nothing later (sealed year and held-back months untouched); no vault. Minute bars are stamped at their start (cv-118): a reading "at T" uses only bars that closed by T. ADR20 = mean full-session range of the 20 prior sessions. Overnight (ON) = 18:00 ET (prior day) to 09:29 bar; RTH = 09:30..15:59 bars.

## Definitions (frozen)
- **ON break**: the first RTH bar whose high > ON high (up) or low < ON low (down). Break time = that bar's start. A day can break both sides; "one-sided by 10:30" = only one side broken by the 10:29 bar.
- **Break-time bucket**: by 09:45 / 09:45-10:00 / 10:00-10:30 / 10:30-12:00 / after 12:00 / never.
- **Trend day in a direction** (the day-card definition, `day_cards.classify_day_type`): RTH range >= 1.2 x the median RTH range of the prior 20 sessions AND close in the top 20 % (up) / bottom 20 % (down) of the RTH range.
- **Extension** (in the first break's direction): the furthest RTH price beyond the broken ON level after the break, / ADR20.

## Primary test (ONE, alpha 0.05, two-sided)
Among days whose FIRST ON break comes by 10:00 and is one-sided by 10:30 ("quick break"), the share that end as a trend day IN THE BREAK'S DIRECTION, against the same share for days whose first ON break comes 10:00-12:00 ("slow break"). Day-blocked is automatic (one row a day); test = two-proportion difference with a 90 % / 95 % bootstrap CI (2,000 resamples, seed 1) and chronological halves (both signs must agree to call it stable).
Power: about 2,200 days; if 40 % of days are quick breaks and 25 % slow, a 10-point difference (e.g. 25 % vs 15 %) has power above 0.9.

## The money question (secondary, description)
On the saved break and run book (4,063 trades, `break_run_model`), the overnight-break trades (cell ON_BO) split by the same break-time buckets: dollars a trade at 4R (today) and with no target (out 16:00), and their difference, day-blocked 90 % CI. If quick breaks show a clearly larger no-target-minus-4R difference, the rule to forward-test is "quick break: no target; otherwise 4R".

## The 10:30 readings (secondary, Holm over 5)
Each split in thirds (cuts from the 250 prior days, causal), outcome = the day ends a trend day (either direction) and, where a direction is defined, in that direction:
1. first-hour range (09:30-10:29) / the median first-hour range of the 20 prior days;
2. first-hour volume / the median first-hour volume of the 20 prior days;
3. gap (09:30 open - prior RTH close) / ADR20, absolute;
4. ES agrees: ES broke its own ON range the same side by 10:30 (yes / no / ES broke the other side);
5. VIX prior close (thirds).
Reported as trend-day share by third, with the top-minus-bottom difference and Holm-adjusted p.

## What each result means (next-step tree)
- Primary CONFIRMED and the money split agrees: register a forward paper rule ("quick one-sided ON break: no target") in the break and run advisor log; Sim1 only on the user's go after forward trades.
- Primary confirmed, money split does not: the morning tells the DAY but not this trade's exit; look for a trade that rides the quick break directly (next registered test).
- Primary NOT SHOWN: say exactly what was not shown (the difference and its CI); park, don't retire (co-025); the 10:30 readings table still describes which readings lean.
- News days are NOT excluded in the primary (the user's caveat is reported as a split: CPI / NFP / FOMC days vs the rest, description).
