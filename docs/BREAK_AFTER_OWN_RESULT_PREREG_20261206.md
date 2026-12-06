# Break and run the day after its own winning day: plan written before the rule is measured (register row 351)

Written 2026-12-06, after 13:41 ET. Family `break_after_own_result_20261206`. Script `scripts/edge_plan/break_after_own_result.py`.

User, 2026-12-06: "How do i prevent $9800 in drawdown? ... Do you just let the setup trade through it?", then, on the lead below,
"What donyou think". Standing word: "Keep testing which ever setups you think have something".

## 1. Where the lead comes from (already seen; look 995)

Describing the break book's drawdown (row 347 addendum) showed that its P&L pulls back: one session against the next -0.111 on
2,114 sessions of NQ 2016-11-18..2025-05-16, and the real drawdown is shallower than shuffled order gives. That was found after the
fact, on the window the trade was chosen on. So **NQ on these years cannot confirm anything here**; it can only say whether the
lead is steady enough (halves, years) and large enough as a rule to deserve a look at years it has not seen. None of the 80 sorting
inputs used the trade's own previous result.

## 2. The rule (frozen)

For every session with at least one break trade: PREV = the break book's net P&L on the last earlier session that had a break
trade. "After a winning day" = PREV above zero; "after a losing day" = PREV at or below zero. No other cut is tested.

- **Difference:** the session P&L after a losing day minus after a winning day.
- **Skip rule (what a one-contract trader can do):** take no break trade on a session after a winning day. Its gain = the book with
  the rule minus the book as it is (the P&L of the skipped sessions, sign turned), a session.

Dollars on one MNQ at ADR20 910.4 after a 1-point round trip; session P&L = the sum of that session's break trades.

## 3. Data

NQ: the saved break book, 2016-11-18..2025-05-16 (4,007 trades). ES: the break book rebuilt with the house function on the same
dates (3,972 trades; read before in rows 325 and 349), in the same dollars. Nothing after 2025-05-16; no 2010-2016 file.
ES trades the same days as NQ, so ES agreeing is only mild support; ES disagreeing is a real warning (it was right on row 349).

## 4. Counted cells (one EXPLORE look, ledger tests = 4, Holm)

For NQ and for ES: (1) the difference above zero; (2) the skip rule's gain above zero. One-sided, house p (`p_one` through
`older_years_checks.one`; the difference is tested as a weighted session series whose mean is the difference).

Described beside them: halves (split 2021-01-01), 2023-25, each year, a shuffled-order p for the difference, dollars a trade after
a winning / losing day, the share of sessions skipped, and the book with and without the rule (dollars a session and a year, reward
per unit of swing, deepest drawdown). Also described, not a rule: PREV split in three (losing day, win below / above the median of
the previous 60 winning days).

## 5. The bar for asking to open 2010-2016 (frozen)

Ask the user for ONE look at the older years only if ALL hold: on NQ the difference has raw p < 0.05, both halves above zero,
2023-25 above zero, and at least 6 of the 8 full years 2017-2024 above zero; AND on ES the difference is above zero with raw
p < 0.10. Otherwise: parked, no look asked.

## 6. What I expect, said before the run

The NQ difference will be above zero overall (I have in effect seen it: about 19 in 20). Both halves above zero: about 5 in 6.
Six of eight years: about 3 in 5. ES agrees: about 2 in 3. The skip rule's gain above zero on NQ (the skipped sessions LOSE money,
not merely earn less): about 1 in 3. All of section 5 together: a bit under even.

## 7. What each outcome means (next-step tree)

- **Bar met:** the user is asked for ONE look at 2010-2016 with this exact rule (power and odds stated first). Nothing changes on
  Sim1 or the paper log before that holds.
- **Bar not met:** parked (co-025) with the part that failed. The drawdown answer stands as given: room and account choice.
- Either way no other cut of PREV, no streak length, no size-up rule on these years.

## 8. Amendment log

- 2026-12-06 14:03, before the run. Self-test 5 of 5 on made-up numbers: independent sessions show no difference, a built-in pull-back is found by both
  the house p and the shuffled-order p, the two means and the skip rule's gain equal a hand count.
