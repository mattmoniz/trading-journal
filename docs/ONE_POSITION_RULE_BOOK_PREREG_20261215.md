# Prereg: the seat book under the LIVE one-MNQ-position rule (register row 579)

Frozen 2026-12-15 11:29 ET, before any run. Described, in-sample, 0 counted tests. Family / claim `one_position_rule_book_20261215`. Script `scripts/edge_plan/one_position_rule_book.py`.

## Why
User 2026-12-15 (~10:10): "Why cant the two stack?" This morning the strong-open seat held 1 MNQ short and the trend seat's 10:00 short was SKIPPED_BUSY. Since 2026-12-14 every equity seat runs `allowSameDirectionStack: false`, so at most ONE MNQ position is held across seats. The ~30% pass figure (row 570: the five seats, FRESH haircuts, 30.1 / 69.7) comes from row 509's book, which only drops a trade when another seat holds the OPPOSITE side, so same-side stacking is allowed there. This replay asks two things: (1) what the pass odds are under the rule that is actually live; (2) whether allowing stacking would raise them.

## Data and machinery (reused, nothing new)
- Row 509's saved inputs and functions in `scripts/edge_plan/seat_book_today.py`. The sessions are rebuilt with its own calls (`nb_legs_and_oob`, `CE.trades` / `CE.walk`, `vcc_table`, `usd_of`). The gap seat comes from `seat_book_gap.gap_points()`.
- Haircuts are `trimmed_book.FRESH` and the race is `CB.run_race`. NQ 2016-10-10..2025-05-05, 2,132 sessions, already opened.

## Gates (hard stop on failure)
- G1: the rebuilt per-seat dollars under row 509's rule equal the saved `*_usd_drops` columns on every session (max abs diff < 1e-6).
- G2: the five-seat book rebuilt this way equals row 570's FRESH race for `nb+so+vcc+oob+gap`.

## Books compared (FRESH haircuts, the same race)
- A. Row 570 as saved: opposite-side drops only (stacking allowed).
- B. LIVE rule: each seat's entry attempt (each trend-seat leg, the strong open, the ORB, the close rule, the gap seat) is skipped when another seat's KEPT position is open on MNQ at its entry bar. Skipped means lost; there is no re-entry (the live trend seat consumes the event). A seat's own legs never block each other.
  - Conventions: holds as in row 509 (strong open and gap e <= b <= x, others e < b <= x).
  - Same-bar ties are taken in the order gap, strong open, trend, ORB, close rule.
- B2. As B, but the close rule exempt (its MES leg would trade anyway; bound only).
- C. SAME-SIDE stacking (what the user asked for): the same first-come walk as B, but an attempt is skipped only when another seat's kept position holds the OPPOSITE side. One account nets a long against a short, so opposite sides can never both be held.
- C0. Upper bound only (not achievable on one account): no drops at all (the `*_usd_plain` columns + gap).
- Amended 11:29 ET, before any run: C was first written as 'no drops'. It is now same-side stacking because of the netting point; C0 keeps the old definition as an upper bound.

## Reading (frozen)
- The pass / fail numbers of A, B, B2 and C are printed side by side.
- 'Stacking would help' = C minus B pass share >= +2.0 points AND C's fail share rises by less than its pass share. Otherwise 'the live rule costs nothing that matters'.
- If B's pass share is more than 2 points under A's, the ~30% figure quoted to the user is restated as B's.
- Nothing is switched by this result. Any change to the live stacking rule is the user's call (hr-073 trade-prevention family: read the register first).

## Context splits
The race is a whole-book path measure, so the per-trade volatility splits do not apply. Instead, the share of sessions with a busy skip is printed by VXN tercile beside the result.
