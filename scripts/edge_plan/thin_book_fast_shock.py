#!/usr/bin/env python3
"""Explore (TWO counted tests, Holm; prereg docs/THIN_BOOK_FAST_SHOCK_EXPLORE_20261217.md):
Fixes Row 672's 60s-median lag, 1-tick noise trigger, raw points, and macro-news mixing.
  T1: Fast 5s near-book THIN shock + real 30s move (>= 0.012 ADR20) -> go WITH move (15m, R units) vs matched-move random times.
  T2: Fast 5s near-book THICK book + real 30s move (>= 0.012 ADR20) -> FADE move (15m, R units) vs matched-move random fades.
Stages: count (outcome-free) | look (logs research_looks) | run (refused without look marker).
Run: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/thin_book_fast_shock.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import book_thickness_range as K  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'thin_book_fast_shock')
MK = os.path.join(OUT, 'look.txt')
FAMILY = CLAIM = 'thin_book_fast_shock_20261217'
PREREG = 'docs/THIN_BOOK_FAST_SHOCK_EXPLORE_20261217.md'
SCRIPT = 'scripts/edge_plan/thin_book_fast_shock.py'

S0, S1, NS = 34200, 57600, 23400           # 09:30..16:00 ET
E0, E1 = 35100, 55800                      # 09:45..15:30 ET
# Exclude scheduled 10:00 macro & 14:00 FOMC windows (seconds of day)
NEWS_EX = ((35940, 36120), (50340, 50520))
QUIET, COOL, ROLL = 180, 900, 5            # 5-second fast median (reacts in ~3s!)
W, H_MAIN, COST, N_RAND = 30, 900, 1.0, 5
MIN_MV_ADR = 0.012                         # ~6-10 pts real 30s move (filters 1-tick noise)
RACE_ADR = 0.05                            # symmetric first-passage barrier (+/- 0.05 ADR20)
PRIOR, PRIOR_MIN, Q_THIN, Q_THICK, BOOT = 20, 10, 0.05, 0.90, 2000
FIRST = pd.Timestamp('2026-07-23')


def _is_news(sec):
    return any(a <= sec <= b for a, b in NEWS_EX)


def load_sessions():
    B = K.bars()
    sess = B.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'))
    adr_map = (sess.h - sess.l).shift(1).rolling(20, min_periods=15).mean().to_dict()
    files = K.pick_files(B)
    S = []
    for td, (p, n, tag) in sorted(files.items()):
        adr = adr_map.get(td, np.nan)
        if not np.isfinite(adr) or adr <= 0:
            continue
        x = pd.read_csv(p, sep='\t', header=None, usecols=[0, 1, 2, 5, 6], names=['s', 'bid', 'ask', 'b10', 'a10'])
        x = x[(x.s >= S0) & (x.s < S1)].drop_duplicates('s').set_index('s').reindex(range(S0, S1))
        ok = (x.bid > 0) & (x.ask > x.bid) & (x.ask - x.bid <= 5)
        mid = ((x.bid + x.ask) / 2).where(ok).ffill().to_numpy()
        spr = (x.ask - x.bid).where(ok).to_numpy()
        b10 = x.b10.where(x.b10 > 0)
        a10 = x.a10.where(x.a10 > 0)
        tot10 = (b10 + a10).where((b10 + a10) > 0)
        lb = np.log(tot10.rolling(ROLL, min_periods=3).median()).to_numpy()
        # Bid share within 10 ticks (5s median) for asymmetry diagnostics
        bsh = (b10 / tot10).rolling(ROLL, min_periods=3).median().to_numpy()
        minute = np.log(tot10).groupby(np.arange(NS) // 60).mean().reindex(range(NS // 60)).to_numpy()
        S.append(dict(td=td, adr=float(adr), mid=mid, spr=spr, lb=lb, bsh=bsh, minute=minute))

    out = []
    for i, s in enumerate(S):
        prev = S[max(0, i - PRIOR):i]
        if len(prev) >= PRIOR_MIN:
            norm = np.nanmean(np.vstack([q['minute'] for q in prev]), axis=0)
            s['z'] = s['lb'] - np.repeat(norm, 60)
        else:
            s['z'] = None
        zs = [q['z'][::10] for q in prev if q.get('z') is not None]
        if s['z'] is not None and len(zs) >= PRIOR_MIN:
            allz = np.concatenate(zs); allz = allz[np.isfinite(allz)]
            s['thin'], s['thick'] = float(np.quantile(allz, Q_THIN)), float(np.quantile(allz, Q_THICK))
            if s['td'] >= FIRST:
                out.append(s)
    return out


def find_events(s, kind='thin'):
    z, line = s['z'], s[kind]
    hit = (z <= line) if kind == 'thin' else (z >= line)
    hit = np.where(np.isfinite(z), hit, False)
    out, run, last = [], 0, -10 ** 9
    min_mv = MIN_MV_ADR * s['adr']
    mid = s['mid']
    for k in range(NS - W - H_MAIN - 1):
        sec = S0 + k
        if hit[k]:
            if E0 <= sec <= E1 and not _is_news(sec) and run >= QUIET and sec - last >= COOL:
                if np.isfinite(mid[k]) and np.isfinite(mid[k + W]) and abs(mid[k + W] - mid[k]) >= min_mv:
                    out.append(k)
                    last = sec
            run = 0
        else:
            run += 1
    return out


def eval_trade(s, k, direction_mult, H=H_MAIN):
    """direction_mult = +1 (go WITH 30s move) or -1 (FADE 30s move)."""
    mid, adr = s['mid'], s['adr']
    a, b = k + W, k + W + H
    if b >= NS or not (np.isfinite(mid[k]) and np.isfinite(mid[a]) and np.isfinite(mid[b])):
        return None
    mv30 = mid[a] - mid[k]
    if abs(mv30) < MIN_MV_ADR * adr:
        return None
    move_dir = 1 if mv30 > 0 else -1
    side = int(direction_mult * move_dir)
    pts = float(side * (mid[b] - mid[a]) - COST)
    ret_r = pts / adr
    # Symmetric first-passage race (+/- 0.05 ADR20 within 15m)
    bar = RACE_ADR * adr
    path = side * (mid[a + 1:b + 1] - mid[a])
    hit_up = np.flatnonzero(path >= bar)
    hit_dn = np.flatnonzero(path <= -bar)
    u0 = int(hit_up[0]) if len(hit_up) else 10 ** 9
    d0 = int(hit_dn[0]) if len(hit_dn) else 10 ** 9
    race = 1 if (u0 < d0 and u0 < 10 ** 9) else (0 if (d0 < u0 and d0 < 10 ** 9) else np.nan)
    # Refill & asymmetry diagnostics (strictly known by entry time a = k + W!)
    z_chg = float(s['z'][a] - s['z'][k]) if (np.isfinite(s['z'][a]) and np.isfinite(s['z'][k])) else np.nan
    bsh_a = float(s['bsh'][a]) if np.isfinite(s['bsh'][a]) else np.nan
    # ahead_thin: if price moved UP (+1), ask is ahead -> high bsh means asks thinned; if DOWN (-1), bid is ahead -> low bsh means bids thinned
    ahead_thin = bool((move_dir == 1 and bsh_a > 0.55) or (move_dir == -1 and bsh_a < 0.45)) if np.isfinite(bsh_a) else None
    spr_a = float(s['spr'][a]) if np.isfinite(s['spr'][a]) else np.nan
    return dict(td=s['td'], pts=pts, r=ret_r, mv=float(abs(mid[b] - mid[a])), side=side,
                race=race, z_chg=z_chg, ahead_thin=ahead_thin, spr=spr_a, k=k)


def collect(S, kind, direction_mult, H=H_MAIN, seed=700):
    rows = []
    rng = np.random.default_rng(seed)
    for s in S:
        ev = find_events(s, kind)
        if not ev:
            continue
        for k in ev:
            t = eval_trade(s, k, direction_mult, H)
            if t:
                t['grp'] = 'event'
                rows.append(t)
        # Apples-to-apples control: sample same-day non-news seconds that ALSO pass >= 0.012 ADR20 30s move!
        mid = s['mid']
        lo_k, hi_k = E0 - S0, min(E1 - S0, NS - W - H - 1)
        ks = np.arange(lo_k, hi_k + 1)
        secs = S0 + ks
        ok_news = np.array([not _is_news(int(sec)) for sec in secs])
        mv_ok = np.abs(mid[ks + W] - mid[ks]) >= (MIN_MV_ADR * s['adr'])
        pool = ks[ok_news & mv_ok & np.isfinite(mid[ks + W + H])]
        if len(pool):
            picks = rng.choice(pool, size=min(len(pool), N_RAND * len(ev)), replace=(len(pool) < N_RAND * len(ev)))
            for pk in picks:
                t = eval_trade(s, int(pk), direction_mult, H)
                if t:
                    t['grp'] = 'random'
                    rows.append(t)
    return pd.DataFrame(rows)


def gap_stats(X):
    g = X.groupby(['td', 'grp']).r.agg(['sum', 'count']).unstack('grp').fillna(0)
    days = g.index.to_numpy()
    def _gap(G):
        ne, nr = G[('count', 'event')].sum(), G[('count', 'random')].sum()
        if ne == 0 or nr == 0:
            return np.nan
        return float(G[('sum', 'event')].sum() / ne - G[('sum', 'random')].sum() / nr)
    obs = _gap(g)
    rng = np.random.default_rng(1)
    bb = np.array([_gap(g.loc[rng.choice(days, len(days))]) for _ in range(BOOT)])
    bb = bb[np.isfinite(bb)]
    mid = days[len(days) // 2]
    return obs, float((bb <= 0).mean()), [float(np.quantile(bb, 0.05)), float(np.quantile(bb, 0.95))], [_gap(g[g.index < mid]), _gap(g[g.index >= mid])]


def count():
    S = load_sessions()
    n_thin = [len(find_events(s, 'thin')) for s in S]
    n_thick = [len(find_events(s, 'thick')) for s in S]
    print(json.dumps(dict(
        sessions=len(S), first=str(S[0]['td'].date()), last=str(S[-1]['td'].date()),
        thin_shock_events=int(sum(n_thin)), thin_per_day=round(float(np.mean(n_thin)), 2),
        thick_book_events=int(sum(n_thick)), thick_per_day=round(float(np.mean(n_thick)), 2),
    ), indent=1))


def look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('look already logged: ' + open(MK).read().strip())
    lk = dict(
        family=FAMILY,
        dataWindow='NQ per-second RTH book (5s near-book b10+a10) 2026-07-23..2026-12-16, news-excluded',
        kind='EXPLORE', tests=2,
        label='T1 Fast thin-book shock continuation + T2 Thick-book fade mirror (>=0.012 ADR20 30s move, R units, matched-move control)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
        notes={'holm': 0.05, 'tests': ['T1_thin_shock_go', 'T2_thick_book_fade']},
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(MK, 'w').write(str(lid) + '\n')
    print('look', lid)


def _describe_arm(X):
    e = X[X.grp == 'event']
    r = X[X.grp == 'random']
    out = dict(
        race_event_wr=round(100.0 * float(e['race'].dropna().mean()), 1) if e['race'].notna().any() else None,
        race_event_n=int(e['race'].notna().sum()),
        race_rand_wr=round(100.0 * float(r['race'].dropna().mean()), 1) if r['race'].notna().any() else None,
        long=[int((e.side == 1).sum()), round(float(e[e.side == 1].r.mean()), 4), round(float(e[e.side == 1].pts.mean()), 2)],
        short=[int((e.side == -1).sum()), round(float(e[e.side == -1].r.mean()), 4), round(float(e[e.side == -1].pts.mean()), 2)],
    )
    # Refill vs stayed thin during 30s wait
    ref = e[e['z_chg'] > 0]; stay = e[e['z_chg'] <= 0]
    out['refilled_30s'] = dict(n=int(len(ref)), mean_r=round(float(ref.r.mean()), 4) if len(ref) else None, pts=round(float(ref.pts.mean()), 2) if len(ref) else None)
    out['stayed_thin_30s'] = dict(n=int(len(stay)), mean_r=round(float(stay.r.mean()), 4) if len(stay) else None, pts=round(float(stay.pts.mean()), 2) if len(stay) else None)
    # Asymmetric ahead-of-move thinning
    ah = e[e['ahead_thin'] == True]; bh = e[e['ahead_thin'] == False]  # noqa: E712
    out['ahead_thinned'] = dict(n=int(len(ah)), mean_r=round(float(ah.r.mean()), 4) if len(ah) else None, pts=round(float(ah.pts.mean()), 2) if len(ah) else None)
    out['behind_thinned'] = dict(n=int(len(bh)), mean_r=round(float(bh.r.mean()), 4) if len(bh) else None, pts=round(float(bh.pts.mean()), 2) if len(bh) else None)
    # Spread jump (>= 1.5 pts vs normal)
    ws = e[e['spr'] >= 1.5]; ns = e[e['spr'] < 1.5]
    out['wide_spread'] = dict(n=int(len(ws)), mean_r=round(float(ws.r.mean()), 4) if len(ws) else None, pts=round(float(ws.pts.mean()), 2) if len(ws) else None)
    out['normal_spread'] = dict(n=int(len(ns)), mean_r=round(float(ns.r.mean()), 4) if len(ns) else None, pts=round(float(ns.pts.mean()), 2) if len(ns) else None)
    return out


def run():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: log look first'
    S = load_sessions()
    specs = [('T1_thin_shock_go', 'thin', 1, 701), ('T2_thick_book_fade', 'thick', -1, 702)]
    res, ps = {}, []
    for nm, kind, dmult, seed in specs:
        X = collect(S, kind, dmult, H_MAIN, seed)
        e = X[X.grp == 'event']; r = X[X.grp == 'random']
        obs, p, ci, halves = gap_stats(X)
        res[nm] = dict(
            n_event=int(len(e)), n_random=int(len(r)), days=int(e.td.nunique()),
            event_r=round(float(e.r.mean()), 4), random_r=round(float(r.r.mean()), 4),
            gap_r=round(obs, 4), ci90_r=[round(ci[0], 4), round(ci[1], 4)],
            p=round(p, 4), halves_r=[round(halves[0], 4), round(halves[1], 4)],
            event_pts=round(float(e.pts.mean()), 2), random_pts=round(float(r.pts.mean()), 2),
            travel_event=round(float(e.mv.mean()), 1), travel_random=round(float(r.mv.mean()), 1),
            details=_describe_arm(X),
        )
        ps.append(p)
    # Holm adjustment across the 2 counted tests
    order = np.argsort(ps); run_h = 0.0
    keys = [s[0] for s in specs]
    for rank, i in enumerate(order):
        run_h = max(run_h, min(1.0, (len(ps) - rank) * ps[i]))
        t = res[keys[i]]
        t['holm'] = round(run_h, 4)
        t['passed'] = bool(t['holm'] <= 0.05 and t['event_r'] > 0 and min(t['halves_r']) > 0)

    # Extra horizons (5m & 30m) described
    horizons = {}
    for nm, kind, dmult, seed in specs:
        for H in (300, 1800):
            X = collect(S, kind, dmult, H, seed + H)
            e = X[X.grp == 'event']; r = X[X.grp == 'random']
            horizons[f'{nm}_{H // 60}m'] = dict(n=int(len(e)), event_r=round(float(e.r.mean()), 4), random_r=round(float(r.r.mean()), 4), event_pts=round(float(e.pts.mean()), 2))

    out = dict(look=open(MK).read().strip(), counted=res, horizons=horizons)
    os.makedirs(OUT, exist_ok=True)
    json.dump(out, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    for k in keys:
        t = res[k]
        print(f"COUNTED {k}: event {t['event_r']:+.4f} R ({t['event_pts']:+.2f} pts, n={t['n_event']}) vs matched-move rand {t['random_r']:+.4f} R ({t['random_pts']:+.2f} pts); "
              f"gap {t['gap_r']:+.4f} R (90% {t['ci90_r'][0]:+.4f}..{t['ci90_r'][1]:+.4f}) p={t['p']:.4f} Holm={t['holm']:.4f}; halves {t['halves_r']} -> {'PASS' if t['passed'] else 'NOT SHOWN'}")
        d = t['details']
        print(f"  race(+/-0.05 ADR): event {d['race_event_wr']}% (n={d['race_event_n']}) vs rand {d['race_rand_wr']}% | L={d['long']} S={d['short']}")
        print(f"  30s refill: {d['refilled_30s']} | stayed: {d['stayed_thin_30s']}")
        print(f"  asymmetry: ahead_thin={d['ahead_thinned']} | behind_thin={d['behind_thinned']} | wide_spr={d['wide_spread']}")


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(count=count, look=look, run=run)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
