# Are stack-onto-winners adds worse in a thin book? (2026-12-17, register row 673; FORWARD, pre-registered before the first live add; ONE counted test)

**Asked:** the user 12-17 'Ok' to: stack onto winners (live on Sim1 from tonight's restart) adds with a tight 0.10 ADR20 stop; row 670 says a thin book means a bigger, directionless next move (row 672), which could knock a tight stop out before the winner carries on.
**Why forward:** the stacking history (rows 651-656) ends 2025-05 and the per-second book starts 2026-06: no overlap. Historically ~195 adds a year (1,679 on 2016-2025), so 60 live adds come in about 3-4 months.
**Adds:** public.active_setups rows with stack_entry->>'stacked' = 'true', fired from 2026-12-18, fired 09:45-15:59 ET (the book extract is cash hours only), closed. At 2026-12-17 15:14 there are 0 such rows.
**Reading:** z40 at fired_at = log median(b40 + a40) over the 900 seconds before minus the mean of the same window on the prior 20 depth sessions (>= 10), computed at read time from the nightly extract (no lookahead: only seconds before fired_at).
**Counted test (one), predicted side written now: THIN is WORSE.** Dollars per add (active_setups.actual_pnl), thinner half (z below the median) minus thicker half < 0, sessions resampled 2,000 times, one-sided p <= 0.05. Described: stop-out share thin vs thick.
**Read:** once, at 60 closed RTH adds or 2027-04-30 (script `scripts/edge_plan/stack_add_thin_book_forward.py read`, FORWARD look first). Power: 60 adds with a spread of roughly $100 can only see a large gap (~$50+ an add).
**Then:** THIN BOOK HURTS -> a registered test of a wider stop (or no add) when the book is thin at the add, on the user's word before any change. NOT SHOWN -> keep the add as built.
