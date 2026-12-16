#!/usr/bin/env python3
"""Row 503 audit (0 counted tests): an INDEPENDENT re-derivation of the two rules that passed in scripts/edge_plan/authors_other_rules.py (ORB5 and BAND), written from
the prereg text and sharing no code with it. It reads the other bar store (scratch/stat_model), works on New York wall-clock strings and walks each session bar by bar
in plain Python. Then controls for ORB5 (cv-029: an asymmetric stop / target needs a random-direction placebo with the same structure): the same trade taken AGAINST the
first candle (stop at the candle's other end), and a random side each day.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/authors_other_rules_audit.py NQ|ES"""
import os, sys
import numpy as np, pandas as pd

R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); root = sys.argv[1]; USD, COST = {'NQ': (2.0, 2.0), 'ES': (5.0, 3.5)}[root]
OUT = f'{R}/scratch/edge_plan/authors_other_rules'
thin = pd.read_parquet(f'{R}/scratch/stat_model/roll_{root}.parquet', columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(thin[thin.thin_front.astype(bool)].trade_date))
d = pd.read_parquet(f'{R}/scratch/stat_model/stitched_1m_{root}.parquet', columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'],
                    filters=[('trade_date', '>=', pd.Timestamp('2016-09-09')), ('trade_date', '<=', pd.Timestamp('2025-05-16'))])
d = d[~pd.to_datetime(d.trade_date).isin(thin)]; ny = d.index.tz_convert('America/New_York'); d = d.assign(hm=ny.strftime('%H:%M'), day=pd.to_datetime(d.trade_date)); rth = d[(d.hm >= '09:30') & (d.hm < '16:00')]
FIRST = ['09:30', '09:31', '09:32', '09:33', '09:34']; CHECKS = [f'{h:02d}:{m:02d}' for h in range(9, 16) for m in (0, 15, 30, 45) if (h, m) >= (9, 45)]
before = lambda t: (pd.Timestamp('2000-01-01 ' + t) - pd.Timedelta(minutes=1)).strftime('%H:%M')     # noqa: E731


def orb_walk(g, side):
    """One session, given the side: entry at the 09:35 open, stop at the first candle's far end for that side, target 10 x risk, else the last close."""
    f = g[g.hm.isin(FIRST)]; rest = g[g.hm >= '09:35']
    if rest.empty or rest.hm.iloc[0] != '09:35': return None
    e = rest.open.iloc[0]; stop = f.low.min() if side > 0 else f.high.max(); risk = side * (e - stop)
    if risk <= 0: return None
    tgt = e + side * 10 * risk
    for i, (o, h, l) in enumerate(zip(rest.open.to_numpy(), rest.high.to_numpy(), rest.low.to_numpy())):
        if side > 0:
            if i > 0 and o < stop: return e, o, risk
            if l <= stop: return e, stop, risk
            if h >= tgt: return e, tgt, risk
        else:
            if i > 0 and o > stop: return e, o, risk
            if h >= stop: return e, stop, risk
            if l <= tgt: return e, tgt, risk
    return e, rest.close.iloc[-1], risk


sess, per = [], {}
for day, g in rth.groupby('day', sort=True):
    full = len(g) >= 380 and g.hm.iloc[0] == '09:30'; sess.append((day, g.contract.iloc[0], g.high.max(), g.low.min(), g.close.iloc[-1], full))
    if full: per[day] = g
S = pd.DataFrame(sess, columns=['day', 'con', 'hi', 'lo', 'last', 'full']).set_index('day'); pc = S['last'].shift(1).where(S.con.shift(1) == S.con)
tr = pd.concat([S.hi - S.lo, (S.hi - pc).abs(), (S.lo - pc).abs()], axis=1).max(axis=1); fd = S.index[S.full]; atr = tr[fd].rolling(14).mean().shift(1)     # the 14 full sessions before the day
tested = [x for x in fd if np.isfinite(atr[x])]; adr = (S.hi - S.lo).where(S.full).shift(1).rolling(20, min_periods=15).mean()
orb, both, band = [], [], []
for day in tested:
    g = per[day]; f = g[g.hm.isin(FIRST)]; o1, c1 = g.open.iloc[0], f.close.iloc[-1]; side = int(np.sign(c1 - o1)); rl, rs = orb_walk(g, 1), orb_walk(g, -1)
    if side != 0:
        r = rl if side > 0 else rs
        if r is not None: orb.append((day, side, r[0], r[1], side * (r[1] - r[0]), r[2])); a = rs if side > 0 else rl; both.append((day, side * (r[1] - r[0]), (-side) * (a[1] - a[0]) if a is not None else np.nan))
    gi = g.set_index('hm'); o0 = gi.open.iloc[0]; cl = gi.close.reindex(pd.Index(sorted(set(gi.index) | set(CHECKS) | {before(t) for t in CHECKS}))).ffill(); ub, lb = o0 + 0.5 * atr[day], o0 - 0.5 * atr[day]; pos, ent = 0, None
    for t in CHECKS:
        p = cl[before(t)]; x = gi.open[t] if t in gi.index else p; new = pos
        if pos == 1 and p <= o0: new = 0
        if pos == -1 and p >= o0: new = 0
        if new == 0: new = 1 if p > ub else (-1 if p < lb else 0)
        if new != pos:
            if pos != 0: band.append((day, pos, ent[0], ent[1], x))
            if new != 0: ent = (t, x)
            pos = new
    if pos != 0: band.append((day, pos, ent[0], ent[1], gi.close.iloc[-1]))
