"""Row 453, described only (amendment v2): 'big buyers carry it when brokers pull sells'. On the TapeLens book days (2026-07-24..12-09), at every
DISCOVER v2 box break: the book in the 5 min (and 15 min) before the break decision (row 452's book_feats, oriented to the break side) crossed with the
bubbles (BUB_IMB oriented). Outcome = follow-through (FT, Model B's label) and the T2 trade (break side, stop at the box middle, 1:1).
DISCOVER window only (already read by looks 1212-1213 and 1211); no CONFIRM data exists for the book. Logs its look first.
Usage: scratch/.venv/bin/python scripts/tape_state/back_break_book.py"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'msm'), os.path.join(ROOT, 'scripts', 'quant')): sys.path.insert(0, p)
import store, states
import tug_of_war as T, back_break as BB
from whole_story import book_feats
from pivot_turn import BASE_FROM, EXP_FROM, EXP_TO
SRC = os.path.join(BB.OUT)


def main():
    look = {'family': BB.FAMILY, 'dataWindow': f'NQ TapeLens book days {EXP_FROM}..{EXP_TO} at DISCOVER v2 box breaks', 'kind': 'EXPLORE', 'tests': 2,
            'label': 'Row 453 book describe: opposing-side pulls x bubble side at box breaks -> follow-through / T2 trade (described only)',
            'script': 'scripts/tape_state/back_break_book.py', 'prereg': 'docs/BACK_BREAK_PREREG_20261211.md', 'claimSlug': BB.FAMILY}
    lk = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(look)], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip().split('\n')[-1]
    print('look', lk, flush=True)
    K = pd.read_parquet(os.path.join(SRC, 'discover_v2_breaks.parquet')); M = pd.read_parquet(os.path.join(SRC, 'discover_v2_minutes.parquet'))
    K = K[(K.td >= EXP_FROM) & (K.td <= EXP_TO)].copy(); Dd = BB.mk_days(M[M.td.isin(K.td.unique())]); K['FT'] = BB.ft_label(Dd, K)
    usd = []
    for r in K.itertuples():
        D = Dd[r.td]; e = r.j + 1; usd.append(BB.trade(D, e, r.dir, (r.lo + r.hi) / 2) if e < BB.NS else None)
    K['usd'] = pd.to_numeric(pd.Series(usd, index=K.index), errors='coerce')
    bars = states.classify(states.load(store.trading_days(BASE_FROM, EXP_TO), [])['v500'], 'v500'); t1 = np.array([b['t1'] for b in bars], np.int64)
    for w, lab in ((300_000_000, '5m'), (900_000_000, '15m')):
        vals = []
        for r in K.itertuples():
            Tus = store.session_open_utc_us(r.td) + (r.j + 1) * 60_000_000
            lo, hi = int(np.searchsorted(t1, Tus - w)), int(np.searchsorted(t1, Tus)); f = book_feats(bars, max(lo, 1), hi) if hi > lo else None
            vals.append({f'{k}_{lab}': (v * r.dir if v is not None and k != 'DEPTH_IMB' else (v * r.dir if v is not None else np.nan)) for k, v in (f or {}).items()})
        K = pd.concat([K, pd.DataFrame(vals, index=K.index)], axis=1)
    res = {'look_id': lk, 'window': [EXP_FROM, EXP_TO]}
    for s in ('RTH', 'GLX', 'ALL'):
        X = K if s == 'ALL' else K[K.sess == s]; X = X.dropna(subset=['PULL_BAL_5m', 'usd']); o = {'breaks': int(len(X)), 'days': int(X.td.nunique()), 'ft_all': round(float(X.FT.mean()), 3), 'usd_all': round(float(X.usd.mean()), 2)}
        for lab in ('5m', '15m'):
            pull = X[f'PULL_BAL_{lab}'] > 0; bub = X.BUB_IMB > 0
            cells = {'pull&bub': pull & bub, 'pull_only': pull & ~bub, 'bub_only': ~pull & bub, 'neither': ~pull & ~bub}
            o[lab] = {c: {'n': int(m.sum()), 'ft': round(float(X.FT[m].mean()), 3) if m.any() else None, 'usd': round(float(X.usd[m].mean()), 2) if m.any() else None} for c, m in cells.items()}
            a = X[cells['pull&bub']].groupby('td').usd.mean(); b = X[~cells['pull&bub']].groupby('td').usd.mean(); dd = (a - b).dropna()
            o[lab]['pull&bub_minus_rest_same_day'] = T.day_t(dd)
            for k in ('PULL_BAL', 'STACK_BAL', 'BIG_PULL_NET', 'ABSORB_NET', 'FLOW'):
                c = f'{k}_{lab}'; hi_ = X[X[c] > X[c].median()]; lo_ = X[X[c] <= X[c].median()]
                o[lab][f'{k}_top_minus_bottom_half_usd'] = round(float(hi_.usd.mean() - lo_.usd.mean()), 2)
        res[s] = o
    json.dump(res, open(os.path.join(SRC, 'book_describe_v2.json'), 'w'), indent=1, default=float); print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
