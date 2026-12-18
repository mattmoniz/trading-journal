"""Walls on ANY timeframe, distances in the market's own units (design: docs/WALL_ANY_TIMEFRAME_EXPLORE_20261216.md, written before any outcome). Described, no verdict.
Walls = prices that SHOW on a redraw of the user's Market Depth Historical Graph (wall_chart_grid.py 10-s max-size grid) at 5-min and / or 30-min bars:
bar-max size > 10% of the largest bar-max over the prior 150 bars (visible at all on the screen), for >= 3 bars in a row (A1: a lasting line, not only bright ones). A bar's max is known at its END: a wall is live from the end of its first showing bar
until one bar after the end of its last (gaps <= 1 bar join). Tagged by the timeframes it is live on at the entry and by its earlier appearances at that price (flashes).
Speed unit U per day = median 30-min high-low of the 1-s mid over the prior 48 half-hours of data (causal). Near 0.25 U, push 0.5 U (the A3 entry of wall_age_map.py),
first passage +/- 0.75 U from the entry within 2 h. Mirror ghost: the level the same distance from the other best at the wall's live start, not live on any timeframe then.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/wall_any_tf.py [CL GC NQ]"""
import glob
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wall_age_map as M  # noqa: E402
from wall_chart_grid import OUT as GOUT  # noqa: E402

TFS = (5, 30); VIS = 150; SHOW = 0.10; MINBARS = 3;   # A1 (before any outcome): visible at all (above the user's near-black Range 0, <= 10%) for >= 3 bars in a row
HZ_US = 7_200_000_000; OUTD = os.path.join(M.ROOT, 'scratch', 'tape_state', 'wall_any_tf')


def load(root):
    """Per date: 1-s best bid / ask (v3 npz) and the grid in ABSOLUTE ticks."""
    D = {}
    for p in sorted(glob.glob(os.path.join(M.OUT, root, '*.npz'))):
        d = os.path.basename(p)[:10]; pg = os.path.join(GOUT, root, f'{d}.npz')
        if not os.path.exists(pg): continue
        z = np.load(p); g = np.load(pg); assert int(z['base']) == int(g['base']), (root, d)
        r = g['rows'].astype(np.int64); D[d] = dict(base=int(z['base']), s_t=z['s_t'], bb=z['s_bb'].astype(np.int64), ba=z['s_ba'].astype(np.int64),
                                                   gt=g['slot_t'][r[:, 0]], side=r[:, 1], L=r[:, 2] + int(z['base']), q=r[:, 3])
    return D


def walls(D, tf):
    """Live intervals (absolute ticks) of prices showing on tf-minute bars: rows (side, Labs, live_from_us, live_to_us, episode_no_at_price)."""
    gt = np.concatenate([D[d]['gt'] for d in D]); side = np.concatenate([D[d]['side'] for d in D]); L = np.concatenate([D[d]['L'] for d in D]); q = np.concatenate([D[d]['q'] for d in D])
    bar = gt // (tf * 60_000_000)
    B = pd.DataFrame({'bar': bar, 'side': side, 'L': L, 'q': q}).groupby(['bar', 'side', 'L'], as_index=False).q.max()
    bmax = B.groupby('bar').q.max().sort_index(); bars = bmax.index.values
    vis = pd.Series(bmax.values).rolling(VIS, min_periods=1).max().values; B = B.merge(pd.DataFrame({'bar': bars, 'vis': vis}), on='bar')
    S = B[B.q > SHOW * B.vis].sort_values(['side', 'L', 'bar'])
    out = []
    for (sd, lv), g in S.groupby(['side', 'L']):
        b = g.bar.values; starts = np.r_[0, np.where(np.diff(b) > 2)[0] + 1]; ends = np.r_[starts[1:] - 1, len(b) - 1]
        k = 0
        for s, e in zip(starts, ends):
            if e - s + 1 < MINBARS: continue
            out.append((sd, lv, (b[s + MINBARS - 1] + 1) * tf * 60_000_000, (b[e] + 2) * tf * 60_000_000, k)); k += 1
    return pd.DataFrame(out, columns=['side', 'L', 'tfrom', 'tto', 'ep'])


