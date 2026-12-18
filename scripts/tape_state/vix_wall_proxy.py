"""VIX futures depth walls as a pointer for NQ / ES (design: docs/VIX_WALL_PROXY_EXPLORE_20261216.md, written before any outcome). Described, no verdict.
VX entries come from wall_any_tf.run() unchanged (5 / 30-min walls, A1 show rule, A3 push-away entry, mirror ghost). VX pushing DOWN off an offer wall -> NQ / ES LONG,
VX pushing UP off a bid wall -> NQ / ES SHORT. NQ outcome: 1-s mid (v3 npz, same contract only) first passage +/- 0.75 U_NQ within 2 h; ES: stitched 1-min bars from the next
bar's open (bars stamped at their start), a bar touching both sides = 0. U = median 30-min high-low over the prior 48 half-hours of stitched bars before the entry (causal).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/vix_wall_proxy.py [VXF27 VXZ26]"""
import glob
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
import wall_any_tf as A  # noqa: E402

HZ = A.HZ_US; K = 0.75; HH = 1_800_000_000
OUTD = os.path.join(M.ROOT, 'scratch', 'tape_state', 'vix_wall_proxy')


def nq_series():
    """1-s NQ mid (points) in same-contract runs: list of (t array, mid array)."""
    runs, cur = [], None
    for p in sorted(glob.glob(os.path.join(M.OUT, 'NQ', '*.npz'))):
        if os.path.basename(p)[:10] < '2026-11-15': continue
        z = np.load(p); c = str(z['src'])[:5]; mid = ((z['s_bb'].astype(np.float64) + z['s_ba']) / 2.0 + int(z['base'])) * M.TICK['NQ']
        ok = (z['s_bb'] > 0) & (z['s_ba'] > 0)
        if cur is None or cur[0] != c: cur = [c, [], []]; runs.append(cur)
        cur[1].append(z['s_t'][ok]); cur[2].append(mid[ok])
    return [(np.concatenate(r[1]), np.concatenate(r[2]), r[0]) for r in runs]


