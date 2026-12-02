"""Shared delete-a-block jackknife inference core (hr-022).

Factored from scripts/stat_model/next_tests/setup_size_forecast.jackknife_stat
so both setup_size_forecast.py and scripts/fire_sim/seq_scorer.py share the exact
same block-splitting, variance estimator, and t_{G-1} inference.
"""
import numpy as np
from scipy import stats as scipy_stats

JK_G = 20


def jackknife_blocks(n_days, G, first_block_len=None):
    """Split sorted session indices 0..n_days-1 into G contiguous blocks."""
    idx = np.arange(n_days)
    if first_block_len is not None:
        if first_block_len <= 0 or first_block_len >= n_days or G < 2:
            raise ValueError(f'Invalid first_block_len={first_block_len} for n_days={n_days}, G={G}')
        return [idx[:first_block_len]] + np.array_split(idx[first_block_len:], G - 1)
    return np.array_split(idx, G)


def jackknife_from_loo(obs, T_loo, G_eff, require_min_g=8):
    """Compute delete-a-block jackknife SE, t_{G-1}, p-values, 95% CI, MDE, and max influence from LOO estimates."""
    T_loo = np.asarray(T_loo, dtype=np.float64)
    T_mean = float(np.mean(T_loo))
    V = ((G_eff - 1.0) / G_eff) * float(np.sum((T_loo - T_mean) ** 2))
    se = float(np.sqrt(V))
    if not np.isfinite(se) or se == 0.0:
        return dict(
            diff=np.nan, se=np.nan, t=np.nan, p=np.nan, p_one_pos=np.nan, p_one_neg=np.nan,
            lo95=np.nan, hi95=np.nan, mde=np.nan, max_influence=np.nan,
            G=int(G_eff), df=int(G_eff - 1), status='NOT_SHOWN',
        )

    max_inf = float(np.max(np.abs(T_loo - obs)) / se)
    if require_min_g is not None and G_eff < int(require_min_g):
        return dict(
            diff=obs, se=se, t=np.nan, p=np.nan, p_one_pos=np.nan, p_one_neg=np.nan,
            lo95=np.nan, hi95=np.nan, mde=np.nan, max_influence=max_inf,
            G=int(G_eff), df=int(G_eff - 1), status='uncalibrated, no p',
        )

    df_t = G_eff - 1
    t_stat = obs / se
    p = float(2.0 * scipy_stats.t.sf(abs(t_stat), df=df_t))
    p_one_pos = float(scipy_stats.t.sf(t_stat, df=df_t))
    p_one_neg = float(scipy_stats.t.cdf(t_stat, df=df_t))
    t_crit = float(scipy_stats.t.ppf(0.975, df=df_t))
    t_80 = float(scipy_stats.t.ppf(0.80, df=df_t))
    lo95 = obs - t_crit * se
    hi95 = obs + t_crit * se
    mde = (t_crit + t_80) * se
    return dict(
        diff=obs, se=se, t=t_stat, p=p, p_one_pos=p_one_pos, p_one_neg=p_one_neg,
        lo95=lo95, hi95=hi95, mde=mde, max_influence=max_inf,
        G=int(G_eff), df=int(df_t), status='OK',
    )


def jackknife_daily_mean(d, G=JK_G, adaptive_G=True, first_block_len=None, require_min_g=8):
    """Delete-a-block jackknife t_{G-1} inference for the mean of a daily paired difference series d."""
    d = np.asarray(d, dtype=np.float64)
    d = d[np.isfinite(d)]
    n_days = len(d)
    if n_days == 0:
        return dict(
            diff=np.nan, se=np.nan, t=np.nan, p=np.nan, p_one_pos=np.nan, p_one_neg=np.nan,
            lo95=np.nan, hi95=np.nan, mde=np.nan, max_influence=np.nan,
            G=0, df=0, n_days=0, status='NOT_SHOWN',
        )
    obs = float(np.mean(d))
    G_eff = min(int(G), n_days // 5) if adaptive_G else min(int(G), n_days)
    if G_eff < 2:
        return dict(
            diff=obs, se=np.nan, t=np.nan, p=np.nan, p_one_pos=np.nan, p_one_neg=np.nan,
            lo95=np.nan, hi95=np.nan, mde=np.nan, max_influence=np.nan,
            G=int(G_eff), df=0, n_days=int(n_days), status='uncalibrated, no p',
        )
    blocks = jackknife_blocks(n_days, G_eff, first_block_len=first_block_len)
    tot = float(np.sum(d))
    blk_sums = np.array([float(np.sum(d[b])) for b in blocks], dtype=np.float64)
    blk_lens = np.array([len(b) for b in blocks], dtype=np.float64)
    T_loo = (tot - blk_sums) / (n_days - blk_lens)
    res = jackknife_from_loo(obs, T_loo, G_eff, require_min_g=require_min_g)
    res['n_days'] = int(n_days)
    return res
