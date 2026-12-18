"""Row 624 A18 MAP (docs/NQ_FLUSH_WALL_EXPLORE_20261216.md; the user 12-16: "Maybe it's the numbers ... the aggregate resting orders or the size of those resting orders or some
standard deviation thereof"). At every stored flash_lines retest (explore days) read the committed book at the end of the touch second and record, on the side facing price:
size at the line (p +- 1 tick), order count there (Sierra depth NumOrders), average order size, size vs the median non-empty level within 20 ticks, the resting total within
20 ticks of the best on that side and on the other side. Outcomes come from the stored scan (DIR300 from the touch; bow-away e_dir300). Explore days only.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/wall_numbers.py scan NQ | map NQ"""
import glob
import os
import struct
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
import flash_lines as FL  # noqa: E402
from book_signatures import SIZE, _best_bid, _best_ask  # noqa: E402

OUT = os.path.join(FL.OUT, 'numbers')


@njit(cache=True)
def _snap(B, A, NB, NA, bb, ba, p, sg, out, k):
    """Book numbers for a touch of p (absolute-from-base ticks); sg -1 = resistance (ask side), +1 = support (bid side)."""
    W_ = A if sg == -1 else B; N_ = NA if sg == -1 else NB; O_ = B if sg == -1 else A
    q = 0.0; no = 0.0
    for x in range(p - 1, p + 2):
        if 0 <= x < SIZE: q += W_[x]; no += N_[x]
    tmp = np.zeros(41); n = 0
    for x in range(p - 20, p + 21):
        if 0 <= x < SIZE and abs(x - p) >= 2 and W_[x] > 0: tmp[n] = W_[x]; n += 1
    med = np.median(tmp[:n]) if n > 0 else 0.0
    tw = 0.0; to = 0.0
    for d in range(20):
        if sg == -1:
            if ba + d < SIZE: tw += A[ba + d]
            if bb - d >= 0: to += B[bb - d]
        else:
            if bb - d >= 0: tw += B[bb - d]
            if ba + d < SIZE: to += A[ba + d]
    out[k, 0] = q; out[k, 1] = no; out[k, 2] = med; out[k, 3] = tw; out[k, 4] = to; out[k, 5] = bb; out[k, 6] = ba


@njit(cache=True)
def _run(t, cmd, fl, tk, q, no, B, A, NB, NA, TB, TA, TNB, TNA, st, req_t, req_p, req_s, out):
    k = int(st[3])
    for i in range(len(t)):
        while k < len(req_t) and t[i] >= req_t[k]:
            st[1] = _best_bid(B, int(st[1])); st[2] = _best_ask(A, int(st[2]))
            if 0 < st[1] < st[2] < SIZE - 1: _snap(B, A, NB, NA, int(st[1]), int(st[2]), int(req_p[k]), int(req_s[k]), out, k)
            k += 1
        c = cmd[i]; ix = tk[i]
        if c == 1:
            st[0] = 1; TB[:] = 0; TA[:] = 0; TNB[:] = 0; TNA[:] = 0
            continue
        if 0 <= ix < SIZE:
            if st[0] == 1:
                if c == 2 or c == 4: TB[ix] = q[i]; TNB[ix] = no[i]
                elif c == 3 or c == 5: TA[ix] = q[i]; TNA[ix] = no[i]
                elif c == 6: TB[ix] = 0; TNB[ix] = 0
                elif c == 7: TA[ix] = 0; TNA[ix] = 0
            else:
                if c == 2 or c == 4: B[ix] = q[i]; NB[ix] = no[i]
                elif c == 3 or c == 5: A[ix] = q[i]; NA[ix] = no[i]
                elif c == 6: B[ix] = 0; NB[ix] = 0
                elif c == 7: A[ix] = 0; NA[ix] = 0
        if st[0] == 1 and (fl[i] & 1):
            B[:] = TB; A[:] = TA; NB[:] = TNB; NA[:] = TNA; st[0] = 0
    st[3] = k


