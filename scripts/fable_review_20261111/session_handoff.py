"""T9a-d (prereg amendment A10): session hand-offs on EXPLORE NQ 1-minute bars. Bars stamped at their START, ET. No sealed data."""
import sys, os, numpy as np, pandas as pd
from zoneinfo import ZoneInfo
from scipy.stats import spearmanr, rankdata
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tick_microstructure'))
from roll_calendar import nq_roll_week_dates
D = 'scratch/fable_review_20261111/'; rng = np.random.default_rng(2026111110); NB = 10000
b = pd.read_csv(D + 'nq1m_explore.csv', parse_dates=['ts']); ev = pd.read_csv(D + 'events.csv', parse_dates=['event_date'])
# trading day: bars from 18:00 belong to the next calendar day; x = minutes since 18:00 of the evening before
h = b.ts.dt.hour; b['td'] = (b.ts + pd.to_timedelta(np.where(h >= 18, 1, 0), unit='D')).dt.date
b['x'] = np.where(h >= 18, h * 60 + b.ts.dt.minute - 1080, h * 60 + b.ts.dt.minute + 360)
roll = set().union(*[nq_roll_week_dates(y) for y in (2023, 2024, 2025)])
short = set(ev[ev.event_type.isin(['HOLIDAY_SHORT', 'EARLY_CLOSE'])].event_date.dt.date)
rel = set(ev[ev.event_type.isin(['CPI', 'NFP', 'FOMC_DECISION'])].event_date.dt.date)
ET, LON = ZoneInfo('America/New_York'), ZoneInfo('Europe/London')
def e_x(d):
    t = pd.Timestamp(d.year, d.month, d.day, 8, 0, tzinfo=LON).tz_convert(ET); return t.hour * 60 + t.minute + 360
X = lambda hh, mm: hh * 60 + mm + 360
rows = []
for d, g in b.groupby('td', sort=True):
    if d.weekday() >= 5 or d in roll or d in short: continue
    g = g.set_index('x'); e = e_x(d)
    W = {'a': ((0, e), (e, e + 60)), 'b': ((e, X(8, 0)), (X(8, 0), X(9, 0))), 'c': ((X(8, 0), X(9, 30)), (X(9, 30), X(10, 30))), 'd': ((X(9, 30), X(15, 0)), (X(15, 0), X(16, 0)))}
    r = {'d': d, 'e': e}
    def seg(lo, hi):
        s = g.loc[(g.index >= lo) & (g.index < hi)]
        if len(s) < 0.9 * (hi - lo): return None
        return s
    for k, (o, nx) in W.items():
        so, sn = seg(*o), seg(*nx)
        if so is None or sn is None: continue
        r[k + '_out'] = so.close.iloc[-1] - so.open.iloc[0]; r[k + '_nxt'] = sn.close.iloc[-1] - sn.open.iloc[0]
        hi, lo = so.high.max(), so.low.min(); r[k + '_pos'] = (so.close.iloc[-1] - lo) / (hi - lo) if hi > lo else .5; r[k + '_vol'] = so.volume.sum()
        r[k + '_nabs'] = sn.high.max() - sn.low.min()
        if k == 'c':
            for mm, nm in ((30, 'n30'), (90, 'n90')):
                s2 = seg(X(9, 30), X(9, 30) + mm); r['c_' + nm] = (s2.close.iloc[-1] - s2.open.iloc[0]) if s2 is not None else np.nan
    rows.append(r)
T = pd.DataFrame(rows); print(f"trading days kept {len(T)}; days with E at 04:00 ET {(T.e == X(4, 0)).sum()}")
def perm_p(x, y):
    r0 = spearmanr(x, y)[0]; rx = rankdata(x); ry = rankdata(y); rx = (rx - rx.mean()) / rx.std(); ry = (ry - ry.mean()) / ry.std()
    pr = np.array([np.mean(rx * rng.permutation(ry)) for _ in range(NB)]); return r0, float(np.mean(np.abs(pr) >= abs(r0)))
def bci(x, y):
    n = len(x); v = [spearmanr(x[i], y[i])[0] for i in (rng.integers(0, n, n) for _ in range(2000))]; return np.percentile(v, [5, 95])
