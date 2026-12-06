# The break-trade picker: what is it, and does it hold on markets it never saw?

Register row 329. Family / claim `stacked_picker_checks_20261205`. Script `scripts/edge_plan/stacked_picker_checks.py`.
Written 2026-12-05 22:22 ET, before any number below exists. User, 2026-12-05 about 22:20, on row 327's picker result:
"Keep going until you find something ... Might need more inputs ... this might be something to build."
Sections 1 to 6 are frozen at the commit that adds this file.

## 1. Where we stand

Row 327 (look 947): the stacked score, used to pick which of row 325's break trades to take, split them into TAKEN +39.80
a trade and SKIPPED +6.29 on NQ 2017-09 to 2025-05 (gap +33.50, one-sided p 0.0234). A lead, not a tested edge: the 28
signals were chosen knowing those years. The one clean confirmation is a look at 2010-2016, which needs the user's go.
Nothing here opens 2010-2016 or any bar after 2025-05-16.

## 2. Check B, the test: other markets

**Question.** Do picker models trained only on NQ's past split ES and RTY break trades the same way?

- **Trades.** Row 325's counted trade (`older_years_checks.book`, unchanged) on ES and on RTY, 2016-09-09 to 2025-05-16
  (RTY from its first session in the store). Known approximation: the functions keep NQ's 0.25 grid on RTY (tick 0.10).
- **Signals.** `stacked_score.t2_table`, unchanged, on each market's own bars. The "other market" signal uses NQ for ES
  (as in row 327) and ES for RTY.
- **Models.** Row 327's own walk-forward: the same nine blocks of NQ sessions, each model fitted only on NQ trades before
  its block (`stacked_picker.fit`, the recipe of `walk_t2`). Parity first: the models must reproduce row 327's saved NQ
  forecasts exactly. Each ES / RTY trade is scored by the model whose block holds its date (a block runs from its first
  NQ session to the day before the next block's first, so the model saw only NQ sessions before the trade's own date),
  and is TAKEN when its forecast is at or above that model's NQ training median. No ES or RTY outcome is ever used to fit anything.
- **Test, per market.** Gap = mean of TAKEN minus mean of SKIPPED, in dollars a trade on one MNQ at ADR20 910.4 (the
  move over that market's own ADR20, so the two markets read on NQ's scale; the cost is the same on both sides and
  drops out of the gap). One-sided p from the day-block / month-block bootstrap (`stacked_score.diff_one`).
  Holm at 0.05 across the two markets.
- **Labels.** REPLICATES (passes Holm) / LEANS THE SAME WAY (gap above zero, does not pass) / NOT SHOWN (gap at or below
  zero).
- **What it can and cannot show.** ES and RTY trade on the same days as NQ and move with it, so this is not a new
  period. It asks whether the picker reads something about the day that carries across index futures, or something
  particular to NQ's own bars. RTY is the more independent of the two. Described beside the test: how often a market's
  TAKEN trade sits beside a TAKEN NQ trade of the same day and range, and how its outcomes move with NQ's.
- **Described, not tested:** the gap in each half and in 2023-25; TAKEN cut at the market's own median; the frozen
  full-sample NQ weights (these saw NQ outcomes of the same days, so their figure is flattered and is shown only as that).

## 3. Check A, described: which plain rule is the picker closest to

On the 3,611 NQ walk-forward trades of row 327. Six rules, each a signal already in the picker read at zero, all turned
to the trade's side: with the night's move; price beyond yesterday's cash range; price in the upper half of yesterday's
range; price beyond yesterday's cash close; the night's buying / selling with the break; with the night AND beyond
yesterday's close. For each: share of trades taken, agreement with the picker, the gap with its range, both halves,
2023-25, and what the picker still adds inside each side of the rule. **No verdict.** The rules were named after seeing
what the picker takes (look 948) on these same trades, so the best rule's figure is not evidence. Purpose: a rule that
can be said in one line and seen on a chart, to log beside the picker tag and to carry as a second, pre-named test into
any later confirmation.

## 4. Check C, described: the evaluation race

