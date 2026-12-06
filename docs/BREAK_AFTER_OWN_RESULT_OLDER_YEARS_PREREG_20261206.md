# Break and run the day after its own winning day: the ONE look at 2010-2016, plan written before the look (register row 352)

Written 2026-12-06, after 14:23 ET. Family `break_after_own_result_older_years_20261206`.
Script `scripts/edge_plan/break_after_own_result_vault.py`.

User, 2026-12-06: "I guess i dont wantnto trust a system that had made me $20k and trust it all the way back to zero", then "What do
you think about running it", then, after the power and odds were stated, **"Ok do it"**. That go covers this one look and nothing
else.

## 1. Where this comes from

Row 351 (look 996), NQ 2016-11-18..2025-05-16, one MNQ: break and run earned -47.7 dollars a session after its own winning day
(805 sessions) and +105.9 after a losing day (1,295); difference +153.6 (p 0.0001, both halves, 8 of 8 full years); ES on the same
days +61.6 (p 0.038). The skip rule (no break trade the session after a winning break day) added +18.3 a session (raw p 0.021, a
lean). That window is the one the lead was found on (look 995), so it confirms nothing. The pre-set bar for asking was met.

## 2. Question

Does the same gap show on NQ 2010-03-11..2016-09-08, years on which neither the trade nor this rule was chosen?

## 3. The rule (frozen in row 351, unchanged)

For every session with at least one break trade: PREV = the break book's net P&L on the last earlier session that had a break
trade. "After a winning day" = PREV above zero; "after a losing day" = PREV at or below zero.

- **Difference:** session P&L after a losing day minus after a winning day.
- **Skip rule:** no break trade on a session after a winning day; its gain = the book with the rule minus the book as it is.

Dollars on one MNQ at ADR20 910.4 after a 1-point round trip; session P&L = the sum of that session's break trades. The first
session of the window has no PREV and is left out. The numbers are computed by row 351's own functions (`sessions`, `study`), with
only the window's dates and the half split (2013-06-10, the house split for these years) changed.

## 4. Data

The break book of the house function on NQ 2010-03-11..2016-09-08 (2,987 trades; it must equal the saved book
`scratch/edge_plan/older_years_checks/vault_trades_NQ.parquet` trade for trade before any result is computed). Not read: ES on
these years, any bar after 2025-05-16, any other cut of PREV, a streak length, a size-up rule.

## 5. Counted tests (ONE look, ledger tests = 2, Holm across the two)

1. **The difference is above zero** (the gap is real). One-sided house p (`older_years_checks.one` on the weighted session series).
2. **The skip rule's gain is above zero** (skipping those sessions adds dollars, not only a smoother ride).

For each: **CONFIRMED** = Holm p < 0.05 and both halves above zero; **SAME DIRECTION, UNDER THE BAR** = the estimate is above zero
but not confirmed; **NOT SUPPORTED** = the estimate is at or below zero.

Described beside them: dollars a session and a trade after a winning / losing day, share of sessions up, each year, a
shuffled-order p, the last 20 months (from 2015-01-01), PREV in three groups, the share of sessions skipped, and the book as it is
against the book with the rule (dollars a year, reward per unit of swing, deepest drawdown). Also described: the same three book
figures with the two windows stacked (2010-2016 then 2016-2025). If and only if test 1 is CONFIRMED: the walk-away line of row 347
addendum 2 recomputed for the book with the rule, from the saved session files of this look and row 351 (a description, nothing
installed).

## 6. The guard (cv-111)

`check` runs this script's own path on 2016-2025 and must reproduce row 351's saved figures (sessions, both groups, the
difference, its band and p, the halves, the skip rule, both books, and the saved session file row for row). It writes the hash of
this script and of row 351's script. `vault` refuses without the user's words, refuses if the hash differs, refuses if a result
exists, logs the look first, and stops before any result if the rebuilt book is not the saved book. `recount` afterwards: a plain
loop over the saved trades.

## 7. Power and odds, said before the look

To the user before the go: about 1,620 sessions, standard error about 35 dollars a session on the difference; the 5% test alone
finds the gap about 99 times in 100 if it is as seen, about 7 in 10 if half, about 4 in 10 if a third. Counting two tests with Holm
makes the half-size case nearer 6 in 10; the full-size case is unchanged. The real session count and standard error go in section
9 from the counts-only check.

My odds: the difference CONFIRMED about 3 in 5; same direction but under the bar about 1 in 6; not supported about 1 in 5. (To the
user: holds about 2 in 3, fails about 1 in 3.) The skip rule's gain above zero as an estimate: about even; CONFIRMED: about 1 in 5.
Today's other in-sample lead on this trade (the wider target, p 0.0004) failed its look at these same years; this one differs in
that ES agreed and every year agreed.

## 8. What each outcome means (next-step tree)

- **Difference CONFIRMED and the skip rule's gain above zero:** put to the user as (a) a hidden tag on the break trade's paper log
  (their word; it changes a script the nightly job runs) and (b) a Sim1 change (their go, design and review passes, a flat
  restart). The walk-away line is recomputed with the rule. Nothing is installed without their word.
- **Difference CONFIRMED, skip gain at or below zero here:** the gap is real but the skipped days still earn on these years. The
  rule is then a smoother-ride choice with a stated cost a year, offered only as that.
- **SAME DIRECTION, UNDER THE BAR:** recorded with its size; a forward tag only on the user's word; nothing changes.
- **NOT SUPPORTED:** parked (co-025) with the autopsy: which group moved (the days after a win, or the days after a loss) and by
  how much. The drawdown answer stays: a walk-away line near 12,800, money taken out as it is made, the trade not carried alone.
- Either way: the 2010-2016 look for this family is spent. No other cut of the previous result, no streak length and no size-up
  rule on either window.

## 9. Amendment log

- 2026-12-06 14:26, before the look. `check` (look 998, a reproduction, no new statistic) PASSED 11 of 11: this script's path on
  2016-2025 gives row 351's figures (4,007 trades, 2,100 sessions, -47.7 / +105.9, difference +153.6 with the same band, p and
  halves, skip gain +18.3, both books, and the saved session file row for row). Counts only from the older years: 1,576 sessions
  with a break trade (I had said about 1,620), expected standard error of the difference 36.1 dollars a session. Power restated:
  at one-sided 5% the gap is found about 100 times in 100 if as seen, 68 in 100 if half, 41 in 100 if a third; at Holm's harder
  step (2.5%) 99 / 57 / 29. Odds of section 7 unchanged.