t_of = lambda x: float(np.mean(x) / (np.std(x, ddof=1) / np.sqrt(len(x))))     # noqa: E731
O = pd.DataFrame(orb, columns=['day', 'side', 'entry', 'exit', 'pts', 'risk']); B = pd.DataFrame(band, columns=['day', 'side', 'entry_t', 'entry', 'exit']); B['pts'] = B.side * (B.exit - B.entry)
for name, T2 in (('ORB5', O), ('BAND', B)):
    net = (T2.pts * USD - COST).groupby(T2.day).sum().reindex(tested).fillna(0.0); A = pd.read_parquet(f'{OUT}/trades_{root}_{name}.parquet'); D = pd.read_parquet(f'{OUT}/daily_{root}_{name}.parquet')
    key = lambda X: set(zip(pd.to_datetime(X.day), X.side, np.round(X.entry, 2), np.round(X.exit, 2)))     # noqa: E731
    a, b = key(A), key(T2); print(f'{root} {name} SECOND METHOD: sessions {len(tested)} trades {len(T2)} mean ${net.mean():+.2f}/session plain t {t_of(net.to_numpy()):+.2f} total ${net.sum():+.0f} | first method: sessions {len(D)} trades {len(A)} '
                                  f'mean ${D.net.mean():+.2f} | identical trades {len(a & b)} | only first {len(a - b)} | only second {len(b - a)} | daily max abs diff ${float((D.net.reindex(net.index) - net).abs().max()):.4f}')
    x = net.to_numpy(); eq = net.cumsum(); dd = eq.cummax().clip(lower=0) - eq; w = net.rolling(63).sum().dropna(); wk = net.groupby(net.index.to_period('W')).sum()
    print(f'   weekly-sum t {t_of(wk.to_numpy()):+.2f} | deepest fall ${dd.max():.0f} (trough {dd.idxmax().date()}), longest under water {int((dd > 0).astype(int).groupby((dd == 0).cumsum()).sum().max())} sessions | rolling 63 sessions: median ${w.median():+.0f}, '
          f'10th pct ${w.quantile(.1):+.0f}, above zero {float((w > 0).mean()):.0%} | since 2023: ${net[net.index >= "2023-01-01"].mean():+.2f}/session (n {int((net.index >= "2023-01-01").sum())})')
    net.rename('net').to_frame().to_parquet(f'{OUT}/audit_daily_{root}_{name}.parquet')
P = pd.DataFrame(both, columns=['day', 'real', 'anti']).dropna(); rng = np.random.default_rng(5); pick = rng.random((5000, len(P))) < 0.5; rand = np.where(pick, P.real.to_numpy(), P['anti'].to_numpy()).mean(axis=1)
print(f'{root} ORB5 CONTROL (same structure, other direction): with the first candle {P.real.mean():+.2f} pts a trade (t {t_of(P.real.to_numpy()):+.2f}) | AGAINST it {P["anti"].mean():+.2f} (t {t_of(P["anti"].to_numpy()):+.2f}) | random side each day: mean {rand.mean():+.2f}, '
      f'99th pct {np.quantile(rand, .99):+.2f}, share of random runs at or above the real {(1 + (rand >= P.real.mean()).sum()) / 5001:.4f} | with minus against, paired: {(P.real - P["anti"]).mean():+.2f} pts (t {t_of((P.real - P["anti"]).to_numpy()):+.2f})')
rk = (O.risk / O.day.map(adr)).dropna(); q = pd.qcut(rk, 3, labels=['small stop', 'middle', 'large stop']); rr = (O.pts - COST / USD) / O.risk
print(f'{root} ORB5 by the size of the stop against ADR20 (thirds; described only): ' + ' | '.join(f'{k}: n {len(v)}, {v.mean():+.2f} pts, {rr[v.index].mean():+.3f} R, stop {rk[v.index].median():.3f} ADR' for k, v in O.pts.groupby(q, observed=True)))
