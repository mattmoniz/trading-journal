# A sharp yen move in Asia hours, then the Nasdaq over the next 1-2 hours (carry-trade unwind) — MAP on 2016-09..2020, ONE frozen check on 2021-01..2025-05-16 — 2026-12-16

Families `yen_leads_nq_map_20261216` (map), `yen_leads_nq_check_20261216` (check). Script `scripts/edge_plan/yen_leads_nq.py`. Written BEFORE any outcome is read. Register row 618.

## Why
The user 2026-12-16 asked which tests are worth running on 6J. Mechanism: funds borrow yen to buy risk (the carry trade). When they cut, they buy yen back first
(the yen jumps) and sell the risk after (August 2024). Row 613 read the other way (a busy NQ push, then the yen) and found no flight to safety; this way round is untested.

## Map (described; reads row 613's saved half-hour table scratch/edge_plan/busy_push_map/points.parquet, 2016-09-09..2020-12-31)
- Signal at a half-hour boundary t in Asia hours (boundaries 18:30..03:00 ET, row 613's block 'asia') and, beside, Europe hours: the 6J move over [t-30, t] in 6J ADR20 (m),
  BIG = |m| above its own clock's prior-250-session 80th (q80) or 95th (q95) percentile of |m| (causal, row 613's columns).
- Outcome: NQ's move from t over the next 60 / 120 minutes (NQ ADR20), traded AGAINST the yen's direction (yen up -> short NQ). Also ES beside.
- Baseline (hr-041, same pass): NQ's mean move at the same clock over all boundaries; excess = trade minus the side x baseline.
- Day-clustered SEs, halves 2016-18 / 2019-20, 5 best days dropped, yen-up vs yen-down sides apart.

## Frozen carry rule (written now)
Of the four cells {q80, q95} x {60, 120} in ASIA hours: carry the one with the largest excess t, ONLY IF its excess t >= 2, both halves' excess > 0, it stays > 0 without the 5 best
days, and yen-up and yen-down sides both > 0. Otherwise NOT SHOWN, no check.

## Frozen check (ONE look, 2021-01-04..2025-05-16, rebuilt with busy_push_map's own load / boundaries / build; nothing later loaded)
The carried cell, NQ, trade net of row 613's cost (2 ticks + 0.5 pt fee, in ADR20). CONFIRMED = net > 0 with day-clustered one-sided p <= 0.05, excess > 0, both halves
(2021-22 / 2023-25) net > 0. LEAN = net > 0, p <= 0.10. Else NOT CONFIRMED (no paper log). VIX9D/VIX context split described beside.

## Result
RUN 2026-12-16 14:11 ET (map look 1657; rehearsal reproduced the carried cell exactly; check look 1658). **NOT CONFIRMED.**
- Map 2016-09..2020, NQ, Asia hours: q80/60 excess +0.0046 (t 2.56, n 3,096), q80/120 +0.0033 (t 1.18), q95/60 +0.0106 (t 2.65, n 816), q95/120 +0.0047; almost all on yen-UP moves
  (q95/60 yen-up +0.025, yen-down -0.006); ES the same; Europe hours nothing. Net after costs negative in every NQ cell (q80/60 -0.0059, t -3.3). Carried NQ/asia/q80/60.
- Check 2021-01..2025-05-16: n 3,548 (986 days); excess -0.0001 (t -0.07), yen-up side 0.0; net -0.0036 (t -2.57, ~-$2 a MNQ); halves net -0.007 / -0.001. The tilt did not persist. No paper log.
