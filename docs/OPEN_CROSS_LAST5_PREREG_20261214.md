# NQ in the five minutes before the 09:30 opening cross, with the overnight gap (register row 539)

Frozen 2026-12-14 11:40 ET, before any outcome was read. Scripts `scripts/edge_plan/open_cross_last5.py` + `scripts/edge_plan/clock_step.py` (combined sha 9f78257ad908596c, selftest 8/8), family / claim `open_cross_last5_20261214`, ONE EXPLORE look, 1 counted test.

## Why
Market-on-open orders meet in Nasdaq's and NYSE's opening auctions at 09:30: index funds, rebalancers, and overnight news executed at the cross. Nasdaq publishes the imbalance from 09:25. Whoever must fill at the open, or hedges an imbalance they can see, pushes the futures in the minutes before. Gold showed the same shape before its London auction (rows 514 / 536). Row 521 found, on row 519's big-gap days, that the gap stretched FURTHER from 09:25 to 09:30. So the side is fixed in advance: **with the overnight gap**. The 09:25-09:30 slot is empty in the book, and the trade hands over cleanly to the gap seat, which enters against big gaps at 09:30.

## Rule (all causal)
- gap = P[09:25] - the prior cash close (close of the bar that started 15:59 New York on the previous trade date).
- x = sign(gap) x (P[09:30] - P[09:25]) / ADR20. P[T] = close of the bar that started at T-1 minute (row 497's `price_at`, at most 5 minutes old); ADR20 from earlier days only.
- **COUNTED (1 test):** NQ, 2016-11-01..2025-05-16, excluding row 519's gap-reversal days (T1 or T3, from the seat's own `gap_reversal_held_back.book`), because row 521 already saw those. PASS = mean x > 0 and one-sided stationary-bootstrap p <= 0.05.
- Money: 1 MNQ, $2 a round trip; 0.0047 ADR20 at the median range.

## Beside (described, no verdict)
- ES with the same rule (MES, $3.50).
- Row 519's days (already seen).
- Gap-size thirds; gap up vs gap down; halves (before / from 2021); by year.
- The unconditional long step.
- Controls with the gap at that time: 09:15 -> 09:20 and 08:55 -> 09:00.
- 09:30 -> 09:35 on the same side.
- Context splits (standing rule): stress = VIX9D/VIX vs its trailing-250 median; iv level = VXN (NQ) / VIX (ES) vs its trailing-250 median; relative volume = the 15 minutes before 09:25 vs the previous 20 sessions.

## Unsigned counts (read before freezing)
- NQ: 2,124 days, 143 row-519 days excluded, 1,981 counted; median |step| 0.024 ADR20, SD 0.042.
- The test finds 0.0023 ADR20 at 80% power (one-sided 0.05); the cost is 0.0047. Only 4 zero-gap days.
- ES: 1,995 counted days, cost 0.0143.

## Odds and what happens next
About 30% for a statistical PASS. About 10% that it also clears $2 a trade with room to spare. It is most likely on the bigger-gap third, which is beside only.
- **PASS + clears the cost:** a forward paper log the same session; the Leads card; held-back months only on the user's word. A Sim1 seat would need the user's word and a check against the gap seat's 09:30 entry.
- **PASS under the cost:** noted; it describes the open, which may help the gap seat.
- **NOT SHOWN:** parked (null 1).

## RESULT (2026-12-14 11:41 ET, look 1454, `scratch/edge_plan/open_cross_last5/result.json`)
- **COUNTED (NQ, ordinary days, 1,977): NOT SHOWN, and the sign is reversed.** With the gap: −0.0053 ADR20 (t −5.5), 43% winners; −$1.80 gross a micro, −$3.80 net.
- So on ordinary days NQ moves AGAINST the overnight gap in the last five minutes before the cross:
  - gap up −0.0073 (t −5.8, n 1,171); gap down −0.0025 (t −1.5);
  - the unconditional long step is −0.0032 (t −3.3), so part of it is a plain dip into the open.
- **It is fading:** before 2021 −0.0079, from 2021 −0.0029 (t −2.1). By year −0.0098 (2017), −0.0102 (2018), −0.0016 (2021), −0.0040 (2024), +0.0017 (2025).
- Row 519's big-gap days (already seen by row 521): the gap stretches, +0.017 (n 143, t 2.85). The open's pre-cross push goes with the gap only on big-gap days.
- Gap thirds: small −0.0043, mid −0.0044, big −0.0072 (all against). Controls with the gap: 09:15 −0.0010, 08:55 −0.0010. 09:30 -> 09:35: +0.0001.
- ES: −0.0034 (t −3.1), same story.
- Context (described): no cell differs (stress, VXN, volume all −0.005 to −0.006).
- **Verdict:** parked (null 1). The reverse, against the gap into the open, was found after the fact. It is about $1.80 a micro gross (under the $2 cost) and fading, so it is noted, not chased. For the gap seat it supports what row 521 saw: on big gaps the stretch keeps going into 09:30, which is why the 09:30 entry beats earlier ones.
