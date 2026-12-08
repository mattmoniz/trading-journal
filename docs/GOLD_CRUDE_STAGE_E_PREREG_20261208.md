# Gold and crude oil, stage E: the ONE confirm look on 2019-01-01..2025-05-16 (frozen 2026-12-08 before any confirm bar is read)

**The user, 2026-12-08 ~12:10 ET:** "confirm look on both gold and crude". Register row 392; scope `docs/GOLD_CRUDE_STUDY_SCOPE_20261208.md` (stage H result in its section 15); family and claim `gold_crude_study_20261208`; script `scripts/gold_crude/stage_e.py`.

## 1. What is being confirmed (stage H's one lead, unchanged)
Gold and crude tend to keep going to the pit close on the day they first trade, in pit hours, at a monthly level that the month had not traded yet. On 2011-03..2018-12 (described, the best row of about 700 in the study): gold +32.93 dollars a trade on one micro (130 trades, 113 days), crude +14.91 (182 trades), before costs. It is not a pivot effect: arbitrary prices under the same rule show the same (+26.2 in gold). It is a "new month-to-date high or low in pit hours" continuation; the monthly levels are the tripwires that pick about 17 (gold) and 23 (crude) such days a year.

## 2. The rule (frozen; computed by stage H's own function, `stage_h.process_market`, with only the dates changed)
- Market data: the stitched one-minute front-month bars; pit hours gold 08:20-13:30 ET, crude 09:00-14:30 ET; usable sessions only (stage A's flags: no roll day, no thin front, no half-empty session).
- Levels, per calendar month, from the bars of the contract that is the front month on the touch date: the monthly pivot P = (H + L + C) / 3, R1 = 2P - L, S1 = 2P - H, R2 = P + (H - L), S2 = P - (H - L), and the prior month's high and low, where H, L, C are the prior calendar month's high, low and last close before the settlement time, on days with 300+ bars; the prior month needs at least 12 such days. Tick-rounded.
- Event: for each of the seven levels, its FIRST touch of the month in pit hours (a minute whose range holds the level, the prior minute's close not on it). Kept only if the level had NOT traded at any hour earlier in that month (stage H's cut `no_outside_pit_before`).
- Trade: WITH the move (approach from below = long, from above = short); entry at the touch minute's close; exit at the close of the last pit minute the same day; one micro (MGC 10 dollars a point, MCL 100 dollars a dollar); cost 3.60 (MGC) / 3.00 (MCL) a round trip.
- Several levels touched the same day are several trades; the test is on DAY sums, so they count once.
- As stage H built it (kept, reproduced by `check`): a month is handled per front contract, so in a month with a roll (every month in crude, five a year in gold) each contract's stretch has its own levels and its own "first touch" and "not yet traded" memory. A level that touches in the last pit minute is a zero-length trade that pays the cost. If the last pit minute has no bar the exit is the last price before it.
- Dollars are a micro's on the full contract's prices. MCL has traded only since 2021-07: before that the crude figures are what one micro WOULD have made at today's cost, not a tradable history.

## 3. The two counted tests (one look, both read together)
- T1 gold, T2 crude: the mean of the day-summed NET dollars over event days, 2019-01-01..2025-05-16, one-sided "above zero", p from `scripts/quant/validate.py` `stationary_boot_p` (centred stationary bootstrap, 2,000 draws, its own block length), 90 % range from `block_ci`.
- Holm at 0.10 over the two (`validate.holm`): the stronger must clear 0.05, the weaker 0.10.
- **CONFIRMED** (per market) = its Holm-adjusted p is at most 0.10. Otherwise **NOT CONFIRMED**.
- **FRAGILE** (said beside a CONFIRMED): the net mean without that market's 3 best days is at or below zero.

## 4. Described beside the tests (never a second test)
Three other yardsticks on the same day sums, added before the look on the reviewer's advice (J259), reported BESIDE the frozen test and never in its place: a Newey-West t (`hac_mean_test`), the count of positive days with a sign test and Wilcoxon's signed-rank test, and a t on calendar-month sums; the biggest day's share of the total. Trades, days, trades a year; gross and net dollars a trade; median, winners, standard deviation; first half / second half of the window; each year; longs / shorts; best, worst, without the 3 best trades; deepest drop of the running total; the level-already-traded complement (discovery: nothing); **crude also without 2020-03-01..2020-05-31** (the negative-price spring: one or two days there could carry the whole result).

## 5. Power and odds, said BEFORE the look (from the discovery day sums; `stage_e.py check` prints them)
- From `stage_e.py check` (look 1068; discovery day sums, normal approximation). Gold: 113 discovery event days, net day-sum mean +33.74, sd 109; the confirm window expects about 92 event days, standard error 11.4. Crude: 171 days, +12.68, sd 83; about 139 days expected, standard error 7.0.
- Chance to pass, by the true effect (at one-sided 0.05 / at 0.10; Holm asks 0.05 of the stronger market and 0.10 of the weaker):

| True effect | Gold | Crude |
|---|---|---|
| = discovery | 91 % / 95 % | 56 % / 70 % |
| = half of it | 43 % / 58 % | 23 % / 35 % |
| = zero | 5 % / 10 % | 5 % / 10 % |

- Crude's spread from 2020 on is wider than in discovery, so its row is on the generous side.
- The best row of 700 usually shrinks. **My odds: gold confirms about 1 in 3, crude about 1 in 5; at least one about 2 in 5.**
- Worth if confirmed: about 17 (gold) and 23 (crude) trades a year, one micro each, flat by the pit close: a second and third market beside NQ for the prop account, small on their own.

## 6. What this look uses up
- The confirm window is opened ONCE for this study (`spendSealedLook`, one row for family + window, database-enforced). No second look, no variant (other exits, weekly levels, a filter) on 2019-01..2025-05-16.
- The scope allowed at most two candidates: these are the two. The gold Fed-day lead (scope section 14) gets NO confirm look; it can only be judged forward.
- Nothing after 2025-05-16 is read (bars are filtered at the file read; the script asserts it).
- Any later gold / crude question on these years (stage J's range breakouts, the other studies) stays in this family, so it cannot open the window again under another name.

## 7. Order of work (hr-031, cv-111)
1. `selftest`: synthetic, the scoring arithmetic.
2. `check`: the SAME code path on DISCOVERY (2011-03-01..2018-12-31, already read): must reproduce stage H's saved rows exactly (gold 130 trades, +32.931 gross; crude 182, +14.912) and prints the power table. A separate command that must pass; it stores the code hash.
3. Hydrogen High, review-only, of this document and the script (no confirm data).
4. `run --user-go "<the user's words>"`: refuses without a passing check of this exact code or if a result exists; logs the SEALED look first; then reads the window once.
   **Review done (J259, `scratch/hydrogen_queue_reports/J259_stdout.log`): SAFE TO SPEND.** Taken: the contract-spec file joins the code hash; a pre-flight on contract names runs before the look is logged (and in `check`); the yardsticks of section 4; the clarifications in section 2. No lookahead found (levels from the prior month only, the 20-day range shifted a day, "already traded" from earlier days and pre-pit minutes only).
5. Claude audits the result with separate code on the saved trade rows; claim, register row, index.

## 8. Next-step tree
- **A market CONFIRMED, not fragile:** a forward paper log starts (by hand after each close, with the others); the MGC / MCL order path is scoped (symbols, margins, a simulated account). Orders on Sim1 only on the user's word.
- **CONFIRMED but FRAGILE:** paper log only; no order build before 20 forward trades.
- **NOT CONFIRMED:** parked. One look, one null: said as "not shown on 2019-01..2025-05", with what was tested; not retired (co-025). The three other gold / crude studies the user approved (multi-day trend following, forced-flow windows, crude carry) do not depend on it.
- **Reproduction fails at `check`:** nothing is spent; fix first.
Failure autopsy goes in register row 392.

## 9. Result (2026-12-08 12:28 ET, sealed look 1069; the window 2019-01-01..2025-05-16 is now spent for this study)
- **GOLD: CONFIRMED (Holm 0.047 against 0.10; p 0.0235). 110 trades on 103 days, about 18 a year; gross +22.91, NET +19.31 dollars a trade on one micro (discovery's gross was +32.93: about 70 % of it held); day-sum mean +20.62, 90 % +2.22..+38.68. Not fragile by the frozen rule (+11.3 a day without the 3 best days).**
- How thin it is: winners 53 %, median +7.4, so the pay sits in a few big days (the biggest is 19 % of the total); first half +3.8 a trade (48), second half +31.3 (62); years +7, 0, +24, +3, +12, +48, +46 (none negative, four small); longs +7.9 (62), shorts +34.0 (48); worst trade -284, deepest drop of the running total -759 on one micro. Beside the test: Newey-West t +1.77 (p 0.039), calendar-month sums p 0.049, Wilcoxon p 0.097, positive days 53 of 103 (sign test p 0.42).
- The "not yet traded this month" cut did not separate in these years: levels already traded earned +14.09 net on 90 trades (discovery -5.14). Described only.
- What it is worth: about 18 trades x 19 dollars = about 350 dollars a year on one micro, against a worst stretch of -759. At a size that respects a 2,000-dollar trailing loss it is a small add-on, not something that passes an exam by itself.
- **CRUDE: NOT CONFIRMED (p 0.675). 145 trades on 133 days; gross -0.39, NET -3.39 a trade; negative in 4 of 7 years; -4.24 without 2020-03..05 (2 trades); every yardstick beside the test agrees. Parked: one look, one null.**
- Audit: Claude's own separate builder (not stage H's code) reproduces all 200 gold and 289 crude monthly first touches, every side, fresh flag and dollar figure, and both p-values. Result file `scratch/gold_crude/stage_e/result.json`, trade rows `trades_GC.parquet` / `trades_CL.parquet` beside it.
- By the tree (section 8): gold goes to a forward paper log and a scoping of the MGC order path; orders on Sim1 only on the user's word. The paper log needs gold bars from 2026-12-08 on and November 2026's high / low / close for December's levels: OPEN_DECISION `gold_month_level_paper_log_20261208` (the user's go, because gold after 2025-05-16 is held back). A paper log at 18 trades a year is plumbing and a watch, not a second test (20 trades would take over a year and could not tell +19 from zero).
- Autopsy, crude: the discovery row was the weaker of the two from the start (day-blocked about 2.5 against gold's 3.5; power 56 % at the full effect) and the best row of about 700; it kept none of its 14.9. Nothing was changed after the look.

## 10. The forward paper watch log (register row 395; the user 2026-12-08 about 12:50 ET: "Do the gold paper log")
- **What:** the rule of section 2, unchanged, on gold only (crude was not confirmed), no orders. Script `scripts/gold_crude/gold_month_forward.py` (`selftest`, `build`, `log`, `show`). It calls stage H's own `process_market`, `period_hlc` and `calc_seven` (hr-022); only the dates, the bar store and the per-contract reader are swapped.
- **Data:** Sierra's own gold contract files from GCZ26 on, converted by `ingest_scid.py` and rolled by `roll.py` (both imported) into a SEPARATE store, `scratch/gold_crude/forward`, so the study's files are never rewritten. The roll latch starts 2026-09-01 with GCZ26 the true front (started in June, when both files are thin back months, it flipped on noise; found and fixed before the first run). The front month's file is being written all day: the log reads what is there and uses only sessions whose bars reach 13:30 ET.
- **Counted** = the first pit-hours touch of a FRESH level on or after **2026-12-09**. Sessions of 2026-12-01..2026-12-08 are read only to know which of December's levels are already used: their touches keep a date and a level, no price and no dollars. November 2026's bars give December's levels (high, low, last close before 13:30 on days with 300+ bars). This is the read of gold after 2025-05-16 that the user's go covers; nothing else of those months is opened.
- **Not a test.** About 18 trades a year: 20 trades take over a year and could not tell +19 a trade from zero. Not blind. It is plumbing (does the level build and the roll hold up month after month) and a watch (the user can see the month's levels and what the rule did). First-touch rows on a level already traded that month are logged and marked, never counted.
- **Run:** by hand after gold's pit close (13:30 ET), with the other paper logs: `scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_month_forward.py log`.
- **First run 2026-12-08 (through 2026-12-07; look 1071):** December on GCG27 (front since the roll of 2026-11-26): November high 4191.5, low 3453.8, close 3665.4 -> MR2 4507.9, PMH 4191.5, MR1 4086.7, MP 3770.2, PML 3453.8, MS1 3349.0, MS2 3032.5. MP was used on 2026-12-03 (before the start). The six others are open and fresh; the nearest is about 240 points from the price, so December may log nothing. Claude re-derived the three November prices, the seven levels and the MP touch with separate code: equal.
- **Next-step tree:** each month-end, counts and a clean build; at 20 counted trades or 2027-12-31 a description beside history (+19.31 on 110). A month with no levels (fewer than 12 full days in the prior month for the front contract, or a feed gap) is reported, not patched. Orders (an MGC path, a simulated account) only on the user's word. Failure autopsy in register row 395.
