# Row 383: the "results come back" switches of row 381, ONE look at 2010-2016 across the library

Registered 2026-12-07 18:59 ET, before any 2010-2016 bar is loaded for this question. Family / claim `edge_rotation_vault_20261207`, two counted tests. Scripts `scripts/edge_plan/edge_rotation_books.py` (rebuilds the rule books from bars) and `scripts/edge_plan/edge_rotation_vault.py` (the check and the look).
The user's go, 2026-12-07 after row 381: "Go ahead, run it, design it, and have sonic run it if you think it's capable".

## 1. The question

Row 381 (look 1043, 2016-2025, 56 rules, 127,953 trades): a rule does WORSE right after it has done better than its own usual, and better right after it has done worse, at the one-day and one-week scales (gaps -0.049 and -0.023 in own-spread units, Holm 0.003 / 0.010). That was found on the years the library was searched on. Outside review J239 (code): "the result stands on 2016-2025", no required fix.
**Does the same switch, unchanged, show the same thing on 2010-03-11..2016-09-08?**

## 2. Data

- The library of row 381, rule for rule, REBUILT FROM BARS on 2010-03-11..2016-09-08 by the functions that built the saved 2016-2025 books (imported, not copied; hr-022). NQ one-minute bars, the full-history stitched series (`opening_half_hour_vault.frame('NQ', 'vault')`).
- Before the look, the same builder must rebuild every 2016-2025 book trade for trade (same days, same entry times, same results), and the rebuilt 2016-2025 books must give row 381's six gaps again. A rule that cannot be rebuilt on the older years for a data reason (no outcome involved) is dropped and listed BEFORE the look.
- A rule enters with at least 300 trades on these years (row 381's floor). Each rule's results are divided by its own standard deviation on these years.
- What these years have already been used for: the strong open (row 296), the break trade IB / overnight (row 325), the day after the break trade's own result (row 352: the gap shrank to about a seventh there and was not clear), three first-round cells (row 310's confirm), MOPEN_O (row 317), the afternoon carry-on (row 379). For about 45 rules the years are unopened. **This look reads only the two switches: no rule's own 2010-2016 average is printed, saved in a result file or read.** The per-trade files it writes are not to be opened for another question without a new go.

## 3. Rules (frozen from row 381, same code)

- Switch at scale W = 1 trading day and W = 5 trading days: ON when the rule's mean result over the last W trading days (through yesterday) is above ITS OWN mean over everything before; OFF when below. Read only with at least 1 / 3 trades in the window, at least 60 earlier trades and at least 126 trading days of history (`edge_rotation.state_arrays`).
- Gap per rule = mean of ON trades minus OFF trades (at least 30 of each); pooled with weight n_on x n_off / (n_on + n_off) (`edge_rotation.gap`).
- **Counted (2):** the pooled gap at 1 day and at 1 week, ONE-SIDED in the direction found (below zero: results come back). p = the share of block-bootstrap gaps at or above zero (blocks of 21 trading days, every rule resampled together, 2,000 draws). Holm over the two at 0.05.
- **Verdict:** HELD ON 2010-2016 = gap below zero, Holm p <= 0.05, both halves (split 2013-06-01) below zero. SAME SIDE, NOT CLEAR = gap below zero, otherwise. NOT SHOWN = gap at or above zero.
- **Described, no verdict:** the other four scales (same day, month, quarter, year), two-sided; the counted gaps without BRK:IB_BO and BRK:ON_BO (their 2010-2016 day-after result was already seen in row 352); by year; by family (fixed lists in the script: go-with-the-move rules; cash fades and levels; overnight fades and levels); the gap with the order of the days shuffled; the plain switch on yesterday's result in dollars (one MNQ at today's range, after 3 dollars) for the go-with-the-move rules and for the fades, against taking every trade; a trade-by-trade second count.
- **Amendment slot (before the look only):** if row 382 (times of day and times of year, run on 2016-2025 tonight) gives a SHOWN switch, it is added here as a counted test with Holm over three, by a dated amendment written before the look. Otherwise nothing changes.

