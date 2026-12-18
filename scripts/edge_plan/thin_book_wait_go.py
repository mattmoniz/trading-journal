#!/usr/bin/env python3
"""Register row 672 (explore, THREE counted tests, Holm; prereg docs/THIN_BOOK_WAIT_THEN_GO_EXPLORE_20261217.md): when the NQ book goes thin, wait W seconds
(30 / 60 / 120), then go with the way price moved; out 15 minutes later. Against 5 random times a event, same rule, same pass.
Stages, each its own command:  count (outcome-free: events per session) | look | run (refused without the look marker)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/thin_book_wait_go.py <stage>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import book_thickness_range as K  # noqa: E402  (the same files and contract match as row 670)
ROOT = K.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'thin_book_wait_go'); MK = os.path.join(OUT, 'look.txt')
FAMILY = CLAIM = 'thin_book_wait_go_20261217'; PREREG = 'docs/THIN_BOOK_WAIT_THEN_GO_EXPLORE_20261217.md'; SCRIPT = 'scripts/edge_plan/thin_book_wait_go.py'
S0, S1, NS = 34200, 57600, 23400                       # 09:30:00 .. 16:00:00 (seconds of day)
E0, E1, QUIET, COOL, ROLL = 35100, 55800, 300, 900, 60   # events 09:45-15:30; >= 300 s above the line first; one a 15 min; 60 s book median
WAITS, H_MAIN, H_DESC, COST, N_RAND, PRIOR, PRIOR_MIN, Q_THIN, Q_THICK, BOOT = (30, 60, 120), 900, (300, 1800), 1.0, 5, 20, 10, 0.10, 0.90, 2000
FIRST = pd.Timestamp('2026-07-23')


def sessions():
    """Per session: mid price and log book per second (09:30-16:00), and the minute-of-day mean log book."""
    files = K.pick_files(K.bars()); out = []
    for td, (p, n, tag) in sorted(files.items()):
        x = pd.read_csv(p, sep='\t', header=None, usecols=[0, 1, 2, 7, 8], names=['s', 'bid', 'ask', 'b40', 'a40'])
        x = x[(x.s >= S0) & (x.s < S1)].drop_duplicates('s').set_index('s').reindex(range(S0, S1))
        ok = (x.bid > 0) & (x.ask > x.bid) & (x.ask - x.bid <= 5)
        mid = ((x.bid + x.ask) / 2).where(ok).ffill().to_numpy()
        book = (x.b40 + x.a40).where((x.b40 + x.a40) > 0)
        lb = np.log(book.rolling(ROLL, min_periods=30).median()).to_numpy()
        minute = np.log(book).groupby((np.arange(NS)) // 60).mean().reindex(range(NS // 60)).to_numpy()
        out.append(dict(td=td, mid=mid, lb=lb, minute=minute))
    return out


def z_and_lines(S):
    """z per second vs the prior-20-session minute norm; the thin / thick lines = 10th / 90th pct of the prior sessions' z (>= 10 sessions with z)."""
    for i, s in enumerate(S):
        prev = [S[j]['minute'] for j in range(max(0, i - PRIOR), i)]
        if len(prev) >= PRIOR_MIN:
            norm = np.nanmean(np.vstack(prev), axis=0); s['z'] = s['lb'] - np.repeat(norm, 60)
        else:
            s['z'] = None
        zs = [S[j]['z'] for j in range(max(0, i - PRIOR), i) if S[j].get('z') is not None]
        if s['z'] is not None and len(zs) >= PRIOR_MIN:
            allz = np.concatenate(zs); allz = allz[np.isfinite(allz)]; s['thin'], s['thick'] = float(np.quantile(allz, Q_THIN)), float(np.quantile(allz, Q_THICK))
        else:
            s['thin'] = s['thick'] = None
    return [s for s in S if s['thin'] is not None and s['td'] >= FIRST]


def events(s, kind='thin'):
    z, line = s['z'], s[kind]; hit = (z <= line) if kind == 'thin' else (z >= line); hit = np.where(np.isfinite(z), hit, False); out, run, last = [], 0, -10 ** 9
    for k in range(NS):
        sec = S0 + k
        if hit[k]:
            if E0 <= sec <= E1 and run >= QUIET and sec - last >= COOL: out.append(k); last = sec
            run = 0
        else:
            run += 1
    return out


def trade(mid, k, W, H):
    a, b = k + W, k + W + H
    if b >= NS or not (np.isfinite(mid[k]) and np.isfinite(mid[a]) and np.isfinite(mid[b])): return None
    side = np.sign(mid[a] - mid[k])
    if side == 0: return None
    return float(side * (mid[b] - mid[a]) - COST), float(abs(mid[b] - mid[a])), int(side)


def count():
    S = z_and_lines(sessions()); n = [len(events(s)) for s in S]; nk = [len(events(s, 'thick')) for s in S]
    flat = {W: float(np.mean([trade(s['mid'], k, W, H_MAIN) is None for s in S for k in events(s)])) for W in WAITS}
    print(json.dumps(dict(sessions=len(S), first=str(S[0]['td'].date()), last=str(S[-1]['td'].date()), thin_events=int(sum(n)), per_session=round(float(np.mean(n)), 2),
                          thick_events=int(sum(nk)), no_side_or_no_exit_share=flat)))


