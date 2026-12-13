# Gold's monthly-level rule on five other markets: one look (frozen 2026-12-13 before any bar of the five is read)

**The user, 2026-12-13 morning:** "Lets make some winners". This is the next step offered since 12-11 (memory `project_edge_hunt_state_20261211_eve`): the one rule that held up on held-out years (gold, row 392 stage E), unchanged, on other markets, to build several small real edges. Register row 482; family and claim `gold_rule_other_markets_20261213`; script `scripts/gold_crude/stage_m.py`. Research only: no order, no server change, no Sim1 change.

## 1. Why this could work (the mechanism)
On gold, the first time in a month that pit-hours trading reaches one of the month's seven levels, and the month had not traded there before, price tended to keep going the same way into the pit close (stage E, 2019-01..2025-05-16: 110 trades, +$19.31 a trade net on one micro, Holm 0.047; crude did not confirm, -$3.39). Stage H showed it is not about the pivot math: arbitrary prices did the same. It is a **new month-to-date extreme in the main session**. Stops above / below the month's range and traders who wait for a monthly break act together, then the session runs into the close. The levels are only tripwires that pick about 17-23 such days a year. If the mechanism is general it should show in other liquid futures with a main session; if it is a gold story (2024-25 trend) it will not.

## 2. The rule (frozen; stage H's own functions, only market constants new)
1. **Levels**, per calendar month, from the front contract's own bars of the prior calendar month (300+ bars a day, at least 12 such days): P = (H+L+C)/3, R1 = 2P-L, S1 = 2P-H, R2 = P+(H-L), S2 = P-(H-L), the prior month's high and low; C = the last close before the settlement minute. Rounded to the full contract's tick.
2. **Event:** each level's FIRST touch of the month in pit hours (a minute whose range holds the level, the prior minute's close not on it), kept only if the level had NOT traded at any hour earlier in that month. A month is handled per front contract (stage H's convention; a roll month splits).
3. **Trade:** WITH the move (from below = long, from above = short), entry at the touch minute's close, exit at the last pit minute's close, same day.
4. **Per market (frozen here):**

| Market | Pit hours ET (= settlement minute at the end) | Dollars a point | Cost a round trip | First counted month | Bars read from (vault date) |
|---|---|---|---|---|---|
| NQ (MNQ) | 09:30-16:00 | 2 | 3.00 | 2016-11 | 2016-09-09 |
| ES (MES) | 09:30-16:00 | 5 | 4.50 | 2016-11 | 2016-09-09 |
| RTY (M2K) | 09:30-16:00 | 5 | 3.00 | 2017-08 | 2017-06-08 |
| ZN (1/10 of ZN; no micro exists) | 08:20-15:00 | 100 | 5.125 | 2016-10 | 2016-08-26 |
| 6E (M6E) | 08:20-15:00 | 12,500 | 4.50 | 2016-11 | 2016-09-16 |

Cost = 2 micro ticks + the micro's $2 round trip (contract_specs.json; the house MNQ convention, hr-005). That is dearer than gold's Lucid fee: conservative. Equity "pit" = the cash session; ZN = the old CBOT pit hours; 6E = the old CME FX pit hours; each ends at that market's daily settlement (equities 16:00, Treasuries and FX 14:00 CT = 15:00 ET).

5. **Two recorded differences from the gold computation, both made to follow the rule as written:**
   - **Tick snap.** Gold's, RTY's and 6E's stored bar prices sit a hair off the tick grid (float32 storage: only about 20 % of gold highs are exactly on a tick). A minute whose high is exactly a level can then fail to "hold" it, and the likeliest misses are tag-and-turn minutes, where a with-the-move trade loses. Stage M snaps every bar price to the tick grid. NQ, ES and ZN prices are already exact (no change). The `check` stage measures what the snap does to gold's own result on its already-read years (a described **precision audit of row 392**), before this look.
   - **Session flags:** the per-year median of bars (stage A's half-empty-session flag) is taken over the loaded window only. It changes only warm-up months; `check` proves gold's and crude's trades are reproduced row for row.

## 3. The counted tests (one look, five tests)
- T1..T5 = NQ, ES, RTY, ZN, 6E: the mean of the day-summed NET dollars over event days, fresh levels only, one-sided "above zero", `validate.stationary_boot_p`; 90 % range `block_ci` (stage E's `test`, unchanged).
- **Window:** each market's first counted month (table) to **2025-05-16**. The sealed window 2025-05-17..2026-06-14 is not read. No bar before a market's vault date is read.
- **Holm at 0.10 over the five.** CONFIRMED per market = Holm-adjusted p <= 0.10; FRAGILE beside a CONFIRMED = the net mean without its 3 best days <= 0.

## 4. Described beside (never a second test)
Stage E's whole description per market (halves, each year, longs / shorts, best / worst, without the 3 best, deepest drop, the level-already-traded complement, HAC / sign / Wilcoxon / month sums). A **pooled** read in 20-day-range units (all five; the three equity indexes). **After the sealed window:** 2026-08-01..the latest bar (2026-12-02..12-11 by market), all seven markets including gold and crude, described only (about 5-8 trades a market: no verdict possible). This is the "does it work NOW" line.

## 5. Power, said before the look
From gold's confirmed day sums (stage E, effect about 0.19 sd per event day) at about 18 event days a year (8.5 years: ~150 days a market; RTY ~140). `stage_m.py check` prints the exact table; filled in below before the run.

From `stage_m.py check` (look 1339, 2026-12-13 09:00; gold's confirmed day sums: effect 0.183 sd per event day; 18 event days a year assumed; normal approximation):

| Market | Event days expected | Effect = gold's: pass at 0.02 (Holm's first) / at 0.10 | Effect = half of gold's |
|---|---|---|---|
| NQ | ~154 | 58% / 84% | 18% / 44% |
| ES | ~154 | 58% / 84% | 18% / 44% |
| RTY | ~140 | 54% / 81% | 17% / 42% |
| ZN | ~155 | 59% / 84% | 18% / 44% |
| 6E | ~154 | 58% / 84% | 18% / 44% |

**Check results (look 1339, 2026-12-13 09:00):** the stage M composer reproduced stage H's discovery rows (gold 242 / 130 fresh, crude 332 / 182) and stage E's confirm trades row for row (gold 200, crude 289). **Precision audit of row 392 (described):** with bars snapped to the tick grid, gold's confirm window gives 109 fresh trades, net +19.89 a trade (day mean +21.25, p 0.034) against the raw 110 / +19.31: one trade differs (a -14.60 loser the raw quirk kept). Discovery: identical trades. **Gold's confirmed result does not rest on the float quirk.** Crude: confirm -3.78 snapped vs -3.39 raw (still nothing).


My odds before the look: the equity indexes are the most-traded, most-arbitraged markets in the world, and NQ direction ideas have been null all month; a gold-sized effect there would be a surprise. **At least one market confirms: about 1 in 4. NQ or ES specifically: about 1 in 8.** If none confirms, gold stays a one-market rule (still on its forward watch, row 395).

## 6. What follows (next-step tree, co-022)
- **A market CONFIRMS (not fragile):** a forward paper watch log for it, built like gold's (row 395: no order, counts only), and the user decides on any order path. MNQ / MES / M2K are Lucid-approved, so a confirmed equity market is directly usable in the prop bucket.
- **CONFIRMED, FRAGILE:** the forward watch only, no order talk until 20 forward trades.
- **NOT CONFIRMED everywhere:** parked (co-025: one null, not retired). Gold's own rule stays as it is. A retirement needs a second pre-registered null with MDE <= 0.015 ADR20.
- **The precision audit shows gold's result depends on the float quirk:** reported to the user at once, and row 395's forward log gets the snapped rule beside the raw one.

## 7. Result
**NOT CONFIRMED on all five (look 1340, 2026-12-13 09:03; claim `gold_rule_other_markets_20261213`).** Fresh monthly level, with the move to the pit close, one micro, net:

| Market | Trades (a year) | Gross a trade | NET a trade | Day-sum mean (90 %) | One-sided p | Verdict |
|---|---|---|---|---|---|---|
| NQ (MNQ) | 175 (20.6) | -11.07 | -14.07 | -14.92 (-37.31..+7.94) | 0.849 | NOT CONFIRMED |
| ES (MES) | 181 (21.2) | -8.86 | -13.36 | -14.14 (-31.39..+2.27) | 0.912 | NOT CONFIRMED |
| RTY (M2K) | 154 (20.3) | -0.68 | -3.68 | -4.08 (-14.79..+7.02) | 0.731 | NOT CONFIRMED |
| ZN (1/10) | 148 (17.3) | -1.02 | -6.15 | -7.00 (-11.29..-2.77) | 0.996 | NOT CONFIRMED |
| 6E (M6E) | 125 (14.8) | +4.80 | +0.30 | +0.33 (-3.91..+4.69) | 0.467 | NOT CONFIRMED |

- Both halves negative for NQ, ES, RTY and ZN; 6E about zero in both. ZN's net is mostly its cost (gross -1.02). The level-already-traded complement is no better.
- Pooled (described, 20-day-range units): all five +0.004 a trade (p 0.42), the three equity indexes -0.008 (p 0.62). MDE of the pooled read about 0.063 ADR20 an event day: far above co-025's 0.015, so this is a park, not a retirement.
- After the sealed window (2026-08..latest, described, 1-8 trades a market): noise either way (NQ +141 on 8, ES -112 on 5, gold -1 on 3).
- Audit: Claude re-derived 9 sampled trades (NQ, ZN, 6E, 2017-2024) from the raw contract files with separate code: level, side, points and freshness equal on all 9. The composer itself reproduced gold's and crude's saved trades row for row (check, look 1339).
- **Autopsy:** the 'new month-to-date extreme in the main session runs to the close' story does not hold in stock indexes, bonds or the euro. In NQ / ES the move after the touch goes slightly AGAINST the break (gross -9 to -11 a trade), not significant either way. Gold's effect is gold's own (confirmed on its held-out years, and robust to the tick snap), not a general rule.
- **Next:** gold stays a one-market rule on its forward watch (row 395). Nothing goes forward from this row. PARKED (co-025, one null): revived only with a new market whose session and mechanism resemble gold's (e.g. silver, when data exists) or on the user's word.

