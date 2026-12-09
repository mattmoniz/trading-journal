### Top 3 Reasons Moments Were Passed (What the Scan Must Exclude)

1. **No rejection bar or opposing delta turn on the signal bar:** The prior pre-filter fired while price and delta were still pushing *into* or breaking *through* the level (e.g., green bar with `+22` to `+207` delta pushing into resistance, or red bar with `-62` delta pushing into support, with `d20` still expanding in the push direction).
2. **Chopped, over-tested, or low-conviction levels:** Price had already sawed across the level repeatedly (`episodes_before_this_one` up to `11–13`, especially on VWAP) or lingered on the level for `7+` minutes / `10+` bars with nobody trapped, or the touch was on a non-boundary level (`PD mid`, `POC`, `IB mid`).
3. **Late/chasing entry geometry or abnormal volatility regime:** Either the bounce had already happened 1–2 bars earlier so the signal bar closed `> 0.45 ATR` away from the level (breaking stop/reward geometry), or the tape was in a panic/exhaustion regime (`atr_ratio_to_20d_median > 1.75` or `pct_adr20_used > 125%`).

---

### Computable Scan Spec (Target: ~1–3 Moments / Week)

Let `sigma = atr1m_pts` (last closed 1-min ATR14), `L*` = candidate level price, `O_t, H_t, L_t, C_t` = signal 500V bar OHLC, `d20_t` = rolling 20-bar `sum(buy - sell) / max(1, sum(vol))`, and `bar_delta` = `buy_t - sell_t`. A moment passes the scan if **all** conditions below hold:

1. **Eligible levels (priority order; if multiple qualify on bar `t`, take highest priority, tie-break nearest to `C_t`):**
   - Rank 1: `IB high`, `IB low` (only if `et_time >= 10:30:00`).
   - Rank 2: `PD high`, `PD low`, `ON high`, `ON low`.
   - Rank 3: `PD VAH`, `PD VAL`, `PW VAH`, `PW VAL`.
   - Rank 4: `RTH VWAP`, `Day VWAP`.
   - Rank 5: `IB ext 1.5x up/down`, `IB ext 2x up/down` (only if `et_time >= 10:30:00` and `pct_adr20_used >= 70.0`).
   - **Exclude:** `PD mid`, `PD POC`, `IB mid`, `PD 16:00 close`.

2. **Clock, warmup, and news blackout:**
   - `09:35:00 <= et_time <= 15:40:00` ET.
   - RTH 500V bar count `m >= 50`.
   - Outside `09:55:00–10:05:00` ET and `13:55:00–14:05:00` ET.

3. **Volatility, bar tempo, and session stretch:**
   - Normalized 1m ATR `rho = 10000 * sigma / C_t` in `[5.0, 45.0]` bps.
   - `atr_ratio_to_20d_median` in `[0.55, 1.75]` (when `volatility.ref_sessions >= 5`).
   - Bar tempo z-score of `ln(max(0.1, bar_seconds))` over the last `min(m, 100)` RTH bars in `[-1.50, +1.25]`.
   - `pct_adr20_used <= 125.0` (when `adr20_pts` is not null).

4. **Fresh, unchopped level test (anti-sawing):**
   - `episodes_before_this_one <= 2` for static levels; `episodes_before_this_one <= 1` for `RTH VWAP` and `Day VWAP`.
   - If `episodes_before_this_one >= 1`, `min_since_prev_episode_touch >= 10.0` minutes.
   - Current test episode is fresh: `touch_bars_in_episode <= 6` and `min_in_this_episode <= 6.0` minutes.

5. **No acceptance beyond the level (from episode ticks):**
   - `acceptance.share_seconds_beyond <= 0.35`.
   - `acceptance.share_volume_beyond <= 0.35`.
   - `acceptance.max_overshoot_atr <= 0.55`.

6. **2-bar level touch and rejection candle close:**
   - **Short (approached from below):**
     - `S_high = max(H_t, H_{t-1})` satisfies `L* - 0.15 * sigma <= S_high <= L* + 0.50 * sigma`.
     - Red close back below the level: `C_t < O_t` and `L* - 0.45 * sigma <= C_t < L*`.
     - Close in lower 45% of bar range: `(C_t - L_t) / max(0.25, H_t - L_t) <= 0.45`.
   - **Long (approached from above):**
     - `S_low = min(L_t, L_{t-1})` satisfies `L* - 0.50 * sigma <= S_low <= L* + 0.15 * sigma`.
     - Green close back above the level: `C_t > O_t` and `L* < C_t <= L* + 0.45 * sigma`.
     - Close in upper 45% of bar range: `(H_t - C_t) / max(0.25, H_t - L_t) <= 0.45`.
   - If both sides qualify on bar `t`, reject both.

7. **Prior one-sided aggression into the level:**
   - **Short:** `max(d20_{t-j} for j in 1..8) >= +0.05`.
   - **Long:** `min(d20_{t-j} for j in 1..8) <= -0.05`.

8. **Fresh opposing delta turn on bar `t` (includes near-zero sharp snaps):**
   - **Short:** `d20_t < d20_{t-1}` AND (`bar_delta <= -75` OR `bar_delta_z <= -0.75`) AND (`d20_t < 0.0` OR (`d20_t <= 0.04` AND `d20_{t-1} - d20_t >= 0.015`)).
   - **Long:** `d20_t > d20_{t-1}` AND (`bar_delta >= +75` OR `bar_delta_z >= +0.75`) AND (`d20_t > 0.0` OR (`d20_t >= -0.04` AND `d20_t - d20_{t-1} >= 0.015`)).

9. **Absorption / order-flow sanity check:**
   - `absorption.log_lambda_ratio >= 0.0` OR `large_print_skew.large_bounce_minus_push >= -0.05`.

10. **Stop geometry and deduplication:**
    - Stop distance `R = abs(C_t - stop)` satisfies `0.35 * sigma <= R <= 1.25 * sigma`, where `stop = round_0.25(S_high + 0.40 * sigma)` for shorts and `round_0.25(S_low - 0.40 * sigma)` for longs.
    - Suppress duplicate triggers on the same level and direction for the next `10` bars (or until a new episode starts after price moves `>= 1.0 * sigma` away).
