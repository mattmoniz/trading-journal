# Preregistration: Noise-Band Calm-Day Half-Size Tilt (`VIX9D / VIX`) Forward Paper Log

Started: `2026-12-14`
Family / Claim: `noise_band_vix9d_forward_20261214`
Blind counts key (`public/forward_shadow_counts.json`): `noiseBandVix9dPaper`
Status: **Paper forward log only** (no orders, no `active_setups` rows, does NOT alter frozen `noise_band_forward.py`).

## 1. Frozen Strategy Rule (`hr-022`)
Uses the exact same NQ whole-day noise-band trend rule and live Sim1 stop/cap geometry:
- Signal & exits: `noise_band_momentum.grid / features / adr20`
- Intraday stop & daily stop cap: `noise_band_stop.trades` with `stopAdrShare = 0.25` (cash-hours ADR20), `dailyStopOutCap = 2`
- Stitched bar loader & window guard: `noise_band_forward.load_window` (warm-up from `2026-10-15`; refuses any bar before `2026-10-01`)
- Cost model per trade: `$2.00/pt` (`1 MNQ`), `$2.00` round-trip cost (`net_usd_flat = pts_total * 2.0 - n_trades * 2.0`)

## 2. Causal Volatility-Slope Tilt (Prior Close Only)
- Source: CBOE daily closes (`scratch/iv/iv_daily_VIX9D.csv` and `scratch/iv/iv_daily_VIX.csv`, refreshed via `scripts/ingest_cboe_iv.py --db`).
- Ratio: `r9 = vix9d / vix`.
- Strictly causal rolling baseline: `r9_med252 = r9.rolling(252, min_periods=60).median().shift(1)` (only observations strictly prior to `iv_date`).
- Alignment: for each tested session `day >= 2026-12-14`, take the latest `iv_date < day` (`merge_asof(..., allow_exact_matches=False)`).
- Regime & size multiplier:
  - `HIGH`: `r9 > r9_med252` -> `size_mult = 1.0`
  - `LOW` (calm day): `r9 <= r9_med252` -> `size_mult = 0.5`
  - `net_usd_tilted = net_usd_flat * size_mult`
- Staleness guard: if prior IV data is missing or `(day - iv_prior_date).days > 5`, hold the session in `waiting_iv` and retry on subsequent nightly runs (never guess or freeze incomplete data).

## 2b. Quiet-Day Adaptive Stop & Target Shadow Companions (Descriptive Side-by-Side)
Added pre-Day-1 (`2026-12-14`, before any forward session is frozen) to track two quiet-day management variants side-by-side against the `0.25 × ADR20` baseline (descriptive only; does not add counted tests to the primary `VIX9D/VIX` tilt):
- **`vxn_stop` (Forward-Looking Implied-Move Stop):** Same Noise-Band entries, exits, and `MAX_STOPS = 2`, but replaces lagging 20-day `ADR20` in the stop formula with prior-close `VXN` 1-day implied move: `imp_move_pts = prior_rth_close * (vxn_prev / 100) / sqrt(252)` and `vxn_stop_pts = 0.25 * imp_move_pts` (historically `imp_move / ADR20` has median `0.99`, so `0.25` is an uncalibrated 1-for-1 swap that automatically tightens stops on quiet days and widens them on expansion days).
- **`calm_tp` (Calm-Day Profit Target / Stress-Day Ride):** Same `0.25 × ADR20` stop and `MAX_STOPS = 2`, plus a `0.50 × ADR20` profit target on `LOW` (calm) days (`VIX9D/VIX <= med252`) and no fixed target on `HIGH` (stress/expansion) days (conservative tie-break: if stop and target touch on the same 1-minute bar, stop wins).

## 3. Freeze & Pre-Registered Single Read
- Forward start: `2026-12-14`. Completed sessions passing `iv_ok` are frozen into `scratch/edge_plan/noise_band_vix9d_forward/sessions.parquet` at first insert and never rewritten.
- Nightly runs write blind session/trade/regime counts ONLY (`COUNT_KEYS`) atomically to `public/forward_shadow_counts.json` under `noiseBandVix9dPaper`.
- **Single read gate:** `read` is refused until at least `60` NQ forward sessions have been logged OR date `>= 2027-03-31`, whichever comes first, and refused after a first read (`read.json` exists).
- When triggered, `read` logs ONE `FORWARD` look via `node scripts/msm/log_look.mjs` before computing outcomes: compares `tilted` (`1.0x / 0.5x`) vs `flat` (`1.0x`) paired session mean, SD, annualized Sharpe, and `HIGH` vs `LOW` mean difference.
