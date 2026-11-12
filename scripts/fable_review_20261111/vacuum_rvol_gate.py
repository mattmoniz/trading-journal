"""T10 (prereg amendment A11, look 289): the liquidity pull (live 500V ROC10 expansion rule) split by session relative volume (RVOL60) on EXPLORE, RTH and Globex.
Events and base results come from the shared onset loop and simulator (hr-022). No sealed data."""
import sys, os, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..'); sys.path.insert(0, os.path.join(HERE, '..', 'vacuum_sim'))
import unified_exit_lock as U
D = os.path.join(ROOT, 'scratch', 'fable_review_20261111'); rng = np.random.default_rng(2026111111); NB = 10000
b = pd.read_csv(os.path.join(D, 'nq1m_explore.csv'), parse_dates=['ts'], usecols=['ts', 'volume'])
h = b.ts.dt.hour; b['td'] = (b.ts + pd.to_timedelta(np.where(h >= 18, 1, 0), unit='D')).dt.strftime('%Y-%m-%d'); b['x'] = np.where(h >= 18, h * 60 + b.ts.dt.minute - 1080, h * 60 + b.ts.dt.minute + 360)
b = b[b.ts.dt.dayofweek.ne(5)]; days = sorted(b.td.unique()); di = {d: i for i, d in enumerate(days)}; V = np.zeros((len(days), 1380)); V[b.td.map(di).values, b.x.values] = b.volume.values
CS = np.concatenate([np.zeros((len(days), 1)), np.cumsum(V, axis=1)], axis=1); del b
def rvol(date, x, w):
    i = di.get(date)
    if i is None or i < 5: return np.nan
    lo = max(0, x - w); cur = CS[i, x] - CS[i, lo]; past = CS[max(0, i - 40):i, x] - CS[max(0, i - 40):i, lo]; past = past[past > 0][-20:]
    return cur / np.median(past) if len(past) >= 10 and cur > 0 else np.nan
