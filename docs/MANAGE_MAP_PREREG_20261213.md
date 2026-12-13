# Management map, then frozen management rules tested on unread years: pre-registration (register row 481)

Frozen 2026-12-13 08:50 ET. User (after row 480): "Can you find a way to manage the trades with what we know now and the new statistics? Derive some new ones if you want, globex or rth or both".
Family / claim `manage_map_20261213`. Script `scripts/statbook/manage_map.py`. Research only: nothing live changes on any result.

## 1. Why this design
Row 480 tested three rules chosen in advance and all lost to HOLD; earlier generic trails and locks also lost. Instead of guessing a rule again, this row first MEASURES where each trade makes its money and what happens after it is in, by day context, on the DISCOVERY half only, then freezes at most 4 rules from that map and tests them ONCE on the half never read for management.

## 2. Data and halves
- RTH: break and run, strong open, OOB_ORB (plain 2R), grind-up, exactly as row 480 (same walkers, parity 100 %). Discovery 2016-10-07..2020-12-31; confirmation 2021-01-01..2025-05-16.
- Overnight: the order-flow trade on all nights (00:00 entry in the sign of the 18:00-21:00 ask-minus-bid volume, 400-point stop, out at 14:30; `ovn_sim.sim`, saved per-night minutes `scratch/ovn_orderflow_20261104/days.json`, parity vs `rows_allnights.csv`). Discovery 2023-03-10..2024-06-30; confirmation 2024-07-01..2025-05-16 and 2026-06-15..2026-11-03. The sealed year 2025-05-17..2026-06-14 is never read.
- Day context = the stat book (`days.load`, 10:30 outlook from earlier days only), as row 480.
Honest limit: the confirmation years of the four RTH books were read by earlier rows for OTHER exits (rows 460 / 461 / 480 pooled all years); the overnight trade's confirmation nights were read for its profit lock (row 207). No management rule chosen here has been looked at on them.

## 3. Stage `describe` (one EXPLORE look, no tests, discovery half only)
- Exit at +15 / 30 / 60 / 90 / 120 / 180 / 240 minutes vs HOLD per setup, and by state at that bar (open profit in R, cross state, 10:30 day type, 'trade-direction extreme likely in', range used tercile, before / after noon).
- After a target is hit: price from the target to 15:54 in the trade's direction, and the median further reach, by state.
- Overnight trade: exit at 03:00 / 06:00 / 08:00 / 09:30 / 10:00 / 10:30 / 11:00 / 12:00 / 13:00 vs HOLD to 14:30; at 10:30 by open profit tercile, whether the first RTH hour pushed past the night's extreme in the trade direction, the outlook's 'extreme likely in', day type.

## 4. Stage `confirm` (frozen in an addendum to this file BEFORE it runs)
At most 4 rules, each written as an exact causal rule with its population, picked from the map by its size AND its mechanism (not the single best cell). One counted test per rule on the confirmation half only: paired rule minus HOLD on the same entries, day-block one-sided p (`older_years_checks.one`), Holm over the number of rules, both confirmation sub-halves positive. SHOWN -> forward shadow tag (log only) under its own prereg; LEAN -> park with the tag; NOT SHOWN -> recorded, HOLD stays.

## Addendum A: the rules frozen from the describe map (look 1337), written before `confirm` runs
What the discovery map showed (descriptive, not verdicts): on the RTH books, exiting early lost at every time on break and run (-$52 to -$72 a trade, 15-180 minutes) and on strong open / OOB_ORB (around -$10 to -$40): HOLD is right for them, no RTH exit rule is carried forward. After-target continuation was positive on all three (BR +$38, OOB +$95, SO +$103 a trade to 15:54, none significant, BR's version already PASSED as the row 348 extender), so no new RTH rule. The overnight flow trade (HOLD -$18 a night on 310 discovery nights) did better exiting at 10:00-13:00 (+$49 to +$76), and at 10:30 the stat book separated the nights: 'trade-direction extreme likely already in' +$183 (n 132, 90% +60..+310) vs 'not likely in' -$18 (n 169).
Two rules, one counted test each, Holm over 2, on the confirmation nights only (2024-07-01..2025-05-16 and 2026-06-15..2026-11-03; sealed year excluded):
- **R1 OVERNIGHT TRADE, 10:30 EXTREME-IN EXIT.** For a night whose trade is still open at 10:30 (not stopped), if the 10:30 outlook's 'high already in' share (long) / 'low already in' share (short) is ABOVE its all-days share, exit at the 10:30 bar's open (the trade's own simulator, `sim(..., exit_m=630)`); otherwise hold to 14:30. Statistic: mean (R1 exit minus HOLD) over the nights where R1 exits, scaled to today's ADR (`older_years_checks.one`, one-sided). Beside it: the same 10:30 exit on the 'not likely in' nights (expected at or below 0; contrast `diff_test`).
- **R2 OVERNIGHT TRADE, 12:00 CLOCK EXIT.** Every night still open at 12:00 exits at the 12:00 bar's open instead of 14:30. Same statistic over those nights.
Verdicts: SHOWN = Holm p < 0.05, both confirmation blocks (2024-07..2025-05 and 2026-06..11) above 0, and for R1 the contrast above 0; LEAN = raw p < 0.05 and both blocks above 0; else NOT SHOWN.
Power (from the discovery spread): R1 affects about 4 nights in 10, so about 130 confirmation nights; its discovery standard error was about $75 a night, so it finds an effect of about $190 four times in five; the discovery size (+$183) is near that, so roughly a coin flip to a 3-in-4 chance of passing if the effect is real at that size. R2 covers all open nights (about 320) but its discovery effect (+$61) is under its MDE (about $160): weak power, reported for the record.

## Result (2026-12-13 08:52, look 1338)
R1 -$82.9 a night at today's range (raw -$42.4, n 116, p 0.87, blocks +13.5 / -280.9), R2 +$10.9 (n 271, p 0.40): both NOT SHOWN. The discovery cell did not replicate. `scratch/statbook/manage_map/confirm.json`.
