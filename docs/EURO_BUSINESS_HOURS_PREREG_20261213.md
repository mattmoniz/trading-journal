# The euro's business-hours pattern on the euro future (6E): short while Europe works, long while only the US works. Prereg FROZEN (2026-12-13, after the 16:34 ET power stage)

Family / claim `euro_business_hours_20261213`, register row 493. Script `scripts/edge_plan/euro_business_hours.py` (self-test 8/8), built on row 360's kit
(`screen_lib.py`, `euro_london_fix.py` cost and window; hr-022).

## 1. Why
The user 2026-12-13: "Is there anything on blogs or social media platforms ... the forums that we can glean more information?" Claude sent four searches into
practitioner sources (quant blogs, forums, flow commentary, commodity and currency desks). This was the one idea that came back from three of the four, independently:
- QuantRocket (Brian Stanley, undated, hourly EUR.USD 2005 to "present"): sell EUR/USD 03:00-11:00 New York (09:00-17:00 in Europe), buy 11:00-16:00 New York;
  6.2% a year, Sharpe 0.70, after spot costs of about 0.45 basis points a trade; "has not substantially diminished" by year.
- Brent Donnelly (Spectra Markets; FXStreet 2025-04-25): ran a time-of-day rule of this kind on a desk "off and on" 2009-2017, "a couple of million dollars per
  year" at small size, "not particularly scalable"; says the effect was stronger than usual in 2025. His 2025-09-17 note says the Asia-hours part reversed.
- The mechanism is Breedon & Ranaldo / Ranaldo (2009): firms are net buyers of FOREIGN currency during their own business hours, so a currency falls in its home
  hours and rises outside them. A named, standing flow.
- Not tested here before: row 360 tested New York's break of London's morning range and the fade after the 4pm London fix (both NOT SHOWN), not the clock pattern.

## 2. The rule (the source's, nothing tuned)
- **S**: SHORT one 6E from 03:00 to 11:00 New York. Entry = the open of the first bar that starts 03:00-03:04, exit = the open of the first bar that starts 11:00-11:04.
- **L**: LONG one 6E from 11:00 to 16:00 New York. Entry = that 11:00 open, exit = the open of the first bar that starts 16:00-16:04.
- Every usable session (900+ bars, one contract, ADR20 known). No stop, no target: the raw move first.
- Move = side x (exit - entry) as a share of ADR20 (mean range of the prior 20 usable sessions). Cost = row 360's: one tick a side + the Lucid fee on the one
  approved contract = 2.768 ticks a round trip = 1.85% of the median ADR20 (17.30 dollars). Lucid lists only the full-size contract; there is no micro on it.

## 3. Power, before any signed outcome (`scratch/edge_plan/euro_business_hours/power.json`)
2016-09-16..2025-05-16: 2,200 sessions, 2,185 usable. Leg S 2,185 trades, sd of its move 0.51 of ADR20, finds from 0.031 (80% of the time). Leg L 2,142 trades,
sd 0.30, finds from 0.018. Median ADR20 149 ticks.
The published size is about 1.7 basis points a leg before costs = about 3.8 ticks = **0.025 of ADR20 before costs, about +0.007 after costs** (about 4 dollars a trade).
- So the BEFORE-costs read can see the published size (leg S about 65%, leg L about 90%).
- The counted AFTER-costs test cannot: if the truth equals the published size, each leg reaches p <= 0.10 only about 1 time in 6.
- Odds said before the look (Claude): the before-costs pattern shows on at least one leg, about 45%; either leg reaches LEAN after costs, about 12%; PASS, about 6%.
  The likely useful outcome is "the flow is there before costs but a market-order round trip on the full-size contract eats it", which is information for an
  execution design, not a trade.

## 4. Counted tests and verdict (row 360's frozen order, `screen_lib.verdict`)
Two tests (S, L): the move after costs, one-sided p = the larger of the day-block and month-block bootstrap, Holm over 2 at 0.10.
- PASSES THE RAW SCREEN: mean after costs > 0, Holm p <= 0.10, excess over the clock baseline > 0 with its own p <= 0.10, both halves (before / from 2021) positive.
- LEAN: mean after costs > 0, raw p <= 0.10, excess > 0, both halves positive. Otherwise NOT SHOWN.
- Clock baseline = the same side and holding time started at every OTHER hour of the same session (14 other starts for S, 17 for L): it removes the euro's own
  drift and asks whether these hours are special.