## 4. Power (approximate, from row 381's standard errors scaled to about 1,640 trading days; redone at the check stage from the one-sided test's own standard error on 2016-2025, scaled the same way. The older years' trade counts are not known before the look.)

Standard error of the gap about 0.009 (1 day) and 0.0085 (1 week). Chance of HELD by size of the true effect:

| True effect | 1 day | 1 week |
|---|---|---|
| As large as 2016-2025 | about 100% | about 75% |
| Half | about 75% | about 25% |
| A seventh (the break trade's shrink, row 352) | about 12% | about 6% |

So: a clear answer if the one-day effect kept at least half its size; blind to a seventh. A NOT CLEAR on the week scale alone means little.

## 5. What follows

- HELD (1 day): the first thing in this project found on 2016-2025 and seen again on other years in a form that says WHEN a rule pays. Next: the simplest tradable form (a go-with-the-move trade taken only on days after its own losing day) is written as its own registered rule and judged forward on Sim1's two live trades, log-only first; a Sim1 change is the user's call at the Saturday review.
- SAME SIDE, NOT CLEAR: stays a lead, forward tag only.
- NOT SHOWN: parked as "2016-2025 only", like the break trade's version (row 352). The forward on/off journal (row 177) remains the live test of the idea.
- Not to be re-cut on 2010-2016 after the look: another scale, another reference, another floor, a family subset.

## 6. Before the look: the build, and two notes (written 2026-12-07 19:15 ET; no 2010-2016 bar loaded yet)

- **The builder** (`scripts/edge_plan/edge_rotation_books.py`, written by a Sonnet worker to a fixed brief, audited by Claude): every family is built by importing its original builder's functions. On 2016-2025 it gives **56 of 56 rule books identical to the saved ones** (same trades, same days, same entry and exit times, results equal to the last digit; look 1044; 414 seconds). It needs nothing but the bars: no database, no saved input file (the ATR map of the pivot rule is rebuilt from the bars). The worker never loaded an older bar. Claude's one change: the floor on the older years is 300 trades (section 2), where the worker had left 1.
- **Amendment slot: empty.** Row 382 (times of day and times of year, look 1045) showed nothing, so the counted tests stay at two.
- **Bid / ask volume.** Four rules read the bars' bid / ask volume (STRONG_OPEN; BRACKET_BO, STOP_SWEEP, VWAP_RECLAIM). The older bars carry it (row 296's look used it). The look prints, before any result, the share of bars carrying it by year, and the counted gaps are also described without those four rules. The counted version is unchanged whatever that shows.
- **Warm-up.** The saved 2016-2025 books start by themselves 20 sessions into their window (ADR20); the older years start the same way, by the same code. No extra date floor.
- The node workers run the app's current code (value-area profile, POC rotation, pivots): those files are inside the hash lock between the check and the look.
- **Outside review J240** (Hydrogen High, review only, `scratch/hydrogen_queue_reports/J240.md`, landed 19:17; noted here 19:18, still before the look): **"ROW 383: SAFE TO SPEND", no required fix.** Checked by it: nothing from 2010-2016 is loaded before the look is logged and the look cannot run twice; no date floor, database query or saved 2016-2025 input reaches the older build, and every rolling warm-up seeds from the window start as it does on 2016-2025; the one-sided test, Holm and the verdict words match section 3; no rule's own 2010-2016 average is printed or stored. Claude's audit of it: its one factual correction is right (of the four rules named above only STRONG_OPEN and VWAP_RECLAIM read bid / ask volume; BRACKET_BO and STOP_SWEEP do not), so the described "without those four" line drops two rules more than it needs to; it is described only and stays as written. Its three optional points (an atomic write of the result file, a gate on the bar loader, the shorter list) are NOT applied: any edit now would need the whole check again, and none changes a number. The user, 19:15: "You can spend it if its worth it".

