# J240 (Hydrogen High, REVIEW ONLY, before a one-time look): row 383, the rotation switches on 2010-2016

You are reviewing code BEFORE it is run once on held-back history. Read only. Do NOT run any stage of any script (in particular never `vault`), do NOT load any bar or trade dated before 2016-09-09, do NOT open files named `vault_*` under scratch/, do NOT run any repo script with `--help`, do NOT edit files, no database access. At most 600 words. Give file and line for every finding.

Read:
- docs/EDGE_ROTATION_VAULT_PREREG_20261207.md (the frozen plan)
- scripts/edge_plan/edge_rotation_vault.py (the check and the look)
- scripts/edge_plan/edge_rotation_books.py (rebuilds every rule book from bars by importing the original builders; written by a worker, passed a trade-for-trade parity test on 2016-2025)
- scripts/edge_plan/edge_rotation.py (row 381: `library`, `panel`, `state_arrays`, `gap`, `blocks`, `test`), and the builders that edge_rotation_books.py imports, as far as needed.

Answer each, briefly:
1. ORDER OF EVENTS. In `vault()`, can any 2010-2016 bar be loaded or any outcome computed before the look is logged and the marker written? Is there any path by which `edge_rotation_books.build('vault')` runs without the marker? Can the look run twice?
2. SAME RULE ON OLDER YEARS. Parity was proven on 2016-2025 only. In edge_rotation_books.py and the builders it calls, find anything that would make the 2010-2016 build a DIFFERENT rule or leak later information into it: a date floor or filter fixed to 2016-2025; a saved input file (an ATR map, an events file, a JSON of levels) made from 2016-2025 data and reused; a database query; a parameter fitted on later years being applied as if known; a rolling window that is seeded differently at the start of the older window. Say which of these are harmless.
3. THE TEST. Do `one_sided`, `holm2` and `verdict` implement section 3 of the plan exactly (one-sided below zero, the share of block-bootstrap gaps at or above zero, 21-day blocks, Holm over two at 0.05, HELD needs both halves below zero with the split at 2013-06-01)? Is the percentile-bootstrap p a fair one-sided p here? Is `analyse` on 2010-2016 the same computation as on 2016-2025 apart from the split date?
4. WHAT IS PRINTED. The plan says no rule's own 2010-2016 average is printed or written to the result. Does `analyse` / `show` / the result JSON break that anywhere?
5. CRASH AFTER THE LOOK IS LOGGED. What could fail on the older years that did not fail on 2016-2025 (a rule with no trades, fewer than 300, NaN ADR20 at the start, an empty half, an empty family, a year with no scored trades, a missing column)? Would a crash leave the look spent with no result, and can the stage be re-run safely under the same look?
6. ANYTHING ELSE that could make the 2010-2016 number wrong or unfair in either direction.

End with exactly one of:
`ROW 383: SAFE TO SPEND`
`ROW 383: NOT SAFE: <the required fix>`
then a list `REQUIRED fixes` (or None) and `Optional fixes`.
Write the report to scratch/hydrogen_queue_reports/J240.md.
