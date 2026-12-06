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

## 8. Results (written 2026-12-05 22:36; looks 952 to 955)

Every figure is dollars a trade on one MNQ at ADR20 910.4, on 2016-09 to 2025-05. No bar of 2010-2016 and no bar after
2025-05-16 was opened. Result files: `scratch/edge_plan/stacked_picker_checks/{power,result,rule,race}.json`.

### 8.1 Check B (look 953): the picker on markets it never saw

| Market | TAKEN | SKIPPED | Gap [90% range] | One-sided p | Halves | 2023-25 | Label |
|---|---|---|---|---|---|---|---|
| ES | +29.24 (n 1,761) | -0.95 (n 1,820) | +30.19 [+2.96, +57.18] | 0.0342 | +30.5 / +29.6 | +10.6 | LEANS THE SAME WAY (Holm bar 0.025) |
| RTY | +4.67 (n 1,709) | -1.78 (n 1,742) | +6.45 [-21.02, +33.93] | 0.3457 | -10.2 / +18.5 | +7.8 | LEANS THE SAME WAY (next to nothing) |

Described: ES's trades are largely NQ's days (outcomes move with NQ's +0.51, same tag 75%; where NQ's trade of the
day was SKIPPED the ES gap is -21.3). RTY: outcomes with NQ +0.26, same tag 60%; cut at RTY's own median the gap is
-0.2. The break trade itself barely exists on RTY (+1.41 a trade over the scored trades; ES +13.90).
**Reading: the 31-weight picker does not carry to RTY and only leans on ES.**

### 8.2 Check A (look 953): plain rules on the 3,611 NQ walk-forward trades (described, no verdict)

