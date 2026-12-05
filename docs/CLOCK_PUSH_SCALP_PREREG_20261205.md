# The clock push as a seconds-long scalp: does it pay with real bid / ask fills? (PREREG, row 314)

**Written 2026-12-05 12:34 ET, before any of its outcomes was read.** Family / claim `clock_push_scalp_20261205`. Runner
`scripts/edge_plan/clock_push.py`.

**User, 2026-12-05 ~12:25:** "is there any way that we can methodically figure out a way to get a daily scalp for some extra cash and a
statistically rigorous way? Doesn't have to be a home run, but a base hit".

## 1. Why this test

A base hit on a prop account is bounded by the loss limit, so it needs a trade whose RISK is small enough that size can do the work. Every
ride tested so far holds for 30 to 120 minutes and risks 0.10 to 0.25 of a day's range. One thing already measured is different: on
strong-open days the price moves the opening's way in the FIRST SECOND after 10:00:00 (look 863, 2016-2025: +0.62% of ADR20, 66% with /
28% against, n 927; look 891, May 2025 - Dec 2026: 110 with / 49 against, +0.67%). The same table shows smaller pushes at 09:45:00,
10:15:00 and 10:30:00. That was measured from the last trade before each second, with no bid / ask cost. Nobody has priced it as a trade:
in a few seconds before, out a few seconds after, paying the spread both ways.

What has been seen already (so it is not new evidence here): the 10:00:00 gross path on all read years and on the held-back period; the
first second of every minute 09:45-10:30 on event days, signed by the OPENING's direction.

## 2. The trade

