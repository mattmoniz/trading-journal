# Down week, all with-the-move seats: explore prereg (2026-12-17, register row 652)

**Question (the user 12-17 'Any good hunches?'; Claude's hunch):** row 647 CONFIRMED on held-back 2010-2016 that cash days are more one-way after a down week (+0.032, p 0.003). If that is the mechanism behind break and run's after-down-week edge (rows 345 / 644), every seat in the prop-mirror book that rides the day's move should also earn more after a down week, and the one seat that trades AGAINST the move (gap reversal) should earn less.

**Data:** row 579 / 651's book (`one_position_rule_book.build()`: noise band legs `nb`, strong open `so`, OOB ORB `oob`, vol control close `vcc`, gap reversal `gap`), each seat STANDALONE (no one-position walk), dollars at today's ADR as in the book; week flag = `break_down_week_vault.week_flag` on NQ calib bars (prior ISO week, 4+ sessions, same-contract close to close). Explore years only (the book's sessions); the sealed window is never loaded. These sessions were used by rows 579 / 650 / 651 in aggregate, never split by the week flag.

**Frozen reading (ONE counted test):** pool the four with-the-move seats (nb, so, oob, vcc); statistic = after-down minus after-up dollars a trade, with each seat x side mean taken out (row 644's method); whole ISO weeks resampled 4,000 times. **PASS** = one-sided p <= 0.05 AND both halves (before / from 2021-01-01) > 0. Else NOT SHOWN.

**Described only (not counted):** each seat on its own; gap reversal predicted NEGATIVE; by year.

**If PASS:** the with-move seats' size could lean on the week (a sizing test in the 50K race, its own prereg), and a held-back look at 2010-2016 if the seats can be rebuilt there. **If NOT SHOWN:** the down-week effect stays break and run's alone; no change.