rows = []
for o in U.vacuum_onsets():
    a = o['a']; x = int(o['en'][a] // 60); args = (o['o'], o['h'], o['l'], o['c'], o['ei'], o['last'])
    base, _, _ = U.sim_vac(*args, o['s'], o['sd'], None); fade, _, _ = U.sim_vac(*args, -o['s'], o['sd'], None); gross = o['s'] * (float(o['c'][o['last']]) - float(o['o'][o['ei']]))
    rows.append(dict(date=o['date'], pop=o['pop'], x=x, s=o['s'], base=base, fade=fade, gross_nostop=gross, dur=float(o['dur_win'][-1]), r60=rvol(o['date'], x, 60), r15=rvol(o['date'], x, 15), r240=rvol(o['date'], x, 240)))
T = pd.DataFrame(rows); T.to_csv(os.path.join(D, 't10_events.csv'), index=False); print(f"onsets {len(T)} | by track {T['pop'].value_counts().to_dict()} | RVOL60 missing {T.r60.isna().sum()}")
def dayboot(t, f):
    """f(frame) -> statistic; day-block bootstrap via per-day index lists."""
    ud = t.date.unique(); idx = {d: np.where(t.date.values == d)[0] for d in ud}; out = np.empty(NB)
    for k in range(NB): out[k] = f(np.concatenate([idx[d] for d in rng.choice(ud, len(ud))]))
    return out
res = []
for pop, nm in (('V_RTH', 'RTH'), ('V_GBX', 'GLOBEX')):
    t = T[(T['pop'] == pop) & T.r60.notna()].sort_values(['date', 'x']).reset_index(drop=True); q = t.r60.quantile([1 / 3, 2 / 3]).values; cls = np.where(t.r60 <= q[0], 0, np.where(t.r60 <= q[1], 1, 2)); base = t.base.values; fade = t.fade.values
    print(f"\n===== {nm}: N {len(t)} on {t.date.nunique()} days | all fires net {base.mean():+.2f} pt (fade net {fade.mean():+.2f}) | RVOL60 third cuts {q[0]:.2f} / {q[1]:.2f} | median RVOL60 {t.r60.median():.2f}")
    for c, lab in enumerate(('LOW', 'MID', 'HIGH')):
        m = cls == c; print(f"   {lab}: N {m.sum()} with-thrust net {base[m].mean():+.2f} (gross with stop {base[m].mean() + 2:+.2f}, no-stop 30-bar gross {t.gross_nostop[m].mean():+.2f}) | fade net {fade[m].mean():+.2f} | win share {np.mean(base[m] > 0):.3f} | sd {base[m].std():.1f}")
    hh = t.date.values <= np.sort(t.date.unique())[t.date.nunique() // 2 - 1]
    tests = (('HIGH minus LOW (two-sided)', lambda ii: base[ii][cls[ii] == 2].mean() - base[ii][cls[ii] == 0].mean(), 2),
             ('HIGH with-thrust net > 0', lambda ii: base[ii][cls[ii] == 2].mean(), 1), ('LOW fade net > 0', lambda ii: fade[ii][cls[ii] == 0].mean(), 1))
    allidx = np.arange(len(t))
    for lab, f, sides in tests:
        obs = f(allidx); bs = dayboot(t, f); p = float(np.mean(bs <= 0)) if sides == 1 else float(2 * min(np.mean(bs <= 0), np.mean(bs >= 0))); h1, h2 = f(allidx[hh]), f(allidx[~hh])
        print(f"   TEST {lab}: {obs:+.2f} pt, 90% day-block [{np.percentile(bs, 5):+.2f}, {np.percentile(bs, 95):+.2f}], p {p:.4f} | halves {h1:+.2f} / {h2:+.2f} | boot se {bs.std():.2f} (MDE ~{2.12 * bs.std():.2f})")
        res.append((p, f'{nm} {lab}', obs, h1, h2))
    print('   DESCRIPTIVE by RVOL60 fifth (net, no-stop gross, N):', [(round(base[g.index].mean(), 2), round(g.gross_nostop.mean(), 2), len(g)) for _, g in t.groupby(pd.qcut(t.r60, 5, labels=False))])
    for w in ('r15', 'r240'):
        u = t[t[w].notna()]; qq = u[w].quantile([1 / 3, 2 / 3]).values; print(f"   {w} thirds net: LOW {u.base[u[w] <= qq[0]].mean():+.2f} MID {u.base[(u[w] > qq[0]) & (u[w] <= qq[1])].mean():+.2f} HIGH {u.base[u[w] > qq[1]].mean():+.2f}")
    t['yr'] = t.date.str[:4]; print('   by year (LOW / MID / HIGH net):', {y: [round(g.base[cls[g.index] == c].mean(), 2) for c in range(3)] for y, g in t.groupby('yr')})
    if pop == 'V_RTH': f15 = t.dur <= 15; print(f"   signal bar <= 15 s: N {f15.sum()} net {base[f15].mean():+.2f} | slower: N {(~f15).sum()} net {base[~f15].mean():+.2f} | <=15 s within HIGH: {base[f15 & (cls == 2)].mean():+.2f} (N {(f15 & (cls == 2)).sum()}), within LOW: {base[f15 & (cls == 0)].mean():+.2f} (N {(f15 & (cls == 0)).sum()})")
    else:
        for lab, m in (('18:00-02:00', t.x < 480), ('02:00-08:00', (t.x >= 480) & (t.x < 840)), ('08:00-09:25', t.x >= 840)):
            print(f"   {lab}: N {m.sum()} net {base[m].mean():+.2f} | LOW {base[m & (cls == 0)].mean():+.2f} (N {(m & (cls == 0)).sum()}) HIGH {base[m & (cls == 2)].mean():+.2f} (N {(m & (cls == 2)).sum()}) | fade in LOW {fade[m & (cls == 0)].mean():+.2f}")
res.sort(); adj = 0; print('\nHolm at 0.10 across the six:')
for i, (p, lab, obs, h1, h2) in enumerate(res):
    adj = max(adj, min(1, p * (6 - i))); print(f"   {lab}: {obs:+.2f} pt p {p:.4f} Holm-adjusted {adj:.4f} | same sign halves {np.sign(h1) == np.sign(h2)} -> {'LEAD' if adj < .10 and np.sign(h1) == np.sign(h2) else 'NOT SHOWN'}")
