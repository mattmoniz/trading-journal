"""Synthetic checks of scripts/quant/f1_trend.py (no market data read; cv-120 binomial bounds). Run:
scratch/.venv/bin/python scripts/quant/test_f1_trend.py   (log: scratch/quant/f1_trend_selftest.log)"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f1_trend as F  # noqa: E402

RESULTS = []
BASE = {'NQ': 15000.0, 'ES': 4000.0, 'RTY': 2000.0, 'ZN': 120.0, '6E': 1.15}


def check(name, ok, **info):
    RESULTS.append(bool(ok))
    print(json.dumps(dict(test=name, ok=bool(ok), **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in info.items()}), default=str), flush=True)


def make(T=3500, mode='noise', seed=0, rty_from=0):
    """mode: 'noise' (iid, zero mean), 'trend' (persistent regime drift, flips ~every 120 days), 'drift' (constant positive mean)."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range('2010-01-04', periods=T)
    common = rng.normal(0, 0.008, T)
    out = {}
    for m in BASE:
        eps = (common + rng.normal(0, 0.006, T)) if m in ('NQ', 'ES', 'RTY') else rng.normal(0, 0.01, T)
        if mode == 'trend':
            flips = rng.random(T) < 1 / 120
            mu = 0.0015 * np.where(np.cumsum(flips) % 2 == 0, 1.0, -1.0) * rng.choice([-1, 1])
        elif mode == 'drift':
            mu = np.full(T, 0.0006)
        else:
            mu = np.zeros(T)
        r = mu + eps
        r[0] = np.nan
        px = np.cumprod(1 + np.nan_to_num(r))
        df = pd.DataFrame({'ret': r, 'px_ratio': px, 'mark': BASE[m] * px, 'roll': (np.arange(T) % 63 == 62), 'ret_break': False}, index=days)
        df.index.name = 'trade_date'
        if m == 'RTY' and rty_from:
            df = df.iloc[rty_from:].copy(); df.iloc[0, df.columns.get_loc('ret')] = np.nan
            df['px_ratio'] = np.cumprod(1 + np.nan_to_num(df['ret']))
        out[m] = df
    return out


def run(mk, n_pl=300):
    nets, port = F.build(mk)
    _, port_dm = F.build(mk, returns_override=F.demeaned_returns(mk))
    pp, _ = F.portfolio_placebo_p(nets, mk, n=n_pl)
    return F.primary_verdict(port, port_dm, pp, n_trials=1), nets, port


def test_warmup_and_causality():
    mk = make(T=1200, mode='trend', seed=3)
    sig = F.lookback_signals(mk['NQ']['px_ratio'])
    check('s_250 is NaN for the first 250 rows of the window (warm-up inside the window)', sig['s_250'].iloc[:250].isna().all() and sig['s_250'].iloc[250:].notna().all())
    w0 = F.market_weights(mk['NQ'], pd.Series(1, index=mk['NQ'].index))
    df2 = mk['NQ'].copy()
    r = df2['ret'].to_numpy().copy(); r[801:] = -r[801:] * 3
    df2['ret'] = r; df2['px_ratio'] = np.cumprod(1 + np.nan_to_num(r)); df2['mark'] = BASE['NQ'] * df2['px_ratio']
    w1 = F.market_weights(df2, pd.Series(1, index=df2.index))
    check('weights up to row t do not change when returns after t change (causal)', np.allclose(w0.iloc[:801], w1.iloc[:801]))


def test_costs_and_rolls():
    idx = pd.bdate_range('2020-01-01', periods=12)
    df = pd.DataFrame({'ret': [np.nan] + [0.0] * 11, 'mark': 20000.0, 'roll': [False] * 10 + [True, False], 'px_ratio': 1.0, 'ret_break': False}, index=idx)
    w = pd.Series(1.0, index=idx)
    f = F.market_net(df, w, 'NQ', slip_ticks=1.0)
    c = (1.0 + 0.25 * 2.0) / (20000.0 * 2.0)                                     # MNQ: fee/2 $1 + 1 tick $0.50, per $ of notional
    exp = np.zeros(12); exp[0] = c; exp[10] = 2 * c
    check('costs: entry once, nothing while held, one extra round trip on the roll', np.allclose(f['cost'].to_numpy(), exp), got=list(f['cost'].round(8)))


