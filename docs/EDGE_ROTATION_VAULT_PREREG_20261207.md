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

## 4. Power (approximate, from row 381's standard errors scaled to about 1,640 trading days; redone exactly at the check stage from trade counts only)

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
