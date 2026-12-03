"""F1 Macro-Unit State & Causal CUSUM Stop / Restart (DESIGN sections 8, 9 B, hr-003).

WARNING (Opus review 2026-12-02, A0 point 2): the mean-referenced CUSUM below (z = (pnl - mu_ref) / sigma, mu_ref = the unit's OWN
trailing mean) never stops a unit that loses STEADILY, because a steady loser's trailing mean tracks its losses. It is kept unchanged ONLY
because frozen rows 248 (screen) and 251 (F1_RIDE_L5 / L10 arms) were registered on it. Any NEW kill switch / stop (row 244 forward arms,
mining cohorts, live rules) must use the zero-referenced one: scripts/mining/evidence.py `cusum_vs_zero` (alive reference in dollars,
zero after costs, winsorised, fast-up SD; calibrated + Hydrogen-reviewed J202) or `run_f1_zero_unit` here (row 251's F1_ZERO arm).

Operates on pooled macro-units:
  - style_group x direction x session (e.g. FADE|LONG|RTH, CONT|SHORT|RTH)
  - pure direction x session (e.g. LONG|RTH, SHORT|RTH)

Implements:
  - Trailing L-session lookback state (L in {5, 10, 20}) for both RIDE (momentum) and
    FADE (reversal) variants.
  - Zero static thresholds (hr-003): standardized session returns
      z_t = (pnl_t - mu_ref_t) / sigma_t
    from trailing 60 active sessions (min_ref=20), with causal CUSUM stop boundary
    h_stop(u, t) derived as the (1 - alpha_stop) stationary-bootstrap quantile of max
    CUSUM excursion over W sessions from the unit's own trailing 60-session returns.
  - Explicit restart rule:
      * 'cusum_sym': symmetric positive CUSUM c_pos >= h_start(u, t) on shadow P&L
      * 'cooldown_pos': min cooldown c_min active sessions + trailing positive shadow window
"""
import numpy as np
import pandas as pd

REF_WINDOW = 60
MIN_REF_SESSIONS = 20
BOOT_HORIZON_W = 20
BOOT_PATHS = 400
BOOT_MEAN_BLOCK = 2.0
EPS = 1e-9


def stationary_bootstrap_cusum_quantile(
    z_hist,
    alpha_stop=0.05,
    w_horizon=BOOT_HORIZON_W,
    burn_in=None,
    n_boot=BOOT_PATHS,
    mean_block=BOOT_MEAN_BLOCK,
    seed=20261202,
):
    """Causal stationary-bootstrap (1 - alpha_stop) quantile of max CUSUM excursion over W sessions.

    Uses steady-state burn-in (default 2 * w_horizon) so h_stop calibrates the continuous-running
    false-stop rate over w_horizon sessions rather than only starting from CUSUM=0.
    """
    z = np.asarray(z_hist, dtype=np.float64)
    z = z[np.isfinite(z)]
    m = len(z)
    if m < 5:
        return float('inf')

    if burn_in is None:
        burn_in = 3 * int(w_horizon)
    total_steps = int(burn_in) + int(w_horizon)

    # Center the empirical residuals under the stationary null
    z_c = z - float(np.mean(z))
    rng = np.random.default_rng(seed)
    p_jump = 1.0 / max(1.0, float(mean_block))

    starts = rng.integers(0, m, size=(n_boot, total_steps))
    jumps = rng.random(size=(n_boot, total_steps)) < p_jump
    idx = np.empty((n_boot, total_steps), dtype=np.int64)
    idx[:, 0] = starts[:, 0]
    for s in range(1, total_steps):
        idx[:, s] = np.where(jumps[:, s], starts[:, s], (idx[:, s - 1] + 1) % m)

    paths = z_c[idx]
    cur = np.zeros(n_boot, dtype=np.float64)
    max_excursions = np.zeros(n_boot, dtype=np.float64)
    for s in range(total_steps):
        cur = np.maximum(0.0, cur + paths[:, s])
        if s >= burn_in:
            max_excursions = np.maximum(max_excursions, cur)
    q_val = float(np.quantile(max_excursions, 1.0 - float(alpha_stop)))
    return max(q_val, EPS)


