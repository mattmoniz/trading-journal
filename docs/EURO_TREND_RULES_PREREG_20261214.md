# The two published day-trend rules that passed on NQ, unchanged, on the full-size euro (6E) (register row 518)

Status: FROZEN 2026-12-14 06:47 ET, before any signed outcome.
Family: `euro_trend_rules_20261214`. Script: `scripts/edge_plan/euro_trend_rules.py` (sha256 prefix d46016b83b13666d; the window assert corrected from the Russell's start date before any read), the row 517 wrapper with the
euro's first day (panel vault date 2016-09-16) and the FULL-SIZE spec (the prop firm lists 6E full size only; M6E is not approved).

## 1. Why
Row 517's question on the last prop-list market with bars on disk that these rules have not met (NQ / ES row 500, 503; gold / crude row 510;
Russell row 517). Low prior: the full contract costs 2 x 6.25 + 2 x 2.40 = 17.30 dollars a round trip.

## 2. Rules, window, counted
Exactly row 517 sections 2-4 (`docs/RUSSELL_TREND_RULES_PREREG_20261214.md`), on one 6E: T1 noise band, T2 ATR band; mean net dollars a session,
one-sided, Holm 0.10, both halves (split 2021-01-01). Sessions 2016-10-07..2025-05-16 (2,114), explore years; nothing later read.
Unsigned counts: noise band 1,912 trades (0.9 a session, 60% of sessions), ATR band 942; spread of a session about 183 dollars; finds about
10 dollars a session at 80% power. Self-test 5/5.

## 3. What each result does
PASS / LEAN: Leads card + paper log (it waits: Sierra stopped writing 6E bars on 2026-12-03, on the user), race replay beside the NQ seat.
NOT SHOWN: parked; no variants without a new prereg.

## 4. RESULT (the one look: ledger look 1418, run 2026-12-14 06:47 ET, exit 0)

**Both NOT SHOWN.** One full-size 6E after 17.30 a round trip, 2,114 sessions:
- T1 noise band: -18.44 dollars a session (t -4.99, halves -19.31 / -17.60, 1,912 trades); before cost about -2.9 a session: the
  cost is nearly all of it, and the rule has no edge before cost either.
- T2 ATR band: -0.80 (t -0.22, halves +4.25 / -5.67, 942 trades).
Beside: session correlation with the NQ seats about 0.02-0.08 (the euro does trade on different days), but it loses on them.
Autopsy: a full-size contract's 17.30 round trip against a market whose cash-hours trend is not carried by these rules. Parked.
With row 517 this closes the prop-list markets with bars on disk for these two rules (NQ pass in-sample / not told apart fresh;
ES weak; gold, crude, Russell, euro not shown).