def bars(root):
    b = pd.read_parquet(os.path.join(M.ROOT, 'scratch', 'stat_model', f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close'],
                        filters=[('trade_date', '>=', pd.Timestamp('2026-11-10'))])
    b['us'] = ((b.index - M.EPOCH).total_seconds().astype('int64') * 1_000_000).values
    hh = (b.high.groupby(b.us // HH).max() - b.low.groupby(b.us // HH).min())
    return b.reset_index(drop=True), hh


def unit(hh, t):
    prior = hh[hh.index < t // HH].tail(48); return float(prior.median()) if len(prior) >= 24 else np.nan


def nq_out(runs, t, sg, k):
    for ts, mid, _c in runs:
        if not (ts[0] <= t <= ts[-1]): continue
        i = np.searchsorted(ts, t); j = np.searchsorted(ts, t + HZ); x = sg * (mid[i:j] - mid[i])
        up = np.where(x >= k)[0]; dn = np.where(x <= -k)[0]; a = up[0] if len(up) else 10**9; b = dn[0] if len(dn) else 10**9
        if a < b: return 1, k, int(ts[-1] < t + HZ)
        if b < a: return -1, -k, int(ts[-1] < t + HZ)
        return 0, float(x[-1]) if len(x) else 0.0, int(ts[-1] < t + HZ)
    return None


def es_out(B, t, sg, k):
    i = np.searchsorted(B.us.values, (t // 60_000_000 + 1) * 60_000_000)   # next whole bar after the entry second
    if i >= len(B): return None
    j = np.searchsorted(B.us.values, B.us.values[i] + HZ); X = B.iloc[i:j]; X = X[X.contract == B.contract.values[i]]; x0 = B.open.values[i]
    for h, lo, c in zip(X.high.values, X.low.values, X.close.values):
        fav, adv = (h - x0, x0 - lo) if sg == 1 else (x0 - lo, h - x0)
        if fav >= k and adv >= k: return 0, 0.0
        if fav >= k: return 1, k
        if adv >= k: return -1, -k
    return 0, float(sg * (X.close.values[-1] - x0)) if len(X) else 0.0


def build(roots):
    runs = nq_series(); BN, HN = bars('NQ'); BE, HE = bars('ES'); parts = []
    for root in roots:
        T = A.run(root)
        if T.empty: continue
        T = T.assign(vx=root, sg=np.where(T.side == 1, 1, -1))   # offer wall (side 1): VX pushed down -> stocks long
        rows = []
        for r in T.itertuples():
            un = unit(HN, r.t); ue = unit(HE, r.t); o = nq_out(runs, r.t, r.sg, K * un) if np.isfinite(un) else None
            e = es_out(BE, r.t, r.sg, K * ue) if np.isfinite(ue) else None
            rows.append(dict(nq_fp=o[0] if o else np.nan, nq_usd=(o[1] / M.TICK['NQ'] * M.USD_TICK['NQ'] - M.COST['NQ']) if o else np.nan, nq_trunc=o[2] if o else np.nan,
                             es_fp=e[0] if e else np.nan, es_usd=(e[1] / M.TICK['ES'] * M.USD_TICK['ES'] - M.COST['ES']) if e else np.nan, Unq=un, Ues=ue))
        parts.append(pd.concat([T.reset_index(drop=True), pd.DataFrame(rows)], axis=1))
    T = pd.concat(parts, ignore_index=True)
    # both months: an entry of the other VX month in the same stock direction within 10 min (wall rows only)
    T['both_months'] = 0
    if T.vx.nunique() == 2:
        for vx in T.vx.unique():
            o = T[(T.vx != vx) & (T.ghost == 0)]
            for i in T.index[(T.vx == vx) & (T.ghost == 0)]:
                T.at[i, 'both_months'] = int(((o.sg == T.at[i, 'sg']) & ((o.t - T.at[i, 't']).abs() <= 600_000_000)).any())
    T['et'] = (M.EPOCH + pd.to_timedelta(T.t, unit='us')).dt.tz_convert('America/New_York')
    T['first30'] = ~T.sort_values('t').assign(b=T.t // HH).duplicated(['vx', 'ghost', 'sg', 'b']).reindex(T.index)
    os.makedirs(OUTD, exist_ok=True); T.drop(columns=['et']).to_parquet(os.path.join(OUTD, 'entries.parquet')); return T


def describe(T):
    for vx in list(T.vx.unique()) + ['both']:
        X = T if vx == 'both' else T[T.vx == vx]
        print(f'\n== {vx}: {X.date.nunique()} VX days, entries wall {int((X.ghost == 0).sum())} ghost {int((X.ghost == 1).sum())}; fp +1 = the stock move went 0.75 U its way first (2 h)')

        def line(lab, m, mg=None, Y=X):
            w = Y[m & (Y.ghost == 0)]; g = Y[(Y.ghost == 1) & (mg if mg is not None else True)]
            for col, lab2 in (('nq_fp', 'NQ'), ('es_fp', 'ES')):
                d = pd.concat([w.groupby('date')[col].mean().rename('w'), g.groupby('date')[col].mean().rename('g')], axis=1).dropna()
                usd = col.replace('fp', 'usd')
                print(f'   {lab:30s} {lab2} wall {w[col].mean():+.3f} n {w[col].notna().sum():4d} ${w[usd].mean():+7.2f} | ghost {g[col].mean():+.3f} n {g[col].notna().sum():4d} | ahead {int((d.w > d.g).sum())}/{len(d)}'
                      + (f' | VX own wall {w.fp.mean():+.3f} ghost {g.fp.mean():+.3f}' if lab2 == 'NQ' else ''))
        line('all', X.ghost >= 0)
        line('first per 30 min', X.first30, X.first30)
        for ng, mm in (('test 1', X.num == 1), ('test 2', X.num == 2), ('test 3+', X.num >= 3)): line(ng, mm, mm)
        for s in sorted(X[X.ghost == 0].tfset.unique()): line(f'shows on {s}-min', X.tfset == s)
        line('offer wall -> stocks long', X.side == 1, X.side == 1); line('bid wall -> stocks short', X.side == 0, X.side == 0)
        if vx == 'both': line('both months agree (10 min)', X.both_months == 1)
        rth = X.et.dt.hour * 60 + X.et.dt.minute
        line('RTH 09:30-16:00', (rth >= 570) & (rth < 960), (rth >= 570) & (rth < 960)); line('Globex', (rth < 570) | (rth >= 960), (rth < 570) | (rth >= 960))




# ---- Forward rule E (frozen 2026-12-16, docs/VIX_WALL_PROXY_EXPLORE_20261216.md): ES walls showing on the 5-min redraw (alone or with 30-min), 2nd+ test,
# wall vs ghost (2nd+ test), per market-day paired excess, market-days from 2026-12-17, judged once at >= 20 days: CONFIRMED if excess > 0, one-sided t p <= 0.05 and $/MES > 0.
E_FIRST, E_MIN = '2026-12-17', 20


def es_count():
    """Builds new whole ES depth days (v3 + grid) and prints counts only (no outcome)."""
    import wall_retest_forward as F
    F.build_new('ES'); ds = [os.path.basename(p)[:10] for p in glob.glob(os.path.join(A.GOUT, 'ES', '*.npz'))]; print('E ES forward grid days', sum(d >= E_FIRST for d in ds))


def es_forward():
    import json
    import subprocess
    from scipy import stats as SS
    rd = os.path.join(OUTD, 'es_forward_judge.json'); assert not os.path.exists(rd), 'refused: already judged'
    T = A.run('ES'); T = T[T.date >= E_FIRST] if len(T) else T
    w = T[(T.ghost == 0) & T.tfset.isin(['5', '5+30']) & (T.num >= 2)]; g = T[(T.ghost == 1) & (T.num >= 2)]
    d = pd.concat([w.groupby('date').fp.mean().rename('w'), g.groupby('date').fp.mean().rename('g')], axis=1).dropna()
    print(f'E forward market-days with both: {len(d)} (need {E_MIN}); wall entries {len(w)}')
    if len(d) < E_MIN: return
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='vix_wall_proxy_20261216', dataWindow=f'ESH27+ recorded depth {E_FIRST}..', kind='EXPLORE', tests=1,
                        script='scripts/tape_state/vix_wall_proxy.py', prereg='docs/VIX_WALL_PROXY_EXPLORE_20261216.md', claimSlug='es_walls_forward_20261216', label='Rule E forward judge: ES 5-min walls, 2nd+ test, vs ghost'))],
                       cwd=M.ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]
    x = d.w - d.g; t = float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))); p = float(SS.t.sf(t, len(x) - 1))
    res = dict(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], market_days=int(len(x)), n_wall=int(len(w)), fp_wall=round(float(w.fp.mean()), 3), fp_ghost=round(float(g.fp.mean()), 3),
               excess=round(float(x.mean()), 3), t=round(t, 2), p_one=round(p, 4), usd_wall=round(float(w.usd.mean()), 2))
    res['verdict'] = 'CONFIRMED' if res['excess'] > 0 and p <= 0.05 and res['usd_wall'] > 0 else ('LEAN' if res['excess'] > 0 and p <= 0.10 else 'NOT CONFIRMED')
    os.makedirs(OUTD, exist_ok=True); json.dump(res, open(rd, 'w'), indent=1); print(json.dumps(res, indent=1))


