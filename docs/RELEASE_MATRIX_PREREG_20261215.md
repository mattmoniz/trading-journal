# Report-day rolling matrix (register row 597)

Written 2026-12-15 evening. Family `release_matrix_20261215`. Script `scripts/edge_plan/release_matrix.py` (selftest | history | nightly). Descriptive panel + system drift alarms, not a test.

The user, 2026-12-15: "keep a rolling matrix ... how everything we track and all the instruments are reacting on those days and how they have been historically ... in case the edge changes".

- **History panel:** every row 595 / 596 cell (15 reports + ISM x 9 instruments x 8 windows) in its frozen direction: $ a trade, win share, per year, last 24 events, size ratio vs ordinary days. Data to 2025-05-16 only (already read by looks 1600 / 1602).
- **Gap:** 2025-05-17..2026-12-15 is held back and stays unread until the user says.
- **Forward:** from 2026-12-16, both report paper logs; nightly verdicts only (forward dollars blind until 2027-06-30): HOLDING (betting e-process vs 0, bar 1/0.10) and FADING (forward below the cell's history, `evidence.cusum_vs_zero` / e-process). A FADING verdict on a trial seat or book cell raises `flag_decision` HIGH once.
- **Surface:** `public/release_matrix.json`, a Models-tab card.
