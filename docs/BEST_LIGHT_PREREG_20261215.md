# "Best light": does a level setup fired only in its best context beat firing it every time the level is touched? (row 588, FROZEN 2026-12-15 17:50 ET)

**The user (2026-12-15):** "I'm just looking to see what holds under the best light and just firing it then versus firing it every time the line is crossed. If a setup or level can perform under the proper context, then I'd rather see it in its best light without curve fitting."

**The honest version of that idea:** choose each setup's best context using OLDER fires only, then score that context on fires it never saw. If the context is real it keeps paying; if it was fitted to noise it falls back to the setup's ordinary result.

**Data:** the two exports of looks 1589 / 1591 (level setup types, cluster primaries, the real-trade filter; replay rows 2023-11..2026-07 + real fires to 2026-12-15), cash hours and overnight kept apart. Context read only from bars before the fire minute.

**Split** (the 2026-10-11/12 boundary, hr-061): CHOOSE on fires before 2026-10-11; SCORE on real fires from 2026-10-13. Tercile cut points come from the CHOOSE rows only.

**Contexts** (the fixed list of looks 1589 / 1591, nothing added): time of day (5 buckets cash, 6 overnight); touches of the level before (0, 1-3, 4+); VWAP side (against, at, with); VIX (<16, 16-20, 20+); thirds of run-away distance, range used and ADR20.

**Rule:** a setup needs 60 CHOOSE fires and 20 SCORE fires. A context is eligible with 25 CHOOSE fires on 10 days and at most 80% of the setup's fires. BEST = the eligible context with the highest day-clustered t in CHOOSE.

**Counted: 2 tests (cash hours, overnight), Holm 0.10.** Pooled over setups on the SCORE fires: dollars a trade in each setup's BEST context minus dollars a trade firing every time. The luck check: the same number from a context picked at random per setup, 2,000 times; p = share of random picks at least as good.
- **PASS needs all of:** uplift > 0; Holm < 0.10; the BEST-context trades positive with a 90% day-clustered range clear of zero.

**Described beside it:** the same on the tick replay dollars (a second pricing method); each setup's picked context and its SCORE result; how many setups' picked context beat their own every-time result; the WORST context (does avoiding it help); the whole family treated as one setup.

**What a result would do:** PASS -> the picked contexts become gated SHADOW variants with a forward count (no orders). NOT SHOWN -> context picking from history does not carry forward for these setups; they are judged as fired.

**Limits said up front:** the SCORE window is 45 days in one regime (ADR about double, nights drifting down); a context that only exists in the old regime cannot score. Pass odds for the evaluation are not moved by this test either way (no level setup is on the order roster).

Script `scripts/edge_plan/best_light.py` (selftest 5/5: a planted context is found and beats the random pick; pure noise does not; cut points never read SCORE rows). Output `scratch/edge_plan/best_light/`.

## Result (2026-12-15 17:57 ET, look 1593): both NOT SHOWN

- **Cash hours (34 setups, 22 with enough unseen fires):** the best context picked on older fires made +$0.18 a trade on unseen fires (90% -4.6..+4.9, 570 trades) against -$1.33 firing every time (1,656 trades). Uplift +$1.51; a context picked at random gives +$0.33 on average and beats +$1.51 about 1 time in 3 (p 0.32). On the tick replay: -$1.67 against -$4.42 (p 0.17).
- The picked contexts averaged about +$20 a trade on the fires they were chosen on and about $0 afterwards. 13 of 22 beat their own every-time result; 12 of 22 were positive.
- **Overnight (7 setups):** -$0.84 a trade in the picked contexts against +$0.39 every time (p 0.58).
- Described: each setup's WORST historical context stayed bad in cash hours (-$5.05 a trade, range clear below zero; -$6.18 against -$4.42 on ticks). Avoiding a setup's worst context carried forward better than chasing its best, but it is not a counted result.
- The stored P&L of cash-hours level fires since 10-13 is about $3 a trade better than the tick replay of the same fires (-$1.33 against -$4.42).

## Row 591: the same question for the remaining setups (written 2026-12-15 18:08 ET, after the descriptive scoreboard, before any context cut)

**The user (2026-12-15 evening):** "look at all the other setups we have that have fired that you have not reviewed and see if there's anything you find there in better light".

**Fires:** every real fire since 2026-07-09 of a setup type that is NOT a level setup (rows 588 / looks 1589, 1591 covered those) and NOT on the blind list (38 hidden-result types from `scripts/lib/blindRegistry.mjs` plus the retest and out-of-balance trial types: never read here). Cluster primaries, filled on the tick replay; dollars = the tick replay (LIVE band). 2,899 fires, 72 types, 29 with 15+ fires.

**Already seen (the scoreboard, descriptive):** the group loses $3.39 a trade (90% -8.7 to +2.0); no type is clear of zero on the whole window.

**Counted, 1 test:** row 588's rule unchanged (same context list, same thresholds: 60 CHOOSE fires before 2026-10-11, 20 SCORE fires from 2026-10-13, best context by day-clustered t, random-context luck check, 2,000 picks), cash-hours and overnight fires together as one family of setups. PASS as in row 588.

**Said before the run:** only a few types have 60 fires before October, so the per-setup test will cover few setups; the whole group treated as one setup is run beside it (described). Also described: an in-sample count of context cells per setup against a shuffle of the same fires; longs against shorts since 2026-10-13 beside the market's own direction.

### Row 591 result (2026-12-15 18:09 ET, look 1596): NOT SHOWN, and mostly not testable

- Only one setup had 60 fires before October (FAILED_AUCTION_LONG): its picked context made -$8.28 a trade on unseen fires against -$4.94 every time.
- In-sample context cells against a shuffle: cash hours 2 good (1.1 expected by luck, p 0.28) and 9 bad (9.4 expected); overnight 1 good (1.1 expected). Nothing beyond luck.
- The group as one setup: cash -$1.09 in the picked context against -$0.07 every time; overnight -$18.67 against -$11.50.
- **Direction explains the last two months.** NQ fell 4,616 points from 2026-10-13 to 2026-12-15. Cash-hours shorts: +$26.91 a trade on down days, -$27.33 on up days. Longs: -$33.94 and +$14.64. AMT_TELL_SHORT +$239 / -$20; RTH_FLUSH_SHORT +$154 / -$171; FAILED_SWEEP_REVERSAL_SHORT +$103 / +$4.
- Blind types (38 hidden-result types plus the retest and out-of-balance trial types) were masked and not read.
