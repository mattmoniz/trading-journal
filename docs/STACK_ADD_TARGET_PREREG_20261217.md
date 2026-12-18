# A profit target on the stacked add (stack onto winners): 50K race (2026-12-17, register row 656; described, 0 counted tests)

**Asked:** the user 12-17: 'And would results improve if you change the target on the add'.

**Book:** row 651's Q3 book (the rule being built: six seats incl. down-week break and run; same-side stacks only onto WINNING holders; when a holder is up >= 0.10 ADR20 the add's stop is 0.10 ADR20 from its entry), row 651's own `walk()` reproduced with one change: every stacked add also gets a TARGET T x ADR20 from its own entry, filled at the target (the stop is checked first when both are touched in one bar; the stop fills at the bar's open if it gapped past, cv-030). The holders are untouched.
T in {0.10, 0.15, 0.20, 0.30, 0.50}; NONE = row 651's Q3 (gate: must reproduce 33.1% / 66.8%).

**Reading:** a target HELPS if FRESH pass >= Q3 + 1.0 point and fail <= Q3. Print the adds' dollars a trade, the share that hit the target, and the halves. Explore, in-sample (2016-10..2025-05), the sealed window never loaded. Nothing changes live from this; a target worth having is offered to the user.
