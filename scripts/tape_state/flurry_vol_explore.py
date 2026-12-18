"""EXPLORE (no test): does a pull flurry predict a BIGGER next move beyond plain volatility clustering? (user 2026-12-16 12:3x: 'If it is a function of volatility, that'll be a lot
easier to sort of diagnose and attack'). Same days as looks 1631-1639 (2026-07-10..08-28). Rules frozen here before the run:
For every flurry entry bar (look 1631 events) and every 10th ordinary bar: R30 = the range of the PRIOR 30 bars (ADR20), the bar's half-hour, and the SIZE of the next 30 bars
(high-low range and |close-open| from the next bar's open, ADR20). Matched comparison: each flurry against ordinary bars of the same session part and half-hour AND the same fifth
of R30 (fifths cut on ordinary bars). Ratio > 1 = the flurry says more than recent volatility already did. Also: how often the next 30 bars reach +-0.10 / 0.15 ADR20 from the
entry on EITHER side, and on BOTH sides (whipsaw), matched the same way (what a bracket would face).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/flurry_vol_explore.py"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pull_flurry_explore as P  # noqa: E402
TL, L = P.TL, P.L
N, STEP, H = 30, 10, 30


def row(bars, k, adr):
    day = bars[k]['td']; s = k
    while s > 0 and bars[s - 1]['td'] == day and k - s < N:
        s -= 1
    end = k + H
    if k - s < N or end >= len(bars) or bars[end]['td'] != day or not np.isfinite(adr):
        return None
    w = bars[s:k]; f = bars[k:end + 1]; o = f[0]['o']; hi = max(x['h'] for x in f); lo = min(x['l'] for x in f)
    et = pd.Timestamp(bars[k]['t0'] * 1000, tz='UTC').tz_convert('America/New_York'); m = et.hour * 60 + et.minute
    r = dict(td=day, rth=570 <= m < 960, slot=m // 30, R30=(max(x['h'] for x in w) - min(x['l'] for x in w)) / adr, rng=(hi - lo) / adr, net=abs(f[-1]['c'] - o) / adr)
    for d in (0.10, 0.15):
        up, dn = hi - o >= d * adr, o - lo >= d * adr; r[f'either{int(d * 100)}'] = up or dn; r[f'both{int(d * 100)}'] = up and dn
    return r


def main():
    days = sorted(f[5:15] for f in os.listdir(TL.OUT) if f.startswith('bars_') and f.endswith('.json') and P.LO <= f[5:15] <= P.HI)
    lk = L.log_look(dict(family='flurry_vol_explore_20261216', dataWindow=f'{days[0]}..{days[-1]} NQ replayed book days ({len(days)}), same as looks 1631-1639', kind='EXPLORE', tests=0,
                         label='EXPLORE: flurry -> bigger next move beyond prior-30-bar range (matched half-hour + range fifth); bracket reach either / both sides',
                         script='scripts/tape_state/flurry_vol_explore.py', prereg='docs/PULL_FLURRY_EXPLORE_20261216.md', claimSlug='flurry_vol_explore_20261216', ref='user 12:3x volatility attack', notes={}))
    assert lk is not None; print('look', lk, flush=True)
    warm = [str(d.date()) for d in pd.bdate_range(end=pd.Timestamp(days[0]) - pd.Timedelta(days=1), periods=12)]
    S = TL.load(days, warm)['v500']; TL.classify(S, 'v500'); bars = [b for b in S if not b.get('warm')]
    B, T = P.minute_bars(str((pd.Timestamp(days[0]) - pd.Timedelta(days=40)).date()), str((pd.Timestamp(days[-1]) + pd.Timedelta(days=1)).date())); adr_of = T.adr.to_dict()
    E = pd.read_parquet(os.path.join(P.OUT, 'events.parquet')); fl = []
    for r in E.itertuples():
        assert bars[r.i]['td'] == r.td and abs(bars[r.i]['st']) == 2
        x = row(bars, r.j + 1, adr_of.get(pd.Timestamp(r.td), np.nan))
        if x:
            fl.append(dict(x, quiet=r.quiet))
    F = pd.DataFrame(fl); flk = set(E.j + 1)
    O = pd.DataFrame([x for k in range(0, len(bars), STEP) if k not in flk for x in [row(bars, k, adr_of.get(pd.Timestamp(bars[k]['td']), np.nan))] if x])
    cuts = O.R30.quantile([0.2, 0.4, 0.6, 0.8]).to_numpy(); O['q'] = np.searchsorted(cuts, O.R30); F['q'] = np.searchsorted(cuts, F.R30)
    print('ordinary bars', len(O), 'flurries', len(F), '| flurry R30 fifth counts', F.q.value_counts().sort_index().to_dict())
    cols = ['rng', 'net', 'either10', 'both10', 'either15', 'both15']; out = []
    for r in F.itertuples():
        M = O[(O.rth == r.rth) & (O.slot == r.slot) & (O.q == r.q)]
        if len(M) < 5:
            M = O[(O.rth == r.rth) & (O.q == r.q)]
        out.append(dict(td=r.td, quiet=r.quiet, rth=r.rth, n_match=len(M), **{c: float(getattr(r, c)) for c in cols}, **{'m_' + c: float(M[c].mean()) for c in cols}))
    Z = pd.DataFrame(out)
    with pd.option_context('display.width', 200):
        for nm, G in (('ALL flurries', Z), ('with quiet', Z[Z.quiet]), ('no quiet', Z[~Z.quiet]), ('RTH', Z[Z.rth])):
            line = {c: f"{G[c].mean():.3f} vs {G['m_' + c].mean():.3f} (x{G[c].mean() / G['m_' + c].mean():.2f})" for c in ('rng', 'net')}
            line.update({c: f"{G[c].mean():.0%} vs {G['m_' + c].mean():.0%}" for c in cols[2:]})
            d = (G.rng - G.m_rng).groupby(G.td).mean(); t = d.mean() / d.std(ddof=1) * np.sqrt(len(d))
            print(f'\n{nm} (n {len(G)}, days {G.td.nunique()}): flurry vs matched ordinary bars; next-30-bar range day-blocked t {t:+.2f}')
            for c, v in line.items():
                print(f'   {c:9s} {v}')
    print('\nordinary bars: next-30 range by prior-range fifth (volatility clustering on its own):', O.groupby('q').rng.mean().round(3).to_dict())
    Z.to_parquet(os.path.join(P.OUT, 'flurry_vol.parquet'))


if __name__ == '__main__':
    main()
