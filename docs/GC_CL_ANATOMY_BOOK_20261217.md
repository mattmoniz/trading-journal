# Gold and crude anatomy book (descriptive)

Window: trade dates 2016-09-09 to 2025-05-16 (nothing later was read). Research look 1795, family `gc_cl_anatomy_book_20261217`.
This book describes how GC and CL move. It is **not** a test. No number here is a trade rule, a win rate of a rule, or an edge claim.
Script: `scripts/edge_plan/gc_cl_anatomy_book.py` (selftest first, 24 checks pass). Sections 1-7 are the day (Part 1); sections 8-13 are the week and the night (Part 2, at the bottom). Numbers: `scratch/edge_plan/gc_cl_anatomy_book/anatomy.json`.

How to read the units:
- Dollars are per ONE micro: MGC $10 a point, MCL $100 a point, MNQ $2 a point. Round trip cost: MGC 0.36 pt ($3.60), MCL 0.03 pt ($3.00), MNQ 1.0 pt ($2.00).
- "ADR20" = average high-low of the prior 20 sessions. "Pit ADR20" = same, pit hours only. "Full ADR20" = full session (18:00 to 17:00 ET). Typical values below are medians over the window.
- Pit hours (ET): gold 08:20-13:30, crude 09:00-14:30, NQ regular hours 09:30-16:00.
- Days used: GC 2,206, CL 2,197, NQ 2,166 (window days with a full pit session and 20 prior sessions).

| Typical ADR20 | Pit points | Pit $ per micro | Full-session points | Full $ per micro |
|---|---|---|---|---|
| Gold GC | 16.8 | $168 | 23.3 | $233 |
| Crude CL | 1.42 | $142 | 1.89 | $189 |
| Nasdaq NQ | 176 | $353 | 218 | $435 |

## What to know about gold
- A normal pit day is about 13.7 points ($137 per micro). The full 23-hour day is about 20 points. The pit is under a quarter of the clock but holds half of the volume (49%) and a third of the movement (34%).
- The busy stretch is 08:00 to 11:00 ET. Peaks: 09:30, 10:00, 08:30, 09:00, 10:30. After 12:00 it gets quiet, and the last hour before the 13:30 settle is quieter than an average pit hour.
- CPI and payrolls at 08:30 are the big scheduled shocks: the first 15 minutes move 6.4 points ($64) on average, 2.9 times a normal day at that clock, with 3.4 times the volume. 10:00 is also busier than average (1.4 times the move, 1.7 times the volume). 11:00 is not special.
- Cost is heavy for a short hold. $3.60 is 24% of a typical 30-minute move (1.5 points, $15) and 17% of a typical 60-minute move (2.1 points, $21). On NQ the same cost share is 7% and 5%.
- Plain noise: a random entry moves against you by a median 1.3 points ($13) within 15 minutes, 2.1 points at the 75th percentile, 3.25 points at the 90th. A stop of 1.7 points (0.10 ADR) is touched by plain noise about 37% of the time. At 4.2 points (0.25 ADR) it is about 8%.
- After a sudden fast move (the first 5-minute move bigger than the 80th percentile of recent days), price was further in that direction only 46-49% of the time at +15 min, +60 min and the pit close (467 events). Next day 52%, five days later 50%. The typical later move is about zero in ADR terms. Gold does not simply keep going after a burst.
- But the burst is rarely a clean dash. The deepest pullback in the next hour was a median 62% of the burst's own size (quartiles 28% to 104%). Price went all the way back to where the burst started 28% of the time within an hour and 45% of the time by the close.
- Gold moves slightly against itself over a few minutes (5-minute sign correlation -0.03, small but clearly below zero) and is close to a coin flip at 30 minutes and beyond. Over 20 days there is a mild lean to give back (variance ratio 0.91, but the error bar is about plus or minus 0.12).