def run_unit_cusum_rule(
    daily_pnl,
    variant='RIDE',
    lookback=10,
    restart_rule='cusum_sym',
    alpha_stop=0.05,
    alpha_start=0.10,
    c_min=5,
    w_up=7,
    ref_window=REF_WINDOW,
    min_ref=MIN_REF_SESSIONS,
    w_horizon=BOOT_HORIZON_W,
    n_boot=BOOT_PATHS,
    boot_refresh_every=5,
    seed=20261202,
):
    """Causal per-session ON/OFF decisions + telemetry for one unit's active-session P&L series.

    Decision at index t uses strictly prior realized sessions [0 .. t-1] (zero lookahead).
    Returns DataFrame with columns:
      on (bool), z_prev, c_neg, c_pos, h_stop, h_start, trail_mean, stop_triggered, restart_triggered
    """
    p = np.asarray(daily_pnl, dtype=np.float64)
    n = len(p)
    on_arr = np.ones(n, dtype=bool) if variant == 'RIDE' else np.zeros(n, dtype=bool)
    after_arr = np.ones(n, dtype=bool) if variant == 'RIDE' else np.zeros(n, dtype=bool)
    z_arr = np.full(n, np.nan)
    c_neg_arr = np.zeros(n, dtype=np.float64)
    c_pos_arr = np.zeros(n, dtype=np.float64)
    h_stop_arr = np.full(n, np.nan)
    h_start_arr = np.full(n, np.nan)
    trail_arr = np.full(n, np.nan)
    stop_trig = np.zeros(n, dtype=bool)
    restart_trig = np.zeros(n, dtype=bool)

    state_on = (variant == 'RIDE')
    c_neg = 0.0
    c_pos = 0.0
    off_streak = 0
    z_hist = []
    cached_h_stop = float('inf')
    cached_h_start = float('inf')

    for t in range(n):
        # Record causal decision for session t BEFORE seeing p[t]
        on_arr[t] = state_on
        c_neg_arr[t] = c_neg
        c_pos_arr[t] = c_pos
        h_stop_arr[t] = cached_h_stop if np.isfinite(cached_h_stop) else np.nan
        h_start_arr[t] = cached_h_start if np.isfinite(cached_h_start) else np.nan
        if t >= lookback:
            trail_arr[t] = float(np.mean(p[t - lookback:t]))

        # After session t resolves, update causal reference & CUSUM state for t+1
        if not np.isfinite(p[t]):
            continue

        # Standardized return using strictly prior [max(0, t - ref_window) : t]
        if t >= min_ref:
            ref_slice = p[max(0, t - ref_window):t]
            ref_slice = ref_slice[np.isfinite(ref_slice)]
            if len(ref_slice) >= min_ref:
                mu_ref = float(np.mean(ref_slice))
                sd_ref = float(np.std(ref_slice, ddof=1))
                if sd_ref > EPS:
                    z_t = (p[t] - mu_ref) / sd_ref
                    z_arr[t] = z_t
                    z_hist.append(z_t)

                    if len(z_hist) >= min_ref and (len(z_hist) == min_ref or len(z_hist) % boot_refresh_every == 0):
                        tail_z = z_hist[-ref_window:]
                        cached_h_stop = stationary_bootstrap_cusum_quantile(
                            tail_z, alpha_stop=alpha_stop, w_horizon=w_horizon,
                            burn_in=3 * int(w_horizon), n_boot=n_boot, seed=seed + t,
                        )
                        cached_h_start = stationary_bootstrap_cusum_quantile(
                            tail_z, alpha_stop=alpha_start, w_horizon=w_horizon,
                            burn_in=0, n_boot=n_boot, seed=seed + 100000 + t,
                        )

                    c_neg = max(0.0, c_neg - z_t)
                    c_pos = max(0.0, c_pos + z_t)

        # Evaluate state transitions using updated causal state
        trail_ok = (t + 1 >= lookback) and (float(np.mean(p[t + 1 - lookback:t + 1])) > 0.0)
        if variant == 'RIDE':
            if state_on:
                if (t + 1 >= min_ref) and np.isfinite(cached_h_stop) and c_neg >= cached_h_stop:
                    state_on = False
                    off_streak = 0
                    c_neg = 0.0
                    c_pos = 0.0
                    stop_trig[t] = True
            else:
                off_streak += 1
                if restart_rule == 'cusum_sym':
                    if np.isfinite(cached_h_start) and c_pos >= cached_h_start and trail_ok:
                        state_on = True
                        c_neg = 0.0
                        c_pos = 0.0
                        restart_trig[t] = True
                elif restart_rule == 'cooldown_pos':
                    w_ok = (t + 1 >= w_up) and (float(np.mean(p[t + 1 - w_up:t + 1])) > 0.0)
                    if off_streak >= c_min and w_ok:
                        state_on = True
                        c_neg = 0.0
                        c_pos = 0.0
                        restart_trig[t] = True
                else:
                    raise ValueError(f'Unknown restart_rule: {restart_rule}')
        elif variant == 'FADE':
            # FADE (reversal) turns ON after negative downturn excursion and stops once recovery finishes
            if not state_on:
                off_streak += 1
                trail_neg = (t + 1 >= lookback) and (float(np.mean(p[t + 1 - lookback:t + 1])) < 0.0)
                if restart_rule == 'cusum_sym':
                    if np.isfinite(cached_h_start) and c_neg >= cached_h_start and trail_neg:
                        state_on = True
                        c_neg = 0.0
                        c_pos = 0.0
                        restart_trig[t] = True
                elif restart_rule == 'cooldown_pos':
                    if off_streak >= c_min and trail_neg:
                        state_on = True
                        c_neg = 0.0
                        c_pos = 0.0
                        restart_trig[t] = True
                else:
                    raise ValueError(f'Unknown restart_rule: {restart_rule}')
            else:
                if (np.isfinite(cached_h_stop) and c_pos >= cached_h_stop) or trail_ok:
                    state_on = False
                    off_streak = 0
                    c_neg = 0.0
                    c_pos = 0.0
                    stop_trig[t] = True
        else:
            raise ValueError(f'Unknown F1 variant: {variant}')
        after_arr[t] = state_on

    return pd.DataFrame({
        'on': on_arr,
        'state_after': after_arr,
        'z_obs': z_arr,
        'c_neg': c_neg_arr,
        'c_pos': c_pos_arr,
        'h_stop': h_stop_arr,
        'h_start': h_start_arr,
        'trail_mean': trail_arr,
        'stop_triggered': stop_trig,
        'restart_triggered': restart_trig,
    })