Enter at market 10 seconds before the clock boundary, exit at market 5 seconds after it. Fills from every trade with its aggressor side
(tick store): a buy fills at the first buyer-initiated trade at or after the order time (the ask), a sell at the first seller-initiated
trade (the bid); no such trade within 5 seconds = no trade. g = the trade's points between its two fills (the spread is paid twice);
commission 1.0 point a round trip on top (house MNQ figure; Lucid's page says 0.5). Scale-free result = g / ADR20. Dollars today for one
MNQ = 2 x (mean(g / ADR20) x ADR - 1.0), which scales the historical spread up with the range (conservative), at ADR 637.9 (median of
June-Dec 2026, the opening rule's frozen reference) and 910 (the current ADR20).

## 3. Cells

- **T1 (a costing of a known effect, not a new significance claim):** 10:00:00 on the registered STRONG_OPEN event days, the rule's own
  side (read at 09:59 on bars 09:30-09:58), all read years 2016-09-09..2025-05-16.
- **T2 (described):** 10:00:00 on all other days, the side of the reading's median.
- **T3 (counted):** the eleven half-hour boundaries 10:30:00 ... 15:30:00 pooled; side = the move of the 30 minutes that just ended (last
  trade before the boundary minus 1,800 s to the last trade before the entry); event = that move, in ADR20, larger than 60% of the same
  boundary's previous 60 days (so two days in five, like the opening rule).
- **T4 (counted):** 09:30:00, same recipe on the 30 minutes before the cash open.
- **T5 (counted):** overnight, the hourly boundaries 01:00:00 ... 08:00:00 pooled, same recipe (hr-002). 19:00-23:00 is not covered
  (the trade files are by calendar day); recorded as a gap, not a finding.
- **Described only:** every quarter-hour boundary 09:45 ... 15:45 plus 15:50 and 16:00, one line each; the same cells signed by the
  session-so-far move instead of the last 30 minutes; exits at 1 / 2 / 15 / 60 seconds and an entry 60 seconds before; the split by the
  burst of trades in the boundary second (known only afterwards, so not a filter); the worst trades.

## 4. Counting

- T3, T4, T5: screened on 2016-09-09..2021-12-31 (later years are not read for them at this stage). One-sided (mean g / ADR20 > 0, the
  continuation side named above), day-block and month-block bootstrap (the larger p), Holm over the three at 0.10. A survivor also needs
  dollars today > 0 at ADR 637.9 and both halves of the screen positive. Survivors are counted once on 2022-01-01..2025-05-16 (one-sided
  0.05, Holm over the survivors, dollars today > 0).
- T1: WORTH A FORWARD TEST only if all of: mean g / ADR20 > 0 with one-sided p < 0.01; positive in each of 2016-19, 2020-22, 2023-25;
  dollars today >= 3 per MNQ at ADR 637.9; and mean over standard deviation of the net trade (at ADR 637.9) >= 0.10. Otherwise NOT WORTH
  IT AS A SCALP, and the opening rule stays as it is.
- Power: T1 n about 930, the gross push has SE 0.066% of ADR20 against 0.62%; T3 about 5,800 screen trades. Both are powered to see
  anything large enough to cover costs; a null here is a strong one.

## 5. What follows

- T1 passes -> its size table (mean, spread of results, worst trades, at 637.9 and 910) decides how many MNQ a plan's loss limit
  carries, and the next step is ONE read of the held-back period (164 events, the user's go) and a Sim1 form. Sim fills cannot prove
  the exit slippage at size; that needs MNQ's own trades or a real fill sample, and is said so with any dollar figure.
- T3 / T4 / T5 survive both stages -> more clock scalps of the same kind (breadth), each to its own forward count.
- Nothing passes -> the push is real but smaller than the cost of crossing the spread twice; it stays what it is today (the reason the
  opening rule must be on before 10:00:00), and the base-hit arithmetic is reported as it stands.

## 6. Limits known before the read

NQ trades stand in for MNQ (same tick, thinner book in a burst). Trades before 2021 are partly stamped to the whole second; boundaries
are whole seconds, so a fill can be up to a second late in those years. Days with a 10:00 report cannot be told apart beforehand without
a release calendar; the worst trades are reported with the size table instead of being filtered. Nothing here reads the held-back
period, the sealed year or 2010-2016.

## 7. Screen result (look 908, 2026-12-05 12:38) and Amendment A1, written before 2022-2025 is read for any cell but T1 / T2

**T1 (10:00:00 on the opening rule's event days, 2016-09..2025-05, n 922): WORTH A FORWARD TEST by the registered rule.** Between the two
fills +0.681% of ADR20 (90% +0.500 to +0.862, one-sided p 0.0001); 547 won / 351 lost / 24 flat; 2016-19 +0.41%, 2020-22 +0.87%,
2023-25 +0.80%; as traded after 1.0 pt: -0.65 / +1.51 / +1.67 points. Per MNQ after 1.0 pt: +6.69 USD at ADR 637.9 (SD 43, mean / SD
0.156), +10.40 at 910. The spread cost about 0.09% of ADR20 (last-trade path +0.775%). Out after 1 or 2 seconds is as good with less
spread of results (mean / SD 0.18); out after 60 seconds keeps the mean and doubles the risk. T2 (all other days): +0.056%, -1.28 USD:
nothing. Independent recount: 180 of 180 fills agree, the first second equals look 863's grid on 923 days, the opposite side on the same
days -0.846%. The five worst trades are all 10:00 report days (worst -216 USD per MNQ at ADR 637.9).

**T3 (half-hour boundaries 10:30-15:30, n 5,452): survives the screen** (+0.215%, Holm p 0.0003, both halves) but is small: +0.75 USD
per MNQ at ADR 637.9. T4 (09:30:00) +0.249%, Holm p 0.14; T5 (overnight) +0.035%, Holm p 0.14: neither survives.

**The described table (screen years only) shows the push is not one clock.** Largest: 09:45:00 +0.907% (337 / 158), 10:15:00 +0.488%,
10:30:00 +0.449%, 15:50:00 +0.541%; and at 16:00:00 the first seconds go AGAINST the session-so-far move (+1.008% for the fade, 314 /
179). These were picked from 36 boundaries x 2 signs on the same years, so they are leads and will shrink.

**Amendment A1 (decided before the read).** Named cells by a fixed rule: every described boundary whose screen dollars at ADR 637.9 were
at least 3 USD on the registered continuation side (09:45, 10:15, 10:30, 15:50; 10:00 is left out because T1 has read every year at
that boundary), plus the one boundary that paid at least 3 USD the other way (16:00:00, against the move from 09:30:00 to the entry,
event = that move larger than 60% of the previous 60 days). Same trade: in 10 s before, out 5 s after.
- One read of 2022-01-01..2025-05-16. One-sided in the screen's direction. Holm 0.05 over SIX tests: T3 and the five named cells.
- CONFIRMED = Holm p < 0.05 and dollars at ADR 637.9 >= 3 USD (T3: > 0, as registered).
- Power on about 330 later trades a cell, at the screen's effect / at half of it (z): 09:45 6.1 / 3.1; 10:15 4.4 / 2.2; 10:30 4.0 / 2.0;
  15:50 2.2 / 1.1 (weak: a miss there says little); 16:00 5.7 / 2.8. Holm's hardest step needs z above about 2.4.
- My odds before the read: 09:45 and 16:00 confirm about 2 in 3 each; 10:15 / 10:30 about 1 in 2; 15:50 about 1 in 4.
- Unchanged: nothing reads the held-back period, the sealed year or 2010-2016.

## 8. Confirm result (look 909, 2026-12-05 12:41) and Amendment A2 (controls, written before they are run)

**All six tests are CONFIRMED on 2022-01-01..2025-05-16** (one-sided, Holm over six; n, between the fills in % of ADR20, won / lost,
USD per MNQ after 1.0 pt at ADR 637.9, mean / SD of one trade): T3 3,762, +0.273%, 2,158 / 1,509, +1.48, 0.06 (small). 09:45:00 332,
+0.704%, 201 / 122, +6.99, 0.20. 10:15:00 332, +0.408%, 203 / 122, +3.21, 0.13. 10:30:00 345, +0.626%, 220 / 116, +5.99, 0.25.
15:50:00 329, +0.584%, 195 / 133, +5.45, 0.12. 16:00:00 fade 335, +1.117%, 217 / 112, +12.25, 0.36. Holm p 0.0006 (15:50: 0.0016).

**Amendment A2.** A result this clean is checked before it is believed. Post hoc controls on the years already read (their own look):
1. Placebo: the same trade, same signals, with each named boundary shifted by +433 s and by -167 s. A real clock effect gives about
   nothing there; momentum or a fill-model flaw would repeat. Read as: a placebo above a third of its boundary's effect = the cell is
   not a clock effect and is withdrawn.
2. Worst fill: enter at the worst same-side trade in the second after the order, exit at the worst in the second after the exit. Reported
   as the pessimistic dollars; a cell under 3 USD there is called fill-sensitive.
3. Aggressor flag: opposite-side trades within 20 ms should show the ask-side trade above the bid-side one.
4. The six named cells as one daily book (from the saved rows): trades a day, dollars a day, by year, how the cells move together, plan
   odds with whole days drawn together.

## 9. Controls (look 910, 2026-12-05 12:44) and Amendment A3 (the fill bracket, written before it is run)

- **Placebo, non-round times: nothing.** Shifted +433 s / -167 s the six cells give -0.13% to +0.10% of ADR20 (boundary: +0.46% to
  +1.05%). No placebo reaches a third of its boundary's effect: these are clock effects, not momentum and not the fill model.
- **Aggressor flag is informative:** in 106.5 million opposite-side pairs within 20 ms the ask-side trade printed above the bid-side one
  60.3%, equal 37.0%, below 2.7%.
- **Worst fill inside the first second: the profit is gone** in all six (between -0.12% and +0.12% of ADR20; -3.5 to -0.5 USD). The
  highest ask-side and lowest bid-side trade inside one second are about 1.4-2.1 points apart, which is the size of the effect itself
  (about 2 points on NQ in 2023-25). Every cell is FILL-SENSITIVE by the registered wording.
- **The book on the runner's fills** (six cells, saved rows): 2.45 trades a session, a trade on 89% of sessions, cells uncorrelated
  (-0.10 to +0.09); per MNQ +16.43 USD a session at ADR 637.9 (SD 61). As traded after 1.0 pt, points a session: 2016-19 negative
  (ranges too small), 2020 +0.9, 2021 +3.9, 2022 +4.6, 2023 +0.8, 2024 +4.1, 2025 +2.3. A daily mean / SD of 0.27 is far better than
  anything a slow trader should expect, which is itself a warning that the runner's fill is too kind.

**Amendment A3.** The runner fills at the first same-side trade AFTER the order. That favours the trader: when no buyer arrives it is
because price is falling, and the next ask-side trade prints lower than the ask the order would have paid. The ask at the arrival lies
between the last ask-side trade before it and the first after it. So each cell is re-priced four ways (NEXT = the runner's, PREV = the
last same-side trade before the arrival, WORSE = the worse of the two for the trader, MID = their average), with the order arriving 0
and 250 ms late. Read as: the claim that survives is the WORSE one. A cell is TRADEABLE ON PAPER only if WORSE at 250 ms still pays at
least 3 USD per MNQ at ADR 637.9; between that and NEXT it is "real effect, execution decides", to be settled by measured fills only.

## 10. Fill bracket (look 911, 2026-12-05 12:46), the book, and where this stands

**Per MNQ after 1.0 pt at ADR 637.9, order arriving 250 ms late** (NEXT = the runner's fill / MID / WORSE = the claim that survives):

| Cell | Trades (2016-09..2025-05) | NEXT | MID | WORSE | Reading (registered in A3) |
|---|---|---|---|---|---|
| 09:45:00, with the last 30 minutes | 849 | +8.09 | +7.11 | +4.59 | TRADEABLE ON PAPER |
| 10:00:00, opening rule days (T1) | 922 | +6.21 | +4.98 | +2.10 | real effect, execution decides |
| 10:15:00, with the last 30 minutes | 840 | +4.33 | +3.17 | +0.69 | real effect, execution decides |
| 10:30:00, with the last 30 minutes | 848 | +4.45 | +3.50 | +1.09 | real effect, execution decides |
| 15:50:00, with the last 30 minutes | 826 | +4.59 | +3.76 | +1.07 | real effect, execution decides |
| 16:00:00, AGAINST the session-so-far move | 842 | +10.91 | +9.91 | +7.80 | TRADEABLE ON PAPER |
| all six | 5,127 | +6.44 | +5.41 | +2.89 | |

One more tick each way for MNQ's thinner book takes another 1.00 USD off every figure. At ADR 910 the six-cell figures are +10.04 /
+8.58 / +4.97.

**The book, order 250 ms late (per MNQ, ADR 637.9; whole days drawn together for the plan odds; the floor trails the best end-of-day
balance and any dip to it is a bust; no lock modelled):**
- TWO cells (09:45 + 16:00), WORSE fills: 0.81 trades a session, +6.19 USD a trade (SD 37), +5.00 a session, worst session -176. 50K
  plan: 5 MNQ = +25 a session, passes 0.90; 150K plan: 10 MNQ = +50 a session, passes 0.91; 20 MNQ = +100 a session, passes 0.66.
- ALL SIX, MID fills: 2.43 trades a session, +5.41 a trade, +13.17 a session, worst session -259. 150K plan: 5 MNQ = +66 a session,
  passes 0.99; 10 MNQ = +132, passes 0.84. ALL SIX, WORSE fills: +7.07 a session; 150K plan 5 MNQ = +35, passes 0.84.
- As traded at each year's own range (six cells, MID, NQ points a session after 1.0 pt): 2017-19 about -1.1 to -1.9 (ranges too
  small to cover costs), 2020 +0.5, 2021 +3.4, 2022 +4.0, 2023 +0.3, 2024 +3.3, 2025 (to May 16) +0.5. The dollars come from the range.

**The most recent stretch read (WORSE fills, % of ADR20 between fills):** six cells 2024-07..2025-05 +0.43% (n 517) against +0.46%
on 2022-01..2024-06: steady. But single cells swing: Jan-May 2025 the two paper-tradeable cells together made -0.28% on 62 trades
(09:45: 9 of 28 won) against +0.83% on 2020-2024, while 10:00 and 15:50 carried the book. T1 itself lost in 2023 (-0.50%, 103 trades)
and made +1.10% in 2024. A year of one cell proves nothing either way; the book is the unit.

**Standing.** The clock push is a real, replicated effect of the last ten years: it is at the round time and nowhere else (placebos
zero), it confirmed on unseen years with almost no shrinkage, and it is not one clock but six. What is NOT settled is the money: the
effect is about 2 NQ points in recent years, the size of one second of price movement, so the result runs from clearly positive to
nothing depending on the fill. History with trades only cannot narrow that further. Not tested: MNQ's own book (no MNQ trade files on
this machine), order sizes above one lot, the held-back period for any cell but the first second at 10:00:00 (look 891), 2010-2016.

**Next (each needs the user's go).** (1) ONE read of the held-back period, May 2025 - Dec 2026, same code, six cells: about 980 trades
(two cells about 325), at today's ranges. Power: six cells z about 4.7 at the history's WORSE effect, two cells 4.1 (2.0 at half).
My odds: the six-cell book positive and clear about 7 in 10; the two-cell conservative figure still at least 3 USD about 1 in 2.
(2) A Sim1 form that sends the timed market orders and logs the real fill against the trade tape, to measure the one thing history
cannot (hr-031 three phases, a restart). (3) Nothing goes on a paid plan before (1) and a measured fill sample.

## 11. Amendment A4: the held-back read (user 2026-12-05 ~12:55: "Do it"), written before it is opened

**Window:** 2025-05-17..2026-12-04 = the sealed year (2025-05-17..2026-06-14, spent for this family through `spendSealedLook`) plus the
months after it, read together as one result. Runner `scripts/edge_plan/clock_push_held.py`: `check` on already-read rows first, as a
separate command (cv-111), then `run`. Sessions and the opening rule's sides come from the table look 888 saved (no outcome of it is
used). The six cells, their sides and their event rules are exactly sections 3 and 7; the rolling 60-day reference continues from the
read years. Fills are section 9's.

**Three readings in a fixed order (one-sided 0.05 each; a later one counts only if the earlier passed; day-block and month-block
bootstrap, the larger p). Dollars here are AS TRADED: 2 x (points between the fills - 1.0) per MNQ at the period's own prices, with no
rescaling, because the period's range is today's.**
1. **EFFECT:** six cells pooled, the registered trade (first same-side trade after the order, no delay): mean points / ADR20 above 0.
2. **PAYS AT AN AVERAGE FILL:** six cells pooled, the average of the same-side trade before and after an order 250 ms late: mean dollars
   per MNQ a trade above 0.
3. **PAYS AT THE HARSH FILL:** the two cells 09:45:00 and 16:00:00, the worse of before / after, 250 ms late: mean dollars above 0 AND
   at least 3 USD.

**Verdict words.** All three: HOLDS. 1 and 2: HOLDS AT AN AVERAGE FILL (execution decides, measure the fill). 1 only: THE EFFECT IS
ALIVE BUT DOES NOT PAY at today's costs. 1 fails: NOT SUPPORTED on 2025-2026, and the family is parked (co-025) with the opening rule
unchanged. In every case the result is also set beside its history (2020-01..2025-05, % of ADR20): a held-back mean whose 90% interval
lies wholly below the history's mean is called WEAKER THAN ITS HISTORY whatever its sign.

**Described, not counted:** each cell under the three fills; the sealed year and the months after it side by side (the months after =
the most recent stretch); the same trades shifted +433 s / -167 s (placebo); the six-cell book a session as traded (mean, spread,
worst session) and plan odds drawn from the held-back days themselves.

**Power (from section 10's spreads):** reading 1 about 980 trades, z about 4.7 at the history's effect; reading 3 about 325 trades, z
about 4.1 (2.0 at half). **My odds before the read:** reading 1 passes about 8 in 10; readings 1 and 2 about 7 in 10; all three about
1 in 2. Nothing else is read: no ES, no 2010-2016, no other cells.

## 12. The held-back read (looks 913 sealed + 914 months after, 2026-12-05 13:00; check look 912 passed first; user go "Do it")

382 sessions, 2025-05-17..2026-12-04, mean ADR20 456 points. Dollars as traded per MNQ after 1.0 pt.

| Reading | Trades | Result | 90% interval | One-sided p | History 2020-01..2025-05 | |
|---|---|---|---|---|---|---|
| 1. EFFECT (registered trade, six cells) | 959 | +0.540% of ADR20, 568 won / 379 lost | +0.395 to +0.683 | 0.0001 | +0.776% | PASSES, weaker than its history |
| 2. PAYS AT AN AVERAGE FILL (six cells) | 959 | +1.49 USD a trade | +0.16 to +2.80 | 0.031 | (+0.448% vs +0.677%) | PASSES, weaker than its history |
| 3. PAYS AT THE HARSH FILL (09:45 + 16:00) | 324 | +0.08 USD a trade | -2.17 to +2.33 | 0.47 | (+0.308% vs +0.766%) | does not pass |

**VERDICT (registered words): HOLDS AT AN AVERAGE FILL; execution decides.** My odds before the read were 8 in 10 / 7 in 10 / 1 in 2;
the third did not come in.

- Every cell is positive on the registered trade (09:45 +0.651%, 10:00 +0.772%, 10:15 +0.275%, 10:30 +0.484%, 15:50 +0.658%, 16:00
  +0.400%); placebos at shifted times -0.35% to +0.33% on about 160 trades each (noise around zero).
- Book, six cells, average fill, as traded per MNQ: 2.51 trades a session, +1.49 USD a trade, +3.75 a session (SD 39), worst session
  -194. Harsh fill: +0.16 a session. Two cells, harsh fill: +0.06 a session.
- **It is fading.** Registered trade by quarter, % of ADR20: 2025 Q2 +0.58, Q3 +0.90, Q4 +0.39, 2026 Q1 +0.69, Q2 +0.60, Q3 +0.31, Q4
  +0.16. The most recent stretch, 2026-06-15..2026-12-04 (276 trades, mean ADR20 618): +0.257% (SE 0.153), average fill +0.34 USD a
  trade, harsh fill -1.45. The 10:00:00 cell was -0.51% on its 51 trades there, the same softness the opening rule showed in 2026.

**Standing.** The clock push is a real effect that survived a third, never-read period, so it is not a product of the search. As a
stand-alone trade at a slow trader's fills it is not a base hit today: about 1.50 USD per MNQ a trade over the 19 months and about
break-even over the last six, with nothing left at the harsh fill. No Sim1 order path is built for it and nothing goes on a paid plan.
**Autopsy of the money (not of the effect):** the push is about 2 points; crossing the spread twice plus commission is about 1.5 to
2.5 points at these ranges, so the round trip eats it.

**What it is still good for (not tested yet, named as the next test):** a trade that is being taken ANYWAY pays its spread regardless.
For such a trade the push is free: an entry WITH the last 30 minutes' move belongs just before the round time, an entry AGAINST it
(every level fade) just after, and an exit against the day's move should not sit across 16:00:00. Next test: how many Sim1 / paper
entries of the last months fell inside the 15 seconds around these six times, and what the shift would have been worth, counted on the
rows we already have (co-025: parked as a stand-alone trade, kept as a timing rule to test). Retire rule: under 5% of entries near a
boundary, or under 1 point a trade gained = not worth wiring.