# ---- 250-volume bars for ES (amendment B1, docs/VIX_WALL_PROXY_EXPLORE_20261216.md, written before any 250V outcome)
VBARS, VVIS, VMIN = 250, 700, 25   # the user's 12-16 ES screen = ~700 250V bars (11:15-13:50); a line = >= 25 bars in a row (~5 min in RTH)


def walls_v(D, root='ES', V=VBARS):
    import wall_volbars as WV
    gt = np.concatenate([D[d]['gt'] for d in D]); side = np.concatenate([D[d]['side'] for d in D]); L = np.concatenate([D[d]['L'] for d in D]); q = np.concatenate([D[d]['q'] for d in D])
    st = WV.bar_starts(root, int(gt.min()), int(gt.max()) + 1, V); st = np.r_[st, np.iinfo(np.int64).max // 2]
    bar = np.searchsorted(st, gt, 'right') - 1; k = bar >= 0
    B = pd.DataFrame({'bar': bar[k], 'side': side[k], 'L': L[k], 'q': q[k]}).groupby(['bar', 'side', 'L'], as_index=False).q.max()
    bmax = B.groupby('bar').q.max().sort_index(); vis = pd.Series(bmax.values).rolling(VVIS, min_periods=1).max().values
    B = B.merge(pd.DataFrame({'bar': bmax.index.values, 'vis': vis}), on='bar'); S = B[B.q > A.SHOW * B.vis].sort_values(['side', 'L', 'bar']); out = []
    for (sd, lv), g in S.groupby(['side', 'L']):
        b = g.bar.values; starts = np.r_[0, np.where(np.diff(b) > 2)[0] + 1]; ends = np.r_[starts[1:] - 1, len(b) - 1]; n = 0
        for s0, e in zip(starts, ends):
            if e - s0 + 1 < VMIN: continue
            out.append((sd, lv, int(st[min(b[s0 + VMIN - 1] + 1, len(st) - 1)]), int(st[min(b[e] + 2, len(st) - 1)]), n)); n += 1
    return pd.DataFrame(out, columns=['side', 'L', 'tfrom', 'tto', 'ep'])


def es_with_volume():
    orig_w, orig_t = A.walls, A.TFS
    A.walls = lambda D, tf: walls_v(D) if tf == 250 else orig_w(D, tf); A.TFS = (5, 30, 250)   # 250 = the 250-VOLUME bars (wl rows are int64)
    try:
        T = A.run('ES', True)
    finally:
        A.walls, A.TFS = orig_w, orig_t
    return T


if __name__ == '__main__':
    if sys.argv[1:2] == ['--es-count']: es_count()
    elif sys.argv[1:2] == ['--es-forward']: es_forward()
    elif sys.argv[1:2] == ['--es-250v']:
        T = es_with_volume(); T.to_csv(os.path.join(OUTD, 'ES_entries_250v.csv'), index=False); A.describe('ES', T)
    else: describe(build(sys.argv[1:] or ['VXF27', 'VXZ26']))