def scan_day(args):
    root, d = args
    out_f = os.path.join(OUT, root, f'{d}.parquet')
    if os.path.exists(out_f): return d, 'cached'
    ev = os.path.join(FL.OUT, root, f'{d}.parquet')
    if not os.path.exists(ev): return d, 'no scan'
    E = pd.read_parquet(ev); S = np.load(ev.replace('.parquet', '.S.npy')); path = M.files_for(root, d)
    with open(path, 'rb') as f: _m, hs, _rs, _v = struct.unpack('<4sIII', f.read(16))
    mm = np.memmap(path, dtype=M.REC, mode='r', offset=hs); sc = M.scale_of(root, path); tick = M.TICK[root]
    px0 = float(np.median(mm['px'][:200_000][mm['px'][:200_000] > 0])) / sc; base = int(round(px0 / tick)) - SIZE // 2
    E = E.sort_values('sec').reset_index(drop=True)
    req_t = ((E.sec.values.astype(np.int64) + 1) * 1_000_000); req_p = (E.p.values - base).astype(np.int64); req_s = E.sg.values.astype(np.int64)
    B = np.zeros(SIZE, np.int64); A = np.zeros(SIZE, np.int64); NB = np.zeros(SIZE, np.int64); NA = np.zeros(SIZE, np.int64)
    TB = np.zeros(SIZE, np.int64); TA = np.zeros(SIZE, np.int64); TNB = np.zeros(SIZE, np.int64); TNA = np.zeros(SIZE, np.int64)
    st = np.zeros(4, np.int64); out = np.full((len(E), 7), np.nan)
    for a in range(0, len(mm), 5_000_000):
        ch = mm[a:min(a + 5_000_000, len(mm))]; tk = (np.rint(ch['px'].astype(np.float64) / sc / tick) - base).astype(np.int64); tk[ch['px'] <= 0] = -1
        _run(np.ascontiguousarray(ch['t']), np.ascontiguousarray(ch['cmd']), np.ascontiguousarray(ch['fl']), tk, np.ascontiguousarray(ch['q']).astype(np.int64),
             np.ascontiguousarray(ch['no']).astype(np.int64), B, A, NB, NA, TB, TA, TNB, TNA, st, req_t, req_p, req_s, out)
    E[['q', 'nord', 'med20', 'tot_w', 'tot_o', 'bb', 'ba']] = out
    os.makedirs(os.path.dirname(out_f), exist_ok=True); E.to_parquet(out_f)
    return d, f'{len(E)} touches, {int(np.isfinite(out[:, 0]).sum())} read'


def _q5(s):
    # ties (many empty / 1-lot levels) broken at random, not by row order (row order = date order would pile the ties of one quintile onto the early days)
    j = np.random.default_rng(7).random(len(s)) * 1e-9
    return pd.qcut((s.astype(float) + j).rank(method='first'), 5, labels=['Q1 low', 'Q2', 'Q3', 'Q4', 'Q5 high'])


def map_(root):
    ds = set(FL.explore_days(root))
    fs = [f for f in sorted(glob.glob(os.path.join(OUT, root, '*.parquet'))) if os.path.basename(f)[:10] in ds]
    E = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    E = E[np.isfinite(E.q) & (E.sess != 'close')].copy()
    E['avg'] = E.q / E.nord.clip(lower=1); E['rel'] = E.q / E.med20.clip(lower=1); E['imb'] = (E.tot_w - E.tot_o) / (E.tot_w + E.tot_o).clip(lower=1)
    E['lq'] = np.log1p(E.q)
    # size as a standard score within the day's session at that price's own distance from the touch (causal enough for a map: same-day pooled, described only)
    E['zq'] = E.groupby(['date', 'sess']).lq.transform(lambda s: (s - s.mean()) / s.std())
    feats = (('q', 'size at the line (lots)'), ('zq', 'size z-score (day / session)'), ('nord', 'orders at the line'), ('avg', 'average order size'),
             ('rel', 'size vs nearby median'), ('imb', 'wall side vs other side, total resting'))
    print(f'{root} A18 book numbers at the touch: {E.date.nunique()} explore days, {len(E)} touches (all prices, all approaches; close excluded)')
    for appr_lbl, m in (('approach 2+', E.appr >= 2), ('approach 1', E.appr == 1)):
        X = E[m]
        for col, nm in feats:
            for sess in ('rth', 'globex'):
                Y = X[X.sess == sess].copy(); Y['b'] = _q5(Y[col])
                g = Y.groupby('b', observed=True); r = g.dir300.mean(); e = g.e_dir300.mean(); n = g.size()
                hi, lo = Y[Y.b == 'Q5 high'], Y[Y.b == 'Q1 low']
                dd = pd.concat([hi.groupby('date').dir300.mean(), lo.groupby('date').dir300.mean()], axis=1, keys=['h', 'l']).dropna(); x = dd.h - dd.l
                t = x.mean() / (x.std() / np.sqrt(len(x))) if len(x) > 4 else np.nan
                print(f'  {appr_lbl:12s} {sess:6s} {nm:40s} touch DIR300 Q1..Q5 ' + ' '.join(f'{v:+5.2f}' for v in r.values) +
                      f'  | bow-away ' + ' '.join(f'{v:+5.2f}' for v in e.values) + f'  | Q5-Q1 per day {x.mean():+5.2f} t {t:+4.1f} ({int((x > 0).sum())}/{len(x)})  n/q {int(n.mean())}'
                      f'  Q5 from {Y[col][Y.b == "Q5 high"].min():.3g}')
    return E


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['scan']:
        from multiprocessing import Pool
        root = a[1]; ds = a[2:] or FL.explore_days(root); print(root, len(ds), 'days', flush=True)
        with Pool(3) as P_:
            for d, msg in P_.imap_unordered(scan_day, [(root, d) for d in ds]): print(d, msg, flush=True)
    elif a[:1] == ['one']:
        import time; t_ = time.time(); print(scan_day((a[1], a[2])), round(time.time() - t_, 1), 's')
    elif a[:1] == ['map']: map_(a[1])