| Rule (turned to the trade's side) | Takes | Agrees with the picker | Rule-true | Rule-false | Gap [90% range] | Halves | 2023-25 | Picker still adds (inside / outside) |
|---|---|---|---|---|---|---|---|---|
| With the night's move | 61% | 71% | +36.08 | +2.33 | +33.74 [+5.38, +62.14] | +39.2 / +29.7 | +45.3 | +18.7 / +33.5 |
| Beyond yesterday's cash range | 43% | 79% | +40.83 | +9.25 | +31.59 [+3.40, +59.52] | +11.6 / +46.2 | +49.8 | +22.6 / +23.5 |
| **Near half of yesterday's range** | 74% | 69% | +39.49 | -25.45 | +64.93 [+36.44, +92.82] | +81.6 / +52.4 | +48.4 | +14.2 / -15.1 |
| Beyond yesterday's close | 83% | 65% | +25.48 | +9.04 | +16.44 [-16.06, +47.38] | +36.4 / +0.7 | +16.8 | +37.7 / -115.7 |
| Night's buying / selling with the break | 57% | 68% | +36.96 | +3.73 | +33.23 [+5.11, +60.77] | +18.6 / +44.0 | +70.2 | +34.1 / +11.2 |
| With the night AND beyond yesterday's close | 59% | 72% | +37.13 | +2.31 | +34.82 [+6.74, +62.80] | +39.3 / +31.5 | +47.6 | +18.5 / +29.7 |

No rule met section 6's bar (85% agreement), so none stands in for the picker. One rule did more than the picker by
itself and left the picker little to add; section 7 registered it as its own test before any ES / RTY figure for it.

### 8.3 Check D (look 954): the plain rule

**The rule: take the break only when the break bar closes in the half of yesterday's cash range on the break's side.**

| Market | Trades | Rule-true | Rule-false | Gap [90% range] | One-sided p | Halves | 2023-25 | Years rule-true ahead | Label |
|---|---|---|---|---|---|---|---|---|---|
| NQ (audit, not a test) | 4,063 | +41.59 (n 3,010) | -22.29 (n 1,053) | +63.88 [+36.88, +89.50] | 0.0001 | +75.9 / +52.4 | +48.4 | 9 of 10 | found here |
| ES | 4,026 | +22.16 (n 3,001) | -13.25 (n 1,025) | +35.41 [+6.58, +63.48] | 0.0230 | +61.1 / +10.7 | -35.3 | 7 of 10 | **REPLICATES** |
| RTY | 3,503 | +9.99 (n 2,686) | -19.97 (n 817) | +29.96 [+0.02, +58.16] | 0.0499 | +47.1 / +17.0 | +12.8 | 7 of 9 | **REPLICATES** (at the bar: Holm 0.05) |

Where the gap comes from (rule-true / rule-false, n of rule-false):

| | NQ | ES | RTY |
|---|---|---|---|
| Long breaks | +51.0 / -36.6 (441) | +41.7 / -28.8 (443) | +18.1 / -56.0 (376) |
| Short breaks | +28.1 / -12.0 (612) | -5.2 / -1.4 (582) | +0.8 / +10.7 (441) |
| Overnight range | +36.9 / -3.0 (464) | +26.9 / -40.1 (381) | +7.5 / -17.4 (362) |
| First-hour range | +46.7 / -37.5 (589) | +16.9 / +2.6 (644) | +12.9 / -22.0 (455) |
| Beyond the far side of yesterday | +17.4 (219) | +22.6 (209) | +8.5 (132) |
| Far half | -32.0 (831) | -20.9 (803) | -26.2 (684) |
| Near half | +31.7 (1,279) | +6.7 (1,262) | +31.0 (1,185) |
| Beyond the near side | +48.4 (1,734) | +32.3 (1,752) | -6.2 (1,502) |
| Per unit of the trade's own risk | +0.186 / -0.119 | +0.085 / -0.054 | +0.068 / -0.094 |
| Exits at target / stop / time, rule-true | 16% / 68% / 16% | 16% / 70% / 14% | 15% / 70% / 15% |
| Exits at target / stop / time, rule-false | 13% / 77% / 9% | 16% / 78% / 7% | 14% / 76% / 10% |

By year, NQ (rule-true / rule-false): 2016 +47/-18, 2017 +52/-19, 2018 +67/-54, 2019 +51/-27, 2020 +31/-2, 2021
+29/-34, 2022 +49/-5, 2023 +10/-70, 2024 +68/-1, 2025 to May -20/+72 (46 rule-false trades). ES: behind in 2020
(+19/+32), 2024 (-2/+98), 2025 (-89/+54). RTY: behind in 2021 (+5/+27), 2025 (-24/+11). Recount of the rule from the
raw bars by plain pandas: 300 of 300 trades the same.

**Reading.**
1. The rule passed the test that was frozen before its ES and RTY figures existed, on both markets, narrowly on each
   (RTY sits on the bar; a different bootstrap seed could put it either side).
2. ES and RTY trade on NQ's calendar days. This is breadth across index futures, not a new period.
3. What repeats on all three: a break made while price is still in the FAR half of yesterday's range loses (-32, -21,
   -26 a trade), and on the long side most of all (rule-false longs -37, -29, -56: buying an upside break while price
   is still below yesterday's midpoint). Shorts show the effect on NQ only, so on ES and RTY the pass is carried by longs.
4. The latest stretch is the weak spot. In 2025 to May the rule was behind on all three markets (46 to 61 rule-false
   trades each; which weeks carried it was not broken out); ES 2023-25
   is -35 and ES's second half is +11 against +61 in its first. On NQ 2023-25 it is +48.
5. The picker's information is mostly this one rule plus some of the night's direction.

### 8.4 Check C (look 955): the evaluation race (described; 50K plan, one MNQ each, 1,905 sessions 2017-09-25 to 2025-05-16)

| Arm | Dollars a session | Spread a session | Passes | Passes, strict | Typical sessions to pass | 2023-25: dollars / passes |
|---|---|---|---|---|---|---|
| Strong open alone | +21.67 | 266 | 55.2% | 40.7% | 61 | +24.04 / 54.1% |
| TAKEN breaks alone | +37.08 | 552 | 46.0% | 36.8% | 23 | +28.82 / 48.8% |
| Break book alone | +43.15 | 708 | 38.3% | 30.0% | 13 | +31.79 / 37.6% |
| Rule-true breaks alone | +55.57 | 630 | 44.9% | 38.1% | 16 | +41.35 / 42.2% |
| Strong open + TAKEN breaks | +58.76 | 664 | 45.8% | 25.0% | 16 | +52.86 / 49.5% |
| Strong open + break book | +64.82 | 822 | 39.2% | 23.1% | 9 | +55.83 / 41.3% |
| Strong open + rule-true breaks | +77.24 | 744 | 46.3% | 26.0% | 12 | +65.39 / 45.1% |

Day-to-day link of the strong open with TAKEN breaks +0.22, with the whole book +0.28. **Reading: the rule lifts the
dollars a session (the break book's +43 to +56 by dropping a quarter of the trades) but no break arm beats the strong
open alone on pass odds; the break trade is the bigger, rougher earner, not the evaluation passer.** These figures are on
the years the rule was found in.

### 8.5 Where it stands and what happens next

- **Label: a LEAD with breadth, not a tested edge.** The NQ figure is post hoc (best of six); the ES and RTY passes are
  clean of selection but share NQ's days. The one clean period left is 2010-2016.
- **Done now (section 7's commitment):** the rule's reading is stored beside the picker tag on every trade of the break
  trade's paper log (`break_run_forward.rule_near_half`, counts `rule_true` / `rule_false`; logged only).
- **Needs the user's go, not taken:** one look at the 2010-2016 break trades (2,987 on NQ) with the rule as the first
  named test and the frozen picker second (Holm 0.05). It is a second look at those trades (row 325 spent the first).
  Power, from this section's spreads scaled to that count: standard error of the gap about 19 to 20; a true gap of 64
  is found about 9 times in 10, a true gap of 32 (what ES and RTY showed) about 2 times in 5.
- **Needs the user's word, not taken:** using the rule on Sim1 (rule-false breaks logged as SHADOW twins, not ordered).
- **Not opened:** bars after 2025-05-16, which would show whether 2025's reversal lasted.
- **Fails / retire rule:** if the 2010-2016 look shows no gap, the rule stays a logged tag and no input is added to the
  picker; if the paper log's far-half trades are not worse than its near-half trades by the one read (60 trades cannot
  judge it: described only), nothing changes either way.