def build_f1_macro_masks(fires_df, unit_col='unit_dir', variant='RIDE', lookback=10, restart_rule='cusum_sym', alpha_stop=0.05):
    """Compute causal per-fire boolean ON mask across macro-units in fires_df (sorted by date)."""
    n = len(fires_df)
    if n == 0:
        return np.zeros(0, dtype=bool), {}
    dates = fires_df['date'].astype(str).to_numpy()
    units = fires_df[unit_col].astype(str).to_numpy()
    pnls = fires_df['pnl'].to_numpy(float)

    mask = np.ones(n, dtype=bool)
    unit_logs = {}
    for u in sorted(pd.unique(units)):
        u_idx = np.flatnonzero(units == u)
        s = pd.Series(pnls[u_idx]).groupby(dates[u_idx], sort=True).sum()
        u_days = s.index.to_numpy()
        res = run_unit_cusum_rule(
            s.to_numpy(float),
            variant=variant,
            lookback=lookback,
            restart_rule=restart_rule,
            alpha_stop=alpha_stop,
        )
        day_on = dict(zip(u_days, res['on'].to_numpy(bool)))
        for pos in u_idx:
            mask[pos] = day_on.get(dates[pos], True)
        res['date'] = u_days
        unit_logs[u] = res
    return mask, unit_logs


