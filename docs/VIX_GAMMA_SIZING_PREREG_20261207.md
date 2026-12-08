# Row 384: do the VIX big-day gauge or dealer gamma, known before the session, say when our trades pay more?

Registered 2026-12-07 20:53 ET, before the saved books were read for this question. Family / claim `vix_gamma_sizing_20261207`, six counted tests. Script `scripts/edge_plan/vix_gamma_sizing.py`.

## 1. The idea (the user's, 2026-12-07)

"I have plenty of trade. Some make money and some don't. Why can't we use the Vicks against those trades to put on more size or better trades going forward the rest of the day and use that vix gamma thing."
Mechanism: the VIX big-day gauge (row 163, CONFIRMED) says how far a session will move, not which way. A trade that already supplies the direction (a break, a with-the-move rule) should earn more when the day is bigger. Dealer gamma theory adds a switch: with LOW dealer gamma dealers hedge with the move (moves run: with-the-move rules better, fades worse); with HIGH gamma they hedge against it (pinning: fades better).

## 2. Data

Row 381's library unchanged: the 56 saved per-trade books on NQ 2016-10-07..2025-05-16, split into row 383's three fixed families (with the move 17 rules; overnight fades and levels 13; cash fades and levels 26). No bar is loaded, no rule is re-run, 2010-2016 and the held-back year are not read.
Gauges, each read at the last close BEFORE the trade's session (known before its first trade, the overnight included):
- **VIX ratio** = VIX9D / VIX (from `iv_daily_history`, 2011 on). VIX1D starts only 2022-05-13, so VIX1D / VIX is described on 2022-05..2025-05 only.
- **Gamma** = SqueezeMetrics GEX (`data/external/squeezemetrics_DIX.csv`, S&P 500 dealer gamma estimate, 2011-05 on).
Each gauge is turned into its percentile among the 60 trading days before (causal). Top third = percentile >= 2/3, bottom third <= 1/3.

## 3. Rules (fixed now)

- A trade's result = its gross move per ADR20 divided by its rule's own standard deviation (row 381).
- Gap per rule = mean result on top-third days minus bottom-third days (at least 30 trades each), pooled with weight n_top x n_bottom / (n_top + n_bottom) (row 381's function).
- **Counted (6):** family (3) x gauge (2), TWO-SIDED, block bootstrap over days (21-day blocks, 2,000 draws, every rule resampled together), Holm over six at 0.10.
- Expected signs if the idea is right: with the move: VIX ratio gap > 0, gamma gap < 0. Fades: the reverse.
- **Verdict:** SHOWN = Holm p <= 0.10 and both halves (split 2021-01-01) the same sign. LEAN = raw p <= 0.10, both halves the same sign. NOT SHOWN otherwise.
- **Described:** dollars a trade (one MNQ at today's range after 3 dollars) on top / middle / bottom days per family; a sizing rule (2 contracts on the family's favoured third, 1 otherwise) against flat 1, per year in dollars; VIX1D / VIX on 2022-05..2025-05; the share of rules above and below zero.
- Second method: a trade-by-trade recount must equal all six gaps.

## 4. Limits and odds, said first

- Power from trade counts only (`power` stage, run before the look; standard error with unit-variance trades x 1.5 for day clustering, x 3.0 for 80% at Holm-six): found 80% of the time at about 0.073 of a rule's own spread for with the move (17 rules, ~7,600 trades per third: about 25 dollars a trade between top and bottom days), 0.062 overnight (13 rules, ~10,500: about 22 dollars), 0.038 cash (26 rules, ~28,000: about 13 dollars). A 25-30% bigger day lifts a with-the-move trade's average only a little unless the move also runs further.
- The two gauges move together (high VIX ratio tends to go with low gamma), so they are not two independent chances.
- 2016-2025 is the period these rules were found on. A SHOWN here is a lead, not a trade: it would need one confirming look on the held-back year (2025-05-17 on, the user's go; it also answers "does it work NOW").
- Odds, my estimate: about 1 in 4 that anything is SHOWN here; about half that for it then holding on the held-back year.

## 5. Next step tree

- SHOWN or LEAN: offer the held-back-year look with its power; nothing changes on Sim1 before it.
- NOT SHOWN: park. The gauges stay as risk information (stop width, skipping a day near the prop loss limit), not as a size switch.

## 6. Result (run once 2026-12-07, look 1050; second method equal on all six)

**NOT SHOWN on all six.** 56 rules; the gauge's top third against its bottom third, in a rule's own spread (dollars a trade on one MNQ at today's range):

| Family / gauge | Gap | Dollars | 90% range ($) | p | Halves |
|---|---|---|---|---|---|
| With the move / VIX ratio | +0.012 | +4.1 | -7.5..+16.0 | 0.57 | +0.008 / +0.017 |
| With the move / gamma | -0.022 | -7.7 | -19.3..+3.8 | 0.25 | -0.045 / -0.002 |
| Overnight / VIX ratio | +0.001 | +0.3 | -12.2..+12.3 | 1.00 | -0.017 / +0.016 |
| Overnight / gamma | +0.017 | +5.8 | -7.8..+19.5 | 0.48 | +0.048 / -0.015 |
| Cash / VIX ratio | +0.010 | +3.5 | -2.9..+10.3 | 0.37 | -0.009 / +0.027 |
| Cash / gamma | +0.012 | +4.2 | -2.6..+10.8 | 0.33 | +0.039 / -0.011 |

Holm p 1.00 for all. The two with-the-move gaps lean the way the idea says (bigger-day gauge up, low gamma better) but sit well inside noise; the other four have halves of opposite sign.
Described: with the move, dollars a trade top / middle / bottom third: VIX ratio +17.67 / +16.32 / +8.66; gamma +5.21 / +28.53 / +12.40 (not in order: the middle is best). Doubling the favoured third in hindsight adds money only because the family is positive on every third; it is not better than doubling a random third. VIX1D / VIX on 2022-05..2025-05: with the move +0.006 (p 0.996), overnight -0.021, cash -0.010. Rules above / below zero: VIX ratio 29 / 27, gamma 33 / 23.
Powered: the realized standard errors are 4 to 8 dollars a trade; an effect of 13 to 25 dollars would have been found 80% of the time.

Verdict for this period (2016-10..2025-05): the prior-close VIX gauge and dealer gamma do not say when our trades pay more. Parked; the gauges stay risk information only. No held-back look offered (nothing to confirm).
