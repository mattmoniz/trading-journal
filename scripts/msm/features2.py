"""Step 2 feature library (docs/MARKET_STATE_MODEL_PLAN_20261116.md section 5, groups C1-C6; methods docs/MSM_METHODS_REFERENCE_20261116.md). ONE implementation for research and (later) live.
Every input uses only data strictly before the decision time t: minute bars whose minute CLOSED by t (start + 60 <= t), ticks with sec < t, prior sessions, and calendar facts known in advance. Reads no outcome.
Distances are in 'sigma-60 units': points / (price x sigma_t x sqrt(60)) with sigma_t the EWMA (span from scratch/msm/events/params.json) of 1-minute log returns at t.
Not included (stated): dayState.js / rotation legs (JavaScript; re-implementing them here would break hr-022), depth (C7, forward-only add-on).
Usage: scratch/.venv/bin/python scripts/msm/features2.py [--workers 8] -> scratch/msm/features/step2_rth.parquet"""
import os, sys, json, argparse, datetime
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'amt_tell_live'))
import store
from barbuilder import SessionBars
ROOT = store.ROOT; RA, RB = store.RTH_OPEN_S, store.RTH_CLOSE_S; TICK = 0.25
GROUPS = {
    'C1_price': ['p_r5', 'p_r30', 'p_r120', 'p_pos1', 'p_pos5', 'p_pos20', 'p_eff30', 'p_eff120'],
    'C2_vol': ['v_sigfast_ratio', 'v_garch', 'v_pace30'],
    'C3_flow': ['f_imb1', 'f_imb5', 'f_imb30', 'f_vpin', 'f_kyle30', 'f_kyle120', 'f_absorb30', 'f_hawkes10', 'f_hawkes60'],
    'C4_struct': ['s_pdh', 's_pdl', 's_pdc', 's_pvah', 's_pval', 's_ppoc', 's_onh', 's_onl', 's_or5h', 's_or5l', 's_ibh', 's_ibl', 's_vwap', 's_pwh', 's_pwl', 's_touched', 's_on_pos', 's_on_imb', 's_open_vs_va'],
    'C5_clock': ['n_to_next', 'n_since_last', 'n_fomc_day'],
    'C6_es': ['e_r5', 'e_r30', 'e_div5', 'e_div30', 'e_div30s', 'e_imb30'],
}
ALL = [c for g in GROUPS.values() for c in g]


def ewma_sigma(r, span, v0):
    lam = 1 - 2 / (span + 1); out = np.empty(len(r)); v = v0
    for i, x in enumerate(r): v = lam * v + (1 - lam) * x * x; out[i] = np.sqrt(v)       # INCLUDING return i (known at the close of minute i)
    return out


def daily_table(mn):
    """Per trade date: RTH high / low / close / volume / open, Globex (pre-09:30) high / low / buy / sell / volume, VWAP not needed here. From the minute layer."""
    rows = []
    for d, g in mn.groupby('date', sort=True):
        r = g[(g.sec >= RA) & (g.sec < RB)]; o = g[g.sec < RA]
        rows.append(dict(date=d, rth_h=r.h.max() if len(r) else np.nan, rth_l=r.l.min() if len(r) else np.nan, rth_c=r.c.iloc[-1] if len(r) else np.nan, rth_v=r.v.sum(), code=g.code.iloc[0],
                         on_h=o.h.max() if len(o) else np.nan, on_l=o.l.min() if len(o) else np.nan, on_buy=o.buy.sum(), on_sell=o.sell.sum(), on_v=o.v.sum()))
    return pd.DataFrame(rows).set_index('date')


def hawkes(ts, t, tau):
    w = ts[(ts < t) & (ts >= t - 10 * tau)]; return float(np.exp(-(t - w) / tau).sum())


def vpin(sec, size, side, t, bucket_v, n=50):
    """VPIN with exact aggressor signs (methods section 7): equal-volume buckets of bucket_v contracts walking BACK from t; mean |buy - sell| / bucket_v over the last n complete buckets."""
    m = sec < t; sz = size[m][::-1].astype(float); sd = side[m][::-1]
    cum = np.cumsum(sz); need = bucket_v * n
    if len(cum) == 0 or cum[-1] < need: return np.nan
    k = np.searchsorted(cum, need) + 1; sz, sd, cum = sz[:k], sd[:k], cum[:k]
    b = np.minimum((cum - 1e-9) // bucket_v, n - 1).astype(int)        # bucket index of each trade (a trade straddling a boundary is assigned to the bucket of its last contract; documented approximation)
    imb = np.zeros(n); np.add.at(imb, b, sd * sz)
    return float(np.mean(np.abs(imb)) / bucket_v)


def kyle(mb, t, minutes):
    w = mb[(mb.sec + 60 <= t) & (mb.sec >= t - 60 * minutes)]
    if len(w) < 10: return np.nan
    x = (w.buy - w.sell).values.astype(float); y = (w.c - w.o).values.astype(float)
    if np.var(x) <= 0: return np.nan
    return float(np.cov(x, y, bias=True)[0, 1] / np.var(x) * 100)      # points per 100 signed contracts
