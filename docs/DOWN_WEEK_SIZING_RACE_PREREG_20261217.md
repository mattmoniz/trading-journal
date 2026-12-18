# Size the with-the-move seats by the week: 50K race prereg (2026-12-17, register row 653)

**Asked:** the user 12-17 'Thats great! Test away' after row 652 (with-the-move seats earn +$34 a trade more after a down week, explore, p 0.010).

**Book:** the LIVE configuration from tonight's restart = row 651's Q1 book (row 579's five seats + down-week break and run, one-position rule, stacking OFF), same build, same one-position walk (`prop_book_brk_stack_winners.walk` mode 'one'), same race (`CB.run_race`, 3-month 50K, FRESH shares nb 0.19 / so 0 / vcc, oob, gap, brk 0.25). Sizing never changes which trades are taken; it scales a kept trade's dollars (2 MNQ = twice the points and twice the cost).

**Arms (frozen):**
- BASE: every seat 1 MNQ.
- S2 (counted): noise band, strong open, OOB ORB and close rule at 2 MNQ in sessions after a DOWN week, 1 after an up week; gap reversal and break and run unchanged.
- S0 (counted): the same four at 0 (skip) after an UP week, 1 after a down week.
- DBL (control, not counted): the four at 2 MNQ every week.
- PLACEBO for S2 and S0: the week flags circularly shifted along the ISO-week sequence (same share of down weeks, same runs), 200 shifts.

**Honest haircut (the reading):** FRESH-TIMED: each seat keeps its FRESH share of its mean SEPARATELY in down-week and up-week sessions (x - (1 - k) x group mean), so the in-sample down / up gap is shrunk exactly like the edge itself. Plain FRESH (gap kept whole) is printed beside.

**Frozen bar (each counted arm, Holm over 2 at 0.10 on the placebo p):** HELPS if FRESH-TIMED pass >= BASE + 2.0 points AND fail <= BASE fail AND the arm's pass beats its placebo in >= 90% of shifts. Else NOT SHOWN.

**Data:** the book's sessions 2016-10..2025-05 only (explore; the sealed window is never loaded). Week flag = `break_down_week_vault.week_flag` on NQ calib bars.

**If HELPS:** offered to the user as a Sim1 size rule for those four seats (forward judged; a 2-lot needs the prop cushion sizing and the daily loss limit checked first). **If NOT SHOWN:** the down-week lean stays a described tilt; size stays 1.