names = {'a': 'T9a Asia -> Europe open', 'b': 'T9b Europe -> US pre-open 08:00', 'c': 'T9c pre-open -> cash 09:30', 'd': 'T9d cash -> last hour 15:00'}
res = {}
for k in 'abcd':
    t = T.dropna(subset=[k + '_out', k + '_nxt']).reset_index(drop=True).copy()
    for c in ('_out', '_nxt'): t['z' + c] = t[k + c] / t[k + c].rolling(60).std().shift(1)
    t['vr'] = t[k + '_vol'].rolling(61).apply(lambda w: (w[:-1] < w[-1]).mean(), raw=True)
    t = t.dropna(subset=['z_out', 'z_nxt']).reset_index(drop=True); x, y = t.z_out.values, t.z_nxt.values
    r0, p = perm_p(x, y); ci = bci(x, y); hh = len(t) // 2; r1 = spearmanr(x[:hh], y[:hh])[0]; r2 = spearmanr(x[hh:], y[hh:])[0]; res[k] = (r0, p, r1, r2)
    print(f"\n{names[k]}: N={len(t)} rho={r0:+.3f} 90% [{ci[0]:+.3f}, {ci[1]:+.3f}] perm p={p:.4f} | halves {r1:+.3f} / {r2:+.3f}")
    q = pd.qcut(t.z_out, 5, labels=['Q1 most down', 'Q2', 'Q3', 'Q4', 'Q5 most up'])
    print('   next-window mean points by outgoing-move quintile:', {a: round(v, 1) for a, v in t.groupby(q, observed=True)[k + '_nxt'].mean().items()}, '| sd of next window', round(t[k + '_nxt'].std(), 1))
    sgn = np.sign(t[k + '_out']) * t[k + '_nxt']; print(f"   simple follow (next move signed by the outgoing direction): mean {sgn.mean():+.2f} pt, hit rate {np.mean(sgn > 0):.3f}; top+bottom quintile only: {sgn[(q == 'Q1 most down') | (q == 'Q5 most up')].mean():+.2f} pt")
    m = ~t.d.isin(rel); print(f"   without CPI/NFP/FOMC days: N={m.sum()} rho={spearmanr(x[m], y[m])[0]:+.3f}")
    for lab, mk in (('lower third of range', t[k + '_pos'] < 1 / 3), ('middle', (t[k + '_pos'] >= 1 / 3) & (t[k + '_pos'] <= 2 / 3)), ('upper third', t[k + '_pos'] > 2 / 3)):
        print(f"   close in {lab}: N={mk.sum()} rho={spearmanr(x[mk], y[mk])[0]:+.3f} next mean {t[k + '_nxt'][mk].mean():+.2f} pt", end=' |')
    print(); lo, hi_ = t.vr < .5, t.vr >= .5
    print(f"   outgoing volume lower half: N={lo.sum()} rho={spearmanr(x[lo], y[lo])[0]:+.3f} | upper half: N={hi_.sum()} rho={spearmanr(x[hi_], y[hi_])[0]:+.3f}")
    print(f"   |outgoing move| vs next window RANGE (volatility hand-off): rho={spearmanr(np.abs(x), t[k + '_nabs'] / t[k + '_nabs'].rolling(60).mean().shift(1).bfill())[0]:+.3f}")
    if k == 'c':
        for nm in ('n30', 'n90'): mm = t['c_' + nm].notna(); print(f"   T9c next {nm[1:]} minutes: rho={spearmanr(x[mm], t['c_' + nm][mm])[0]:+.3f}")
ps = sorted(((res[k][1], k) for k in 'abcd')); print('\nHolm at 0.10 across the four:'); adj = 0
for i, (p, k) in enumerate(ps):
    adj = max(adj, min(1, p * (4 - i))); r0, _, r1, r2 = res[k]
    print(f"   {names[k]}: p={p:.4f} Holm-adjusted {adj:.4f} | |rho|>=0.10 {abs(r0) >= .10} | same sign halves {np.sign(r1) == np.sign(r2)} -> {'LEAD' if adj < .10 and abs(r0) >= .10 and np.sign(r1) == np.sign(r2) else 'NOT SHOWN'}")
