# The month-end currency fix on the YEN future (6J): row 498's rule, unchanged, on a fresh market — prereg (register row 617)

Frozen 2026-12-16 14:09 ET, before any signed yen outcome was read. Family / claim `month_end_fx_fix_6j_20261216`. Script `scripts/edge_plan/month_end_fx_fix_6j.py` (self-test 3/3; reuses row 498's month_end_fx_fix.py functions, hr-022).

## 1. Why (who is forced to trade, when)
The user 2026-12-16 asked which tests are worth running on 6J. Funds outside the US that hedge the dollar value of their US stocks resize the hedge at the 16:00 London (WM/Reuters) fix on
the month's last business day (Melvin & Prins 2015): after an up month they sell dollars, after a down month they buy them. Japanese life insurers and pensions are among the largest
hedged holders of US assets, so the yen is where the flow should show if anywhere. On the euro (row 498) P1 was NOT SHOWN and P2 a thin LEAN whose mechanism split failed. The yen has never been read for it.

## 2. Rule (row 498's, unchanged)
- Signal: sign of the ES month-to-date return through the PRIOR session's close. 6J is quoted dollars per yen, so dollar selling = 6J UP: the side is the same sign as the signal.
- P1: one full 6J WITH the signal, 11:00 -> 16:00 London, last weekday of the month (open of the first bar from each clock).
- P2: AGAINST the signal, 16:00 -> 18:00 London, same day.
- Cost: one tick a side + $4.80 fee = 2.768 ticks = $17.30 on the full 6J (tick 0.0000005 = $6.25). Prop status of 6J / MJY is UNKNOWN (not on the saved Lucid list): checked before any seat talk.

## 3. Counted
Two one-sided tests on the move after costs (share of ADR20), Holm 0.10. PASS = Holm p <= 0.10, net > 0, both halves (split 2021-01-01) gross > 0. LEAN = raw p <= 0.10 instead. Else NOT SHOWN.
Beside, counted 0 (row 498's own list): ordinary days, the day before, big vs small signal, quarter ends, up vs down months, raw last-day drift, years.
A PASS / LEAN must also show the up-month and down-month sides pointing the same way (row 498's lesson: a plain last-day drift is not the hedge mechanism).

## 4. Unsigned counts and power (read before freezing; power.json)
2016-09-16..2025-05-16: 103 month-ends, 100 usable (71 up / 29 down). Median ADR20 119 ticks; cost share 0.023. Finds 0.116 ADR20 (~$86 a trade) for P1, 0.051 for P2, 80% of the time.
Odds stated before the look: PASS or LEAN about 1 in 4.

## 5. Next steps
- PASS / LEAN with both month sides agreeing: second-method re-derivation, check Lucid for 6J, then the held-back year on the user's go.
- Otherwise: parked (one null). No paper log (user rule 2026-12-16).

## 6. Result
RUN 2026-12-16 14:10 ET (look 1656). **P1 NOT SHOWN, OPPOSITE SIGN; P2 NOT SHOWN.**
- P1 with the signal: -13.3 ticks a trade before costs (gross -0.111 ADR20, t -2.47), -$100 after costs on one full 6J, 38% winners; halves -0.166 / -0.056; up months -0.092 (71), down months -0.158 (29);
  big signals -0.197, small -0.026; corr(signal, move) -0.30; by year 2017 +0.10, 2018 -0.25, 2019 -0.18, 2020 -0.36, 2021 -0.35, 2022 -0.19, 2023 +0.12, 2024 +0.17, 2025 (4) +0.02.
- P2 against the signal 16:00-18:00: +3.0 ticks (t 0.84), +$1.51 after costs. Ordinary days 11:00-16:00 +0.015; the day before +0.037.
- Reading (post hoc, counted 0): both month sides agree, so this is a signal-linked move, not a plain drift, but in the OPPOSITE direction to the hedge story; a mirror flow
  (outside holders of Japanese stocks resizing their yen hedge) would give it. It ran 2018-22 and reversed in 2023-24, so it fails the 'consistent across years' bar.
- Fresh data for the mirror side = the held-back year + months to 2026-12 (~19 month-ends): it would find only ~0.25 ADR20; not worth spending. Parked; no paper log.
