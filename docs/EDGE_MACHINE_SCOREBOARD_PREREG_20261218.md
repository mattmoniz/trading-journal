# Edge machine scoreboard (plan section 1b): words only, frozen before any live number is read

**Status: FROZEN 2026-12-18 04:08 ET, before the job's first run.** Build item: the scoreboard owed on the weekly page (docs/EDGE_MACHINE_DESIGN_20261217.md section 1b; the user 2026-12-17: "the point is to make sure that the accounts equity curve is moving up consistently"). Script `scripts/edge_machine/scoreboard.py`. Monitor, not a test: no claim, no verdict, cuts nothing.

## Why words only

Every seat in the live book (noise band, strong open, close rule, opening-range break, gap reversal, break and run) is BLIND (`scripts/lib/blindRegistry.mjs`): each is judged by its own paper log's one registered read. A pooled dollar figure, a percentile or a win count would leak those results. So the job prints one of a few fixed words, the session count and the band definitions, never the live dollars. The user's own Sierra account shows the real equity; this page says only where it sits against what the book should do.

## Inputs (same as the layer C book alarm, docs/EDGE_MACHINE_BOOK_ALARM_PREREG_20261218.md)

- **Live:** pooled day sums of `active_setups.actual_pnl`, origin ACTIVE, the six seat families, closed rows, trade dates from 2026-12-03 to yesterday; every cash session counted (0 on a day with no trade).
- **Expected:** the replay's books (`scratch/edge_machine/replay/books.parquet`, row 651 Q1 one-position walk, today's dollars, 2016-10-10..2025-05-05). FULL = the six seats as backtested; FRESH (marked-down) = each seat cut to its FRESH share (`trimmed_book.cut`, shares `prop_book_brk_stack_winners.FRESH`), as in the replay.

## Bands and words (fixed now)

For n live sessions: 10,000 stationary block-bootstrap draws (mean block 20 sessions, seed 1218) of an n-session sum from each book; band = 10th to 90th percentile.

| Live n-session sum | Word |
|---|---|
| below the FRESH 10th percentile | **BELOW the marked-down band** |
| inside the FRESH band | **INSIDE the marked-down band** (also says whether it is inside the full-backtest band) |
| above the FRESH 90th, not above the FULL 90th | **ABOVE the marked-down band, inside the full-backtest band** |
| above the FULL 90th percentile | **ABOVE the full-backtest band** |

**Drawdown word:** current depth below the live running peak against the 90th percentile of the deepest drawdown inside n-session windows of the FRESH book: **ordinary** or **deep**.

**Minimum:** no word before 10 sessions ("TOO EARLY"). The live share of up weeks is shown only from 13 weeks on (a quarter), beside the books' own up-week share; before that the books' table only.

**Expected-only lines** (no live data): average day / daily swing (sd), share of up weeks and months, for both books, whole sample, described.

## What it cannot say

Ten to sixty sessions cannot separate the two books (the replay: a book reversal shows in ~2.5 months). A word is a description, never a reason to change a seat; seat changes go through each seat's own paper-log read and the layer B / D alarms.