## 5. Reported, counted 0
Before costs (mean, p); the cost ladder at 1.77 / 2.77 / 3.77 ticks; dollars a trade; both legs as one day; the hour-by-hour map (22 cells, share of ADR20 and t);
halves; years.

## 6. Next-step tree
- PASS or LEAN after costs: the 2010-2016 euro years (never opened; the user's go) confirm; then a forward paper log; Sim1 only on the user's go.
- Before costs clearly positive (p <= 0.05 and above its baseline), after costs not: PARKED as "flow real, cost too high on the full-size contract". Next step named:
  an entry with resting orders at the clock (the 1.77-tick ladder row is the best case) or the micro contract in the personal account; each its own prereg.
- Before costs not above zero on either leg: NOT SHOWN, PARKED; with row 360, the euro's clock ideas are spent on these years.

## 7. Claude's own critique
1. The sources are a vendor backtest on spot and a trader's recollection; neither shows a trade list. The academic sample behind them is 1997-2007.
2. Spot costs (0.45 basis points) are a quarter of the future's (1.85% of ADR20 is about 1.2 basis points): the published net figure does not carry over.
3. The source rule is in New York clock time; Europe changes its clocks on different weekends (about 3 weeks a year the "09:00-17:00 Europe" label is an hour off).
   Kept as stated.
4. Legs overlap known clocks (08:30 releases, the 10:00 and 11:00 fixes); the clock baseline and the hour map show whether the move sits in the stated hours or in
   one release minute.
5. Two counted tests, Holm 0.10; the family joins the nq_es_10y_2016_2025 domain group.

## 8. Change log
- 16:34 ET: power stage run (no signed outcome), frozen.

## 9. Result (post-freeze; nothing above was changed)
Look 1373, 2026-12-13 16:34 ET (`scratch/edge_plan/euro_business_hours/result.json`). Re-derived by Claude from the panel's hourly bars and daily ranges (a
different data path): leg S before costs +0.0105 (script +0.0092), leg L +0.0035 (script +0.0042); the standout hours below match to the third decimal.

**NOT SHOWN on both legs. PARKED.**
- **S, short 03:00 -> 11:00:** 2,185 trades. Before costs +0.0092 of ADR20 (p 0.20; +10 dollars a trade), after costs -0.0099 (p 0.81; -7 dollars); excess over
  the clock baseline +0.0017 (p 0.39); halves -0.0098 / -0.0100; 6 of 10 years positive before costs.
- **L, long 11:00 -> 16:00:** 2,142 trades. Before costs +0.0042 (p 0.26; +3 dollars), after costs -0.0148 (p 0.997; -14 dollars); excess over the baseline
  +0.0087 (p 0.09); halves -0.0139 / -0.0157.
- Both legs as one day, after costs: -0.0237 (p 0.97).
- Reading: the direction is the published one before costs on both legs, at about a third (S) and a sixth (L) of the published size, not told from zero; one
  round trip on the full-size contract costs two to four times what the pattern pays. Even the cheapest ladder row (1.77 ticks) is negative on both legs.
- Against the odds said before: "visible before costs on at least one leg" (45%) did not happen at p <= 0.05; "LEAN after costs" (12%) did not happen.

**Described only (the 22-cell hour map; found after the fact, not a result):** the euro's clock structure is a pair of dips into a clock and recoveries after
it, not a session-long drift.
- 07:00 -> 08:00 New York: -0.0177 of ADR20 (t -5.8; -2.8 ticks; negative in 9 of 10 years). 08:00 -> 09:00: +0.0149 (t +3.0; +2.1 ticks; positive in 9 of 10).
- 02:00 -> 03:00: -0.0083 (t -2.8). 03:00 -> 04:00 (the London open hour): +0.0126 (t +3.3).
- 18:00 -> 19:00 (the reopen hour): +0.0076 (t +4.6; +1.2 ticks).
- Size against cost: the largest cell is 2.8 ticks and a market-order round trip is 2.77 ticks. As found, none of these pays a trade.
- Lead, parked with a next step: the 07:00-09:00 dip and recovery. It would need (1) a named forced trader for that clock (candidates to check in documents,
  not in price: the ECB reference rate at 14:15 Frankfurt = 08:15 New York, the 08:30 releases, the 13:00 London hour), (2) a frozen rule with a resting-order
  entry, (3) the euro's 2010-2016 years, never opened, on the user's go. No further cut of these years.