def test_sleeve_split():
    mk = make(T=900, mode='noise', seed=5, rty_from=450)
    nets, _ = F.build(mk)
    raw = {m: F.market_weights(mk[m], pd.Series(1, index=mk[m].index)) for m in ('NQ', 'ES', 'RTY')}
    a = nets['NQ']['w'].iloc[300] / raw['NQ'].iloc[300]
    b = nets['NQ']['w'].iloc[800] / raw['NQ'].iloc[800]
    check('equities = ONE sleeve: 2 members split its risk before RTY exists, 3 after', np.isclose(a, 0.5) and np.isclose(b, 1 / 3), before=float(a), after=float(b))


def test_planted_trend():
    v, _, port = run(make(mode='trend', seed=11))
    _, p252 = F.build(make(mode='trend', seed=11), returns_override=F.demeaned_returns(make(mode='trend', seed=11), window=252))
    import validate as V
    check('the 252-day trailing demean (draft) erases the planted trend: why the control is expanding', V.stationary_boot_p(p252.dropna().to_numpy()) > 0.10,
          p_252=V.stationary_boot_p(p252.dropna().to_numpy()))
    check('planted persistent trend -> PASS (boot, placebo, demeaned, deflated)', v['PASS'], **{k: v[k] for k in ('boot_p', 'placebo_p', 'demeaned_boot_p', 'deflated_sharpe', 'sharpe_annual')})


def test_noise_calibration():
    ps, passes = [], 0
    for s in range(30):
        v, _, _ = run(make(mode='noise', seed=100 + s), n_pl=200)
        ps.append(v['placebo_p']); passes += v['PASS']
    ps = np.array(ps)
    hits = int((ps <= 0.05).sum())
    check('pure noise: placebo p roughly uniform (mean 0.30-0.70; p<=0.05 in <= 5 of 30, binomial bound at alpha 0.05)',
          0.30 <= ps.mean() <= 0.70 and hits <= 5, mean_p=float(ps.mean()), hits=hits)
    check('pure noise: full PASS rule fires in <= 3 of 30 seeds', passes <= 3, passes=passes)


def test_drift_only():
    passes, raw_pos, dm_fail = 0, 0, 0
    for s in range(10):
        v, _, port = run(make(mode='drift', seed=200 + s), n_pl=200)
        passes += v['PASS']; raw_pos += port.mean() > 0; dm_fail += not (v['demeaned_mean'] > 0 and v['demeaned_boot_p'] <= 0.10)
    check('drift-only: the demeaned control alone rejects >= 8 of 10', dm_fail >= 8, demeaned_rejects=dm_fail)
    check('drift-only market (no timing skill): raw trend P&L mostly positive, yet PASS fails (placebo + demeaned controls)',
          raw_pos >= 7 and passes <= 1, raw_positive=raw_pos, passes=passes)


def test_futility_and_matrix():
    x = pd.Series(np.random.default_rng(9).normal(-0.0005, 0.005, 1500))
    check('futility: clearly negative screen (t <= -1) stops', F.futility(x)['STOP'])
    check('futility: a weak positive screen does not stop', not F.futility(-x)['STOP'])
    mk = make(T=1500, mode='trend', seed=4)
    _, port = F.build(mk)
    tm = F.transition_matrix(mk, port)
    states = {r['state'] for r in tm['by_state']}
    check('transition matrix: CALM / STRESSED states and 2x2 transitions, labeled descriptive', states <= {'CALM', 'STRESSED'} and len(states) == 2
          and tm['label'].startswith('DESCRIPTIVE') and sum(r['months'] for r in tm['transitions']) == tm['months'] - 1, months=tm['months'])


if __name__ == '__main__':
    for f in (test_warmup_and_causality, test_costs_and_rolls, test_sleeve_split, test_planted_trend, test_futility_and_matrix,
              test_drift_only, test_noise_calibration):
        f()
    print(json.dumps(dict(summary='PASS' if all(RESULTS) else 'FAIL', passed=int(sum(RESULTS)), total=len(RESULTS))))
    sys.exit(0 if all(RESULTS) else 1)
