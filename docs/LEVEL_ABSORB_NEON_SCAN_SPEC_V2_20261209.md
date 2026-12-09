### Revised Computable Scan Spec (Target: ~1–3 Moments / Week)

Let `sigma = atr1m_pts` (last closed 1-min ATR14), `L*` = candidate level price, `O_t, H_t, L_t, C_t` = signal 500V bar OHLC, `bar_delta = buy_t - sell_t`, `d20_t` = rolling 20-bar `sum(buy - sell) / max(1, sum(vol))`, and `d5_t` = rolling 5-bar `sum(buy - sell) / max(1, sum(vol))`. A moment passes the scan if **all** 10 conditions hold:

1. **Eligible levels (priority order; if multiple qualify on bar `t`, take highest priority, tie-break nearest to `C_t`):** *(unchanged)*
   - Rank 1: `IB high`, `IB low` (only if `et_time >= 10:30:00`).
   - Rank 2: `PD high`, `PD low`, `ON high`, `ON low`.
   - Rank 3: `PD VAH`, `PD VAL`, `PW VAH`, `PW VAL`.
   - Rank 4: `RTH VWAP`, `Day VWAP`.
   - Rank 5: `IB ext 1.5x up/down`, `IB ext 2x up/down` (only if `et_time >= 10:30:00` and `pct_adr20_used >= 70.0`).
   - **Exclude:** `PD mid`, `PD POC`, `IB mid`, `PD 16:00 close`.

2. **Clock, warmup, and news blackout:** *(unchanged)*
   - `09:35:00 <= et_time <= 15:40:00` ET.
   - RTH 500V bar count `m >= 50`.
   - Outside `09:55:00–10:05:00` ET and `13:55:00–14:05:00` ET.

3. **Volatility, bar tempo, and session stretch:** *(unchanged)*
   - Normalized 1m ATR `rho = 10000 * sigma / C_t` in `[5.0, 45.0]` bps.
   - `atr_ratio_to_20d_median` in `[0.55, 1.75]` (when `volatility.ref_sessions >= 5`).
   - Bar tempo z-score of `ln(max(0.1, bar_seconds))` over the last `min(m, 100)` RTH bars in `[-1.50, +1.25]`.
   - `pct_adr20_used <= 125.0` (when `adr20_pts` is not null).

4. **Fresh, unchopped level test (anti-sawing):** *(changed)*
   - `episodes_before_this_one <= 2` for all eligible levels (including `RTH VWAP` and `Day VWAP`).
   - If `episodes_before_this_one >= 1`, `min_since_prev_episode_touch >= 10.0` minutes.
   - Current test episode is fresh: `touch_bars_in_episode <= 6` and `min_in_this_episode <= 6.0` minutes.

5. **No acceptance beyond the level (from episode ticks):** *(unchanged)*
   - `acceptance.share_seconds_beyond <= 0.35`.
   - `acceptance.share_volume_beyond <= 0.35`.
   - `acceptance.max_overshoot_atr <= 0.55`.

6. **2-bar level touch and rejection candle close:** *(unchanged)*
   - **Short (approached from below):**
     - `S_high = max(H_t, H_{t-1})` satisfies `L* - 0.15 * sigma <= S_high <= L* + 0.50 * sigma`.
     - Red close back below the level: `C_t < O_t` and `L* - 0.45 * sigma <= C_t < L*`.
     - Close in lower 45% of bar range: `(C_t - L_t) / max(0.25, H_t - L_t) <= 0.45`.
   - **Long (approached from above):**
     - `S_low = min(L_t, L_{t-1})` satisfies `L* - 0.50 * sigma <= S_low <= L* + 0.15 * sigma`.
     - Green close back above the level: `C_t > O_t` and `L* < C_t <= L* + 0.45 * sigma`.
     - Close in upper 45% of bar range: `(H_t - C_t) / max(0.25, H_t - L_t) <= 0.45`.
   - If both sides qualify on bar `t`, reject both.

7. **Prior one-sided aggression into the level:** *(unchanged)*
   - **Short:** `max(d20_{t-j} for j in 1..8) >= +0.05`.
   - **Long:** `min(d20_{t-j} for j in 1..8) <= -0.05`.

8. **Fresh opposing delta turn on bar `t`:** *(changed)*
   - **Short:** `bar_delta < 0` AND (`d5_t < d5_{t-1}` OR `bar_delta_z <= -0.50`).
   - **Long:** `bar_delta > 0` AND (`d5_t > d5_{t-1}` OR `bar_delta_z >= +0.50`).

9. **Absorption / order-flow sanity check:** *(changed)*
   - `absorption.log_lambda_ratio >= -0.25` OR `large_print_skew.large_bounce_minus_push >= -0.15`.

10. **Stop geometry and deduplication:** *(unchanged)*
    - Stop distance `R = abs(C_t - stop)` satisfies `0.35 * sigma <= R <= 1.25 * sigma`, where `stop = round_0.25(S_high + 0.40 * sigma)` for shorts and `round_0.25(S_low - 0.40 * sigma)` for longs.
    - Suppress duplicate triggers on the same level and direction for the next `10` bars (or until a new episode starts after price moves `>= 1.0 * sigma` away).

---

### Why Each Change Is the Setup (Not Loosening)

- **C8 (replace `d20` zero-cross & `±75 / ±0.75` gate with opposing `bar_delta` + `d5` turn or `±0.50` clock-hour z):** A 20-bar rolling delta cannot realistically cross zero on the very first rejection bar after a `±0.05` push (C7), which made C6+C7+C8 mutually exclusive; requiring opposing bar delta plus a 5-bar delta turn (or `±0.50` z impulse) measures the actual aggression flip on the rejection bar without lagging past the `0.45 * sigma` entry window.
- **C4 (align `RTH VWAP` / `Day VWAP` to `episodes_before_this_one <= 2`):** Because VWAP initializes at the open and is routinely crossed once or twice in the first few minutes, capping it at `<= 1` discarded fresh mid-session VWAP rejections while `<= 2` (with the 10-minute gap and 6-bar/6-minute caps intact) still blocks sawed-up chop.
- **C9 (shift sanity floor from `0.0 / -0.05` to `-0.25 / -0.15`):** Because `lambda_away` divides price move by net signal-bar delta and `large_print_skew` averages across the whole episode (including the push bars), the stricter floor penalized high-delta rejection bars rather than filtering out one-sided breakout flow.
