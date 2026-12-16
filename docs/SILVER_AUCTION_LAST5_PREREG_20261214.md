# Silver in the last five minutes before the 12:00 London silver auction (register row 557)

Frozen 2026-12-14 16:09 ET, BEFORE any silver data exists in the repo (the user is downloading `reports/sierra_symbols_SI_2010_2027_plain.txt`). Family / claim `silver_auction_last5_20261214`. Script `scripts/gold_crude/silver_auction_last5.py`, to be written after the data lands; it must implement exactly this.

## Mechanism (gold's, carried over)
- Gold slips in the five minutes before the 10:30 London gold auction. Rows 514 / 536 HELD UP on the held-back months: +0.0119 ADR20, t 8.1, and +$6 a micro after the measured spread.
- The cause: dealers trade ahead of the fixed auction where the benchmark's buyers and sellers meet.
- Silver has the same kind of benchmark: the LBMA Silver Price auction at 12:00 London every London business day (before August 2014, the London silver fixing at 12:00).
- The direction is fixed by gold's result, with no pick: silver falls into the auction. Short 1 SIL at 11:55:00 London, out at 12:00 London.

## Measure (one counted test)
- x = (P[11:55 London] - P[12:00 London]) / ADR20 on SI. P = close of the bar that started a minute earlier (`gold_clock_times.price_at`, reused). ADR20 is the same function, on SI's own daily ranges (earlier days only). Positive = silver slipped.
- Days: London business days (`exchange_calendars` XLON) that are also SI sessions. London holidays are excluded, as in the gold seat.
- COUNTED: 2011-03-01..2025-05-16 (the direction is fixed, so the whole old window counts). PASS if mean x > 0 and the one-sided stationary-bootstrap p <= 0.05 (the same stat function as row 536).
- Held back, not read: 2025-05-17 onward (a later look, on the user's word).

## Beside (described, never counted)
- Placebo clocks 10:55 -> 11:00 and 12:55 -> 13:00 London.
- London-holiday weekdays at 11:55 -> 12:00 (the natural placebo, as in gold).
- Halves 2011-18 / 2019-25 and by year.
- Dollars per SIL net of the house cost; a measured-spread cost if SI tick files are present.
- Context splits: stress, VIX level, relative volume.
- The correlation of the daily x with gold's daily step on the same days (is it the same trade twice?).

## Arrival checks (outcome-blind, before the look)
- Contracts present per year.
- Price scale.
- The roll stitched with the house `roll.py`.
- Sessions per year.
- The 12:00 London bar present on at least 95% of London days.

## Verdict, next steps
- PASS: paper log + held-back look + a Sim1 seat design, each on the user's word, like gold.
- NOT SHOWN: parked. Gold's effect is then gold's own.

## Amendment 1 (2026-12-14 17:37 ET, BEFORE any silver price was read for an outcome)
- Data availability, read from file headers and first / last record dates only: the Sierra download (86 contracts SIH10..SIH27) holds NO records for SIH10, SIK10, SIN10, SIU10, SIZ10, SIH11, SIK11 (56-byte header only). The first silver record is 2011-05-26 (SIN11 / SIU11).
- So the COUNTED window becomes: the first London business day on which ADR20 has its full 20 prior sessions on the stitched silver data (about late June 2011) .. 2025-05-16. Nothing else changes (rule, side, test, placebo clocks, gold correlation, arrival checks).
- This costs about 4 of the ~170 counted months. Decided from data availability alone, with no outcome seen.

## RESULT (2026-12-14 17:53 ET, look 1486, script `scripts/gold_crude/silver_auction_last5.py`, selftest 12/12, arrival checks passed)
- COUNTED: PASS. Mean x +0.0074 ADR20, t 9.97, one-sided stationary-bootstrap p 0.0005, CI90 [0.0063, 0.0085], n 3503 (2011-06-24..2025-05-16), win 52.9%. MDE was 0.0017.
- Beside: halves 2011-18 +0.0084 (t 9.0) / 2019-25 +0.0062 (t 5.4); every year positive; placebo 10:55->11:00 +0.0006 (t 1.2), 12:55->13:00 +0.0010 (t 1.5); London-holiday weekdays +0.0003 (n 74); correlation with gold's same-day step r 0.03.
- Profile: the fall accelerates into the last minute (11:59->12:00 -0.0043) and runs on to 12:05 (-0.0031), then reverts by 12:15 (+0.0030).
- Money: about +$4.75 a SIL gross vs ~$11.60 assumed round trip (2 ticks of $5 + an UNCONFIRMED $0.80 fee a side): -$6.85 net. Real, independent of gold, under cost with market orders.
- Context (described): stress high 0.0081 / low 0.0066; VIX high 0.0062 / low 0.0084; relative volume high 0.0059 / low 0.0087.
