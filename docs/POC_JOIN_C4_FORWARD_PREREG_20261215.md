# Prereg: NQ POC Rotation Join `C4_IMPLIED_WIDE` Forward Shadow Paper Log (2026-12-15)

Frozen 2026-12-15 13:58 ET, before the first forward session (`2026-12-16`). Family / claim `poc_join_c4_forward_20261215`. Script `scripts/edge_plan/poc_join_c4_forward.py`. **No live orders, no active_setups edits, nothing live reads it.**

## Provenance
- **Calibration (Look 1559, `2017-11..2025-05`):** `C4_IMPLIED_WIDE` (top causal tercile of `VXN_expected / ADR20`) survived Holm across 8 tests (`D = +0.01005 ADR20`, `p = 0.003`, Holm `q = 0.024`, halves `+0.0101 / +0.0098`). Cash top tercile: `+$23.17/trade` @ ADR 638 (`+$33.92` @ 910).
- **Held-Back (Sealed Look 1560 + Post-Sealed Look 1561, `2025-05-17..2026-12-14`):** Effect replicated to 98% of history (`D = +0.00987 ADR20`, `p = 0.113`, monotonic `top/mid/bot`). Cash top tercile: `+$10.91/trade` actual (`+$20.77` @ 638, `+$3,490` total, Max DD `-$1,123`). With the 1-open-position (no-overlap) cap: `+$12.66/trade` actual (`+$2,468` total, Max DD `-$1,211`, worst day `-$238`).

## Frozen Forward Rule (unchanged from Looks 1559 / 1560)
- **Detector:** Real `detectSignalEvents(0.0022, 'standard', theta, ..., 'pct')` via `r2b_js_events.mjs` (hr-022).
- **Session:** Cash hours (`09:30–16:00 ET`), **both LONG and SHORT** (both were positive in calibration: `+$24.88` / `+$21.38`).
- **Filter:** `C4_IMPLIED_WIDE = prior_close(VXN) / 100 / sqrt(252) * entry / ADR20` in the **top causal tercile (`pct > 2/3`)**, ranked strictly against the prior `1,500` cash fires.
- **Position cap:** **No-overlap (at most 1 open trade at a time, 120-min hold)**.
- **Exit:** Entry at next bar's open; stop `0.12 × ADR20` from entry, else mark-to-market at close `120` bars later. Net dollars = `2 × (pts − 1.0)` (1 MNQ, `$2/pt`, `$2` RT cost).
- **Forward start:** `2026-12-16` (strictly forward-only). Prior bars (`2022-01-01+`) are loaded solely for ADR20, `theta`, and the 1,500-fire causal rank buffer; no outcomes are logged before `2026-12-16`.

## Nightly Logging & Blindness
- Runs nightly in `scripts/run_daily_calibration.sh` (after `refresh_prices.sh` / `nq_auction_forward.py`).
- Freezes each completed forward session once into `scratch/edge_plan/poc_join_c4_forward/log.parquet` (idempotent; never rewrites a frozen date).
- Publishes **blind counts only** (never a P&L, mean, or win rate) to `public/forward_shadow_counts.json` under key `pocJoinC4Paper`.

## How We Know It Is Positive (The ONE Formal Read)
- **Trigger:** `60` counted forward cash-top non-overlapping trades (~6–7 months) OR `2027-12-31`, whichever comes first.
- **Protocol:** `read` logs a `FORWARD` look first (hr-023) and refuses a second read.
- **Verdict bars:**
  - **POSITIVE (promotion candidate):** one-sided day-blocked bootstrap `p <= 0.05` (`mean(net_usd) > 0`), `mean(net_usd) > 0`, `top5_share < 50%`, and Max DD `< $2,000` (50K prop rail).
  - **TRACKING:** `mean(net_usd) > 0` with `0.05 < p <= 0.25`.
  - **NEGATIVE:** `mean(net_usd) <= 0` (park / retire).

## Promotion & Live-Maintenance Path (User's Word Only)
1. **Promotion:** Only after a POSITIVE forward read AND a 50K seat-book replay (`hr-073`, verifying it improves or preserves pass odds under the live one-position rule) AND the user's explicit go-ahead.
2. **Keeping it live:** Rolling 1,500-fire causal tercile adapts automatically to vol regimes (`hr-003`); live risk guarded by `$1k` DLL (`dllGate.js`), one-position rule, nightly `attest_live_day.py`, and auto-demotion to `SHADOW` if rolling live EV drops below `-$5/trade` over `N >= 30` trades.
