# Row 388: honing break and run's shorts with the rotation's cumulative delta

Registered 2026-12-08 (time in the register row), before any result was read for this question. Family / claim `rotation_delta_short_breaks_20261208`, ONE counted test. Script `scripts/edge_plan/rotation_delta_breaks.py`.

## 1. The idea (the user's, 2026-12-08)

After seeing that break and run's shorts are thin (+13 dollars a trade on 2017-2025, +2 on 2010-2016): "Can we hone in shorts with a rotational cumulative delta".
Mechanism: a down-break pushed by aggressive selling through the whole rotation down (sold at the bid far more than bought at the ask) is a real initiative move and should run; a down-break that arrives with balanced or buying-led flow is a drift into the edge and should fail more often. The reverse (heavy selling that gets absorbed at the edge) is also possible, so the test is two-sided.

## 2. Definitions (fixed now)

- Trades: the saved break and run book, BRK:IB_BO + BRK:ON_BO, NQ 2016-10-07..2025-05-16 (no 2010-2016 bar; the months after 2025-05-16 are spent for this trade and are not read).
- The rotation into a break: from the bar AFTER the highest high (for a short; lowest low for a long) of the 240 minutes ending at the break bar, through the break bar itself (same trade date and contract; every bar is closed at the entry). At least 5 bars.
- Rotation delta share = (volume bought at the ask minus volume sold at the bid) / (their sum) over the rotation, from minute bars' ask / bid volume. FLOW WITH THE TRADE = minus that share for a short, plus for a long.
- Thirds of flow-with-the-trade among the short breaks (cutoffs from these trades themselves: a description of history, a live rule would need rolling cutoffs).

## 3. Test

- **Counted (1):** SHORT breaks, dollars a trade (one MNQ at today's range after 3 dollars), top third (selling most in control) minus bottom third; two-sided, 21-day block bootstrap over days, 2,000 draws, alpha 0.10; SHOWN needs both halves (split 2021-01-01) the same sign.
- **Described:** the three thirds' dollars and win rates; the same for the last 60 minutes and for the trade date so far in place of the rotation; the same for LONG breaks; each cell; the rotation's length.

## 4. Limits and odds, said first

- About 1,850 short breaks, 615 a third. Power is weak: found 80% of the time only if the thirds differ by roughly 60 to 70 dollars a trade (the whole short side averages +13).
- Found on the years the trade was chosen on: SHOWN is a lead; the check would be ONE look at the 2011-2016 short breaks (the user's go; about 1,400 trades, the same weak power).
- Odds, my estimate: about 1 in 8 that it is SHOWN here; about 1 in 12 that it ends as a usable short filter.

## 5. Next step tree

- SHOWN: offer the 2011-2016 look for exactly this cut. NOT SHOWN: parked; the short side stays as it is until break and run's read (2027-01-18); no other window, anchor or cut on these years.

## 6. Result (run once 2026-12-08, look 1054; NQ 2016-10..2025-05, 4,063 trades, 1,846 short)

**Counted: NOT SHOWN.** Short breaks, top third (selling most in control through the rotation) minus bottom third: +28.60 dollars a trade (90% -21.57..+78.94, p 0.37; halves +33.34 / +27.56). Thirds: top +42.75, middle -12.74, bottom +14.15 (not in order); win rates 26.3 / 23.5 / 25.3%. The top and bottom thirds are close in flow (top starts at +3.4% of volume, bottom ends at +1.7%).

Described (not counted; eight cuts, one below 0.05 expected by chance about one time in three):
- Short, last 60 minutes: +31.04 (p 0.25): +25.91 / +22.36 / -5.12. Short, trade date so far: +40.78 (p 0.20): +37.59 / +8.71 / -3.19.
- Short by cell: cash first-hour range (IB_BO) +0.05 (p 0.93): +22.21 / -1.65 / +22.16. Overnight range (ON_BO) +88.81 (90% +15.79..+159.39, p 0.04; halves +123.77 / +95.00): +59.86 / +14.74 / -28.96, 301 trades a third.
- Long, rotation: +43.28 (p 0.08; halves +93.18 / -5.47). Long, trade date so far: +64.06 (p 0.015; halves +109.85 / +21.25): +60.85 / +43.64 / -3.21. Long, last 60 minutes: +28.44 (p 0.24).
- Rotation length: median 119 bars (short), 127 (long). Whole side: short +14.37, long +33.76.

Reading (mine): every one of the six side-by-window gaps is positive (flow with the trade goes with better breaks), none clears the bar on shorts, and the counted cut's middle third is the worst. One described lead: down-breaks of the OVERNIGHT range with balanced or buying flow into them lose (-29 a trade), with selling flow earn +60; both halves agree. Found among eight cuts on the years the trade was picked on: a lead, not a filter. Parked as registered; the one honest check would be ONE look at the 2011-2016 overnight-range short breaks (the user's go; about 700 trades, odds about 1 in 4). Sim1 unchanged.