def run_f1_zero_unit(pnls, sigma_unit, h_stop, h_start, lookback=10):
    """Causal per-fire one-sided CUSUM against ZERO for one unit (prereg row 251).

    Standardizes each fire's net P&L by the outcome-blind scale sigma_unit:
      z_i = pnl_i / sigma_unit
    Stops when c_neg >= h_stop; restarts when c_pos >= h_start and trailing `lookback`
    fires have positive mean P&L (same symmetric restart rule as F1 RIDE).
    Decision at fire i uses strictly prior fires [0 .. i-1] (zero lookahead).
    """
    p = np.asarray(pnls, dtype=np.float64)
    n = len(p)
    on_arr = np.ones(n, dtype=bool)
    after_arr = np.ones(n, dtype=bool)
    z_arr = np.full(n, np.nan)
    c_neg_arr = np.zeros(n, dtype=np.float64)
    c_pos_arr = np.zeros(n, dtype=np.float64)
    stop_trig = np.zeros(n, dtype=bool)
    restart_trig = np.zeros(n, dtype=bool)

    sd = float(sigma_unit)
    if not np.isfinite(sd) or sd <= EPS:
        sd = 1.0

    state_on = True
    c_neg = 0.0
    c_pos = 0.0

    for i in range(n):
        on_arr[i] = state_on
        c_neg_arr[i] = c_neg
        c_pos_arr[i] = c_pos

        if np.isfinite(p[i]):
            z_i = p[i] / sd
            z_arr[i] = z_i
            c_neg = max(0.0, c_neg - z_i)
            c_pos = max(0.0, c_pos + z_i)

            if state_on:
                if np.isfinite(h_stop) and c_neg >= float(h_stop):
                    state_on = False
                    c_neg = 0.0
                    c_pos = 0.0
                    stop_trig[i] = True
            else:
                trail_ok = (i + 1 >= lookback) and (float(np.mean(p[i + 1 - lookback:i + 1])) > 0.0)
                if np.isfinite(h_start) and c_pos >= float(h_start) and trail_ok:
                    state_on = True
                    c_neg = 0.0
                    c_pos = 0.0
                    restart_trig[i] = True
        after_arr[i] = state_on

    return pd.DataFrame({
        'on': on_arr,
        'state_after': after_arr,
        'z_obs': z_arr,
        'c_neg': c_neg_arr,
        'c_pos': c_pos_arr,
        'h_stop': np.full(n, float(h_stop)),
        'h_start': np.full(n, float(h_start)),
        'stop_triggered': stop_trig,
        'restart_triggered': restart_trig,
    })


def build_f1_zero_masks(fires_df, calib, unit_col='unit_dir'):
    """Compute causal per-fire boolean ON mask for F1_ZERO using calibrated thresholds."""
    n = len(fires_df)
    if n == 0:
        return np.zeros(0, dtype=bool), {}
    units = fires_df[unit_col].astype(str).to_numpy()
    pnls = fires_df['pnl'].to_numpy(float)
    dates = fires_df['date'].astype(str).to_numpy()
    h_stop = float(calib['h_stop'])
    h_start = float(calib['h_start'])
    lookback = int(calib.get('lookback', 10))
    sigma_map = calib.get('sigma_blind', {})
    default_sd = float(np.median(list(sigma_map.values()))) if sigma_map else 50.0

    mask = np.ones(n, dtype=bool)
    unit_logs = {}
    for u in sorted(pd.unique(units)):
        u_idx = np.flatnonzero(units == u)
        sd = float(sigma_map.get(u, default_sd))
        res = run_f1_zero_unit(pnls[u_idx], sd, h_stop=h_stop, h_start=h_start, lookback=lookback)
        mask[u_idx] = res['on'].to_numpy(bool)
        res['date'] = dates[u_idx]
        if 'fire_utc' in fires_df.columns:
            res['fire_utc'] = fires_df['fire_utc'].iloc[u_idx].to_numpy()
        unit_logs[u] = res
    return mask, unit_logs
