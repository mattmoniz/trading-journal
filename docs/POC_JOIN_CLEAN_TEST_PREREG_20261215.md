# Prereg: POC Rotation Join — Session-Normalized Context & Scaled Larger Rotations (2026-12-15)

Frozen 2026-12-15 13:08 ET, before any outcome is read. Family / claim `poc_join_clean_test_20261215`. Script `scripts/edge_plan/poc_join_clean_test.py`. **8 counted tests** (Holm 0.10 across all 8).

## Why this test exists
Audit of rows 581 and 582 found concrete methodological gaps in the prior tests:
1. Row 581 ranked `V3_USED` and `V4_SPEED` pooled across 24 hours, so the top tercile was 67–73% cash and the bottom tercile was 94–98.5% overnight (a time-of-day confound, not within-session context).
2. Row 581's `V6_TREND` was unsigned (`|close - open| / range`), pooling WITH-trend and AGAINST-trend fires together.
3. Row 581 judged day context on a `0.04 ADR20` stop that stopped out 80.8% of cash fires (choking high-vol days like `V1_IMPLIED`, where the wider ride spread was +0.0405).
4. Row 582's rotation-size ladder (`k = 0.035..0.28`) was statistically significant and monotonic (`k=0.14` Holm 0.034, `k=0.28` Holm 0.053), but failed the `0.05` floor on `(W-L)/n` where 52–87% of trades timed out as `0`, kept `theta` unscaled at ~1–2 pts even for 255-pt legs, and stopped at `k = 0.28` while still climbing.

## Data (in-sample calibration only)
- `V.frame('NQ', 'calib')`: NQ stitched 1-min bars `2016-09-09..2025-05-16`. Held-back months (`2025-05-17+`) are NOT touched.
- Costs: MNQ `$2/pt`, `$2` round trip (`Q.COST = 1.0 pt`), evaluated at ADR 637.9 (primary) and 910.4 (today's scale).

## Part A — Session-Normalized & Directional Day Context (4 counted tests)
- **Population:** Row 318's saved fires (`scratch/edge_plan/good_list_r2b/rides_POC_JOIN.parquet`, 12,784 fires; first 1,000 dropped as warm-up).
- **Outcome `Y_clean`:** Entry at next bar's open, stop `0.12 ADR20` from entry, else mark-to-market at close 120 bars later, in ADR20 units (NaN if 120 bars are not contiguous).
- **Within-session causal ranking:** Each fire's percentile is ranked strictly against the prior 1,500 fires **in the same session** (Cash 09:30–16:00 ET vs Overnight 18:00–09:29 ET), using only bars up to and including the fire bar and prior-day IV closes.
- **4 counted tests** (top vs bottom causal tercile `D = mean(top) - mean(bot)`, two-sided day-blocked bootstrap, 2,000 resamples):
  1. `C1_SIGNED_TREND`: `s * (close - session_open) / range_so_far` (positive = with the session move from 18:00 open).
  2. `C2_USED_WITHIN`: `range_so_far / ADR20` (within-session rank).
  3. `C3_SPEED_WITHIN`: `30-min range / ADR20` (within-session rank).
  4. `C4_IMPLIED_WIDE`: `VXN / 100 / sqrt(252) * entry / ADR20` (within-session rank, judged on `Y_clean`).
- **Survival rule (Part A):** Holm `q < 0.10` (over all 8 tests), same sign of `D` in both halves (`< 2021-01-01` vs `>= 2021-01-01`), good tercile mean > 0 in both halves, and good tercile net USD at ADR 637.9 `>= +$5.00/trade`.
- **Beside (described):** Cash vs Overnight splits, middle tercile, top-5-days share, and `0.04 ADR20 / 60m` + `±0.25 ADR20 / 120m` ride outcomes.

## Part B — Larger Scaled Rotations with Scaled `theta` & Matched Exit (4 counted tests)
- **Detector:** Real `detectSignalEvents(R, 'standard', theta, ..., 'fixed')` via `r2b_js_events.mjs` (hr-022).
- **Ladder:** `k in {0.14, 0.28, 0.42, 0.56}`, with `R = round(k * ADR20, 2)` and `theta = max(theta_base, round(0.05 * R, 2))` where `theta_base` is the causal 60-session median 1-min bar range.
- **Outcome `Y_matched`:** Entry at next bar's open, stop `0.5 * k * ADR20` (half the rotation leg), else mark-to-market at close 120 bars later, in ADR20 units.
- **4 counted tests:** **Cash-session fires** (`09:30–16:00 ET`) for each `k in {0.14, 0.28, 0.42, 0.56}`, two-sided day-blocked bootstrap of `mean(Y_matched) != 0` (2,000 resamples).
- **Survival rule (Part B):** Holm `q < 0.10` (over all 8 tests), same sign in both halves (`< 2021-01-01` vs `>= 2021-01-01`), all 3 chronological thirds positive, top-5-days share `< 50%`, and net USD at ADR 637.9 `>= +$5.00/trade`.
- **Beside (described, hr-002 / cv-033):** Overnight fires, pooled fires, fires/session, win rate, stop-out rate, median trade, 2023–25 alone, and `±0.25 ADR20 / 120m` ride.

## What happens after
- Nothing live changes regardless of result.
- Any survivor is logged as a candidate lead for forward paper tracking (or a held-back check only on the user's explicit go).
- If none survives, POC rotation join's clean-test null is recorded honestly.
