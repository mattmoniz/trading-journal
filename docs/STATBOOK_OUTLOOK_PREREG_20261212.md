# Stat book DAY OUTLOOK: pre-registration (register row 476)

Frozen 2026-12-12 21:20 ET, before any outcome is read. User: "Maybe the build should give context as to likely the day will proceed given the stats" / "Yes build it".
Parent: the stat book (row 475, `docs/STATBOOK_PREREG_20261212.md`). Script: `scripts/statbook/outlook.py`. Informational only: no gate, size, order or Sim1 row reads it.

## 1. What it says
At two checkpoints of each NQ RTH session it finds the past days that matched today on a short list of readings, all at once, and reports how those days went next to how ALL prior days went.

| Checkpoint | Known at | Readings matched, most important first (dropped from the END until at least MIN_N days match) |
|---|---|---|
| `open` | 09:30 (RTH open price) | open vs overnight range (above / inside / below); overnight range third; gap (none / up mid / up big / down mid / down big); open vs yesterday's range (above PDH / inside / below PDL); VIX group |
| `ib` | 10:30 (first hour done, bars 09:30-10:29) | IB width third; where the 10:29 close sits in the IB (top / middle / bottom third); then the `open` list in the same order |

- MIN_N = 30 matched days (above the N >= 20 floor, hr-008). The card names the readings it matched on and the ones it had to drop.
- Thirds are causal: each value against the PRIOR 252 full sessions of the same table (`pct_vs`, share strictly below; hr-003). Gap size third = |open - yesterday's close| / ADR20; 'none' = lowest third, then sign x (middle / top third).
- Matching pool: full, non-sealed NQ sessions strictly BEFORE the day (2010 on; vault on the user's 2026-12-12 go for the stat book). The same feature function builds history and today (hr-022).

## 2. Outcomes reported (rest of RTH after the checkpoint)
- Day type: RTH range / ADR20 against the prior 252 sessions -> quiet (bottom third) / normal / big (top third). Both checkpoints.
- More range from here: final RTH range minus range so far, in ADR20 (median, 25-75 %), shown in points with today's ADR20.
- `open`: ONH touched, ONL touched (open inside only), PDH / PDL touched, gap filled (yesterday's close touched), close above the open.
- `ib`: IB break (up only / down only / both / neither), the day's high made in the IB, the day's low made in the IB, gap filled after 10:30 (if still open), close above the 10:29 close.
- A line 'leans' when |p - base| > 2 x sqrt(base (1 - base) / n): display wording only, not a test.

## 3. Historical check (one EXPLORE look, logged before the run)
Walk-forward: every full non-sealed NQ day from 2017-01-03 on gets the outlook built only from days before it.
- PRIMARY (both checkpoints): day-type Brier score (3 classes) of the outlook vs the base rate (the same prior days' class shares). Per-day difference base - outlook; 90 % stationary-block CI (`validate.block_ci`). PASS = lower bound > 0 at a checkpoint.
- SECONDARY (reported, each with its CI, none gating): IB-break class Brier (ib), high-in-IB and low-in-IB (ib), gap fill (both), ONH / ONL touch (open), close-up (both: the DIRECTION CONTROL, expected to show no skill; skill there = a bug to chase, not an edge).
- Also by era (2017-22 / 2023 on) for the primary.

## 4. Forward grading (the reason it exists)
- Every live outlook is frozen the first time it is written for (date, checkpoint) in table `statbook_outlook` (INSERT ... ON CONFLICT DO NOTHING) and graded nightly from the same bar source.
- The card shows the running Brier skill vs base rate per checkpoint from day 1, labelled EARLY under 40 graded days.
- First forward read at 40 graded days per checkpoint, then every 20; same rule as section 3.

## 5. Next-step tree
- Historical PRIMARY passes at a checkpoint: show its day-type line as the headline of the outlook. Fails: show it as "no better than usual" and keep it out of the narrative.
- A secondary that shows skill in history: may appear in the narrative, marked 'history only' until forward agrees.
- Forward at 60 graded days with the CI wholly below 0 for a line: drop that line from the narrative (not from the record).
- 11:30 and 13:00 checkpoints: added after the first two are live, under an addendum here.
- Retire nothing on this alone; a line with real skill can become its own trade-rule test (targets sized to the range left, skip rules) under its own prereg.

## Addendum A (2026-12-12 21:25 ET, before the walk-forward; only outcome-blind code counts and unconditional base rates had been printed)
- `open vs overnight range (above / inside / below)` is replaced by **where the open sits in the overnight range (bottom / middle / top third)**:
  3,769 of 3,778 NQ opens are inside the overnight range (it runs to 09:29), so the old reading could not separate days. Below / above count as
  bottom / top third. Its place in the matching order is unchanged. The ONH / ONL touch outcomes are unchanged.
