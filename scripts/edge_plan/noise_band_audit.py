#!/usr/bin/env python3
"""Row 500 audit (0 counted tests): an INDEPENDENT re-derivation of scripts/edge_plan/noise_band_momentum.py, written from the paper's text, sharing no code with it.
It reads the raw stitched file itself, works on New York wall-clock timestamps (not minute offsets), builds the bands from a time-of-day pivot, and walks each session
with plain Python. Then controls: hold the first entry to the close with no stop; the same with sides shuffled across days; concentration; by year in ADR20 units.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/noise_band_audit.py NQ|ES"""
import json, os, sys
import numpy as np, pandas as pd

R = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
root = sys.argv[1]; USD, COST = {'NQ': (2.0, 2.0), 'ES': (5.0, 3.5)}[root]
thin = pd.read_parquet(f'{R}/scratch/stat_model/roll_{root}.parquet', columns=['trade_date', 'thin_front']); thin = set(pd.to_datetime(thin[thin.thin_front.astype(bool)].trade_date))
d = pd.read_parquet(f'{R}/scratch/stat_model/stitched_1m_{root}.parquet', columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date'],
                    filters=[('trade_date', '>=', pd.Timestamp('2016-09-09')), ('trade_date', '<=', pd.Timestamp('2025-05-16'))])
d = d[~pd.to_datetime(d.trade_date).isin(thin)]; ny = d.index.tz_convert('America/New_York'); d = d.assign(hm=ny.strftime('%H:%M'), day=pd.to_datetime(d.trade_date))
rth = d[(d.hm >= '09:30') & (d.hm < '16:00')]
times = [f'{h:02d}:{m:02d}' for h in range(10, 16) for m in (0, 30)]                 # decision times 10:00 .. 15:30
prev = {t: (pd.Timestamp('2000-01-01 ' + t) - pd.Timedelta(minutes=1)).strftime('%H:%M') for t in times}
rows, sess = {}, []
for day, g in rth.groupby('day', sort=True):
    if len(g) < 380 or g.hm.iloc[0] != '09:30': 
        sess.append((day, g.contract.iloc[0], g.close.iloc[-1], False, np.nan)); continue
    g = g.set_index('hm'); o0 = g.open.iloc[0]; cl = g.close.reindex(pd.Index(sorted(set(g.index) | set(prev.values()) | set(times)))).ffill()
    tp = (g.high + g.low + g.close) / 3; cum_v, cum_pv = g.volume.cumsum(), (tp * g.volume).cumsum(); vw = (cum_pv / cum_v).reindex(cl.index).ffill()
    rec = {}
    for t in times:
        p = cl[prev[t]]; rec[t] = dict(p=p, fill=g.open[t] if t in g.index else p, vwap=vw[prev[t]], move=abs(p / o0 - 1))
    rows[day] = dict(o0=o0, rec=rec, last=g.close.iloc[-1], con=g.contract.iloc[0], rng=g.high.max() - g.low.min())
    sess.append((day, g.contract.iloc[0], g.close.iloc[-1], True, g.high.max() - g.low.min()))
S = pd.DataFrame(sess, columns=['day', 'con', 'last', 'full', 'rng']).set_index('day')
full_days = [x for x in S.index if S.full[x]]; mv = pd.DataFrame({t: [rows[x]['rec'][t]['move'] for x in full_days] for t in times}, index=full_days)
sig = mv.rolling(14).mean().shift(1)                                                  # the 14 full sessions before the day
adr = S.rng.where(S.full).shift(1).rolling(20, min_periods=15).mean()
tr = []
for i, day in enumerate(full_days):
    if sig.loc[day].isna().any(): continue
    j = S.index.get_loc(day); pc = S['last'].iloc[j - 1] if (j > 0 and S.con.iloc[j - 1] == rows[day]['con']) else None
    o0 = rows[day]['o0']; hi, lo = (max(o0, pc), min(o0, pc)) if pc is not None else (o0, o0); pos = 0; ent = None
    for t in times:
        r = rows[day]['rec'][t]; ub, lb = hi * (1 + sig.loc[day, t]), lo * (1 - sig.loc[day, t]); p = r['p']
        if pos == 0: new = 1 if p > ub else (-1 if p < lb else 0)
        elif pos == 1: new = -1 if p < lb else (0 if p < max(ub, r['vwap']) else 1)
        else: new = 1 if p > ub else (0 if p > min(lb, r['vwap']) else -1)
        if new != pos:
            if pos != 0: tr.append((day, pos, ent[0], ent[1], t, r['fill']))
            if new != 0: ent = (t, r['fill'])
            pos = new
    if pos != 0: tr.append((day, pos, ent[0], ent[1], '16:00', rows[day]['last']))