def look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'): sys.exit('look already logged: ' + open(MK).read().strip())
    lk = dict(family=FAMILY, dataWindow='NQ per-second RTH book + bid/ask 2026-07-23..2026-12-16 (after the held-back year)', kind='EXPLORE', tests=3,
              label='row 672: thin book, wait 30/60/120 s, go with the move, out 15 min; vs random times', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY, notes={'holm': 0.05})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; open(MK, 'w').write(str(lid) + '\n'); print('look', lid)


def rows(S, W, H, kind='thin', rand=True):
    out = []; rng = np.random.default_rng(672 + W)
    for s in S:
        ev = events(s, kind)
        for k in ev:
            t = trade(s['mid'], k, W, H)
            if t: out.append(dict(td=s['td'], grp='event', ret=t[0], mv=t[1], side=t[2], k=k))
        if rand:
            for k in rng.integers(E0 - S0, E1 - S0 + 1, N_RAND * len(ev)):
                t = trade(s['mid'], int(k), W, H)
                if t: out.append(dict(td=s['td'], grp='random', ret=t[0], mv=t[1], side=t[2], k=int(k)))
    return pd.DataFrame(out)


def gap_stats(X):
    g = X.groupby(['td', 'grp']).ret.agg(['sum', 'count']).unstack('grp').fillna(0); days = g.index.to_numpy()
    def gap(G): return G[('sum', 'event')].sum() / G[('count', 'event')].sum() - G[('sum', 'random')].sum() / G[('count', 'random')].sum()
    obs = float(gap(g)); rng = np.random.default_rng(1); bb = np.array([gap(g.loc[rng.choice(days, len(days))]) for _ in range(BOOT)])
    mid = days[len(days) // 2]; halves = [float(gap(g[g.index < mid])), float(gap(g[g.index >= mid]))]
    return obs, float((bb <= 0).mean()), [float(np.quantile(bb, 0.05)), float(np.quantile(bb, 0.95))], halves


def run():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: log the look first'
    S = z_and_lines(sessions()); res, ps = {}, []
    for W in WAITS:
        X = rows(S, W, H_MAIN); e = X[X.grp == 'event']; r = X[X.grp == 'random']; obs, p, ci, halves = gap_stats(X)
        res[W] = dict(n_event=int(len(e)), n_random=int(len(r)), event_pts=float(e.ret.mean()), random_pts=float(r.ret.mean()), gap_pts=obs, ci90=ci, p=p, halves=halves,
                      event_usd=float(2 * e.ret.mean()), travel_event=float(e.mv.mean()), travel_random=float(r.mv.mean()),
                      long=[int((e.side == 1).sum()), float(e[e.side == 1].ret.mean())], short=[int((e.side == -1).sum()), float(e[e.side == -1].ret.mean())])
        ps.append(p)
    order, run_ = np.argsort(ps), 0.0
    for rank, i in enumerate(order):
        run_ = max(run_, min(1.0, (len(ps) - rank) * ps[i])); res[WAITS[i]]['holm'] = run_
    for W in WAITS:
        t = res[W]; t['passed'] = bool(t['holm'] <= 0.05 and t['event_pts'] > 0 and min(t['halves']) > 0)
        print(f"COUNTED wait {W}s: thin-book events {t['event_pts']:+.2f} pts after cost (n {t['n_event']}, ~${t['event_usd']:+.2f}/MNQ) vs random {t['random_pts']:+.2f} (n {t['n_random']}); "
              f"gap {t['gap_pts']:+.2f} (90% {t['ci90'][0]:+.2f}..{t['ci90'][1]:+.2f}) p {t['p']:.3f} Holm {t['holm']:.3f}; halves {t['halves'][0]:+.2f}/{t['halves'][1]:+.2f}; "
              f"travel {t['travel_event']:.1f} vs {t['travel_random']:.1f} pts; long {t['long']} short {t['short']} -> {'PASS' if t['passed'] else 'NOT SHOWN'}")
    desc = {}
    for W in WAITS:
        for H in H_DESC:
            X = rows(S, W, H); desc[f'W{W}_H{H // 60}m'] = dict(event=round(float(X[X.grp == 'event'].ret.mean()), 2), random=round(float(X[X.grp == 'random'].ret.mean()), 2), n=int((X.grp == 'event').sum()))
        Xk = rows(S, W, H_MAIN, 'thick', rand=False); desc[f'W{W}_thick'] = dict(event=round(float(Xk.ret.mean()), 2) if len(Xk) else None, n=int(len(Xk)), travel=round(float(Xk.mv.mean()), 1) if len(Xk) else None)
    # contraction -> expansion: the 15 minutes before the event quiet (range below the session's median 15-min range so far) vs busy
    X = rows(S, 60, H_MAIN, rand=False); mids = {s['td']: s['mid'] for s in S}
    pr = [np.nanmax(mids[td][max(0, k - 900):k]) - np.nanmin(mids[td][max(0, k - 900):k]) if k > 60 else np.nan for td, k in zip(X.td, X.k)]
    X['pre'] = pr; m = X.pre.median(); desc['W60_after_quiet15'] = dict(n=int((X.pre <= m).sum()), pts=round(float(X[X.pre <= m].ret.mean()), 2)); desc['W60_after_busy15'] = dict(n=int((X.pre > m).sum()), pts=round(float(X[X.pre > m].ret.mean()), 2))
    for k_, v in desc.items(): print(' ', k_, v)
    json.dump(dict(counted={str(k): v for k, v in res.items()}, described=desc, look=open(MK).read().strip()), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)


if __name__ == '__main__':
    a = sys.argv[1:]; st = dict(count=count, look=look, run=run)
    if len(a) == 1 and a[0] in st: st[a[0]]()
    else: print(__doc__)
