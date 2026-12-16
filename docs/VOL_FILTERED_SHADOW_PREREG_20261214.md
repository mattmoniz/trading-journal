# Preregistration: Volatility-Filtered Shadow Forward Paper Log (`GLOBEX_FLUSH` & `GRIND_UP`)

Started: `2026-12-14`
Family / Claim: `vol_filtered_shadow_forward_20261214`
Blind counts key (`public/forward_shadow_counts.json`): `volFilteredShadowPaper`
Status: **Shadow forward paper log only** (zero live orders, zero edits to live detectors or Claude's files).

## 1. Purpose
Both `GLOBEX_FLUSH_LONG / _SHORT` and `GRIND_UP_LONG` already fire and resolve in `active_setups` (`SHADOW`). This standalone nightly logger tags each newly resolved trade strictly causally with prior-close CBOE volatility metrics (`VIX`, `VIX9D`, `VXN`) so the volatility-filtered streams accumulate an immutable forward record side-by-side with the unfiltered streams.

## 2. Filtered Arms (Strictly Causal, Prior Close Only)
Source: `scratch/iv/iv_daily_VIX.csv`, `iv_daily_VIX9D.csv`, `iv_daily_VXN.csv` (aligned via `merge_asof(..., allow_exact_matches=False)` with `1 <= (trade_date - iv_prior_date).days <= 5`; rows with stale/missing IV wait in `waiting_iv` and retry the next night).

1. **`globex_flush_calm` (`GLOBEX_FLUSH_LONG`, `GLOBEX_FLUSH_SHORT`):**
   - Filter: `VIX9D / VIX <= trailing 252-day median` (calm nights, `regime == 'LOW'`).
   - Logged alongside unfiltered `GLOBEX_FLUSH` (`HIGH` stress nights logged as `pass_filter = False`).
2. **`grind_up_vix_down` (`GRIND_UP_LONG`, first resolved row per trade_date):**
   - Filter: `vix_prev < vix_ma20_prev` (where `vix_ma20` is the trailing 20-close mean shifted by 1 day, strictly prior).
   - Also records `vxn_prev` and the implied-move stop distance `vxn_stop_pts = 0.25 * entry_price * (vxn_prev / 100) / sqrt(252)` for side-by-side tracking, and compares against unfiltered `GRIND_UP_LONG`.

## 3. Freeze & Single Read
- Forward start: `2026-12-14`. Completed resolved `active_setups` rows passing `iv_ok` are frozen once by `setup_id` into `scratch/edge_plan/vol_filtered_shadow_forward/trades.parquet` and never rewritten.
- Nightly runs write blind counts ONLY (`COUNT_KEYS`) atomically to `public/forward_shadow_counts.json['volFilteredShadowPaper']`.
- **Single read gate:** `read` is refused until at least `40` filtered trades have been logged across the tracked arms OR date `>= 2027-03-31`, whichever comes first, and refused after a first read (`read.json` exists). Logs ONE `FORWARD` look via `scripts/msm/log_look.mjs` before printing outcomes.
