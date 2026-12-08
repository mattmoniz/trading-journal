# J256 (Hydrogen HIGH, design critique, READ-ONLY): the all-factor break-and-run trade model

Read `docs/BREAK_RUN_MODEL_DESIGN_20261208.md` (row 394, the design), `docs/TRADE_PATH_MAP_PREREG_20261208.md` (row 393, the map it builds on), `scripts/edge_plan/trade_path_map.py`, `scripts/edge_plan/trade_path_map_factors.py`, `scripts/edge_plan/globex_break_run.py` (`trades`), and the house statistics kit `scripts/quant/validate.py`.

Rules: read-only. No edits, no git, no database writes, no server restart, no network, no other agents. Never run a repo script with `--help`. Do NOT read outcome columns (gross, usd, code, mfe*, mae*, reached_*, ran_*) or any summary file: design only.

Answer, each with file:line evidence where it applies, at most 700 words, ranked BLOCKER / SHOULD-FIX / NIT:
1. Lookahead: can any input or any plan's label use information after the entry bar? (factor timestamps, the breakeven move in P3, the half exit in P4, the tuning of the margin)
2. Overfitting: with ~4,000 trades on ~2,100 days, 5 plans and ~70 inputs, is the guard set enough (shallow trees, day-sized leaves, ridge rival, best-fixed-plan yardstick, walk-forward by year)? What would you change (fewer plans, feature grouping, a simpler model first)?
3. The grading: are two counted tests and Holm 0.10 right; is "dollars a day" the right unit; is the best-fixed-plan yardstick fair (chosen on the training window only)?
4. The plan menu: are P1..P4 simulable exactly with the existing walk and placeable by the live order path (breakeven move, half exit with 1 MNQ)? Anything missing that the user's question ("early exits like the one we could have just had") needs?
5. Statistical power: roughly, how big a dollars-a-day improvement could 2019-01..2025-05 detect? Use the map's trade and day counts only, not outcomes.
6. The forward shadow and self-check (section 5): anything that would make it fool itself (optional stopping, drift alarm thresholds, self-adding factors)?
