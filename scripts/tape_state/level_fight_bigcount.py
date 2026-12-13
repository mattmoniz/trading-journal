"""Row 457: POWER COUNT for a big-only 'stuffed' test (the user's D13 236 / 486-lot orders). Outcome-blind: on LEARN stage-1 episodes it counts fights
whose fight window (touch .. resolution) holds an aggregated order of >= 150 / 200 / 300 lots, and how many of those orders were TRAPPED (Q's rule:
0.25 R through the VWAP within 120 s before 0.25 R in favour), and whether only ONE side got trapped. No res / win_dir / mfe column is read.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_bigcount.py"""
import os, sys, json
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_models as M, level_fight_trapped as Q, bubbles as BU, store
L = F.L; TPATH = os.path.join(F.ROOT, 'scratch', 'msm', 'ticks'); SIZES = (150, 200, 300)


def day_job(arg):
    d, eps = arg
    s = store.load_session(d)
    if s is None or len(s) < 1000: return []
    ts, px = s['ts_us'].to_numpy(np.int64), s['price'].to_numpy(float)
    a0, a1, osd, oq, ovw = BU.orders(ts, px, s['size'].to_numpy(float), s['side'].to_numpy(np.int64)); k = osd != 0
    oe, osd, oq, ovw = ts[a1[k]], osd[k], oq[k], ovw[k]; t0 = store.session_open_utc_us(d); out = []
    for e in eps:
        w0, w1 = t0 + int(e['t']) * 60_000_000, t0 + (int(e['t_res']) + 1) * 60_000_000
        sel = (oe >= w0) & (oe < w1); r = {'td': d, 'eid': f"{d}#{int(e['t'])}", 'sess': e['sess'], 'touch_n': int(e['touch_n'])}
        for S in SIZES:
            b = sel & (oq >= S); r[f'n{S}'] = int(b.sum())
            if b.any():
                tt = Q.trap_times(ts, px, oe[b], osd[b], ovw[b], np.full(b.sum(), 0.25 * F.R_RES * e['adr']), 120_000_000, True); sd = osd[b][(tt >= 0) & (tt < w1)]   # trapped BEFORE the entry minute (causal)
                r[f'trap{S}'] = int(len(sd)); r[f'one_side{S}'] = int(len(sd) > 0 and len(set(sd.tolist())) == 1); r[f'trap_side{S}'] = int(sd[0]) if r[f'one_side{S}'] else 0
            else: r[f'trap{S}'] = 0; r[f'one_side{S}'] = 0; r[f'trap_side{S}'] = 0
        out.append(r)
    return out


if __name__ == '__main__':
    print('look', F.log_look('Row 457 POWER COUNT (outcome-blind): LEARN fights holding >=150/200/300-lot orders, trapped, one-sided; no outcome column read',
                             'NQ ticks 2023-04..2025-06 (LEARN)', 0), flush=True)
    E = pd.read_parquet(os.path.join(M.OUT, 'learn_episodes.parquet'), columns=['td', 't', 't_res', 'sess', 'touch_n', 'adr'])   # resolution TIME only
    E = E[E.t_res.notna()]
    args = [(d, g.to_dict('records')) for d, g in E.groupby('td')]
    with Pool(4, initializer=L._init, initargs=(TPATH,)) as P: X = pd.DataFrame([x for r in P.imap(day_job, args, chunksize=2) for x in r])
    nd = X.td.nunique(); res = {'fights': int(len(X)), 'days': int(nd)}
    for S in SIZES:
        has, tr, one = X[f'n{S}'] > 0, X[f'trap{S}'] > 0, X[f'one_side{S}'] == 1
        res[f'>={S}'] = {'fights_with_order': int(has.sum()), 'with_trapped': int(tr.sum()), 'one_side_trapped': int(one.sum()),
                         'one_side_per_day': round(one.sum() / nd, 2), 'one_side_RTH': int((one & (X.sess == 'RTH')).sum()), 'one_side_touch2': int((one & (X.touch_n == 2)).sum())}
    json.dump(res, open(os.path.join(M.OUT, 'bigcount.json'), 'w'), indent=1); print(json.dumps(res, indent=1))
    X.to_parquet(os.path.join(M.OUT, 'bigcount_learn.parquet'))                  # per fight: the side whose big orders were trapped (input for amendment T)
