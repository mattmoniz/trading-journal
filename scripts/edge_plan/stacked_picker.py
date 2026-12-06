"""Row 327, Test 2's next step: the break-trade picker with FROZEN weights. `freeze` fits the registered ridge once on every row-325 break trade of
2016-09-09..2025-05-16 (the same recipe as each walk-forward fold of stacked_score.walk_t2) and writes the weights; nothing here reads an outcome after that.
`forecast` / `taken` score any trade table built by stacked_score.t2_table. Used by the break trade's paper log (TAKEN / SKIPPED is logged beside each trade)
and by any later one-look test, which needs its own registration and the user's go.
Stages: freeze | show
"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import stacked_score as SS  # noqa: E402

FROZEN = os.path.join(HERE, 'stacked_picker_frozen.json'); COLS = SS.FEATS + SS.EXTRA


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def fit(X, y):
    """One fold's recipe of stacked_score.walk_t2 on the rows given: standardize, penalty by the 70 / 30 rule, ridge, the median of the fitted forecasts."""
    mu = np.nanmean(X, 0); sd = np.nanstd(X, 0); sd = np.where(sd > 0, sd, 1.0); M = np.clip(np.nan_to_num((X - mu) / sd), -SS.CLIP, SS.CLIP); my = float(y.mean())
    lam = SS.pick_lam(M, y - my, int(0.7 * len(y))); b = SS.ridge(M, y - my, lam)
    return dict(cols=COLS, mu=mu.tolist(), sd=sd.tolist(), beta=b.tolist(), mean=my, median=float(np.median(M @ b + my)), lam=lam, n=int(len(y)))


def load():
    return json.load(open(FROZEN))


def forecast(X, fz=None):
    fz = fz or load(); assert X.shape[1] == len(fz['cols']) and fz['cols'] == COLS
    return np.clip(np.nan_to_num((X - np.array(fz['mu'])) / np.array(fz['sd'])), -SS.CLIP, SS.CLIP) @ np.array(fz['beta']) + fz['mean']


def taken(X, fz=None):
    fz = fz or load(); return forecast(X, fz) >= fz['median']


def freeze():
    if os.path.exists(FROZEN):
        sys.exit('already frozen: ' + FROZEN)
    lk = SS.look('freeze', 0, 'Row 327: the picker weights fitted once on every 2016-2025 break trade and frozen (no test; the fit reads the saved outcomes)', {'stage': 'freeze'})
    N, E = SS.tables(); Tr, X, y = SS.t2_table(N, pd.read_parquet(SS.TRADES)); fz = fit(X, y); fz.update(look=lk, window='2016-09-09..2025-05-16', first=str(pd.Timestamp(Tr.trade_date.min()).date()),
                                                                                                       last=str(pd.Timestamp(Tr.trade_date.max()).date()), taken_share_in_sample=float((forecast(X, fz) >= fz['median']).mean()),
                                                                                                       stacked_score_sha=sha(os.path.join(HERE, 'stacked_score.py')))
    open(FROZEN, 'w').write(json.dumps(fz, indent=1)); show()


def show():
    fz = load(); w = sorted(zip(fz['cols'], fz['beta']), key=lambda kv: -abs(kv[1]))
    print('frozen picker: n', fz['n'], 'penalty', fz['lam'], 'median', round(fz['median'], 5), 'taken share in sample', round(fz['taken_share_in_sample'], 3)); print('weights', [(c, round(v, 5)) for c, v in w[:14]])


if __name__ == '__main__':
    {'freeze': freeze, 'show': show}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