T = pd.DataFrame(tr, columns=['day', 'side', 'entry_t', 'entry', 'exit_t', 'exit']); T['pts'] = T.side * (T.exit - T.entry)
tested = [x for x in full_days if not sig.loc[x].isna().any()]; net = (T.pts * USD - COST).groupby(T.day).sum().reindex(tested).fillna(0.0)
t_of = lambda x: float(np.mean(x) / (np.std(x, ddof=1) / np.sqrt(len(x))))
print(f'{root} SECOND METHOD: sessions {len(tested)} trades {len(T)} mean ${net.mean():+.2f}/session t{t_of(net.to_numpy()):+.2f} total ${net.sum():+.0f} mean pts/trade {T.pts.mean():+.3f}')
A = pd.read_parquet(f'{R}/scratch/edge_plan/noise_band_momentum/trades_{root}.parquet'); B = pd.read_parquet(f'{R}/scratch/edge_plan/noise_band_momentum/daily_{root}.parquet')
key = lambda X, et: list(zip(pd.to_datetime(X.day), X.side, et, np.round(X.entry, 4), np.round(X.exit, 4)))
a = set(key(A, A.entry_min.map(lambda m: f'{m // 60:02d}:{m % 60:02d}'))); b = set(key(T, T.entry_t))
print(f'   first method: sessions {len(B)} trades {len(A)} mean ${B.net.mean():+.2f} | identical trades {len(a & b)} | only first {len(a - b)} | only second {len(b - a)} | daily max abs diff ${float((B.net.reindex(net.index) - net).abs().max()):.4f}')
# --- controls
first = T.sort_values(['day', 'entry_t']).groupby('day').first(); last_px = pd.Series({x: rows[x]['last'] for x in first.index}); hold = first.side * (last_px - first.entry)
print(f'   CONTROL no stop, first entry held to the close: n {len(hold)} mean {hold.mean():+.2f} pts t{t_of(hold.to_numpy()):+.2f} | long {hold[first.side > 0].mean():+.2f} short {hold[first.side < 0].mean():+.2f}')
raw = (last_px - first.entry); rng = np.random.default_rng(3); sh = np.array([(rng.permutation(first.side.to_numpy()) * raw.to_numpy()).mean() for _ in range(5000)])
print(f'   CONTROL sides shuffled across days (same entries, same exits at the close): mean of shuffles {sh.mean():+.2f} pts, 99th pct {np.quantile(sh, .99):+.2f}; real {hold.mean():+.2f}; shuffle p {(1 + (sh >= hold.mean()).sum()) / 5001:.4f}')
x = net.to_numpy(); srt = np.sort(x)[::-1]
print(f'   concentration: best 5 sessions = {srt[:5].sum() / x.sum():.0%} of the total, best 1% ({len(x) // 100}) = {srt[:len(x) // 100].sum() / x.sum():.0%}; without the best 1%: mean ${np.sort(x)[:-(len(x) // 100)].mean():+.2f} t{t_of(np.sort(x)[:-(len(x) // 100)]):+.2f}; median traded session ${np.median(x[x != 0]):+.2f}')
gp = (T.pts.groupby(T.day).sum().reindex(tested).fillna(0.0) / adr.reindex(tested)).dropna(); yr = gp.groupby(gp.index.year)
print('   by year, ADR20 a session (t): ' + ' | '.join(f'{y} {v.mean():+.3f} ({t_of(v.to_numpy()):+.1f})' for y, v in yr))
for c in (COST, 2 * COST, 3 * COST): print(f'   cost ${c:.2f} a round trip: mean ${(T.pts * USD - c).groupby(T.day).sum().reindex(tested).fillna(0).mean():+.2f}/session', end=' ')
print(); eq = net.cumsum(); dd = (eq.cummax().clip(lower=0) - eq); print(f'   drawdown on 1 contract: max ${dd.max():.0f} (trough {dd.idxmax().date()}); longest stretch under water {int((dd > 0).astype(int).groupby((dd == 0).cumsum()).sum().max())} sessions; losing streak max {int(pd.Series((x < 0)).groupby((pd.Series(x) >= 0).cumsum()).sum().max())} sessions')
w = net.rolling(63).sum().dropna(); print(f'   rolling 63-session result on 1 contract: median ${w.median():+.0f}, 10th pct ${w.quantile(.1):+.0f}, 90th ${w.quantile(.9):+.0f}, share above zero {float((w > 0).mean()):.0%}')
net.rename('net').to_frame().to_parquet(f'{R}/scratch/edge_plan/noise_band_momentum/audit_daily_{root}.parquet')
