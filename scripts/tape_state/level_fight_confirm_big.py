"""Row 457 amendment T: CONFIRMATION + THE BIG STUFFED ORDER. S's stage-1 trades (hold_learn.parquet) split by which side's 200+-lot orders were trapped
before entry (bigcount_learn.parquet): BIG_LOSER (the loser's big order stuffed = the user's confirmation), BIG_WINNER, NONE. T1: X_T1 BIG_LOSER - NONE;
T2: BIG_LOSER X_T1 > 0. Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment T.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_confirm_big.py"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_models as M, level_fight_hold as H


def two(D, mask_a, mask_b, col):
    """Difference of group means (a - b) with S's 5-day block bootstrap: per trade value = col for a, -col * n_a/n_b scaling is wrong, so bootstrap both arms."""
    g = D.assign(a=np.where(mask_a, D[col], 0.0), na=mask_a.astype(float), b=np.where(mask_b, D[col], 0.0), nb=mask_b.astype(float)).groupby('td')[['a', 'na', 'b', 'nb']].sum().sort_index()
    A, NA, Bv, NB = (g[c].to_numpy() for c in ('a', 'na', 'b', 'nb')); nd = len(g); rng = np.random.default_rng(7); bs = []
    for _ in range(2000):
        st = rng.integers(0, nd - 5 + 1, int(np.ceil(nd / 5))); ix = (st[:, None] + np.arange(5)).ravel()[:nd]
        bs.append(A[ix].sum() / max(NA[ix].sum(), 1) - Bv[ix].sum() / max(NB[ix].sum(), 1))
    m = A.sum() / NA.sum() - Bv.sum() / NB.sum(); lo, hi = np.percentile(bs, [2.5, 97.5])
    return [round(float(m), 3), round(float(lo), 3), round(float(hi), 3)]


def main():
    print('look', F.log_look('Row 457 amendment T: stage-1 trades split by the side of trapped 200+-lot orders (BIG_LOSER / BIG_WINNER / NONE); X_T1 primary', 'hold_learn + bigcount_learn (LEARN)', 0), flush=True)
    X = pd.read_parquet(H.OUT1).merge(pd.read_parquet(os.path.join(M.OUT, 'bigcount_learn.parquet')), on=['eid', 'td'], how='inner', suffixes=('', '_c'), validate='one_to_one')
    print('joined', len(X), flush=True); out = {}
    for S in (200, 150, 300):
        side = X[f'trap_side{S}']; grp = np.where(side == 0, 'NONE', np.where(side == -X.win_dir, 'BIG_LOSER', 'BIG_WINNER'))
        r = {'n': pd.Series(grp).value_counts().to_dict()}
        for col in ('X_T1', 'X_T2', 'X_TIME'):
            for g in ('BIG_LOSER', 'BIG_WINNER', 'NONE'): r[f'{col}_{g}_mean'] = round(float(X.loc[grp == g, col].mean()), 3)
            r[f'{col}_LOSER_minus_NONE'] = two(X, grp == 'BIG_LOSER', grp == 'NONE', col); r[f'{col}_WINNER_minus_NONE'] = two(X, grp == 'BIG_WINNER', grp == 'NONE', col)
        D = X.assign(_v=np.where(grp == 'BIG_LOSER', X.X_T1, np.nan)).dropna(subset=['_v']); r['T2_LOSER_X_T1_vs_0'] = H.boot(D, '_v')
        r['LOSER_X_T1_winrate'] = round(float((X.loc[grp == 'BIG_LOSER', 'X_T1'] > 0).mean()), 3); r['NONE_X_T1_winrate'] = round(float((X.loc[grp == 'NONE', 'X_T1'] > 0).mean()), 3)
        for s in ('RTH', 'GLX'):
            m = X.sess == s; r[f'{s}_X_T1_LOSER_minus_NONE'] = two(X[m], (grp == 'BIG_LOSER')[m.to_numpy()], (grp == 'NONE')[m.to_numpy()], 'X_T1')
            r[f'{s}_n_LOSER'] = int(((grp == 'BIG_LOSER') & m).sum())
        out[S] = r; print(S, json.dumps(r), flush=True)
    out['T1_pass'] = bool(out[200]['X_T1_LOSER_minus_NONE'][1] > 0); out['T2_pass'] = bool(out[200]['T2_LOSER_X_T1_vs_0'][1] > 0)
    json.dump(out, open(os.path.join(M.OUT, 'confirm_big_fit.json'), 'w'), indent=1); print('T1_pass', out['T1_pass'], 'T2_pass', out['T2_pass'])


if __name__ == '__main__': main()