def speed_unit_bars(D, root):
    """Same unit from the stitched 1-min bars (high - low per 30 min, prior 48 half-hours before the date's first second; causal). Used for the description only
    (2026-12-16 16:00: the depth files alone leave crude 3 / gold 2 usable days); forward rule M keeps speed_unit()."""
    b = pd.read_parquet(os.path.join(M.ROOT, 'scratch', 'stat_model', f'stitched_1m_{root}.parquet'), columns=['high', 'low'], filters=[('trade_date', '>=', pd.Timestamp('2026-11-15'))])
    us = ((b.index - M.EPOCH).total_seconds().astype('int64') * 1_000_000); h = b.high.groupby(us // 1_800_000_000).max() - b.low.groupby(us // 1_800_000_000).min(); h = h / M.TICK[root]; U = {}
    for d in D:
        prior = h[h.index < D[d]['s_t'][0] // 1_800_000_000].tail(48); U[d] = float(prior.median()) if len(prior) >= 24 else np.nan
    return U


def speed_unit(D):
    """Per date: median 30-min high-low (ticks) over the prior 48 half-hours of data (causal: data before the date's first second)."""
    m = pd.concat([pd.Series((D[d]['bb'] + D[d]['ba']) / 2.0 + D[d]['base'], index=D[d]['s_t']) for d in D]).sort_index()
    hh = m.groupby(m.index // 1_800_000_000).agg(lambda x: x.max() - x.min()); U = {}
    for d in D:
        prior = hh[hh.index < D[d]['s_t'][0] // 1_800_000_000].tail(48)
        U[d] = float(prior.median()) if len(prior) >= 24 else np.nan
    return U


def live_any(W, sd, Labs, t):
    m = (W.side == sd) & (W.L == Labs) & (W.tfrom <= t) & (W.tto > t); return bool(m.any())


def run(root, bars=False):
    D = load(root); U = speed_unit_bars(D, root) if bars else speed_unit(D); WS = {tf: walls(D, tf) for tf in TFS}; rows = []
    allw = pd.concat([w.assign(tf=tf) for tf, w in WS.items()])
    for d, z in D.items():
        u = U[d]
        if not np.isfinite(u) or u < 4: continue
        near, push, k = max(2, int(round(0.25 * u))), max(3, int(round(0.5 * u))), 0.75 * u
        t0, t1 = z['s_t'][0], z['s_t'][-1]; wl = []
        for tf, W in WS.items():
            X = W[(W.tto > t0) & (W.tfrom < t1)]
            for r in X.itertuples():
                ts = max(r.tfrom, t0); i = min(np.searchsorted(z['s_t'], ts), len(z['s_t']) - 1); bb, ba = z['bb'][i], z['ba'][i]; Lrel = r.L - z['base']
                dd = (bb - Lrel) if r.side == 0 else (Lrel - ba)
                if dd < near: continue   # a wall must be ahead of price (beyond near) when it goes live
                Lg = ba + dd if r.side == 0 else bb - dd
                ok_g = not live_any(allw, 1 - r.side, Lg + z['base'], ts)
                wl.append((r.side, Lrel, ts, min(r.tto, t1), len(wl), 0, tf, r.ep))
                if ok_g: wl.append((1 - r.side, Lg, ts, min(r.tto, t1), len(wl), 1, tf, r.ep))
        if not wl: continue
        A = np.array(wl, np.int64); out = np.zeros((M.MAXE, 8), np.int64)
        n = M.wall_events(z['s_t'], z['bb'], z['ba'], A[:, :6], near, out, push); E = out[:n]; E = E[E[:, 1] == 2]
        mid = (z['bb'] + z['ba']) / 2.0
        for e in E:
            a = A[e[0]]; sg = 1 if a[0] == 0 else -1; i = e[5]; x0 = mid[i]; fp = 0; last = 0.0; j = i + 1
            while j < len(z['s_t']) and z['s_t'][j] - z['s_t'][i] <= HZ_US:
                x = sg * (mid[j] - x0); last = x
                if x >= k: fp = 1; break
                if x <= -k: fp = -1; break
                j += 1
            usd = (k if fp == 1 else (-k if fp == -1 else last)) * M.USD_TICK[root] - M.COST[root]
            rows.append(dict(date=d, U=u, tf=int(a[6]), ep=int(a[7]), ghost=int(a[5]), side=int(a[0]), L=int(a[1]) + z['base'], t=int(e[6]), num=int(e[2]), fp=fp, usd=usd))
    T = pd.DataFrame(rows)
    if T.empty: return T
    tfset = T[T.ghost == 0].groupby(['side', 'L', 't']).tf.apply(lambda x: '+'.join(str(v) for v in sorted(set(x))))
    T = T.sort_values('tf').drop_duplicates(['ghost', 'side', 'L', 't']); T['tfset'] = [tfset.get((s, lv, t), 'ghost') for s, lv, t in zip(T.side, T.L, T.t)]
    return T


def describe(root, T):
    print(f'\n== {root}: {T.date.nunique()} days (speed U ticks per day: {T.groupby("date").U.first().round(0).to_dict()}); entries wall {int((T.ghost == 0).sum())} ghost {int((T.ghost == 1).sum())}')
    print('   fp = +1 went 0.75 U further first, -1 came back 0.75 U first (2 h); wall | ghost; days wall ahead')

    def line(lab, m, mg=None):
        X = T[m]; G = T[(T.ghost == 1) & (mg if mg is not None else (T.ghost == 1))]; w = X[X.ghost == 0]
        d = pd.concat([w.groupby('date').fp.mean().rename('w'), G.groupby('date').fp.mean().rename('g')], axis=1).dropna()
        print(f'   {lab:34s} wall {w.fp.mean():+.3f} n {len(w):4d} ${w.usd.mean():+6.2f} | ghost {G.fp.mean():+.3f} n {len(G):4d} | ahead {int((d.w > d.g).sum())}/{len(d)}')
    line('all', T.ghost >= 0)
    for ng, mm in (('test 1', T.num == 1), ('test 2', T.num == 2), ('test 3+', T.num >= 3)):
        line(ng, mm, mm)
    for s in sorted(T[T.ghost == 0].tfset.unique()):
        line(f'shows on {s}-min', T.tfset == s)
        line(f'shows on {s}-min, test 2+', (T.tfset == s) & (T.num >= 2), T.num >= 2)
    line('flashed before (2nd+ appearance)', T.ep >= 1, T.ep >= 1)
    line('first appearance', T.ep == 0, T.ep == 0)


FWD_FIRST, FWD_MIN = '2026-12-17', 20


def forward():
    """Forward rule M (docs/WALL_ANY_TIMEFRAME_EXPLORE_20261216.md, frozen 2026-12-16 15:50): walls live on BOTH 5 and 30-min, crude + gold, market-days from 2026-12-17."""
    rd = os.path.join(OUTD, 'forward_judge.json'); assert not os.path.exists(rd), 'refused: already judged'
    parts = []
    for root in ('CL', 'GC'):
        T = run(root)
        if len(T): parts.append(T[T.date >= FWD_FIRST].assign(root=root))
    T = pd.concat(parts) if parts else pd.DataFrame(columns=['root', 'date', 'ghost', 'tfset', 'fp', 'usd'])
    w = T[(T.ghost == 0) & (T.tfset == '5+30')]; g = T[T.ghost == 1]
    d = pd.concat([w.groupby(['root', 'date']).fp.mean().rename('w'), g.groupby(['root', 'date']).fp.mean().rename('g')], axis=1).dropna()
    print(f'forward market-days with both: {len(d)} (need {FWD_MIN}); wall entries {len(w)}')
    if len(d) < FWD_MIN: return
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='wall_any_tf_forward_20261216', dataWindow=f'CL / GC recorded depth {FWD_FIRST}..', kind='EXPLORE', tests=1,
                        script='scripts/tape_state/wall_any_tf.py', prereg='docs/WALL_ANY_TIMEFRAME_EXPLORE_20261216.md', claimSlug='wall_any_tf_forward_20261216', label='Row 622 forward judge: walls on BOTH 5 and 30-min vs ghost'))],
                       cwd=M.ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]
    from scipy import stats as SS
    x = d.w - d.g; t = float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))); p = float(SS.t.sf(t, len(x) - 1))
    res = dict(look=json.loads(r.stdout.strip().splitlines()[-1])['id'], market_days=int(len(x)), n_wall=int(len(w)), fp_wall=round(float(w.fp.mean()), 3), fp_ghost=round(float(g.fp.mean()), 3),
               excess=round(float(x.mean()), 3), t=round(t, 2), p_one=round(p, 4), usd_wall=round(float(w.usd.mean()), 2))
    res['verdict'] = 'CONFIRMED' if res['excess'] > 0 and p <= 0.05 and res['usd_wall'] > 0 else ('LEAN' if res['excess'] > 0 and p <= 0.10 else 'NOT CONFIRMED')
    json.dump(res, open(rd, 'w'), indent=1); print(json.dumps(res, indent=1))


