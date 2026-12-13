# Loser-chart eye check: three things visible before entry (prereg)

**Frozen 2026-12-11 21:33 EST**, before any number below was computed.

## Why
After looking at 24 of the 100 loser charts (`scratch/tape_state/trade_examples/losers`), Claude saw three recurring pictures. The user asked "how do we change the logic to say: this isn't a good spot". Loser charts alone can't answer that, because the same picture may be just as common in winners. So each picture is scored over ALL morning trades, winners included.

## Population
- Row 457 S trades: X_T1 1:1 base-hit exit, RTH entries 09:35-11:30.
- Built with `trade_examples_export.load_pool()` (`morn`), with trade dates **before 2025-05-17**, so the sealed window is excluded.
- Every feature uses only minute bars that closed before the entry minute (cv-118).

## Three features (wd = trade side, +1 long / -1 short)
1. **Stretch**: how far price ran our way in the 15 min before entry, as wd·(close[a-1] − close[a-16]) / ADR20. High means we got in after the move had already happened.
2. **With / against the morning**: wd·(close[a-1] − RTH open) / ADR20. Negative means the trade goes against the morning's move so far.
3. **Where in the day's range**: our-side position in the RTH range so far. 1 means buying at the session high or selling at the session low. 0 means buying at the low or selling at the high.

## Read
- For each feature, split into terciles and report n, stop %, and mean net pts per trade.
- Test statistic: the mean net of the top tercile minus the bottom tercile, with a day-blocked bootstrap 90% CI.
- Holm across 3 at alpha 0.10. "Separates" needs the Holm-adjusted p ≤ 0.10, with the CI excluding 0.
- One look. Describe only, no live wiring.
- A pass means only a candidate filter for a fresh prereg on unseen years. It never changes anything directly.
- A null means the "obvious" picture in the losers shows up just as often in the winners.
