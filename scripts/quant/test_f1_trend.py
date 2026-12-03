"""Synthetic checks of scripts/quant/f1_trend.py (no market data read; cv-120 binomial bounds). Run:
scratch/.venv/bin/python scripts/quant/test_f1_trend.py   (log: scratch/quant/f1_trend_selftest.log)
Revised 2026-12-03 after J214 (edit 10): ret_break / missing marks, NaN-masked overrides, which=L, lag=1, transition causality, net placebo
with RTY missing, and the FULL PASS rule's power at a realistic sleeve Sharpe (~0.45) plus its false-pass rate on noise and drift."""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f1_trend as F  # noqa: E402
import validate as V  # noqa: E402

RESULTS = []
BASE = {'NQ': 15000.0, 'ES': 4000.0, 'RTY': 2000.0, 'ZN': 120.0, '6E': 1.15}
WINDOWS = (('vault', 1386, None), ('screen', 1512, 190), ('confirm', 580, 0))      # (name, days, RTY starts at row; None = no RTY)


def check(name, ok, **info):
    RESULTS.append(bool(ok))
    print(json.dumps(dict(test=name, ok=bool(ok), **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in info.items()}), default=str), flush=True)


def make(T=3500, mode='noise', seed=0, amp=0.0009, rty_from=0, start='2010-01-04'):
    """mode: 'noise' (iid, zero mean), 'trend' (regime drift +-amp flipping ~every 120 days; equities share one regime), 'drift'
    (constant +0.0005 a day: a rising market, no timing skill). amp 0.0009 ~ sleeve Sharpe 0.45 after costs (calibrated 12-03)."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range(start, periods=T)
    common = rng.normal(0, 0.008, T)
    reg_eq = np.where(np.cumsum(rng.random(T) < 1 / 120) % 2 == 0, 1.0, -1.0)
    out = {}
    for m in BASE:
        eq = m in ('NQ', 'ES', 'RTY')
        eps = (common + rng.normal(0, 0.006, T)) if eq else rng.normal(0, 0.01, T)
        if mode == 'trend':
            reg = reg_eq if eq else np.where(np.cumsum(rng.random(T) < 1 / 120) % 2 == 0, 1.0, -1.0)
            mu = amp * reg
        elif mode == 'drift':
            mu = np.full(T, 0.0005)
        else:
            mu = np.zeros(T)
        r = mu + eps
        r[0] = np.nan
        px = np.cumprod(1 + np.nan_to_num(r))
        df = pd.DataFrame({'ret': r, 'px_ratio': px, 'mark': BASE[m] * px, 'roll': (np.arange(T) % 63 == 62), 'ret_break': False}, index=days)
        df.index.name = 'trade_date'
        if m == 'RTY':
            if rty_from is None:
                continue
            if rty_from:
                df = df.iloc[rty_from:].copy(); df.iloc[0, df.columns.get_loc('ret')] = np.nan
                df['px_ratio'] = np.cumprod(1 + np.nan_to_num(df['ret']))
        out[m] = df
    return out


def three_windows(mode, seed, amp=0.0009):
    return {name: make(T=T, mode=mode, seed=seed * 10 + k, amp=amp, rty_from=rf) for k, (name, T, rf) in enumerate(WINDOWS)}


def verdict(wins, n_pl=200):
    ports, ins = {}, []
    for name, mk in wins.items():
        _, ports[name] = F.build(mk)
        ins.append(F.placebo_inputs(mk))
    return F.primary_verdict(ports, F.placebo_p(ins, n=n_pl), {'families_14': 14})


def test_warmup_and_causality():
    mk = make(T=1200, mode='trend', seed=3)
    sig = F.lookback_signals(mk['NQ']['px_ratio'])
    check('s_250 is NaN for the first 250 rows of the window (warm-up inside the window)', sig['s_250'].iloc[:250].isna().all() and sig['s_250'].iloc[250:].notna().all())
    w0, _ = F.raw_weight(mk['NQ'])
    df2 = mk['NQ'].copy()
    r = df2['ret'].to_numpy().copy(); r[801:] = -r[801:] * 3
    df2['ret'] = r; df2['px_ratio'] = np.cumprod(1 + np.nan_to_num(r)); df2['mark'] = BASE['NQ'] * df2['px_ratio']
    w1, _ = F.raw_weight(df2)
    check('weights up to row t do not change when returns after t change (causal)', np.allclose(w0.iloc[:801], w1.iloc[:801]))
    check('primary ensemble excludes L=5 (MOP 1-12 months); L=5 stays a secondary cell', 5 not in F.PRIMARY_LOOKBACKS and 5 in F.ALL_LOOKBACKS)


def test_costs_and_rolls():
    idx = pd.bdate_range('2020-01-01', periods=12)
    df = pd.DataFrame({'ret': [np.nan] + [0.0] * 11, 'mark': 20000.0, 'roll': [False] * 10 + [True, False], 'px_ratio': 1.0, 'ret_break': False}, index=idx)
    f = F.market_net(df, pd.Series(1.0, index=idx), 'NQ', slip_ticks=1.0)
    c = (1.0 + 0.25 * 2.0) / (20000.0 * 2.0)                                     # MNQ: fee/2 $1 + 1 tick $0.50, per $ of notional
    exp = np.zeros(12); exp[0] = c; exp[10] = 2 * c
    check('costs: entry once, nothing while held, one extra round trip on the roll', np.allclose(f['cost'].to_numpy(), exp), got=list(f['cost'].round(8)))


def test_missing_marks_and_breaks():
    mk = make(T=600, mode='trend', seed=8)
    df = mk['ES'].copy()
    df.loc[df.index[400], ['mark', 'ret']] = np.nan                           # missing mark: next ret spans both days in the panel
    df.loc[df.index[450], ['ret']] = np.nan; df.loc[df.index[450], 'ret_break'] = True
    w, _ = F.raw_weight(df)
    check('no mark today -> weight held from yesterday (no trade without a price)', w.iloc[400] == w.iloc[399] and w.iloc[399] != 0)
    f = F.market_net(df, w, 'ES')
    check('held through a NaN return -> net NaN (unpriced, excluded), not 0', pd.isna(f['net'].iloc[400]) and pd.isna(f['net'].iloc[450])
          and bool(f['unpriced'].iloc[450]) and f['cost'].iloc[400] == 0.0)
    nets, port = F.build(mk, returns_override=F.demeaned_returns(mk))
    check('demeaned override: warm-up rows are NaN (unpriced), never 0 - cost (J214 edit 4)', port.iloc[:F.DEMEAN_MIN].isna().all()
          and port.iloc[F.DEMEAN_MIN + 5:].notna().all())


def test_sleeve_split_and_variants():
    mk = make(T=900, mode='noise', seed=5, rty_from=450)
    w = F.split_weights(mk)
    raw = {m: F.raw_weight(mk[m])[0] for m in ('NQ', 'ES', 'RTY')}
    a = w['NQ'].iloc[300] / raw['NQ'].iloc[300]
    b = w['NQ'].iloc[800] / raw['NQ'].iloc[800]
    check('equities = ONE sleeve: 2 members split its risk before RTY exists, 3 after', np.isclose(a, 0.5) and np.isclose(b, 1 / 3), before=float(a), after=float(b))
    _, p20 = F.build(mk, which=20)
    _, pe = F.build(mk)
    nets_l, _ = F.build(mk, lag=1)
    nets_0, _ = F.build(mk)
    w1, _ = F.raw_weight(mk['ZN'], sigma_mode='first'); s1 = F.lookback_signals(mk['ZN']['px_ratio'])
    ratio = (w1[w1 != 0] / s1[[f's_{L}' for L in F.PRIMARY_LOOKBACKS]].mean(axis=1)).replace([np.inf, -np.inf], np.nan).dropna()
    check('sign-only sensitivity: one constant scale per market (no daily vol scaling)', ratio.round(10).nunique() == 1)
    check('which=L and lag=1 run and differ from the ensemble / same-day execution', not np.allclose(p20.fillna(0), pe.fillna(0))
          and np.allclose(nets_l['NQ']['w'].iloc[1:].to_numpy(), nets_0['NQ']['w'].iloc[:-1].to_numpy()))


def test_placebo_identity_and_rty_gap():
    mk = make(T=900, mode='trend', seed=6, rty_from=300)
    nets, port = F.build(mk)
    P = F.placebo_inputs(mk)
    s, T = F._net_sum(P, np.arange(P['T']))
    check('placebo real stat (identity shift) = the portfolio net mean (same function, hr-041)', np.isclose(s / T, port.fillna(0).sum() / len(port)),
          placebo_real=s / T, port=float(port.fillna(0).sum() / len(port)))
    ps = []
    for k in range(30):
        mk = make(T=1200, mode='drift', seed=700 + k, rty_from=500)
        ps.append(F.placebo_p([F.placebo_inputs(mk)], n=200, seed=k)[0])
    ps = np.array(ps)
    check('drift-only with RTY missing for 40% of the window: net placebo p ~ uniform (mean 0.30-0.70, p<=0.05 in <= 5 of 30)',
          0.30 <= ps.mean() <= 0.70 and int((ps <= 0.05).sum()) <= 5, mean_p=float(ps.mean()), hits=int((ps <= 0.05).sum()))


def test_futility_verdict_rules():
    x = pd.Series(np.random.default_rng(9).normal(-0.0005, 0.005, 1500))
    check('futility: clearly negative (t <= -1) stops; a weak positive does not', F.futility([x])['STOP'] and not F.futility([-x])['STOP'])
    check('futility on Screen + Confirm pooled (second stop before the vault)', F.futility([x.iloc[:900], x.iloc[900:]])['STOP'])
    rng = np.random.default_rng(1)
    good = {k: pd.Series(rng.normal(0.0008, 0.006, 1500)) for k in ('screen', 'confirm')}
    v2 = F.primary_verdict(good, (0.001, 0.0, 0.0), {})
    check('no PASS with only 2 of 3 windows opened (vault decides)', not v2['PASS'] and v2['boot_p'] <= 0.05)
    mixed = {'vault': pd.Series(rng.normal(0.0012, 0.006, 3000)), 'screen': pd.Series(rng.normal(-0.0001, 0.006, 300)),
             'confirm': pd.Series(rng.normal(-0.0001, 0.006, 300))}
    mixed = {k: v - v.mean() + (0.0012 if k == 'vault' else -0.0001) for k, v in mixed.items()}
    v3 = F.primary_verdict(mixed, (0.001, 0.0, 0.0), {})
    check('2-of-3 rule: mean > 0 in only 1 window -> no PASS even though pooled is significant', v3['windows_positive'] == 1 and v3['boot_p'] <= 0.05 and not v3['PASS'],
          windows_positive=v3['windows_positive'], boot_p=v3['boot_p'])


def test_transition_matrix():
    mk = make(T=1500, mode='trend', seed=4)
    nets, _ = F.build(mk)
    d = F.regime_days(mk, nets)
    tm = F.transition_summary([d])
    states = {r['cell'] for r in tm['by_state']}
    check('transition matrix: CALM / STRESSED, per-sleeve + portfolio day-weighted, thin cells flagged, labeled descriptive',
          states == {'CALM', 'STRESSED'} and tm['label'].startswith('DESCRIPTIVE') and 'EQUITIES_mean' in tm['by_state'][0]
          and 'PORTFOLIO_mean' in tm['by_state'][0] and all('thin' in r for r in tm['transitions']), months=tm['months'])
    cut = d.index[len(d) // 2]
    mk2 = {m: df.assign(ret=np.where(df.index > cut, df['ret'] * 4, df['ret'])) for m, df in mk.items()}
    d2 = F.regime_days(mk2, F.build(mk2)[0])
    m_cut = pd.Timestamp(cut).to_period('M')
    a = d['state'][d['month'] <= m_cut]; b = d2['state'][d2['month'] <= m_cut]
    check('transition states up to month M unchanged when returns after M change (causal)', a.equals(b.reindex(a.index)))


def test_rounding_table():
    mk = make(T=900, mode='trend', seed=2)
    t = F.micro_rounding(mk, F.split_weights(mk))
    nq = t[t.root == 'NQ'].set_index('capital')
    check('micro rounding: share of days with a micro rises with capital; tiny at $4k for MNQ',
          nq.share_days_with_micro.is_monotonic_increasing and nq.loc[4000, 'share_days_with_micro'] < 0.05, nq_4k=float(nq.loc[4000, 'share_days_with_micro']),
          nq_400k=float(nq.loc[400000, 'share_days_with_micro']))


def test_power_and_false_pass():
    n = 30
    tr = [verdict(three_windows('trend', 1000 + s)) for s in range(n)]
    pw = sum(v['PASS'] for v in tr)
    sl = float(np.mean([v['sharpe_annual'] for v in tr]))
    check(f'POWER: planted trend (sleeve SR ~0.45) passes the FULL rule in >= 15 of {n} (J214 sim: ~0.85 at 0.4)', pw >= 15, passes=pw, portfolio_sr=sl)
    no = sum(verdict(three_windows('noise', 2000 + s))['PASS'] for s in range(n))
    check(f'pure noise: full PASS in <= 3 of {n}', no <= 3, passes=no)
    dr = sum(verdict(three_windows('drift', 3000 + s))['PASS'] for s in range(n))
    check(f'drift-only (rising market, no timing): full PASS in <= 4 of {n} (placebo keeps the long share)', dr <= 4, passes=dr)


if __name__ == '__main__':
    for f in (test_warmup_and_causality, test_costs_and_rolls, test_missing_marks_and_breaks, test_sleeve_split_and_variants,
              test_placebo_identity_and_rty_gap, test_futility_verdict_rules, test_transition_matrix, test_rounding_table, test_power_and_false_pass):
        f()
    print(json.dumps(dict(summary='PASS' if all(RESULTS) else 'FAIL', passed=int(sum(RESULTS)), total=len(RESULTS))))
    sys.exit(0 if all(RESULTS) else 1)