## 7. Result (look 1047, run 2026-12-07 19:23 ET on the user's go; check look 1046; written 19:27)

Check first (2016-2025 only): the rebuilt books gave row 381's six gaps again to the last digit, and the three family gaps and the dollar lines of row 381 as well. Power from the check: 1 day 100% / 78% / 12% (as large / half / a seventh), 1 week 79% / 28% / 6%.
The look: 54 rules with at least 300 trades (BRK:OPP_IB and MOPEN_O fall below), 95,561 trades, 1,610 trading days. Second count (trade by trade, explicit windows): equal on both.

| Scale | 2016-2025 | 2010-2016 | 90% range | One-sided p | Holm | Halves | Verdict |
|---|---|---|---|---|---|---|---|
| 1 day | -0.049 | **+0.001** | -0.017 .. +0.015 | 0.47 | 0.94 | -0.011 / +0.010 | **NOT SHOWN** |
| 1 week | -0.023 | **+0.023** | +0.008 .. +0.035 | 0.996 | 0.996 | +0.039 / +0.009 | **NOT SHOWN** (the other way) |

**Reading.** The "results come back" effect is not on 2010-2016. This is a clear no, not a "could not tell": at one day the older estimate sits 5 standard errors from the 2016-2025 size and 2.6 from half of it; the 90% range tops out at about a third of it. At one week the older years lean the OTHER way (a good week followed by better trades; two-sided p 0.01, described). The two periods differ from each other by 4 standard errors at both scales, so this is not one stable effect measured twice with noise: how a rule's results follow its own recent results was different before about 2016 and after.

Described (same look, no verdict; the plan forbids promoting any of it):
- Bars: 2010 carries bid / ask volume on only 2% of its bars (2011-2016: 100%). Without the rules that read it: 1 day +0.002, 1 week +0.023. No change.
- Without the two break books whose older result was already seen (row 352): +0.003 / +0.024. No change.
- By family, 1 day: cash fades and levels +0.005 (26 rules), overnight fades and levels +0.012 (12), go-with-the-move rules -0.046 (15 rules, 3,142 ON / 5,175 OFF trades; no standard error of its own, roughly 1 to 1.5 of them from zero). In dollars for the go-with-the-move rules (one MNQ, today's range, after 3 dollars): after a worse day +$13.50 a trade, after a better day -$1.19, every trade +$7.93. The same side as 2016-2025 (+$23 / -$7 / +$12), smaller. One week: every family the other way (+0.023 / +0.027 / +0.016).
- By year, 1 day: 2010 -0.001, 2011 -0.017, 2012 -0.003, 2013 -0.014, 2014 +0.027, 2015 +0.032, 2016 (to September) -0.024; then 2017-2025 every year below zero (-0.013 to -0.083). One week: 2011-2013 +0.026 to +0.049, 2014-2015 slightly below zero, 2016 +0.019; then 2017-2025 every year below zero.
- Rules below / above zero: 1 day 31 / 22; 1 week 22 / 31. Days shuffled: 0.000 (sd 0.010 / 0.009).
- The other scales, two-sided: same day +0.002, month +0.004, quarter 0.000, year -0.010: nothing.

**What follows (section 5, fixed beforehand).** Parked as "2016-2025 only", like the break trade's version (row 352). No switch is built and nothing on Sim1 changes. The forward on/off journal (row 177) remains the live test of the rotating-edge idea. Not to be re-cut on 2010-2016 (another scale, reference, floor, or the go-with-the-move family on its own).
What remains open, and is a different question from this one: the effect is in every year from 2017 to 2025 and absent before. History cannot say whether that is a lasting change in the market or a long stretch that will end; only data after 2025-05 can (the held-back year needs the user's go and the library built on it; the forward journal costs nothing).