def forward_count():
    """Counts only (no outcome): forward market-days with depth + grid built."""
    for root in ('CL', 'GC'):
        ds = [os.path.basename(p)[:10] for p in glob.glob(os.path.join(GOUT, root, '*.npz'))]; print('M', root, 'forward grid days', sum(d >= FWD_FIRST for d in ds))


if __name__ == '__main__' and sys.argv[1:2] == ['--forward']:
    os.makedirs(OUTD, exist_ok=True); forward(); sys.exit(0)
if __name__ == '__main__' and sys.argv[1:2] == ['--count']:
    forward_count(); sys.exit(0)
if __name__ == '__main__':
    BARS = '--bars' in sys.argv; roots = [a for a in sys.argv[1:] if not a.startswith('--')] or ['CL', 'GC']
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='wall_any_tf_20261216', dataWindow=f'{"/".join(roots)} recorded depth 2026-12-11..16', kind='EXPLORE', tests=0,
                        script='scripts/tape_state/wall_any_tf.py', prereg='docs/WALL_ANY_TIMEFRAME_EXPLORE_20261216.md', claimSlug='wall_any_tf_20261216',
                        label='Walls shown on 5 / 30-min redraws, speed-scaled pull-away entries, wall vs ghost, described' + (' (speed unit from 1-min bars: all 4 days)' if BARS else '')))], cwd=M.ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-300:]; print('look', json.loads(r.stdout.strip().splitlines()[-1])['id'])
    os.makedirs(OUTD, exist_ok=True)
    for root in roots:
        T = run(root, BARS)
        if T.empty: print(root, 'no entries'); continue
        T.to_csv(os.path.join(OUTD, f'{root}_entries{"_bars" if BARS else ""}.csv'), index=False); describe(root, T)