## What to know about crude
- A normal pit day is about 1.34 points ($134 per micro); the full day is about 1.8 points. The pit holds 60% of the volume and 39% of the movement.
- Busy stretch 09:00 to 11:30 ET, then a second burst of volume into the 14:30 settle (the 14:00 block alone is 6.7% of the day's volume, but only 3.4% of the movement). After 14:30 volume falls to a third.
- Scheduled shocks: Wednesday 10:30 (EIA inventories) moves 0.34 points ($34) in 15 minutes versus 0.19 on other days (1.8 times), with 2.8 times the volume (416 clean Wednesdays, 32 holiday-week Wednesdays skipped). CPI and payrolls at 08:30 (before the pit opens) move 2.0 times as much as other days and have 1.7 times the volume.
- Cost: $3.00 is 20% of a typical 30-minute move (0.15 points, $15) and 14% of a 60-minute move (0.22 points, $22). Slightly lighter than gold per move, still about 2.7 times NQ's share.
- Plain noise: a random entry goes against you a median 0.13 points ($13) in 15 minutes, 0.195 at the 75th percentile, 0.285 ($28.5) at the 90th. A stop of 0.14 points (0.10 ADR) is touched about 37% of the time; 0.36 points (0.25 ADR) about 7%.
- After a sudden fast move, price is further in that direction 50% at +15 min, 52% at +60 min, 50% at the close, 52% next day, 49% after five days (440-472 events). Again about zero typical follow-through either way.
- The burst pullback is similar to gold: median 58% of the burst (quartiles 28% to 103%) within an hour; back to the start 27% within an hour, 44% by the close.
- Crude is close to a coin flip at every intraday horizon (5-minute sign correlation -0.03, 60-minute about zero). Over 20 days there is a mild lean to carry on (variance ratio 1.22, error bar about plus or minus 0.17), but roll days were set to zero (104 of them) so read that as a hint only.

## The week and the night: what to know
### Gold
- The Sunday open gaps up 53% of weeks, down 42%, flat 5%. The median gap is 0.9 points ($9 per micro); one week in ten gaps 4.4 points ($44) or more. A normal weeknight gap is 0.3 points ($3, about the round-trip cost).
- The gap does not follow Friday's pit move (49% same way) or the prior week's (53%). It usually fills: 76% by Sunday 20:00, 89% by Monday 08:00, 91% by the pit close (gaps above the median size: 85%).
- The first hour of the week is about twice a normal weeknight's first hour (range 4.1 vs 2.0 points, volume 1.9 times) and does not carry on (47% to 02:00, 49% to the pit close).
- The weekly open price is revisited in 95% of weeks, so it is no scarce level.
- Every night: Asia holds about 41% of the day's range, London 49%, the pit 72% (shares overlap). Only Asia leans against yesterday's pit direction (54%); the night's direction predicts the pit's 50% of the time, also on the biggest nights.
- Busier nights give bigger pit days (top third of overnight volume: pit range 113% of ADR20 vs 94% in the bottom third) but not more one-way days (40-44% in every bucket).
- Day to day: the pit goes the same way as yesterday 50.8% of the time (49-53), after 2 or 3 same-way days no different. The full-session close-to-close version leans slightly to reversal (47.2%, 45-49).
- Hour-by-hour sign patterns: 6 of 23 hours kept one sign in 7+ of 9 years, against 4.1 expected by chance. Not a tested pattern.
- Before CPI/payrolls the market is quiet: the hour before moves 0.8 times a normal hour. No clear signed drift before any announcement.
### Crude
- The Sunday open gaps up 52%, down 42%, flat 6%. The median gap is 0.09 points ($9); one week in ten gaps 0.57 points ($57) or more (27% of ADR20). A weeknight gap is typically 0.03 points ($3).
- The gap is a coin flip against Friday's pit move (54%, interval 50-59) and the prior week (54%, 49-59). It fills 61% by Sunday 20:00, 80% by Monday 08:00, 87.5% by the pit close (big gaps 81%).
- The first hour of the week is 2.5 times a normal weeknight's first hour (range 0.42 vs 0.17 points, volume 2.6 times). Its direction carries on to 02:00 56% of the time (51-60), the only reading in this block that clears 50/50; to the pit close it is 50%.
- The weekly open is revisited in 89% of weeks; a week whose Monday pit closes above it ends above it 67% of the time, below it 59%.
- Every night: Asia 29% of the day's range, London 49%, the 08:00-09:00 pre-pit hour 24% (the 08:30 data), the pit 78%. No phase copies yesterday's pit direction (47-51%); the night's direction predicts the pit's 50%.
- Busier nights give bigger pit days (113% vs 91% of ADR20); one-way days stay 43-48% of days in every bucket.
- Day to day: the pit goes the same way as yesterday 48.1% (46-50) of the time, a mild lean to reversal; no change after 2 or 3 same-way days.
- 6 of 23 hours kept one sign in 7+ of 9 years (4.1 expected by chance); 07:00 ET is negative in 8 of 9 years but flips in the rolling view.
- Before announcements: the hour before the EIA number moves 0.72 times a normal hour (volume 0.8). The hour before FOMC is the one signed reading beyond 2 standard errors (-3.7% of ADR +- 1.6), among 17 rows: do not lean on it.

## 1. Clock: where the movement sits (30-minute blocks, ET)
Movement share = a block's part of the day's total of 1-minute price changes (so it adds to 100%; an even day is 2.2% per block). Medians over days. Full table is in the JSON.

| Block (ET) | Gold move / volume | Crude move / volume | NQ move / volume |
|---|---|---|---|
| 18:00 evening open | 1.3% / 0.5% | 1.3% / 0.4% | 1.4% / 0.4% |
| 03:00 Europe | 2.5% / 2.2% | 2.4% / 1.8% | 2.2% / 0.9% |
| 08:00 | 3.2% / 3.9% | 2.7% / 2.6% | 1.9% / 1.1% |
| 08:30 | 3.7% / 5.4% | 2.9% / 3.3% | 2.2% / 1.6% |
| 09:00 | 3.5% / 4.9% | 3.9% / 6.2% | 2.2% / 1.9% |
| 09:30 | 4.2% / 6.7% | 4.1% / 6.5% | 6.1% / 12.7% |
| 10:00 | 3.9% / 6.5% | 3.9% / 6.0% | 5.0% / 8.9% |
| 10:30 | 3.4% / 4.7% | 4.0% / 6.2% | 4.2% / 7.1% |
| 11:00 | 3.0% / 4.1% | 4.0% / 6.3% | 3.7% / 6.0% |
| 12:00 | 2.3% / 2.5% | 2.9% / 3.7% | 3.1% / 4.3% |
| 13:30 | 1.9% / 1.7% | 2.5% / 2.9% | 2.7% / 3.5% |
| 14:00 | 1.8% / 1.3% | 3.4% / 6.7% | 2.9% / 3.8% |
| 15:30 | 1.6% / 1.2% | 1.4% / 0.9% | 3.6% / 7.3% |
| Pit hours total | 34% / 49% | 39% / 60% | 48% / 78% |

Meaning: NQ is concentrated (the 09:30 block alone is 6% of movement and 13% of volume). Gold and crude are spread out: movement is high from 08:00 to 11:30, and Europe hours (02:00 to 05:00 ET) are busier than the late US afternoon. For a trader used to NQ, the first minutes of the US open are not the main event in gold or crude; 08:30 data and the 09:00 to 11:00 stretch are.

## 2. Scheduled moments (first 15 minutes after the clock time, ET)
Mean absolute move and volume. "Other" = same clock on days without the event; for fixed daily clocks the comparison is the average pit 15-minute window over all days.

| Market, moment | N days | Mean move | Pit-ADR share | Compare | Move x | Volume x |
|---|---|---|---|---|---|---|
| GC 08:30 CPI/NFP | 205 | 6.36 pt ($64) | 0.41 | other days 2.17 pt | 2.9 | 3.4 |
| GC 10:00 | 2,206 | 2.38 pt ($24) | 0.15 | pit avg 1.65 pt | 1.44 | 1.71 |
| GC 11:00 | 2,206 | 1.64 pt ($16) | 0.10 | pit avg 1.65 pt | 0.99 | 1.01 |
| GC 13:15-13:30 into settle | 2,206 | 1.16 pt ($12) | 0.07 | pit avg 1.65 pt | 0.70 | 0.82 |
| GC 13:30-13:45 after settle | 2,206 | 1.09 pt ($11) | 0.07 | pit avg 1.65 pt | 0.66 | 0.50 |
| CL 08:30 CPI/NFP | 205 | 0.238 pt ($24) | 0.14 | other days 0.121 pt | 2.0 | 1.7 |
| CL Wed 10:30 EIA | 416 | 0.337 pt ($34) | 0.23 | Mon/Tue/Thu/Fri 0.186 pt | 1.8 | 2.8 |
| CL 14:15-14:30 into settle | 2,197 | 0.182 pt ($18) | 0.11 | pit avg 0.158 pt | 1.16 | 1.71 |
| CL 14:30-14:45 after settle | 2,197 | 0.101 pt ($10) | 0.06 | pit avg 0.158 pt | 0.64 | 0.58 |

Meaning: a CPI or payrolls morning moves gold about 6 points in 15 minutes and crude about twice its usual. A 15-minute surprise in gold costs or pays about $64 per micro, nearly 18 times the round-trip cost. Crude's EIA minute is a real event (2.8 times the volume). The gold afternoon fix at 11:00 ET shows nothing special in the average (the 10:00 busy window also holds US data releases, so I cannot say what drives it). Both pits go quiet right after their settle. 209 CPI/NFP dates were in the window; 205 had a usable day.

## 3. Move size versus cost (pit hours)
Cost % = round-trip cost divided by the move.

| Measure | Gold pts / $ / ADR share / cost% | Crude pts / $ / ADR share / cost% | NQ pts / $ / ADR share / cost% |
|---|---|---|---|
| Daily range, full session | 20.3 / $203 / 1.21 / 1.8% | 1.82 / $182 / 1.28 / 1.6% | 193.6 / $387 / 1.10 / 0.5% |
| Daily range, pit | 13.7 / $137 / 0.82 / 2.6% | 1.34 / $134 / 0.94 / 2.2% | 156.5 / $313 / 0.89 / 0.6% |
| Median 30-min move | 1.5 / $15 / 0.09 / 24% | 0.15 / $15 / 0.11 / 20% | 13.5 / $27 / 0.08 / 7.4% |
| Median 60-min move | 2.1 / $21 / 0.13 / 17% | 0.22 / $22 / 0.15 / 14% | 19.3 / $39 / 0.11 / 5.2% |

ADR share is against the pit ADR20 (the median day is below the mean, so full-session ranges read above 1).
Meaning: in dollars per micro, gold and crude move about the same in an hour ($21-22), and half as much as MNQ ($39). The cost is about the same dollars ($3 vs $2). So the cost eats two to three times more of a gold or crude hour than of an NQ hour. A typical hour in gold or crude is about $20; a trade must be capturing a lot more than the typical hour to make the $3 round trip a small part.

## 4. Trend or snap-back, by horizon
Variance ratio (VR) = variance of an h-minute move divided by h times the variance of a 1-minute move. Below 1 means moves partly undo themselves; above 1 means they carry on. Sign correlation = do two back-to-back moves of that size point the same way (+) or opposite (-). Intraday: pit hours, non-overlapping, returns scaled by pit ADR20, 95% range from resampling whole days. Daily: closes at the pit settle, 95% range is a rough 2 standard errors; roll days set to zero (GC 43, CL 104).

| Horizon | Gold VR (range) | Gold sign corr. | Crude VR (range) | Crude sign corr. |
|---|---|---|---|---|
| 5 min | 0.98 (0.96-0.99) | -0.033 (-0.039 to -0.028) | 0.98 (0.97-0.99) | -0.027 (-0.032 to -0.022) |
| 15 min | 0.98 (0.96-1.00) | -0.029 (-0.039 to -0.019) | 0.98 (0.97-1.00) | -0.014 (-0.022 to -0.006) |
| 30 min | 1.00 (0.98-1.03) | -0.018 (-0.032 to -0.003) | 0.98 (0.96-1.01) | -0.010 (-0.023 to 0.001) |
| 60 min | 1.02 (0.97-1.05) | -0.012 (-0.031 to 0.008) | 0.99 (0.95-1.03) | 0.004 (-0.018 to 0.027) |
| 1 day | n/a | -0.039 (+/-0.04) | n/a | 0.002 (+/-0.04) |
| 5 days | 1.01 (+/-0.14) | -0.004 (+/-0.10) | 1.04 (+/-0.14) | 0.039 (+/-0.10) |
| 20 days | 0.91 (+/-0.25) | 0.035 (+/-0.19) | 1.22 (+/-0.33) | 0.062 (+/-0.19) |

Meaning: over a few minutes both markets undo a tiny part of each move (a few percent, small but not zero). From 30 minutes up they are close to a random walk, and the daily horizons do not separate from 1.0 in a way I would lean on (the 20-day crude 1.22 is about 1.3 standard errors). Nothing here says "moves keep going" or "moves come back" at the hour or day scale.

### The first big 5-minute move of the day
Reading at time t uses only bars that closed by t: move = price at t minus price at t-5 minutes, divided by that day's pit ADR20. "Big" = the first time the move reaches the 80th percentile of the biggest 5-minute moves of the prior 60 sessions. "Ordinary" = the first time it falls in the 40th-60th percentile band of the same history (so it is a common size, not a quiet one). One event per day per kind. Events: GC big 469, ordinary 1,224; CL big 472, ordinary 1,179. Share = days where price is further in the move's direction than at the reading. The +- is a rough 95% band. Median is the signed move in pit-ADR20 units (positive = further with the move).

| Horizon | Gold big: share (median) | Gold ordinary | Crude big: share (median) | Crude ordinary |
|---|---|---|---|---|
| +15 min | 46.5% +-4.5 (-0.015) | 47.5% +-2.8 (-0.008) | 50.0% +-4.6 (0.002) | 47.0% +-2.9 (-0.010) |
| +60 min | 46.6% +-4.6 (-0.035) | 47.7% +-2.8 (-0.019) | 52.3% +-4.7 (0.026) | 51.7% +-2.9 (0.019) |
| Pit close | 48.8% +-4.5 (-0.011) | 48.4% +-2.8 (-0.020) | 50.0% +-4.5 (0.003) | 50.6% +-2.9 (0.010) |
| Next day pit close | 52.4% +-4.6 (0.097) | 49.5% +-2.8 (-0.012) | 51.8% +-4.6 (0.018) | 50.6% +-2.9 (0.016) |
| 5 days later | 50.0% +-4.7 (0.008) | 50.1% +-2.9 (0.010) | 48.9% +-5.1 (-0.031) | 51.1% +-3.2 (0.080) |

Spread of the outcome (quartiles, ADR units): at +60 min gold big -0.30 to +0.33, crude big -0.26 to +0.28; at the pit close gold -0.43 to +0.48, crude -0.37 to +0.43. Next day and 5 days later the quartiles are wide (gold 5 days -1.5 to +1.5), far wider than any median.
Meaning: after a sudden burst, price is about as likely to be back behind it as further along, at every horizon from 15 minutes to 5 days, in both markets. A burst alone does not tell you which way the next hour goes. What it does change is the size of the swings: the typical hour after a big burst swings about 0.3 ADR either way. Every share above is inside or close to its 95% band around 50% (the lowest, gold at +15 and +60 min, sits just under it; this is a description, not a claim of a lean).

## 5. Pullbacks after the big move (how not to arrive late)
Using the same big moments. Burst size = the 5-minute move at the reading. Pullback = how far price traded back against the move from the reading price, in the next 60 minutes (events with a full hour left: GC 457, CL 440). "Back to the start" = price traded back to where the 5-minute burst began. "Extreme exceeded" = later in the pit session a bar went past the burst's own high (or low), by at least one tick.

| Measure | Gold big | Gold ordinary | Crude big | Crude ordinary |
|---|---|---|---|---|
| Burst size, median | 7.2 pt ($72), 0.47 ADR | 4.6 pt ($46), 0.28 | 0.56 pt ($56), 0.42 ADR | 0.37 pt ($37), 0.27 |
| Deepest pullback in 60 min, median share of burst | 62% | 82% | 58% | 77% |
| 25th to 75th percentile | 28% to 104% | 39% to 139% | 28% to 103% | 36% to 136% |
| Deepest pullback, median in points | 4.1 pt ($41) | 3.3 pt | 0.34 pt ($34) | 0.29 pt |
| Back to the burst start within 60 min | 28% | 42% | 28% | 39% |
| Back to the burst start by the pit close | 45% | 59% | 44% | 55% |
| Burst extreme exceeded later in the day | 89% | 89% | 93% | 93% |

Meaning: arriving after a big burst, expect to be tested. Half the time price gives back more than about 60% of the burst's size in the next hour, and a quarter of the time it gives back the whole burst or more. That is 4 points ($41) in gold and 0.34 points ($34) in crude at the median, 3 to 10 times the round-trip cost. Yet the burst's extreme is nearly always passed later in the day (89-93%), usually by a small amount: it tells you the day keeps wandering, not that the move continues. Compare with the sizes in section 6: a stop inside the median pullback gets hit most of the time.

## 6. Noise for stops (pit hours)
Wicks: high-low of one bar. 1-minute uses real bars only (minutes with trades). 15-minute = non-overlapping blocks.

| Wick | Gold 50% / 75% | Crude 50% / 75% | NQ 50% / 75% |
|---|---|---|---|
| 1-minute high-low | 0.6 pt $6 / 1.0 pt $10 | 0.06 pt $6 / 0.10 pt $10 | 6.25 pt $12.5 / 11.0 pt $22 |
| 15-minute high-low | 2.6 pt $26 / 4.3 pt $43 | 0.26 pt $26 / 0.39 pt $39 | 25.5 pt $51 / 43.8 pt $88 |

Worst move against an entry in the next 15 minutes, with an entry at EVERY pit minute (same as picking random minutes), long and short averaged:

| Measure | Gold | Crude | NQ |
|---|---|---|---|
| Median | 1.3 pt ($13), 0.086 ADR | 0.13 pt ($13), 0.086 ADR | 12.5 pt ($25), 0.077 ADR |
| 75th percentile | 2.1 pt ($21) | 0.195 pt ($19.5) | 21.4 pt ($43) |
| 90th percentile | 3.25 pt ($32.5), 0.175 ADR | 0.285 pt ($28.5), 0.163 ADR | 33.3 pt ($67) |
| Share of entries pushed past 0.05 ADR | 64% (0.84 pt) | 64% (0.07 pt) | 60% (8.8 pt) |
| ... past 0.10 ADR | 37% (1.7 pt) | 37% (0.14 pt) | 33% (17.6 pt) |
| ... past 0.15 ADR | 21% (2.5 pt) | 21% (0.21 pt) | 18% (26.5 pt) |
| ... past 0.25 ADR | 7.6% (4.2 pt) | 6.7% (0.36 pt) | 5.8% (44 pt) |
| ... past 0.35 ADR | 3.2% (5.9 pt) | 2.4% (0.50 pt) | 2.1% (62 pt) |

Meaning: in ADR terms the three markets look alike: a stop about 0.15 ADR from the entry is touched by plain noise in about one entry in five over 15 minutes, and 0.25 ADR cuts that to under 1 in 12. In dollars per micro, that 0.15 ADR stop is $25 in gold, $21 in crude and $53 in MNQ. The noise is a fixed share of the day's size, so a stop sized to the day's ADR is the sensible unit, and a gold or crude stop of "a few ticks" is inside the noise. These are descriptions of entries at random minutes, not of entries that follow any signal.

## 7. Prior-day levels (pit high and low)
Did the day's pit session trade through the previous pit session's high or low (by at least one tick), and where did the pit close? Days with a contract roll between the two days are left out.

| | Gold (N 2,163) | Crude (N 2,093) |
|---|---|---|
| Traded above prior pit high | 50.4% (1,091 days) | 52.2% (1,093 days) |
| ...closed the pit above it | 62.2% | 60.6% |
| ...closed back inside | 37.8% | 39.4% |
| Traded below prior pit low | 44.5% (963 days) | 45.9% (960 days) |
| ...closed the pit below it | 60.0% | 55.9% |
| ...closed back inside | 40.0% | 44.1% |
| Traded through both | 8.2% | 9.0% |

Meaning: about half of all days break the previous day's high and about 45% break the low. When price breaks a level, it finishes beyond it in roughly 56-62% of cases and falls back inside in 38-44%. A day that breaks a level and closes beyond it has by definition drifted that way, so part of this is the arithmetic of a trending day, not a separate signal. Trading through the level is common; it is not rare, so a break alone says little about the close.

## Checks and caveats
- Selftest passed (24 checks; 16 for Part 1, 8 more for Part 2: Wilson interval, the chance baseline 0.1797, gap-fill both directions and flat gap, volume ratio uses only the prior 20 sessions, hour-boundary alignment): ticks snapping, the 5-minute reading ignores the bar that starts at the reading time (P at t uses only bars that closed by t), pullback measure on a hand-built path (3 ticks of 10 = 0.3, return to start, extreme exceeded, mirrored down path, hour-not-complete = missing).
- Second-way checks agree: median full-session range via a plain groupby on the raw bars (GC 20.3, CL 1.82, NQ 193.6 pts) and pit range (13.7, 1.34, 156.5) equal the pipeline; the first big move was re-derived by a plain loop on 60 random days per market with 0 mismatches; CL 14:15 volume matched a raw-bar recompute exactly (16,724).
- Contract rolls: the files are unadjusted. Daily returns across a roll are set to zero (GC 43 days, CL 104), and "next day" and "5 days later" outcomes are skipped when the contract changed. This trims CL's 5-day sample (366 of 472).
- Bars with no trades are filled with the last price for price paths; volume and the 1-minute wick use only real bars. Days with under 85% of pit minutes present were dropped.
- Sections 4 and 5 overlap in time within a day (one event per day, so days are independent in the share table); the daily variance ratios are rough (non-overlapping blocks, informal error bars).
- Nothing was tested as a trade. The 40th-60th "ordinary" comparison is a first-occurrence description, so it contains earlier-day moves that happen to land in that band.

# PART 2: the week and the night
Same window, same rules (only bars closed by the reading time, ticks snapped, descriptive only). Gold and crude only. Sections 8-13. "Share (a-b)" is a 90% interval around a share; a share whose interval holds 50% is plain 50/50. ADR here is the FULL-session ADR20 unless it says pit.

## 8. The Sunday open and the weekly open
Gap = Sunday 18:00 ET open minus Friday's 17:00 close (weeks with a contract roll left out; flat = exactly 0 ticks). Weeknight = Tue-Fri 18:00 open versus the 17:00 close before it.

| Gap | N | Up / down / flat | Median size | 90th pct size | Median % ADR | 90th % ADR |
|---|---|---|---|---|---|---|
| Gold Sunday | 403 | 53% / 42% / 5% | 0.9 pt ($9) | 4.4 pt ($44) | 3.9% | 17% |
| Gold Weeknight | 1705 | 51% / 36% / 13% | 0.3 pt ($3) | 0.8 pt ($8) | 1.2% | 4% |
| Crude Sunday | 375 | 52% / 42% / 6% | 0.09 pt ($9) | 0.572 pt ($57.2) | 4.3% | 27% |
| Crude Weeknight | 1661 | 53% / 34% / 13% | 0.03 pt ($3) | 0.09 pt ($9) | 1.3% | 4% |

Does the Sunday gap go the way of Friday or of the prior week, and does it fill? Fill = price trades back to Friday's close (flat gaps skipped). Big/small = above/below the median size.

| | Gold | Crude |
|---|---|---|
| Gap same direction as Friday pit move | 49.1% (45-53) N=381 | 54.3% (50-59) N=350 |
| Gap same direction as prior week (Fri close to Fri close) | 53.0% (49-57) N=332 | 54.2% (49-59) N=249 |
| Filled by Sunday 20:00 | 75.9% (72-79) | 61.1% (57-65) |
| Filled by Monday 08:00 | 88.5% (85-91) | 79.8% (76-83) |
| Filled by Monday pit close | 91.1% (88-93) | 87.5% (84-90) |
| ...pit close fill, big gaps / small gaps | 84.8% / 98.3% | 80.8% / 95.6% |

The first hour of the week (18:00-19:00 Sunday) against a normal weeknight's first hour, and whether the first hour's direction carries on (price later further the same way: to 02:00 ET, and to the Monday pit close; weeknights for comparison).

| | Range, median | Volume, median | Carries on to 02:00 | Carries on to pit close |
|---|---|---|---|---|
| Gold Sunday | 4.1 pt (19% ADR) | 2,860 | 47.0% (43-51) | 49.4% (45-54) |
| Gold Weeknight | 2 pt (9% ADR) | 1,510 | 49.4% (47-51) | 48.7% (47-51) |
| Crude Sunday | 0.42 pt (20% ADR) | 3,806 | 55.7% (51-60) | 50.3% (46-55) |
| Crude Weeknight | 0.17 pt (9% ADR) | 1,468 | 47.2% (45-49) | 48.7% (47-51) |

The weekly open (the Sunday open price) as a level. Revisited = after the first hour of the week, price trades back to it from the side it left towards, at any time before Friday's close. Weeks with a contract roll or a missing day left out.

| | Gold | Crude |
|---|---|---|
| Weeks used | 356 | 283 |
| Revisited Mon-Fri | 94.7% (92-96) | 89.4% (86-92) |
| Friday closes above it, given Monday pit closed above | 68.6% (63-74) N=172 | 67.1% (60-73) N=140 |
| Friday closes below it, given Monday pit closed below | 60.2% (54-66) N=181 | 59.4% (53-66) N=143 |
| Friday closes above it, all weeks | 53.7% (49-58) | 53.7% (49-59) |

Meaning: the Sunday gap is usually small (gold median 0.9 points or $9; crude 0.09 points or $9, both a few percent of a day) but the 90th percentile is $44 in gold and $57 in crude. The gap does not follow Friday or the prior week: both are inside a coin flip. Most gaps fill, small ones almost always (96-98%), and the big ones about 81-85% by the pit close; most of that happens before Monday 08:00. The first hour of the week is twice as busy as a normal weeknight's first hour (gold range 4.1 vs 2.0 points, crude 0.42 vs 0.17, volume about 2 to 2.6 times) and has no lean to carry on (the one reading outside 50/50 is crude to 02:00, 56%; the pit-close reading is 50%). The weekly open price gets revisited almost every week (89-95%), so it is no scarce level. A Monday that closes above it has a Friday close above it about two weeks in three; part of that is plain arithmetic of a week that already moved that way.

## 9. Every night's open and its three phases (Tue-Fri sessions, i.e. Mon-Thu nights)
Phases (ET): Asia 18:00-02:00; London 02:00-08:20 (gold) or 02:00-08:00 (crude, with a pre-pit hour 08:00-09:00 that holds the 08:30 data); the pit; and the afternoon after the pit. Range share = the phase's own high-low divided by the whole session's high-low (phases overlap, so shares do not add to 100%). Volume share adds to 100%. "Matches prior pit" = the phase moved the same way as the previous day's pit session.

| Phase | Gold range / volume | Gold matches prior pit | Crude range / volume | Crude matches prior pit |
|---|---|---|---|---|
| Asia | 41% / 14% | 45.9% (44-48) | 29% / 7% | 50.4% (48-52) |
| London | 49% / 24% | 50.8% (49-53) | 49% / 20% | 49.0% (47-51) |
| Pre-pit | n/a | n/a | 24% / 6% | 50.8% (49-53) |
| Pit | 72% / 50% | 50.5% (49-53) | 78% / 60% | 47.1% (45-49) |
| After pit | 26% / 8% | 48.7% (47-51) | 21% / 5% | 50.1% (48-52) |

The night's gap versus the 17:00 close (weeknights, table in section 8): gold up 51% / down 36% / flat 13%, median 0.3 points ($3); crude up 53% / down 34% / flat 13%, median 0.03 points ($3). Weeknight gaps are about a round-trip cost in size.

Does the overnight direction (18:00 open to the pit open) match the pit session's direction? Median signed pit move is the pit move times the night's sign, in pit ADR20 units (positive = the pit goes the night's way). Big nights = the largest third by size, threshold from the prior 60 sessions only.

| | Match share | Median signed pit move | Mean signed pit move |
|---|---|---|---|
| Gold, all nights | 50.2% (48-52) N=2184 | +0.000 | +0.024 |
| Gold, big nights | 50.0% (47-53) N=732 | +0.000 | n/a |
| Crude, all nights | 49.7% (48-51) N=2179 | +0.000 | -0.011 |
| Crude, big nights | 48.9% (46-52) N=730 | -0.015 | n/a |

Meaning: gold gets two fifths of its day's range in Asia and about half in London; crude gets less in Asia (29%) and about half in London plus a quarter in the pre-pit hour. The pit still carries the most (72-78% of the day's range, half to 60% of volume). None of the phases copies the previous pit session's direction (46-51%); the one reading outside 50/50 is gold's Asia session, which goes against yesterday's pit direction a little more often (54%). The night's direction says nothing about the pit's: 50% in both markets, also on the biggest nights, with a median pit move of about zero.

## 10. Volume versus recent days, and what the pit does
Overnight volume = 18:00 to the pit open. First-30 = the first 30 pit minutes. Each is compared with the prior 20 sessions only (today excluded): bucketed in thirds by its rank among those 20, with the median ratio to their median shown. Outcomes: the pit session's range as a share of pit ADR20 (for the first-30 test, the range of the REST of the session after minute 30), and the share of sessions that close in the top or bottom 20% of that range (one-way day; 40% if a close were uniform).

| Bucket | Gold N | ratio | pit range (mean ADR) | one-way close | Crude N | ratio | pit range | one-way close |
|---|---|---|---|---|---|---|---|---|
| Overnight volume, lowest third | 782 | 0.78x | 94% | 40.3% (37-43) | 787 | 0.79x | 91% | 45.1% (42-48) |
| Overnight volume, middle third | 672 | 1.01x | 99% | 43.5% (40-47) | 672 | 1.00x | 101% | 44.0% (41-47) |
| Overnight volume, highest third | 752 | 1.31x | 113% | 43.0% (40-46) | 738 | 1.29x | 113% | 47.6% (45-51) |
| First-30 volume, lowest third | 734 | 0.60x | 80% | 41.8% (39-45) | 754 | 0.70x | 87% | 44.0% (41-47) |
| First-30 volume, middle third | 757 | 0.99x | 92% | 42.0% (39-45) | 711 | 1.00x | 95% | 43.0% (40-46) |
| First-30 volume, highest third | 715 | 1.84x | 103% | 42.0% (39-45) | 732 | 1.41x | 102% | 46.4% (43-49) |
| All days (pit range, one-way) | 2206 | | 102% | 42.2% (40-44) | 2197 | | 101% | 45.6% (44-47) |

Meaning: a busy night or a busy first 30 minutes goes with a bigger pit day. The top third of overnight volume (1.3 times normal) comes with a pit range about 20% larger than the bottom third (gold 113% vs 94% of ADR20; crude 113% vs 91%). The first 30 minutes are even more telling (gold rest-of-session 103% vs 80%). The SHAPE of the day barely changes: the one-way share stays near 40-48% in every bucket (it is 42% for all gold days, 46% for crude). So volume says "bigger day", not "one-way day". Note the first 30 pit minutes are part of the volume reading at minute 30, so only the later minutes are outcomes.

## 11. New trend or continuation, day to day
Share of sessions that move the same way as the one before (pit open to pit close; and the full-session close to close). Zero-move days dropped. 90% interval is a Wilson interval; if 50% sits inside, it is plain 50/50.

| Case | Gold pit | Gold full close | Crude pit | Crude full close |
|---|---|---|---|---|
| All days | 50.8% (49-53) N=2184 | 47.2% (45-49) N=2102 | 48.1% (46-50) N=2187 | 48.5% (47-50) N=1978 |
| Mon follows the day before | 50.7% (47-55) N=420 | 47.3% (43-51) N=402 | 48.9% (45-53) N=419 | 43.9% (40-48) N=367 |
| Tue follows the day before | 50.4% (47-54) N=446 | 48.8% (45-53) N=432 | 48.0% (44-52) N=448 | 48.5% (44-53) N=400 |
| Wed follows the day before | 50.5% (47-54) N=444 | 46.5% (43-50) N=426 | 47.8% (44-52) N=448 | 49.3% (45-53) N=414 |
| Thu follows the day before | 53.8% (50-58) N=439 | 49.6% (46-54) N=425 | 48.6% (45-53) N=444 | 50.5% (46-55) N=412 |
| Fri follows the day before | 48.7% (45-53) N=435 | 43.6% (40-48) N=417 | 47.2% (43-51) N=428 | 50.1% (46-54) N=385 |
| After 2 same-way days | 49.7% (47-52) N=1104 | 45.6% (43-48) N=968 | 47.7% (45-50) N=1050 | 48.0% (45-51) N=905 |
| After 3 same-way days | 51.7% (48-55) N=545 | 46.5% (43-50) N=432 | 47.9% (44-52) N=499 | 46.7% (43-51) N=413 |

Meaning: day to day, price goes the same way as yesterday about as often as not. Pit sessions: gold 50.8%, crude 48.1% (crude's interval just misses 50%, a mild lean to go against yesterday). The full-session close-to-close version leans a little more to reversal in gold (47.2%, interval 45-49) and is flat in crude. A run of 2 or 3 same-way days does not change the odds. The weekdays wobble inside their intervals (on the full-close version Friday gold 43.6% and Monday crude 43.9% are the outliers; with 20 cuts, a couple of those are expected by luck). Read this as "no memory worth trading from direction alone".

## 12. Hour-to-hour patterns that come and go
For each ET hour of the 23-hour session, the mean signed move (percent of full ADR20) per sample year (9 years of 12 months starting 9 Sept 2016; the last is 8 months). "Years same sign" = the larger of years positive and years negative. Chance check: one fixed hour keeps one sign (either way) in 7 or more of 9 years by fair coin 18.0% of the time. With 23 hours that is 4.1 hours expected per market; across both markets (46 hours) 8.3. We see gold 6, crude 6 (12 together; a chance of about 11% to see 12 or more if all 46 were coin flips, though neighbouring hours and the two markets are not independent). Hours kept in 7+ years are listed.

| Market, hour | Mean % ADR (t) | Years same sign | Yearly mean % ADR, year 1 to 9 |
|---|---|---|---|
| Gold 19:00 | +0.39 (+2.2) | 8 of 9 (up) | +0.5 +0.2 +0.5 +1.1 -0.2 +0.2 +0.3 +0.5 +0.6 |
| Gold 21:00 | +0.51 (+1.8) | 7 of 9 (up) | +2.0 -0.7 -0.2 +0.5 +0.2 +0.1 +0.1 +0.1 +3.3 |
| Gold 05:00 | +0.54 (+2.4) | 7 of 9 (up) | +0.9 +1.0 +1.0 -0.3 -1.2 +1.3 +0.7 +0.7 +0.7 |
| Gold 07:00 | -0.46 (-1.9) | 7 of 9 (down) | -0.8 -1.4 -0.5 -0.7 -0.0 -0.5 +0.5 -1.2 +0.9 |
| Gold 10:00 | +0.62 (+1.3) | 7 of 9 (up) | +1.5 +0.8 +1.1 +0.6 -0.7 +0.8 +1.3 -0.7 +0.9 |
| Gold 16:00 | +0.68 (+4.3) | 8 of 9 (up) | +0.0 -0.4 +0.8 +0.6 +0.4 +0.7 +0.2 +1.8 +2.4 |
| Crude 18:00 | -0.09 (-0.4) | 7 of 9 (down) | +1.7 -0.1 -0.1 -0.1 -0.7 +0.9 -0.6 -0.8 -1.6 |
| Crude 23:00 | -0.15 (-1.2) | 7 of 9 (down) | -0.2 -0.0 -0.2 -0.3 -0.2 +0.3 -0.7 +0.2 -0.3 |
| Crude 07:00 | -0.43 (-1.6) | 8 of 9 (down) | -0.8 +0.6 -0.5 -0.9 -0.5 -1.3 -0.1 -0.3 -0.1 |
| Crude 09:00 | -0.32 (-0.6) | 7 of 9 (down) | -0.3 -1.2 -1.2 -0.6 +1.7 -0.1 -0.4 -1.0 +0.4 |
| Crude 10:00 | -0.68 (-1.3) | 7 of 9 (down) | -1.0 -0.1 -2.3 -1.4 +1.0 +1.0 -0.2 -1.3 -2.6 |
| Crude 16:00 | +0.42 (+2.1) | 7 of 9 (up) | +0.8 +0.9 +0.1 +0.2 -0.3 +0.8 +0.5 +0.7 -0.0 |

Rolling 12-month mean (% ADR) of the three most persistent hours of each market (ranked by years same sign, then t; picked AFTER seeing the full sample, so this is the kindest possible view). Window ends in September, plus the sample end.

| 12 months ending | Gold 16:00 | Gold 19:00 | Gold 05:00 | Crude 07:00 | Crude 16:00 | Crude 10:00 |
|---|---|---|---|---|---|---|
| 2017-09-09 | +0.05 | +0.51 | +0.94 | -0.77 | +0.82 | -0.97 |
| 2018-09-10 | -0.34 | +0.19 | +1.00 | +0.56 | +0.85 | -0.23 |
| 2019-09-11 | +0.77 | +0.44 | +1.06 | -0.32 | +0.03 | -2.40 |
| 2020-09-11 | +0.63 | +1.18 | -0.30 | -0.82 | +0.02 | -1.25 |
| 2021-09-12 | +0.34 | -0.21 | -1.29 | -0.62 | -0.20 | +0.90 |
| 2022-09-13 | +0.67 | +0.19 | +1.41 | -1.22 | +0.83 | +0.88 |
| 2023-09-14 | +0.24 | +0.28 | +0.54 | +0.05 | +0.48 | +0.15 |
| 2024-09-14 | +1.63 | +0.54 | +0.93 | -0.26 | +0.75 | -1.55 |
| 2025-05-16 | +2.38 | +0.37 | +0.53 | -0.13 | +0.40 | -2.41 |

Meaning: an hour that looks steady is not a tested pattern. In the rolling view gold 05:00 turned negative for two windows (to 2020-09 and 2021-09) and then recovered; crude 07:00 and 10:00 are negative in most windows but flip positive in some (07:00 in the windows to 2018-09 and 2023-09; 10:00 to 2021-09, 2022-09 and 2023-09); gold 16:00 (the hour before the 17:00 halt) is positive in 8 of 9 windows but large (1.6 to 2.4% of ADR a night) only in the last two, in a period when gold rose strongly, so part of it is plain drift. Eight or nine of nine years can happen by luck when you look at 46 hours (3 seen, about 1.8 expected). If the trader wants to use one of these, it has to be written down first and checked on dates that were not used to pick it.

## 13. Leading up to announcements
Moves in the 1, 3 and 24 hours BEFORE the release time (24 hours = same clock on the previous session; Mondays and day-after-holiday cases left out of the 24-hour row). Signed = mean move in % of full ADR20, with a simple standard error (SE) = standard deviation divided by the square root of N; ordinary = same clock and window on days with none of these events. Ratios are mean absolute move and mean volume against ordinary. Events: CPI/NFP 08:30 (205 days), FOMC decisions 14:00 (69 days), crude EIA Wednesday 10:30 (416 clean weeks; 32 holiday-week Wednesdays skipped). The hour AFTER each of these is in section 2 (CPI/NFP and EIA; the FOMC hour after is not covered there).

| Market | Event, window | N | Signed mean +- SE | Ordinary +- SE | Abs move (ordinary) | Abs x | Volume x |
|---|---|---|---|---|---|---|---|
| Gold | CPI/NFP 08:30 1h | 205 | -1.6 +- 0.9 | -0.0 +- 0.4 | 2.28 pt $23 (2.84) | 0.80 | 0.91 |
| Gold | CPI/NFP 08:30 3h | 205 | -0.5 +- 1.2 | -0.1 +- 0.5 | 3.04 pt $30 (4.04) | 0.75 | 0.89 |
| Gold | CPI/NFP 08:30 24h | 204 | +5.7 +- 3.6 | +2.7 +- 1.7 | 9 pt $90 (11.9) | 0.75 | 0.97 |
| Gold | FOMC 14:00 1h | 69 | +0.4 +- 1.1 | +0.2 +- 0.3 | 1.52 pt $15 (2.02) | 0.75 | 0.86 |
| Gold | FOMC 14:00 3h | 69 | -0.0 +- 1.6 | +0.1 +- 0.5 | 2.33 pt $23 (4.07) | 0.57 | 0.80 |
| Gold | FOMC 14:00 24h | 67 | +10.8 +- 6.0 | +1.7 +- 1.8 | 7.74 pt $77 (12.1) | 0.64 | 0.76 |
| Gold | 3 sessions before FOMC (close to close) | 64 | -9.1 +- 12.6 | +7.6 +- 2.6 | 21 pt $210 (21.3) | 0.98 | 0.91 |
| Crude | CPI/NFP 08:30 1h | 205 | +0.7 +- 1.0 | -0.2 +- 0.3 | 0.219 pt $22 (0.228) | 0.96 | 1.02 |
| Crude | CPI/NFP 08:30 3h | 205 | -0.3 +- 1.7 | -0.4 +- 0.5 | 0.369 pt $37 (0.374) | 0.99 | 1.03 |
| Crude | CPI/NFP 08:30 24h | 203 | +2.3 +- 5.1 | +1.0 +- 1.7 | 1.16 pt $116 (1.08) | 1.08 | 1.06 |
| Crude | FOMC 14:00 1h | 69 | -3.7 +- 1.6 | +0.3 +- 0.4 | 0.214 pt $21 (0.247) | 0.86 | 0.87 |
| Crude | FOMC 14:00 3h | 69 | -3.4 +- 3.2 | +0.3 +- 0.7 | 0.449 pt $45 (0.518) | 0.87 | 1.04 |
| Crude | FOMC 14:00 24h | 67 | -0.4 +- 8.0 | -0.1 +- 1.8 | 1.13 pt $113 (1.07) | 1.05 | 1.00 |
| Crude | EIA Wed 10:30 (clean weeks) 1h | 416 | -0.0 +- 0.8 | -0.8 +- 0.6 | 0.277 pt $28 (0.387) | 0.72 | 0.80 |
| Crude | EIA Wed 10:30 (clean weeks) 3h | 416 | -0.3 +- 1.3 | -0.3 +- 0.8 | 0.465 pt $47 (0.562) | 0.83 | 0.86 |
| Crude | EIA Wed 10:30 (clean weeks) 24h | 403 | +1.7 +- 3.0 | +1.2 +- 1.9 | 1.04 pt $104 (1.09) | 0.95 | 0.92 |
| Crude | 3 sessions before FOMC (close to close) | 58 | +3.7 +- 12.9 | +4.4 +- 2.8 | 1.63 pt $163 (1.97) | 0.83 | 0.97 |

Meaning: the markets get QUIET before scheduled news, not busy. The hour before CPI/payrolls moves gold only 0.8 times a normal hour at that clock (volume 0.9 times), and the hour before the EIA number moves crude 0.72 times (volume 0.8 times); three hours before is 0.57-0.99 times. The three sessions before a FOMC decision are an ordinary size (0.98 times in gold, 0.83 in crude). On the signed side, nothing stands clear: the two largest readings are gold's 24 hours before FOMC (+10.8 +- 6.0, 1.8 SE; ordinary +1.7) and crude's hour before FOMC (-3.7 +- 1.6 vs +0.3, 2.3 SE, N=69). With 17 rows and three readings each in this table, one or two readings at 2 SE are what luck gives; they are descriptions, not leads. The rule of thumb for the trader: expect small, tight ranges into the number, then the section 2 move after it.

## Part 2 checks and caveats
- Second-way checks (raw bars, plain groupby, no grid): Monday gap up share GC 52.3% vs pipeline 52.6%, CL 52.2% vs 52.3%; median gap GC 0.9 pt vs 0.9 pt, CL 0.10 vs 0.09 pt (385 vs 375 weeks: the raw version keeps weeks with a missing-bar open, the pipeline skips them); pit continuation share GC 50.80% vs 50.82%, CL 48.12% vs 48.10%; gold 16:00 hour mean +0.69% ADR (raw) vs +0.68%, crude +0.42% vs +0.42%.
- The Sunday gap and Monday-vs-Friday arithmetic skip weeks with a contract roll between Friday and the Sunday open (the files are unadjusted).
- Gap fill counts a gap filled when ANY bar trades at Friday's close; it does not say the fill was tradeable or that price stayed there.
- Weekly-open revisits and "closes above it" are partly arithmetic (a week that opened low and rallied closes above its open). They are descriptions, not edges.
- Section 12's year buckets are 12 months from 9 Sept 2016; the ninth is partial (8 months). Hours are not independent of each other or between markets, so the chance count is a rough guide.
- Section 13 compares event windows with all other days at the same clock; ordinary days still contain other releases (10:00 data in gold, other FOMC-adjacent news), so the contrast is plain, not clean. The 24-hour row leaves out Mondays and holiday starts.
- Nothing here was tested as a trade. Look 1795 was logged before any outcome was read.
