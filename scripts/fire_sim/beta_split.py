"""Direction check for any book (Opus 3-day review E1, user go 2026-11-28): a result made on a falling window can be short beta,
not skill. One helper (hr-022) used by setup_capture_arming.evaluate_arm, the B0 card (unified_account.py) and any promotion.
Session move = last close - first open of the CME session (eff_d) from NQ 1-min bars (va_ib_regime.bars_dict_by_eff_day)."""
import numpy as np


def nq_session_moves(bars_by_day):
    """{eff_d: last close - first open in points}."""
    return {d: float(b['close'][-1] - b['open'][0]) for d, b in bars_by_day.items() if len(b['close'])}


def up_down_split(daily_pnl, moves):
    """daily_pnl: pandas Series indexed by eff_d. Returns corr, beta ($/pt), up/down-day totals and counts, beta-adjusted total.
    Promotion rule (decision alpha_gate_up_down_split_20261127): both up_total and down_total of a DELTA series must be > 0."""
    days = [d for d in daily_pnl.index if d in moves and np.isfinite(moves[d])]
    if len(days) < 3:
        return {'n_days': len(days)}
    y = np.array([float(daily_pnl[d]) for d in days])
    x = np.array([moves[d] for d in days])
    beta = float(np.polyfit(x, y, 1)[0]) if np.std(x) > 0 else 0.0
    corr = float(np.corrcoef(x, y)[0, 1]) if np.std(x) > 0 and np.std(y) > 0 else 0.0
    up, dn = x > 0, x <= 0
    return {'n_days': len(days), 'corr': round(corr, 3), 'beta_usd_per_pt': round(beta, 4),
            'up_days': int(up.sum()), 'up_total': round(float(y[up].sum()), 2),
            'down_days': int(dn.sum()), 'down_total': round(float(y[dn].sum()), 2),
            'nq_net_pts': round(float(x.sum()), 2), 'beta_adjusted_total': round(float(y.sum() - beta * x.sum()), 2)}


def passes_both_directions(split):
    return bool(split.get('up_total', 0) > 0 and split.get('down_total', 0) > 0)
