# What picks the poke-and-fails worth taking? Six readings fixed in advance (2026-12-17, register row 667; explore, SIX counted tests, Holm + a shuffle null)

**Asked:** the user 12-17 'You can use the depth if you know what you're looking for, or some other metric, or volatility, or anything that might help you get in versus not on the setup'.
**Events:** row 666's 1,844 poke-and-fail trades (NQ 2016-09..2025-05, `scratch/edge_plan/on_poke_fail_all_day/events.parquet`, trade unchanged). Their pooled result and the splits row 666 / row 363 already printed (ES joined / refused, time of day, side, down week; row 363's value / CBOT / balance / quick / flow-turn readings) are NOT counted here; ES joined is reported beside as the known reference.
**Depth:** not in the scan (depth exists only from 2026-06; no overlap with these years; row 665 covered it).
**The six readings, each known at the entry and each with its predicted GOOD side written now (the mechanism in brackets):**
1. Poke volume relative to the same minutes' 20-session average: LOW is good (a poke nobody trades is a failed auction).
2. Poke depth past the level / ADR20: SHALLOW is good (a deep poke is a real break).
3. VIX9D / VIX at the prior close: LOW is good (calm term structure; stress makes breaks run).
4. ADR20 / price (the volatility regime): LOW is good (quiet regimes rotate back to value).
5. Overnight range width / ADR20: WIDE is good (a narrow night's edges get blown through, row 322: narrow nights traverse more).
6. Earlier tests of the level in the session (1-min bars within 0.05 ADR20 of it before the poke): FEW is good (repeated tests wear a level down).
**Reading per test:** gross a trade in the predicted-good third minus the predicted-bad third (thirds cut on the events), calendar months resampled (house `diff_boot`), one-sided. Holm over the six at 0.05.
**A gate PASSES** if Holm <= 0.05, both halves (split 2021-01-01) of the gap > 0, and its good third makes money after cost. **Scan null:** the six readings permuted together across events 1,000 times; family p = share of permutations whose largest standardized gap beats the observed largest (must be <= 0.10 for any PASS to stand).
**Then:** a PASS gate gets one held-back 2010-16 look on the user's go before anything is built.
