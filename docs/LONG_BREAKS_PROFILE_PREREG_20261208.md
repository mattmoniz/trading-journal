# Row 390: what break and run's LONG breaks look like when they pay (described only)

Registered 2026-12-08 07:21 ET, before the saved book was read for this question. Family / claim `long_breaks_profile_20261208`, ZERO counted tests. Script `scripts/edge_plan/long_breaks_profile.py`.

## 1. The question (the user, 2026-12-08)

"Are you considering relative volume and all other factors we consider" / "How do longs look when they are most successful". Row 388 used delta alone. This puts every factor we track beside the long breaks.

## 2. Data and what is computed (fixed now)

- Break and run's saved LONG breaks, NQ 2016-10..2025-05 (about 2,200; Expand from 2017). No rule re-run; 2010-2016 and the months after 2025-05-16 not read.
- Each factor is read at the entry (bars closed before it; prior-close gauges from the close before the session): which range; time of the break; day of week; range width / ADR; relative volume so far (trade-date volume against the median of the 20 dates before at the same minute); Expand bucket and base; delta over the trade date, the rotation, the last 60 minutes; VIX9D / VIX and dealer gamma (60-day percentile, prior close); the broken high against the prior close; the prior day and the prior five days up or down.
- Per group: trades, dollars a trade (one MNQ at today's range after 3 dollars), winners, target hits, and dollars in each half (split 2021-01-01).
- One two-factor table, fixed now: trade-date delta third x relative volume third.
- The top tenth of longs by result: its share of all the dollars.

## 3. Said first

- About 45 groups. Several will look good by chance; a group counts as a lead only if it is large, both halves agree, and it has a reason. Nothing here changes Sim1.
- Already known: the trade's money is in the few breaks that never come back (row 386), so most groups will differ in how often that happens, not in the win rate.
- Odds, my estimate: about 1 in 3 that one factor stands out enough to earn its own registered test on 2011-2016.

## 4. Result (run once 2026-12-08, look 1055; described only; NQ 2016-10..2025-05, 2,217 long breaks)

All longs: +33.76 dollars a trade, 30.6% winners, 14.1% reach the target (halves +39.34 / +28.18). The top tenth of longs by result averages +1,027.80 and makes 3.05 times the side's whole profit; the other nine tenths average -76.86.

Groups where both halves agree (dollars a trade; first half / second half):
- **Where the broken high sits against yesterday's close** (thirds of the distance / ADR): lowest third -6.48 (-13.83 / +0.07), 23.8% winners; middle +48.64 (+39.71 / +58.29); highest +59.11 (+88.18 / +29.00).
- **Prior day:** after an up day +48.19 (+46.52 / +49.98, 1,230 trades); after a down day +15.77 (+29.71 / +2.93, 987).
- **Trade-date delta:** top third +60.85 (+71.30 / +43.71); middle +43.64; bottom -3.21 (-38.55 / +22.46: halves disagree on the bottom).
- **Range width / ADR:** wide +45.12 (+51.26 / +38.96); middle +36.00; narrow +20.15 (+22.24 / +17.79).
- **Expand bucket (2017 on):** top bucket +17.35 (+21.07 / +13.79, 524 trades) against the middle three +48.48 (+50.87 / +46.06, 878): the opposite of "more Expand is better".
- **Day of week:** Monday +78.52 (+93.15 / +62.84), Friday +60.00 (+44.46 / +74.03), Thursday +38.56, Tuesday +16.50, Wednesday -18.61 (+11.97 / -51.90). No reason known; five groups.
- **VIX9D / VIX prior close:** high +44.37 (+49.26 / +40.06), low +23.86 (+36.74 / +9.07).

No pattern: **relative volume** (high +29.52, mid +33.14, low +38.61; the halves flip: high +68.38 / -12.98), dealer gamma (+25.47 / +45.33 / +33.66 high / mid / low), the prior five days (+32.25 up, +36.01 down), which range (+38.54 overnight, +28.87 first hour), Expand base (+37.98 active, +25.74 quiet). Time of the break: 09:30-10:00 +41.55 with the most target hits (17.4%); 14:00 on -3.90 (43 trades, never reaches the target).
Delta x relative volume: delta decides the row (top +46 to +69, bottom -14 to +13 at every volume level); relative volume adds nothing inside a row, and high volume flips sign between halves.

Reading (mine): a paying long break is a break UP on a day already above yesterday's close, after an up day, with buying flow over the session, out of a wider range. The losing long is a break back up from below yesterday's close after a down day on selling flow: a bounce, not a trend. Relative volume and the Expand gauge do not help the long side. About 45 groups were shown on the years the trade was picked on; these are leads. The strongest with a reason (the broken high against yesterday's close, both halves, a third of the trades at about zero) is the one worth a single registered look on 2011-2016 (the user's go).