50K plan (+3,000 before a 2,000 trailing loss), one MNQ each, on row 327's forecast years and on 2023-25, same
calendar: the strong open alone, TAKEN breaks alone, the whole break book alone, strong open + TAKEN breaks, strong open
+ the whole book. Saved series only (`opening_half_hour_prop.sequences`, row 327's picker file). No verdict.

## 5. Power and odds, before the run

Stage `power` (spreads only) fills section 5a before `run`. Expected from row 327: standard error of a gap about 17
dollars, so a true gap of 33 is found about half the time at the Holm bar. My odds before the run: RTY replicates about
1 in 4; at least "leans the same way" on both about 2 in 3.

## 5a. Power, from the spreads only (look 952; no gap was printed)

| Market | Trades scored | Window | TAKEN share | Spread a trade | Standard error of the gap | A gap of 33.5 is found | A gap of 17 is found |
|---|---|---|---|---|---|---|---|
| ES | 3,581 | 2017-09-25 to 2025-05-16 | 0.49 | 457 | 17.0 | 63% at 0.05, 50% at 0.025 | 26% / 17% |
| RTY | 3,451 | 2017-09-25 to 2025-05-16 | 0.50 | 457 | 17.5 | 61% at 0.05, 48% at 0.025 | 25% / 16% |

So even if the picker is exactly as good on these markets as it looked on NQ, each test passes about half the time. A
miss is weak evidence against; a pass is strong evidence for.

## 6. What each outcome leads to

- **RTY REPLICATES (with or without ES):** the picker reads something about the day, not about NQ's bars. Next: the
  2010-2016 look (the user's go) with better odds, and a second picker version with inputs from other markets.
- **LEANS only:** it stays an NQ lead. The 2010-2016 look is still the one clean test; say so plainly.
- **NOT SHOWN on both:** the NQ result is more likely a fit to NQ's own years. The picker tag stays logged on the paper
  log; no further inputs are added to it until 2010-2016 or the forward log says otherwise.
- **Check A finds a plain rule with at least 85% agreement and at least four fifths of the picker's gap:** log that rule
  beside the tag on the paper log (logged only) and name it as the second test for the 2010-2016 look.

## 7. Amendment before stage `rule` (written 2026-12-05 22:30, after look 953, before any figure below exists)

**What look 953 showed (results in section 8).** Check B: ES leans the same way, RTY shows next to nothing; neither
passes. Check A: one plain rule did more than the whole picker on the NQ walk-forward trades. **The rule: take the break
only when price, at the close of the break bar, is in the half of yesterday's cash range on the break's side** (above
yesterday's midpoint for a break up, below it for a break down; beyond the range counts). Rule-true +39.49 a trade,
rule-false -25.45, gap +64.93, and the picker adds little once the rule is applied. That figure is NOT evidence: the
rule was one of six, named after seeing what the picker takes on the same trades.

**Check D, the test: the plain rule on ES and RTY.** The rule has no fitted part, so on another market nothing was
chosen on that market's outcomes. All of each market's break trades, 2016-09-09 to 2025-05-16 (row 325's functions,
`stacked_score`'s `p_pd` signal above zero). Per market: gap = rule-true minus rule-false above zero, one-sided block
bootstrap, Holm 0.05 across the two. Labels REPLICATES / LEANS THE SAME WAY / NOT SHOWN. Same limit as Check B: the
same calendar days as NQ (outcomes move with NQ's about +0.5 on ES, +0.26 on RTY), so RTY is the more independent test.
Power from section 5a's spreads with a 74 / 26 split: standard error of the gap about 20, so a gap of 65 is found over
nine times in ten and a gap of 30 about one time in three at the Holm bar.

**Audit of the NQ figure (post hoc, described):** all 4,063 NQ trades (the rule needs no walk-forward); longs and
shorts; the two ranges; each year; four bands of where price sits against yesterday's range (beyond the far side, far
half, near half, beyond the near side); the gap in multiples of the trade's own risk; how each side of the rule exits;
and a recount of the rule on 300 trades from the raw bars by plain pandas (yesterday's cash high and low, the break
bar's close).

**Check C gets two more rows:** rule-true breaks alone, and the strong open + rule-true breaks.

**What each outcome leads to.** RTY REPLICATES: the rule is about the day's position against yesterday, across index
futures; ask the user for the 2010-2016 look with the rule as the first named test and the picker second. ES only, or
LEANS: an NQ / ES lead with one clean test left (2010-2016). NOT SHOWN on both and the audit finds it carried by one
side or a few years: say so, and it stays a logged tag. In every case the rule is logged beside the picker tag on the
break trade's paper log; nothing changes on Sim1 without the user's word.

