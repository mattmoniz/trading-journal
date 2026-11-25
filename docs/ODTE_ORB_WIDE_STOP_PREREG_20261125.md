# Preregistration: ODTE_ORB Wide-Range Stop Comparison (EXPLORE)

- **Date:** 2026-11-25
- **Job:** Hydrogen J102 (Part B)
- **Kind:** EXPLORE (1 ledger look)
- **Family:** `odte_orb_wide_stop`
- **Register Row:** 186
- **Claim Slug:** `odte_orb_wide_stop_20261125`
- **Script:** `scripts/vx_flow/odte_orb_stop_test.py`

## Question
On wide-range days, the 30-min opening range (`09:30-09:59` ET) exceeds ~249 pts so the $500 daily loss cap skips `ODTE_ORB` trades (`docs/ODTE_ORB_SIM1_FORWARD_PREREG_20261125.md`). Compare two tighter stop rules against the designed stop on historical flagged days (this is evidence for a possible user-approved amendment only; the live Sim1 forward test stays frozen).

## Frozen Rules & Data Window
- **Non-sealed window only:** `2023-03-01 .. 2025-05-16` (pre-seal explore) and `2026-06-15 .. 2026-11-24` (post-seal, prior to 2026-11-25 go-live). The sealed window `2025-05-17 .. 2026-06-14` and live forward dates `>= 2026-11-25` are strictly excluded.
- **Flagged Days:** Prior-close `VIX1D / VIX` in the top third (`pct >= 2/3`) of its trailing 60 dates (`iv_daily_history`, strictly causal).
- **Session & Entry:** RTH only (`09:30-15:55` ET), single contract per day. Opening range = high/low of `09:30-09:59` ET. From `10:00` to `15:30` ET, first completed 1-min bar close > `OR_high` (LONG) or < `OR_low` (SHORT) enters at next bar open. Flatten at `15:55` ET. Max 2 tries/day (Try 2 only after Try 1 is STOPPED).
- **Cost & Sizing:** 1 MNQ, $2.00/pt, $2.00 round-trip commission (`hr-005`).
- **$500 Daily Loss Cap (all arms):** Before entering try `j`, if `day_realized_usd + (-stop_dist_pts * 2.0 - 2.0) < -500.0`, skip the try (`SKIPPED_CAP`).
- **Three Arms:**
  - **V0 (Designed):** Stop at opposite side of OR (`OR_low` for LONG, `OR_high` for SHORT).
  - **V1 (OR Midpoint):** Stop at `(OR_high + OR_low) / 2`.
  - **V2 (ATR-scaled rolling, `hr-003`):** Stop distance = `0.5 * rolling_20d_median_rth_range` (strictly prior 20 RTH sessions via `shift(1).rolling(20).median()`), placed `stop_dist` from entry.

## Metrics & Decision Criteria (3 Buckets)
Over all flagged days (assigning $0 on skipped/no-breakout days so day counts match): `flagged_days`, `days_traded`, `days_skipped_cap`, `trades_taken`, `net $`, `$/trade`, `$/flagged_day`, `worst_day $`, `max_DD $`, `H1 / H2` halves, and **day-block bootstrap CI90** (5-day blocks, 5000 resamples) of `(V1 - V0)` and `(V2 - V0)` in `$/flagged_day`.
- **WORKS:** An alternative arm (`V1` or `V2`) has positive net $/flagged_day AND its `$/flagged_day` CI90 vs `V0` lower bound > 0, consistent across both halves (`H1 > 0` and `H2 > 0`).
- **DOESN'T WORK:** Both alternatives have negative net $/flagged_day OR CI90 vs `V0` upper bound < 0.
- **CAN'T TELL YET:** CI90 vs `V0` straddles 0 or halves disagree.
